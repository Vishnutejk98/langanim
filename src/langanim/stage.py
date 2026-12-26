"""The Python heart of LangAnim.

``LangAnimStage`` maps a LangGraph automatically, then runs it — or a complete
scripted auto-explore tour — on a background worker while streaming paced
animation events to every connected browser over an in-process event bus.
"""

from __future__ import annotations

import asyncio
import inspect
import threading
import time
from dataclasses import dataclass, field
from typing import Any, AsyncIterator, Callable, Iterator, Mapping

from .events import DEFAULT_TIMING, clamp_hold, new_run_id, sanitize_output
from .explore import build_explore_beats, explore_summary
from .graph import Topology, TopologyEdge, TopologyNode, inspect_graph
from .harness import activity, create_harness_callback, parse_activity_payload
from .layout import layout_topology
from .personas import Persona, build_persona
from .scene import build_scene, make_personas, personas_to_scene

MOTION_EVENT_TYPES = {
    "run:start",
    "run:end",
    "run:error",
    "run:cancel",
    "node:enter",
    "node:update",
    "node:exit",
    "edge:traverse",
    "tool:start",
    "tool:end",
    "caption",
    "wait",
}
TERMINAL_EVENTS = {"run:end", "run:error", "run:cancel"}


class RunCancelled(Exception):
    """Internal signal: a newer run or an explicit stop superseded this one."""


@dataclass
class _RunContext:
    run_id: str
    mode: str  # "run" | "explore"
    cancel: threading.Event = field(default_factory=threading.Event)
    last_node: str | None = None

    @property
    def cancelled(self) -> bool:
        return self.cancel.is_set()


class LangAnimStage:
    """Wrap a compiled LangGraph and turn it into an animated, observable stage."""

    def __init__(
        self,
        graph: Any = None,
        *,
        spec: Mapping[str, Any] | None = None,
        name: str | None = None,
        title: str | None = None,
        graph_name: str | None = None,
        auto_explore: bool | Mapping[str, Any] = False,
        explore_loop: bool | None = None,
        loop_delay: float | None = None,
        speed: float = 1.0,
        timing: Mapping[str, float] | None = None,
        overrides: Mapping[str, Any] | None = None,
        edge_overrides: list[Mapping[str, Any]] | None = None,
        trace_llms: bool = True,
        vega: Any = None,  # reserved for forward compatibility
    ) -> None:
        self._lock = threading.RLock()
        self._source_graph = graph if spec is None else None
        self.graph = self._resolve_graph(graph if spec is None else spec)
        self._display_source = spec if spec is not None else graph

        clean_overrides, clean_edges = self._split_overrides(overrides, edge_overrides)
        self._overrides = clean_overrides
        self._edge_overrides = clean_edges

        raw_topo = inspect_graph(self._display_source, name=graph_name or name or title)
        self.scene, self.topology, self.layout_result = build_scene(
            topo=raw_topo,
            title=title or name or graph_name,
            graph_name=graph_name or name or title,
            overrides=self._overrides,
            edge_overrides=self._edge_overrides,
        )
        self.scene["graphName"] = self.scene.get("graphName") or "langgraph"
        self.graph_name = str(self.scene["graphName"])
        self.title = str(self.scene.get("title") or title or name or "LangGraph")
        self.name = name or self.title

        self._timing: dict[str, int] = dict(DEFAULT_TIMING)
        if timing:
            for key, value in timing.items():
                if key in self._timing and isinstance(value, (int, float)):
                    self._timing[key] = int(max(0, value))

        self._speed = self._clamp_speed(speed)
        self._paused = False
        self._trace_llms = bool(trace_llms)
        self._default_input = None

        # Event bus
        self._subscribers: dict[int, tuple[asyncio.AbstractEventLoop, asyncio.Queue[dict[str, Any]]]] = {}
        self._next_sub_id = 0
        self._seq = 0
        self._runtime: list[dict[str, Any]] = []
        self._max_runtime = 600
        self._run_state: dict[str, Any] = {
            "running": False,
            "mode": "idle",
            "runId": None,
            "paused": False,
            "speed": self._speed,
            "caption": "",
        }

        # Execution state
        self._ctx: _RunContext | None = None
        self._workers: list[threading.Thread] = []
        self._dynamic_nodes: set[str] = set()
        self.last_result: Any = None
        self.last_error: str | None = None
        self._explore_delay = float(loop_delay if loop_delay is not None else self._timing["loop_delay"] / 1000.0)

        # Start a guided tour in the background if requested.
        if auto_explore:
            cfg = auto_explore if isinstance(auto_explore, Mapping) else {}
            loop = cfg.get("loop", True) if isinstance(cfg, Mapping) else True
            if explore_loop is not None:
                loop = explore_loop
            delay = cfg.get("delay") if isinstance(cfg, Mapping) else None
            self.start_explore(loop=bool(loop), delay=float(delay) if delay is not None else None)

    # ------------------------------------------------------------------ setup
    @staticmethod
    def _resolve_graph(graph: Any) -> Any:
        if graph is None or isinstance(graph, Mapping):
            return graph
        if not (hasattr(graph, "stream") or hasattr(graph, "invoke")):
            compile_fn = getattr(graph, "compile", None)
            if callable(compile_fn):
                try:
                    return compile_fn()
                except Exception:
                    return graph
        return graph

    @staticmethod
    def _split_overrides(
        overrides: Mapping[str, Any] | None, edge_overrides: list[Mapping[str, Any]] | None
    ) -> tuple[dict[str, dict[str, Any]], list[dict[str, Any]]]:
        nodes: dict[str, dict[str, Any]] = {}
        edges: list[dict[str, Any]] = list(edge_overrides or [])
        if overrides:
            if "nodes" in overrides and isinstance(overrides.get("nodes"), Mapping):
                for key, value in overrides["nodes"].items():
                    if isinstance(value, Mapping):
                        nodes[str(key)] = dict(value)
            else:
                for key, value in overrides.items():
                    if isinstance(value, Mapping):
                        nodes[str(key)] = dict(value)
            if isinstance(overrides.get("edges"), list):
                edges.extend(dict(e) for e in overrides["edges"] if isinstance(e, Mapping))
        return nodes, edges

    @staticmethod
    def _clamp_speed(speed: Any) -> float:
        try:
            value = float(speed)
        except (TypeError, ValueError):
            value = 1.0
        return max(0.25, min(4.0, value))

    def _can_invoke(self) -> bool:
        g = self.graph
        return g is not None and (hasattr(g, "stream") or hasattr(g, "invoke"))

    def __getattr__(self, item: str) -> Any:
        # Delegate unknown attributes to the wrapped graph (get_state, update_state…).
        if item.startswith("_"):
            raise AttributeError(item)
        graph = object.__getattribute__(self, "graph")
        return getattr(graph, item)

    # --------------------------------------------------------------- properties
    @property
    def running(self) -> bool:
        return bool(self._run_state.get("running"))

    @property
    def mode(self) -> str:
        return str(self._run_state.get("mode") or "idle")

    @property
    def paused(self) -> bool:
        return self._paused

    @property
    def speed(self) -> float:
        return self._speed

    @property
    def static_dir(self) -> str:
        import os

        return os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")

    def scene_json(self) -> dict[str, Any]:
        return self.scene

    # ------------------------------------------------------------- event bus
    def subscribe(self, loop: asyncio.AbstractEventLoop | None = None) -> tuple[int, asyncio.Queue[dict[str, Any]]]:
        loop = loop or asyncio.get_running_loop()
        queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=1000)
        with self._lock:
            self._next_sub_id += 1
            sid = self._next_sub_id
            self._subscribers[sid] = (loop, queue)
        return sid, queue

    def unsubscribe(self, sid: int) -> None:
        with self._lock:
            self._subscribers.pop(sid, None)

    @staticmethod
    def _offer(queue: asyncio.Queue[dict[str, Any]], payload: dict[str, Any]) -> None:
        try:
            queue.put_nowait(payload)
        except asyncio.QueueFull:
            try:
                queue.get_nowait()
            except Exception:
                pass
            try:
                queue.put_nowait(payload)
            except Exception:
                pass

    def _broadcast(self, payload: dict[str, Any]) -> None:
        with self._lock:
            subscribers = list(self._subscribers.values())
        for loop, queue in subscribers:
            try:
                loop.call_soon_threadsafe(self._offer, queue, payload)
            except RuntimeError:
                # Event loop closed; the SSE endpoint will unsubscribe itself.
                continue

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            state = dict(self._run_state)
            state["paused"] = self._paused
            state["speed"] = self._speed
            state["running"] = bool(state.get("running"))
            return {
                "type": "sync",
                "scene": self.scene,
                "runtime": list(self._runtime),
                "state": state,
            }

    def _control_payload(self, **extra: Any) -> dict[str, Any]:
        payload = {
            "type": "control",
            "paused": self._paused,
            "speed": self._speed,
            "running": bool(self._run_state.get("running")),
            "mode": self._run_state.get("mode", "idle"),
        }
        payload.update(extra)
        return payload

    def _publish(self, ctx: _RunContext | None, event: Mapping[str, Any]) -> dict[str, Any] | None:
        """Stamp, remember and broadcast one motion event. Thread-safe."""
        if ctx is not None and (ctx.cancelled or ctx is not self._ctx):
            return None
        env = dict(event)
        etype = str(env.get("type") or "")
        if ctx is not None and not env.get("runId"):
            env["runId"] = ctx.run_id
        with self._lock:
            self._seq += 1
            env["seq"] = self._seq
            env["ts"] = int(time.time() * 1000)
            if etype in MOTION_EVENT_TYPES and ctx is not None:
                if etype == "run:start":
                    self._runtime = []
                    self._run_state.update(
                        running=True,
                        mode=env.get("mode", ctx.mode),
                        runId=env.get("runId", ctx.run_id),
                        paused=self._paused,
                        speed=self._speed,
                    )
                self._runtime.append(env)
                if len(self._runtime) > self._max_runtime:
                    self._runtime = self._runtime[-self._max_runtime :]
                if etype in TERMINAL_EVENTS:
                    self._run_state["running"] = False
                    if etype == "run:cancel":
                        self._run_state["mode"] = "idle"
                    self._run_state["paused"] = self._paused
                caption = env.get("narration") or env.get("text")
                if isinstance(caption, str) and caption:
                    self._run_state["caption"] = caption
        self._broadcast(env)
        return env

    def _publish_control(self, **extra: Any) -> None:
        with self._lock:
            self._run_state["paused"] = self._paused
            self._run_state["speed"] = self._speed
        self._broadcast(self._control_payload(**extra))

    def _publish_cancel(self, ctx: _RunContext, narration: str = "Run stopped.") -> None:
        ctx.cancel.set()
        env = {
            "type": "run:cancel",
            "runId": ctx.run_id,
            "narration": narration,
            "mode": "idle",
        }
        with self._lock:
            self._seq += 1
            env["seq"] = self._seq
            env["ts"] = int(time.time() * 1000)
            self._runtime.append(env)
            self._run_state.update(running=False, mode="idle", paused=self._paused, speed=self._speed, caption=narration)
        self._broadcast(env)

    def _publish_scene_update(self) -> None:
        with self._lock:
            self._seq += 1
            payload = {"type": "scene", "scene": self.scene, "seq": self._seq, "ts": int(time.time() * 1000)}
        self._broadcast(payload)

    # ----------------------------------------------------------------- pacing
    def _wait(self, ctx: _RunContext, ms: float) -> bool:
        """Paced, pausable, speed-aware wait. Returns False if the run was cancelled."""
        if ms <= 0:
            return not ctx.cancelled and ctx is self._ctx
        remaining = float(ms)
        while remaining > 0:
            if ctx.cancelled or ctx is not self._ctx:
                return False
            if self._paused:
                time.sleep(0.02)
                continue
            speed = self._speed
            step = min(0.02, remaining / 1000.0 / max(speed, 0.01))
            time.sleep(max(step, 0.001))
            if ctx.cancelled or ctx is not self._ctx:
                return False
            if not self._paused:
                remaining -= step * 1000.0 * speed
        return not ctx.cancelled and ctx is self._ctx

    # -------------------------------------------------------------- controls
    def pause(self) -> "LangAnimStage":
        if not self._paused:
            self._paused = True
            self._publish_control()
        return self

    def resume(self) -> "LangAnimStage":
        if self._paused:
            self._paused = False
            self._publish_control()
        return self

    def toggle_pause(self) -> bool:
        if self._paused:
            self.resume()
        else:
            self.pause()
        return self._paused

    def set_speed(self, speed: float) -> "LangAnimStage":
        self._speed = self._clamp_speed(speed)
        self._publish_control()
        return self

    def stop(self) -> None:
        """Stop the active run or tour and tell every viewer."""
        with self._lock:
            ctx = self._ctx
            was_running = bool(self._run_state.get("running"))
            if self._paused:
                self._paused = False
        if ctx is not None:
            if was_running:
                self._publish_cancel(ctx)
            else:
                # Between two tour cycles (or right after a terminal event) the
                # worker is still alive but not "running": cancel it and go idle.
                ctx.cancel.set()
                with self._lock:
                    self._run_state["running"] = False
                    self._run_state["mode"] = "idle"
            # Keep _ctx pointing at the cancelled context; new runs replace it.
        self._publish_control()

    def wait_until_idle(self, timeout: float | None = None) -> bool:
        """Wait until no run is active. Returns True when idle."""
        deadline = None if timeout is None else time.time() + timeout
        while True:
            if not self.running:
                return True
            if deadline is not None and time.time() >= deadline:
                return False
            time.sleep(0.015)

    # ---------------------------------------------------------------- contexts
    def _begin_ctx(self, mode: str, run_id: str | None = None) -> _RunContext:
        prefix = "explore" if mode == "explore" else "run"
        with self._lock:
            old = self._ctx
            if old is not None:
                old.cancel.set()
            ctx = _RunContext(run_id=run_id or new_run_id(prefix), mode=mode)
            self._ctx = ctx
            self._run_state["running"] = False
            return ctx

    def _spawn(self, target: Callable[..., Any], *args: Any) -> threading.Thread:
        thread = threading.Thread(target=target, args=args, daemon=True, name="langanim-worker")
        self._workers = [t for t in self._workers if t.is_alive()][-3:] + [thread]
        thread.start()
        return thread

    # ------------------------------------------------------------------ errors
    def _handle_error(self, ctx: _RunContext, exc: BaseException) -> None:
        message = str(exc) or exc.__class__.__name__
        if len(message) > 240:
            message = message[:239] + "…"
        self.last_error = message
        if ctx.cancelled or ctx is not self._ctx:
            return
        self._publish(
            ctx,
            {
                "type": "run:error",
                "node": ctx.last_node,
                "error": message,
                "narration": f"Run stopped — {message}",
            },
        )
        self._wait(ctx, self._timing["error"])

    # ------------------------------------------------------------- run events
    def _run_start_event(self, ctx: _RunContext) -> dict[str, Any]:
        if ctx.mode == "explore":
            narration = f"Auto-exploring {self.title} — every agent, edge, branch and loop."
        else:
            narration = "Incoming run — every agent, tool and handoff is traced live."
        return {
            "type": "run:start",
            "runId": ctx.run_id,
            "mode": ctx.mode,
            "title": self.title,
            "graphName": self.graph_name,
            "narration": narration,
        }

    # ---------------------------------------------------------- graph execution
    def invoke(self, input: Any = None, config: Mapping[str, Any] | None = None) -> Any:
        """Run the wrapped LangGraph with full animation. Returns its final state."""
        if not self._can_invoke():
            # Display-only stages still animate one complete simulated pass.
            raise RuntimeError("This LangAnim stage is display-only (no executable LangGraph). Use explore().")
        ctx = self._begin_ctx("run")
        gen = self._drive(ctx, input, config)
        try:
            while True:
                next(gen)
        except StopIteration as stop:
            return stop.value

    def stream(self, input: Any = None, config: Mapping[str, Any] | None = None) -> Iterator[Any]:
        """Instrumented stream: yields raw LangGraph chunks while animating."""
        if not self._can_invoke():
            raise RuntimeError("This LangAnim stage is display-only (no executable LangGraph). Use explore().")

        def generator() -> Iterator[Any]:
            ctx = self._begin_ctx("run")
            gen = self._drive(ctx, input, config)
            try:
                while True:
                    yield next(gen)
            except StopIteration:
                return

        return generator()

    def start_invoke(self, input: Any = None, config: Mapping[str, Any] | None = None) -> str:
        """Start a run on a background worker; stream results arrive over SSE."""
        ctx = self._begin_ctx("run")

        def worker() -> None:
            gen = self._drive(ctx, input, config)
            try:
                while True:
                    next(gen)
            except StopIteration as stop:
                self.last_result = stop.value
            except RunCancelled:
                pass
            except BaseException as exc:  # noqa: BLE001 - surfaced through SSE + last_error
                self.last_error = str(exc) or exc.__class__.__name__

        self._spawn(worker)
        return ctx.run_id

    def _drive(self, ctx: _RunContext, input: Any, config: Mapping[str, Any] | None) -> Iterator[Any]:
        """Generator: starts a run, yields raw graph chunks, returns the final state."""
        self._publish(ctx, self._run_start_event(ctx))
        if not self._wait(ctx, self._timing["start"]):
            raise RunCancelled()
        try:
            final = yield from self._run_events(ctx, input, config)
        except RunCancelled:
            return None
        except Exception as exc:  # noqa: BLE001 - re-raised after visual error
            self._handle_error(ctx, exc)
            raise
        return final

    def _merge_callbacks(self, user_callbacks: Any, harness: Any) -> Any:
        if user_callbacks is None:
            return [harness]
        if isinstance(user_callbacks, (list, tuple)):
            return [*user_callbacks, harness]
        # langchain_core CallbackManager supports copy()/add_handler().
        add_handler = getattr(user_callbacks, "add_handler", None)
        copy = getattr(user_callbacks, "copy", None)
        if callable(add_handler) and callable(copy):
            try:
                manager = copy()
                manager.add_handler(harness, inherit=True)
                return manager
            except Exception:
                pass
        return [user_callbacks, harness]

    def _run_events(self, ctx: _RunContext, input: Any, config: Mapping[str, Any] | None) -> Iterator[Any]:
        if not self._can_invoke():
            raise RuntimeError("No executable LangGraph on this stage.")
        t = self._timing
        controls: list[dict[str, Any]] = []
        harness = create_harness_callback(controls.append)
        merged: dict[str, Any] = dict(config or {})
        merged.pop("stream_mode", None)
        merged["callbacks"] = self._merge_callbacks(merged.get("callbacks"), harness)
        if "recursion_limit" not in merged:
            # Keep LangGraph's own default; do not interfere with it.
            pass

        node_map: dict[str, Persona] = {p.id: p for p in self.layout_result.nodes}
        start_ids = set(self.topology.starts())
        end_ids = set(self.topology.ends())
        active: list[str] = []
        visited: set[str] = set(start_ids)
        visit_order: list[str] = list(start_ids)
        cb_starts: dict[str, int] = {}
        updated: dict[str, int] = {}
        llm_shown: set[str] = set()
        agent_visits = 0
        handoffs = 0
        final_result: Any = None
        interrupted = False

        def known(node_id: str) -> bool:
            return node_id in node_map or node_id in start_ids or node_id in end_ids

        def active_default() -> str | None:
            if ctx.last_node and ctx.last_node in active:
                return ctx.last_node
            return active[-1] if active else (ctx.last_node if ctx.last_node in node_map else None)

        def rebuild_scene() -> None:
            personas = make_personas(self.topology, self._overrides)
            layout = _layout_personas(personas, self.topology)
            self.layout_result = layout
            self.scene = personas_to_scene(
                personas,
                self.topology,
                layout,
                graph_name=self.graph_name,
                title=self.title,
            )
            nonlocal node_map
            node_map = {p.id: p for p in layout.nodes}
            self._publish_scene_update()

        def ensure_node(node_id: str, source: str | None = None) -> None:
            nonlocal node_map
            if known(node_id):
                # A known node id is fine; never mutate the core topology.
                return
            self.topology.nodes.append(TopologyNode(id=node_id, kind="agent"))
            self._dynamic_nodes.add(node_id)
            if source and self.topology.get(source):
                self.topology.edges.append(
                    TopologyEdge(id=f"dyn{len(self.topology.edges)}:{source}->{node_id}", source=source, target=node_id, conditional=True)
                )
            elif self.topology.starts():
                start = self.topology.starts()[0]
                self.topology.edges.append(
                    TopologyEdge(id=f"dyn{len(self.topology.edges)}:{start}->{node_id}", source=start, target=node_id)
                )
            rebuild_scene()

        def ensure_edge(source: str, target: str) -> TopologyEdge | None:
            existing = self.topology.find_edges(source, target)
            if existing:
                return existing[0]
            if source in self._dynamic_nodes or target in self._dynamic_nodes:
                edge = TopologyEdge(id=f"dyn{len(self.topology.edges)}:{source}->{target}", source=source, target=target, conditional=True)
                self.topology.edges.append(edge)
                rebuild_scene()
                return edge
            return None

        def describe_node(node_id: str) -> str:
            persona = node_map.get(node_id)
            if persona is None:
                return f"Entering {node_id}."
            description = persona.description.strip()
            if persona.kind != "agent":
                return description
            return description if description.endswith((".", "!", "?")) else description + "."

        def exit_nodes(nodes: list[str], *, hold: bool = True) -> None:
            for nid in nodes:
                if nid not in active:
                    continue
                active.remove(nid)
                llm_shown.discard(nid)
                self._publish(ctx, {"type": "node:exit", "node": nid, "status": "done"})
            if nodes and hold:
                if not self._wait(ctx, t["exit"]):
                    raise RunCancelled()

        def publish_edge(edge: TopologyEdge, target_name: str, *, hold: int, index: int = 0) -> None:
            nonlocal handoffs
            if edge.source in start_ids:
                narration = f"Launching {target_name}."
            elif edge.label:
                narration = f"Branch “{edge.label}” → {target_name}."
            else:
                narration = f"{node_map[edge.source].name if edge.source in node_map else edge.source} hands off to {target_name}."
            handoffs += 1
            self._publish(
                ctx,
                {
                    "type": "edge:traverse",
                    "edgeId": edge.id,
                    "from": edge.source,
                    "to": edge.target,
                    "label": edge.label,
                    "narration": narration,
                    "hold": hold,
                    "index": index,
                },
            )
            if not self._wait(ctx, hold):
                raise RunCancelled()

        def enter_node(target: str) -> None:
            nonlocal agent_visits
            if target in active:
                return
            persona = node_map.get(target)
            if persona is None:
                return
            incoming = [e for e in self.topology.edges if e.target == target and e.source in node_map]
            from_active = [e for e in incoming if e.source in active]
            source_edges: list[TopologyEdge] = []
            if from_active:
                source_edges = from_active
            else:
                candidates = [e for e in incoming if e.source in visited or e.source in start_ids]
                if candidates:
                    # Prefer the most recently visited source.
                    recency = {nid: i for i, nid in enumerate(visit_order)}
                    candidates.sort(key=lambda e: recency.get(e.source, -1), reverse=True)
                    source_edges = candidates[:1]
                elif target in self._dynamic_nodes:
                    src = active[-1] if active else (visit_order[-1] if visit_order else None)
                    if src:
                        edge = ensure_edge(src, target)
                        if edge:
                            source_edges = [edge]
            to_exit = [e.source for e in source_edges if e.source in active]
            # De-duplicate while preserving order.
            to_exit = list(dict.fromkeys(to_exit))
            if to_exit:
                exit_nodes(to_exit)
            for idx, edge in enumerate(source_edges):
                publish_edge(edge, persona.name, hold=t["edge"] if len(source_edges) == 1 else max(240, t["edge"] - 80), index=idx)
            active.append(target)
            visited.add(target)
            visit_order.append(target)
            ctx.last_node = target
            llm_shown.discard(target)
            if target in end_ids:
                # Terminals pulse via edge events; no bubble needed.
                return
            agent_visits += 1
            self._publish(
                ctx,
                {
                    "type": "node:enter",
                    "node": target,
                    "activity": persona.activity,
                    "kind": "think",
                    "narration": describe_node(target),
                    "hold": t["enter"],
                },
            )
            if not self._wait(ctx, t["enter"]):
                raise RunCancelled()

        def drain_controls() -> None:
            while controls:
                item = controls.pop(0)
                kind = item.get("kind")
                if kind == "node_start":
                    node = item.get("node")
                    if not node:
                        continue
                    ensure_node(node, active[-1] if active else (visit_order[-1] if visit_order else None))
                    cb_starts[node] = cb_starts.get(node, 0) + 1
                    enter_node(node)
                elif kind == "tool_start":
                    node = item.get("node") or active_default()
                    if node:
                        ensure_node(node, active[-1] if active else None)
                        if node not in active and known(node):
                            enter_node(node)
                    name = str(item.get("name") or "tool")
                    persona = node_map.get(node) if node else None
                    who = persona.name if persona else "Agent"
                    self._publish(
                        ctx,
                        {
                            "type": "tool:start",
                            "node": node,
                            "name": name,
                            "text": name,
                            "narration": f"{who} calls {name}.",
                            "hold": t["tool"],
                        },
                    )
                    if not self._wait(ctx, t["tool"]):
                        raise RunCancelled()
                elif kind == "tool_end":
                    node = item.get("node") or active_default()
                    name = str(item.get("name") or "tool")
                    output = item.get("output") or item.get("error") or ""
                    label = f"{name} returned a result" if not item.get("error") else f"{name} failed — adjusting"
                    persona = node_map.get(node) if node else None
                    who = persona.name if persona else "Agent"
                    self._publish(
                        ctx,
                        {
                            "type": "tool:end",
                            "node": node,
                            "name": name,
                            "text": label,
                            "narration": f"{name} handed its result back to {who}.",
                            "hold": t["tool_end"],
                        },
                    )
                    if not self._wait(ctx, t["tool_end"]):
                        raise RunCancelled()
                elif kind == "llm_start":
                    if not self._trace_llms:
                        continue
                    node = item.get("node") or active_default()
                    if not node:
                        continue
                    if node not in active:
                        if not known(node):
                            continue
                        enter_node(node)
                    if node in llm_shown:
                        continue
                    llm_shown.add(node)
                    persona = node_map.get(node) if node else None
                    model = str(item.get("name") or "model")
                    who = persona.name if persona else "Agent"
                    self._publish(
                        ctx,
                        {
                            "type": "node:update",
                            "node": node,
                            "activity": f"Thinking with {model}",
                            "kind": "think",
                            "narration": f"{who} is thinking with {model}…",
                            "hold": t["update"],
                        },
                    )
                    if not self._wait(ctx, t["update"]):
                        raise RunCancelled()

        def handle_custom(payload: Any) -> None:
            default_node = active_default()
            parsed = parse_activity_payload(payload, default_node)
            if not parsed:
                return
            action = parsed["action"]
            node = parsed.get("node") or default_node
            hold = clamp_hold(parsed.get("hold"), t["update"])
            if action == "caption":
                self._publish(ctx, {"type": "caption", "text": parsed.get("text") or "", "hold": hold})
                if not self._wait(ctx, hold):
                    raise RunCancelled()
                return
            if not node:
                return
            if not known(node):
                ensure_node(node, active[-1] if active else None)
            if node not in active and node not in end_ids:
                enter_node(node)
            persona = node_map.get(node)
            name = persona.name if persona else node

            if action == "tool_start":
                tool = str(parsed.get("name") or "tool")
                text = parsed.get("text") or tool
                narration = parsed.get("narration") or f"{name} calls {tool}."
                hold_ms = clamp_hold(parsed.get("hold"), t["tool"])
                self._publish(
                    ctx,
                    {
                        "type": "tool:start",
                        "node": node,
                        "name": tool,
                        "text": str(text),
                        "narration": str(narration),
                        "hold": hold_ms,
                    },
                )
                if not self._wait(ctx, hold_ms):
                    raise RunCancelled()
            elif action == "tool_end":
                tool = str(parsed.get("name") or "tool")
                text = parsed.get("text") or f"{tool} finished"
                narration = parsed.get("narration") or f"{tool} handed its result back to {name}."
                hold_ms = clamp_hold(parsed.get("hold"), t["tool_end"])
                self._publish(
                    ctx,
                    {
                        "type": "tool:end",
                        "node": node,
                        "name": tool,
                        "text": str(text),
                        "narration": str(narration),
                        "hold": hold_ms,
                    },
                )
                if not self._wait(ctx, hold_ms):
                    raise RunCancelled()
            else:
                text = parsed.get("text") or parsed.get("narration") or "Thinking…"
                narration = parsed.get("narration")
                hold_ms = clamp_hold(parsed.get("hold"), t["update"])
                self._publish(
                    ctx,
                    {
                        "type": "node:update",
                        "node": node,
                        "activity": str(text),
                        "kind": parsed.get("kind") or "info",
                        "narration": narration,
                        "hold": hold_ms,
                    },
                )
                if not self._wait(ctx, hold_ms):
                    raise RunCancelled()

        # ---- open the real LangGraph stream and translate every chunk ----
        try:
            stream_obj = self.graph.stream(input, config=merged, stream_mode=["custom", "updates", "values"])  # type: ignore[union-attr]
        except TypeError:
            stream_obj = self.graph.stream(input, merged, stream_mode=["custom", "updates", "values"])  # type: ignore[union-attr]

        try:
            for chunk in stream_obj:
                if ctx.cancelled or ctx is not self._ctx:
                    raise RunCancelled()
                drain_controls()
                mode: str | None = None
                payload: Any = chunk
                if isinstance(chunk, tuple) and len(chunk) == 2 and isinstance(chunk[0], str):
                    mode, payload = chunk
                if mode == "values":
                    if isinstance(payload, Mapping):
                        final_result = dict(payload)
                        if "__interrupt__" in payload:
                            interrupted = True
                    else:
                        final_result = payload
                elif mode == "custom":
                    handle_custom(payload)
                elif mode == "updates":
                    if isinstance(payload, Mapping):
                        if "__interrupt__" in payload:
                            interrupted = True
                        for node, update in payload.items():
                            if node in ("__interrupt__", "__metadata__"):
                                continue
                            node = str(node)
                            ensure_node(node, active[-1] if active else (visit_order[-1] if visit_order else None))
                            updated[node] = updated.get(node, 0) + 1
                            if updated[node] > cb_starts.get(node, 0):
                                cb_starts[node] = cb_starts.get(node, 0) + 1
                                if node not in active:
                                    enter_node(node)
                            if isinstance(update, Mapping) and "__interrupt__" in update:
                                interrupted = True
                # A graph that ignored stream_mode and yielded raw update dicts:
                elif mode is None and isinstance(payload, Mapping):
                    for node in payload.keys():
                        if str(node) in node_map or not known(str(node)):
                            if str(node) in ("__interrupt__", "__metadata__"):
                                continue
                            nid = str(node)
                            updated[nid] = updated.get(nid, 0) + 1
                            if updated[nid] > cb_starts.get(nid, 0):
                                cb_starts[nid] = cb_starts.get(nid, 0) + 1
                                if nid not in active:
                                    enter_node(nid)
                yield chunk
            drain_controls()
        except RunCancelled:
            raise
        except Exception:
            # A node can fail on its very first step, before its buffered start
            # callback has been turned into an enter event. Drain those beats so
            # the audience sees *which* agent failed before the error lands.
            try:
                drain_controls()
            except Exception:
                pass
            raise

        # ---- close the visit gracefully ----
        exit_nodes(list(active))
        if not interrupted and not ctx.cancelled:
            last = ctx.last_node
            end_edge: TopologyEdge | None = None
            if last:
                for edge in self.topology.edges:
                    if edge.source == last and edge.target in end_ids:
                        end_edge = edge
                        break
            if end_edge is None:
                candidates = [e for e in self.topology.edges if e.target in end_ids and e.source in visited]
                end_edge = candidates[-1] if candidates else None
            if end_edge is not None:
                target_persona = node_map.get(end_edge.target)
                publish_edge(end_edge, target_persona.name if target_persona else "Finish", hold=t["edge"])
        narration = (
            "Paused for human input — resume when you're ready."
            if interrupted
            else f"Run complete — {agent_visits} agent steps and {handoffs} handoffs, mapped in real time."
        )
        stats = {
            "agentSteps": agent_visits,
            "handoffs": handoffs,
            "agents": len(self.topology.agents()),
            "edges": len(self.topology.edges),
        }
        result_payload = sanitize_output(final_result)
        self._publish(
            ctx,
            {
                "type": "run:end",
                "mode": "run",
                "narration": narration,
                "hold": t["end"],
                "interrupted": interrupted,
                "output": result_payload,
                "stats": stats,
                "endIds": sorted(end_ids),
            },
        )
        self.last_result = final_result
        if not self._wait(ctx, t["end"]):
            raise RunCancelled()
        return final_result

    # ----------------------------------------------------------- auto-explore
    def explore(self, *, loop: bool = False, delay: float | None = None) -> None:
        """Blocking auto-explore tour (or endless tour when ``loop=True``)."""
        ctx = self._begin_ctx("explore")
        self._explore_worker(ctx, loop=loop, delay=delay)

    def start_explore(self, *, loop: bool = False, delay: float | None = None) -> str:
        """Start an auto-explore tour on a background worker."""
        ctx = self._begin_ctx("explore")
        self._spawn(self._explore_worker, ctx, loop, delay)
        return ctx.run_id

    def replay(self, *, loop: bool = False) -> str:
        """Restart the complete auto-explore tour from the beginning."""
        return self.start_explore(loop=loop)

    def _explore_worker(self, ctx: _RunContext, loop: bool, delay: float | None = None) -> None:
        t = self._timing
        pause_seconds = self._explore_delay if delay is None else max(0.0, float(delay))
        waiting_cycle = False
        first = True
        try:
            while True:
                if not first:
                    ctx.run_id = new_run_id("explore")
                first = False
                self._publish(ctx, self._run_start_event(ctx))
                if not self._wait(ctx, t["start"]):
                    return
                beats = build_explore_beats(self.scene, t)
                for beat in beats:
                    if ctx.cancelled or ctx is not self._ctx:
                        return
                    event = dict(beat)
                    hold = clamp_hold(event.pop("hold", None), 600)
                    event["hold"] = hold
                    self._publish(ctx, event)
                    if not self._wait(ctx, hold):
                        return
                summary = explore_summary(self.scene)
                self._publish(
                    ctx,
                    {
                        "type": "run:end",
                        "mode": "explore",
                        "narration": f"Tour complete — {summary['agents']} agents, {summary['edges']} edges, every branch and loop mapped.",
                        "hold": t["explore_end"],
                        "stats": {**summary, "complete": True},
                        "output": {"tour": summary, "complete": True},
                        "endIds": sorted(self.topology.ends()),
                    },
                )
                if not self._wait(ctx, t["explore_end"]):
                    return
                if not loop:
                    return
                waiting_cycle = True
                if not self._wait(ctx, pause_seconds * 1000):
                    return
                waiting_cycle = False
        except RunCancelled:
            return
        finally:
            _ = waiting_cycle

    # --------------------------------------------------------------- dynamic
    def _add_dynamic_node(self, node_id: str, source: str | None = None) -> None:
        """Public helper for graphs that invent nodes at runtime (Send API, etc.)."""
        if self.topology.get(node_id):
            return
        self.topology.nodes.append(TopologyNode(id=node_id, kind="agent"))
        self._dynamic_nodes.add(node_id)
        if source and self.topology.get(source):
            self.topology.edges.append(TopologyEdge(id=f"dyn{len(self.topology.edges)}:{source}->{node_id}", source=source, target=node_id, conditional=True))
        personas = make_personas(self.topology, self._overrides)
        self.layout_result = _layout_personas(personas, self.topology)
        self.scene = personas_to_scene(personas, self.topology, self.layout_result, graph_name=self.graph_name, title=self.title)
        self._publish_scene_update()

    # ------------------------------------------------------------- integration
    def asgi(self, *, title: str | None = None) -> Any:
        """Return a mountable Starlette sub-app with viewer, SSE, run and control endpoints."""
        from .server import build_stage_app

        return build_stage_app(self, title=title)

    def attach(self, app: Any, path: str = "/langanim", *, title: str | None = None) -> "LangAnimStage":
        """Mount the animated viewer + API into an existing Starlette/FastAPI app."""
        app.mount(path, self.asgi(title=title))
        return self

    def show(
        self,
        host: str = "127.0.0.1",
        port: int = 8765,
        *,
        open_browser: bool = True,
        block: bool = True,
        title: str | None = None,
    ) -> Any:
        """Serve this stage in a standalone animated viewer."""
        from .server import serve_stage

        return serve_stage(self, host=host, port=port, open_browser=open_browser, block=block, title=title)


def _layout_personas(personas: list[Persona], topo: Topology) -> Any:
    result = layout_topology(personas, topo)
    if any(e.source == e.target for e in topo.edges):
        result.width += 86
    return result


def create_stage(spec: Mapping[str, Any] | Any, **options: Any) -> LangAnimStage:
    """Create a display-only animated stage from a plain graph spec (no LangGraph needed)."""
    return LangAnimStage(spec=spec, **options)


def langanim(
    graph: Any,
    *,
    app: Any = None,
    path: str = "/langanim",
    name: str | None = None,
    title: str | None = None,
    graph_name: str | None = None,
    auto_explore: bool | Mapping[str, Any] = False,
    explore_loop: bool | None = None,
    loop_delay: float | None = None,
    speed: float = 1.0,
    timing: Mapping[str, float] | None = None,
    overrides: Mapping[str, Any] | None = None,
    edge_overrides: list[Mapping[str, Any]] | None = None,
    trace_llms: bool = True,
) -> LangAnimStage:
    """Turn any LangGraph into animated agents — import, wrap, done.

    Parameters
    ----------
    graph:
        A compiled LangGraph (or a StateGraph builder, which is compiled for
        you), or a plain ``{"nodes": [...], "edges": [...]}`` spec.
    app:
        Optional Starlette/FastAPI app. When given, the viewer and API are
        mounted at ``path`` automatically.
    auto_explore:
        ``True`` starts a looping, complete guided tour immediately. A mapping
        like ``{"loop": False, "delay": 3}`` customises it.
    speed:
        Playback speed multiplier (0.25–4.0).
    overrides:
        Optional presentation hints: ``{"planner": {"name": "Captain"}}`` or
        ``{"nodes": {...}, "edges": [{"from": ..., "to": ..., "label": ...}]}``.
    """
    stage = LangAnimStage(
        graph,
        name=name,
        title=title,
        graph_name=graph_name,
        auto_explore=auto_explore,
        explore_loop=explore_loop,
        loop_delay=loop_delay,
        speed=speed,
        timing=timing,
        overrides=overrides,
        edge_overrides=edge_overrides,
        trace_llms=trace_llms,
    )
    if app is not None:
        stage.attach(app, path=path)
    return stage


__all__ = ["LangAnimStage", "RunCancelled", "activity", "create_stage", "langanim"]
