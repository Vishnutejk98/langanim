<div align="center">

# LangAnim

**Watch your LangGraph think.**

<p>
  <img src="https://img.shields.io/badge/python-3.10%2B-blue" alt="Python 3.10+" />
  <img src="https://img.shields.io/badge/license-MIT-green" alt="MIT License" />
  <img src="https://img.shields.io/badge/LangGraph-compatible-purple" alt="LangGraph Compatible" />
  <img src="https://img.shields.io/badge/API%20keys-none%20required-brightgreen" alt="No API keys required" />
  <img src="https://img.shields.io/badge/Node.js-not%20required-orange" alt="No Node.js required" />
</p>

<p>
  LangAnim is a Python SDK that turns any LangGraph into a cast of animated agent characters. Wrap a graph in one call and LangAnim auto-discovers its topology, assigns every node a persona, routes the layout, traces real runs through the full lifecycle — nodes, tools, edges, branches, joins, loop-backs, handoffs, start, finish and final result — and can auto-explore the complete workflow, every node and every edge, with zero configuration.
</p>

<p>
  <img src="https://github.com/Vishnutejk98/langanim/blob/main/docs/assets/langanim-demo-v1.gif.gif?raw=true" alt="LangAnim Demo" width="800" />
</p>

</div>

- **All of the logic is Python.** Graph mapping, personas, layout, the harness, pacing, the SSE event bus and the auto-explore choreography live in `langanim`. The browser file (`langanim-stage.js`) only paints the scenes and events Python computed.
- **No API keys, no Node, no frontend build.** The demo workflows are deterministic LangGraphs, and the viewer is plain static JS/CSS shipped with the package.
- **Real runs stay real.** `stage.invoke(...)` returns exactly what your graph returns, `stage.stream(...)` yields the raw LangGraph chunks. The animation is paced alongside execution, never instead of it.

---

## Install

### From this repo (local)

```bash
git clone <your-repo-url>
cd langanim
pip install -e ".[demo]"
```

- `pip install -e ".[demo]"` installs the LangAnim package in editable mode **and** the demo dependencies (`langgraph`).
- For SDK-only usage (no demo workflows): `pip install -e .`
- Optional extras: `.[langgraph]`, `.[demo]`, `.[dev]`

### From Git (without cloning manually)

```bash
pip install "langanim[demo] @ git+[https://github.com/](https://github.com/)<owner>/<repo>.git"
```

Replace `<owner>/<repo>` with your GitHub repository path.

### Requirements

- Python 3.10+
- No Node.js / frontend build required (viewer is bundled static JS/CSS)

### See the output

**1) Full animated showcase (recommended first look, no API keys):**

```bash
langanim demo
# or
python -m showcase
```

Opens `http://127.0.0.1:8000/` with the landing page, a live auto-exploring hero graph, and an interactive playground where you can run 4 real LangGraph workflows (Research Crew, Support Triage, Code Review, Trip Studio), explore every branch/loop, pause, speed up, and see the final graph output.

**2) Print a real graph result in the terminal:**

```bash
python examples/research_crew.py
```

Runs the deterministic Research Crew graph and prints the final published brief (the actual graph return value).

**3) Open one graph in the built-in viewer:**

```bash
python -m langanim serve examples.research_crew:graph --auto-explore
# or, from code:
python -c "from examples.research_crew import graph; from langanim import langanim; langanim(graph, auto_explore=True).show()"
```

Opens `http://127.0.0.1:8765/` with the animated graph view, Run/Explore controls, and live trace.

**4) Mount LangAnim inside your own Starlette/FastAPI app:**

```bash
python examples/starlette_app.py
```

Serves your app and mounts the viewer at `http://127.0.0.1:8000/langanim/`.

> The demo workflows are deterministic and offline — no API keys, no Node, no frontend build. Runtime dependencies are `starlette` and `uvicorn`.

---

## Quickstart

```python
from typing import TypedDict
from langgraph.graph import StateGraph, START, END
from langanim import langanim, activity


class Brief(TypedDict, total=False):
    request: str
    plan: list[str]
    draft: str
    revision: int
    approved: bool
    output: str


def planner(state: Brief):
    activity(kind="plan", text="Framing the brief")
    return {"plan": ["gather", "draft", "edit"]}


def researcher(state: Brief):
    activity(kind="tool", tool="web.search", text="Searching the web")
    return {"draft": "first draft"}


def writer(state: Brief):
    activity(kind="write", text="Writing the brief")
    revision = state.get("revision", 0) + 1
    return {"revision": revision, "draft": f"draft v{revision}"}


def editor(state: Brief):
    activity(kind="review", text="Checking the draft")
    return {"approved": state.get("revision", 0) >= 2}


def route(state: Brief) -> str:
    return "ship" if state.get("approved") else "revise"


graph = (
    StateGraph(Brief)
    .add_node("planner", planner)
    .add_node("researcher", researcher)
    .add_node("writer", writer)
    .add_node("editor", editor)
    .add_edge(START, "planner")
    .add_edge("planner", "researcher")
    .add_edge("researcher", "writer")
    .add_edge("writer", "editor")
    .add_conditional_edges("editor", route, {"revise": "writer", "ship": END})
    .compile()
)

# One line: auto-map, assign personas, trace real runs, tour everything.
stage = langanim(graph, auto_explore=True)
stage.show()   # → [http://127.0.0.1:8765/](http://127.0.0.1:8765/)
```

That is the whole setup. Swap in any compiled LangGraph — or an uncompiled `StateGraph` builder, which is compiled for you — and LangAnim maps it.

Prefer no browser? Run it in Python:

```python
stage = langanim(graph)
result = stage.invoke({"request": "How do urban otters shape city riverbanks?"})
print(result)
print(stage.snapshot()["runtime"])   # every animated beat, in order
```

---

## What the animation simulates

Wrapping a graph builds a **scene**; every run produces a **timeline** of events over that scene.

```
graph / builder / spec
        │  inspect_graph()          topology: nodes, edges, labels, branches, loop-backs
        ▼
   personas (auto name, role, icon, accent, tool, verbs, description)
        │  layout_topology()        layered routing, lanes, curves, fan-in / fan-out
        ▼
     scene JSON  ──►  browser paints nodes, edges, packets, thought bubbles
        ▲
        │  events (paced in Python, streamed over SSE)
   harness: real LangGraph run ── or ── auto-explore choreography
```

- **Real runs** (`invoke`, `stream`, `start_invoke`) execute your graph. LangGraph callbacks and `activity(...)` beats are turned into events: the start line, every edge traversal, node enter, thought/tool/write/review beats, tool start/end, node exit, branch labels, loop-back traversals, the finish line, the sanitised final result, or an error pointing at the failing agent.
- **Auto-explore** is a complete simulated tour computed from the scene alone: every agent is visited, every tool badge is performed, every edge — including every conditional branch and every loop-back — is traversed, and a summary reports full coverage. It works even for display-only specs with no executable graph.
- **The browser never decides anything.** `langanim-stage.js` exposes `createStage(el, {onEvent, onControl})`; Python sends it a scene plus an ordered event list. Late joiners get a `sync` snapshot and replay instantly.

### Real runs trace real behaviour

For the graph above (and for all four showcase workflows), the actual LangGraph run decides which path is taken. LangAnim follows it:

- conditional branches arrive with their `label` (e.g. `"revise"` → writer, `"ship"` → end),
- loop-backs are traversed again with the label that caused them,
- fan-out and parallel nodes each get their own enter/update/exit beats, with `activity()` auto-attributed to the running node,
- errors stop the animation at the failing node (`run:error`) and are re-raised to the caller intact,
- stopping mid-run emits `run:cancel` and the cancelled worker stays silent.

---

## `activity()` — describe what an agent is doing

Call it from inside any node. It writes through LangGraph's stream writer, so it needs no `config` argument, and it is a safe no-op (`False`) outside a streaming run.

```python
from langanim import activity

def billing(state: Ticket):
    # Tool beat: start (wrench badge + orbit appears on the agent)
    activity(
        kind="tool",
        tool="ledger.lookup",
        text="ledger.lookup · acct-4821",
        narration="Billing pulls up the account ledger.",
    )
    findings = lookup_ledger(state["message"])

    # Tool beat: end (shows the result in the thought bubble)
    activity(
        kind="tool",
        tool="ledger.lookup",
        end=True,
        text="Duplicate charge confirmed",
        hold=1100,  # ms to linger on this beat
    )
    return {"findings": findings}


def qa(state: Ticket):
    # Kind aliases: think / plan / tool / info / write / review / done
    activity(
        kind="review",
        text="Checking tone and policy",
        narration="QA reviews the reply before it goes out.",
    )
    return {"approved": state.get("attempts", 0) >= 2}
```

No `activity()` calls at all? The harness still traces node enter / exit, edge traversals, branches, loop-backs, tool callbacks and the finish line.

### Parameters

| Parameter | Type | Meaning |
| --- | --- | --- |
| `kind` | `str` | Beat style. Canonical kinds: `think`, `plan`, `tool`, `info`, `llm`, `write`, `search`, `done`, `error`, `review`. Aliases are normalised: `thought`/`thinking` → `think`, `planning` → `plan`, `tool_call`/`tool_start` → `tool`, `searching` → `search`, `writing` → `write`, `reviewing` → `review`, `message`/`update` → `info`. |
| `text` | `str` | Short text shown in the agent's thought bubble. |
| `tool` | `str` | Tool name. With `kind="tool"` (or any kind plus `tool=`) it emits a `tool:start`; add `end=True` to emit `tool:end`. |
| `end` | `bool` | Marks a `tool:end` beat (completion, result text). |
| `narration` | `str` | Caption spoken by the stage while the beat plays. Falls back to `text` for the timeline caption. |
| `hold` | `int \| None` | Milliseconds to linger on this beat (clamped to 0–15000). Defaults come from the timing table; `0` means as fast as pacing allows. |
| `**extra` | `Any` | Forwarded into the payload (e.g. `caption`, `status`, custom `node`). |

**Auto-attribution.** `activity()` reads `get_config()["metadata"]["langgraph_node"]` so each beat is attributed to the node that emitted it — this keeps parallel fan-out correct when several nodes run at once. `stage.stream()` / auto-explore also accept raw custom-writer payloads in LangGraph's `custom` stream, in these shapes:

```python
{"type": "langanim:activity", "kind": "tool", "tool": "web.search", "text": "..."}
{"type": "tool:start", "name": "web.search", "narration": "..."}
{"type": "tool:end", "name": "web.search", "text": "12 results"}
{"type": "node:update", "text": "Reading sources", "kind": "info"}
{"type": "caption", "text": "..."}
{"type": "activity", "text": "Thinking...", "kind": "think"}
```

Both `:` and `-` separators are accepted in the raw type (`tool:start`, `tool-start`, `tool_start`).

---

## The stage API

```python
from langanim import LangAnimStage, langanim, create_stage

stage = langanim(graph, **options)        # alias for LangAnimStage(graph, **options)
```

`langanim(graph, **options)` accepts:

| Option | Default | Meaning |
| --- | --- | --- |
| `app`, `path` | `None`, `"/langanim"` | Mount the viewer, SSE bridge, run and control routes into a Starlette/FastAPI app at `path`. |
| `name` | `None` | Machine name for the stage. |
| `title` | `None` | Human title shown in the viewer. Falls back to the graph's own name (usually `"LangGraph"`). |
| `graph_name` | `None` | Slug used as `scene["graphName"]` (defaults to `"langgraph"` or the name/title). |
| `auto_explore` | `False` | `True` starts a looping, complete tour immediately. Pass `{"loop": False, "delay": 3}` to tune it. `delay` is seconds of rest between cycles. |
| `explore_loop` | `None` | Overrides the loop flag from `auto_explore`. |
| `loop_delay` | `None` | Seconds of rest between auto-explore cycles (defaults to the `loop_delay` timing, 2.2 s). |
| `speed` | `1.0` | Playback speed multiplier, clamped to `0.25–4.0`. Invalid values fall back to `1.0`. |
| `timing` | `None` | Overrides any key of the timing table in milliseconds (see below). |
| `overrides` | `None` | Per-node presentation overrides (see below). Flat `{"writer": {...}}` and nested `{"nodes": {...}, "edges": [...]}` are both accepted. |
| `edge_overrides` | `None` | List of `{"from": ..., "to": ..., "label": ..., "conditional": ..., "isBack": ...}` entries. |
| `trace_llms` | `True` | Show model-thinking beats from LangChain chat model callbacks. |

`create_stage(spec, **options)` builds a **display-only** stage from a plain spec `{"nodes": [...], "edges": [[source, target], ...]}` with no LangGraph needed. `invoke()` / `stream()` raise `RuntimeError` on it, but `explore()` works and auto-explore can run forever.

An unknown object (no `get_graph`, not a builder, not a mapping) still produces a placeholder `__start__ → agent → __end__` topology so the stage always has something to animate.

### Methods

| Method | What it does |
| --- | --- |
| `stage.invoke(input=None, config=None)` | Run the real graph with full animation and return its final state. Blocks until the animation finishes. Re-raises graph errors after emitting `run:error`. |
| `stage.stream(input=None, config=None)` | Instrumented generator: yields raw LangGraph `(mode, chunk)` tuples from `stream_mode=["custom", "updates", "values"]` while animating. |
| `stage.start_invoke(input=None, config=None)` | Start a run on a background worker; returns `runId`. Results and events arrive over SSE / `snapshot()`. |
| `stage.explore(loop=False, delay=None)` | Play a complete simulated tour of every node and edge. `loop=True` repeats it with a rest between cycles. Works on display-only stages. |
| `stage.start_explore(loop=False, delay=None)` | Background variant; returns the explore `runId`. |
| `stage.replay(loop=False)` | Restart the complete tour from the beginning. |
| `stage.stop()` | Cancel whatever is running (real run or looped tour). A running real call gets a final `run:cancel` event; the state becomes idle. |
| `stage.pause()` / `stage.resume()` / `stage.toggle_pause()` | Freeze/unfreeze the Python pacer mid-event. No events are emitted while paused. |
| `stage.set_speed(x)` | Change playback speed live (clamped `0.25–4.0`). Returns the stage. |
| `stage.snapshot()` | JSON-safe `{type: "sync", scene, runtime, state}` with `state = {running, mode, runId, paused, speed, caption}`. |
| `stage.scene` / `stage.scene_json()` | The auto-mapped scene (nodes, personas, routed edges, stats, canvas size). |
| `stage.show(host="127.0.0.1", port=8765, open_browser=True, block=True, title=None)` | Serve this stage in the built-in viewer (standalone uvicorn server). Pass `block=False` to get the server object back. |
| `stage.asgi(title=None)` | Return a mountable Starlette sub-app with viewer, SSE, run and control routes. |
| `stage.attach(app, path="/langanim", title=None)` | Mount the viewer + API into an existing Starlette/FastAPI app. Returns the stage. |
| `stage.subscribe(loop=None)` / `stage.unsubscribe(sid)` | Low-level event bus: `(subscription_id, asyncio.Queue)` for building your own transport. |
| `stage.wait_until_idle(timeout=None)` | Block until no worker is running. |

Properties: `stage.running`, `stage.mode`, `stage.paused`, `stage.speed`, `stage.title`, `stage.name`, `stage.graph_name`, `stage.last_result`, `stage.last_error`.

After a completed real run the snapshot state is `running=False, mode="run"` with a `caption` like `Run complete — 7 agent steps and 8 handoffs, mapped in real time.` Starting any new run or tour replaces the runtime snapshot. Each event carries `runId`, `seq`, `ts` (epoch ms) and `hold` (ms), so clients can order and pace replays themselves.

### Overrides

```python
stage = langanim(
    graph,
    title="Research Crew",
    overrides={
        "researcher": {
            "name": "Scout",
            "role": "Field researcher",
            "icon": "search",             # icon key from langanim.icons
            "accent": "#FF8A5B",          # hex accent for the agent
            "tool": "web.search",         # tool badge; None or "" removes it
            "verb": "Searching",          # used in auto-generated beats
            "activity": "Gathers sources",# default activity line
            "description": "Scout gathers sources and fresh evidence.",
        },
        "writer": {"name": "Writer"},
    },
    edge_overrides=[
        {"from": "editor", "to": "writer", "label": "revise", "conditional": True},
    ],
)
```

- Node keys are the real graph node ids (`"billing"`, `"qa"`, …). The nested form `{"nodes": {...}, "edges": [...]}` is equivalent; edge entries may also be passed as `edge_overrides`.
- `tool=None` or `tool=""` explicitly removes an auto-detected tool badge; omitting the key keeps auto-detection.
- Without overrides every node still gets an auto persona: titleised name, a role, an icon, an accent from the palette, verbs, activity and description.
- Edges carry `id`, `source`, `target`, `label`, `conditional` (branch) and `isBack` (loop-back). Conditional edges keep their branch label even when LangGraph's drawable omits it (the label is restored from the target node).

---

## Timing

All holds are in milliseconds and divided by the live speed. Defaults (`langanim.DEFAULT_TIMING`):

| Key | ms | Used for |
| --- | --- | --- |
| `start` | 260 | Run/tour begins |
| `enter` | 760 | Agent node entered |
| `update` | 760 | `node:update` thought/plan/tool beats |
| `tool` | 900 | `tool:start` |
| `tool_end` | 540 | `tool:end` |
| `edge` | 410 | Packet travelling an edge |
| `exit` | 120 | Node exit check mark |
| `end` | 1700 | Finish line celebration |
| `error` | 1400 | Error beat |
| `explore_enter` | 980 | Tour: entering an agent |
| `explore_tool` | 760 | Tour: persona tool beat |
| `explore_edge` | 410 | Tour: traversing an edge |
| `explore_exit` | 90 | Tour: leaving an agent |
| `explore_loop_enter` | 850 | Tour: loop-back target entered |
| `explore_loop_edge` | 380 | Tour: loop-back edge |
| `explore_loop_exit` | 80 | Tour: loop-back exit |
| `explore_end` | 1950 | Tour: summary celebration |
| `loop_delay` | 2200 | Default rest between tour cycles |

Override examples: `langanim(graph, timing={"enter": 400, "edge": 200})`, `stage.set_speed(2)`. A beat's own `hold=` overrides the timing key.

---

## Attach to Starlette or FastAPI

```python
from starlette.applications import Starlette
from langanim import langanim

from research_crew import graph

app = Starlette()

# Mounts the viewer, SSE stream and control API at /langanim
stage = langanim(
    graph,
    title="Research Crew",
    auto_explore=True,
    speed=1.0,
    app=app,
    path="/langanim",
)

# Or attach it later to any Starlette / FastAPI app:
stage.attach(app, "/agents/research")

# Run it:
#   pip install "langanim[demo]" uvicorn
#   uvicorn app:app --reload  →  [http://127.0.0.1:8000/langanim](http://127.0.0.1:8000/langanim)
```

A complete, runnable version is in [`examples/starlette_app.py`](examples/starlette_app.py) (`python examples/starlette_app.py`). FastAPI works the same way because it is ASGI; `langanim.server.serve_app(app, port=8000, path="/langanim")` serves any Starlette app with uvicorn and opens the viewer URL.

### Routes mounted by a stage

The viewer is served at the mount path with a trailing slash (requesting `/langanim` redirects to `/langanim/`). All routes are relative to the mount path.

| Route | Method | Purpose |
| --- | --- | --- |
| `/` | GET | Built-in viewer page (title injected server-side). |
| `/events` | GET | SSE stream. First sends `retry: 1200`, then a `sync` snapshot (`{type:"sync", scene, runtime, state}`), then live events; sends `: ping` comments every 12 s idle. |
| `/scene` | GET | Scene JSON (`nodes`, `edges`, `stats`, canvas size). |
| `/runtime` | GET | Same `sync` snapshot as a plain JSON response — handy for polling and tests. |
| `/run` | POST | Start a real run. Body: `{"input": ...}`, `{"prompt": "..."}` (wrapped as `{"input": ...}`), or a raw state object. Returns `202 {"ok": true, "runId": ..., "state": ...}`; display-only stages return `400`. |
| `/explore` | POST | Start a tour. Body `{"loop": false, "delay": 0.5?}` (`delay` in seconds; optional). Returns `202 {"ok": true, "runId": ..., "loop": ...}`. |
| `/control` | POST | `{"action": "pause" \| "resume" \| "toggle" \| "speed" \| "stop" \| "replay" \| "explore", "speed"?: number, "loop"?: bool, "delay"?: number}`. Returns `200 {"ok": true, "paused", "speed", "running"}`. Unknown or empty actions return `400 {"ok": false, "error": "Unknown control action: ..."}`. `replay` starts a single complete tour; `explore` honours `loop`/`delay`. |
| `/assets/*` | GET | Static stage renderer: `langanim-stage.js`, `langanim-stage.css`, `viewer.js`, `viewer.css`, fonts. |

Parsing helpers are public: `langanim.server.parse_run_input(body)` and `langanim.server.apply_control(stage, body)` → `(ok, error)`. `langanim.server.build_stage_app(stage, title=None)` returns the sub-app.

### Event catalogue

One JSON object per SSE `data:` frame.

| `type` | Emitted when | Notable fields |
| --- | --- | --- |
| `run:start` | Run or tour begins | `runId`, `mode` (`"run"`/`"explore"`), `title`, `graphName`, `narration` |
| `node:enter` | An agent is visited | `node`, `activity`, `kind` (`"think"`), `narration` (the browser looks up the persona's name, icon, accent and tool in the scene) |
| `node:update` | A thought/plan/tool beat inside the active node | `node`, `kind`, `activity` (bubble text), `narration` |
| `node:exit` | Node finished, check mark lights up | `node`, `status` (`"done"`) |
| `edge:traverse` | Packet flies along an edge | `edgeId`, `from`, `to`, `label`, `narration`, `index` |
| `tool:start` | Tool call begins (callback or `activity`) | `node`, `name`, `text`, `narration` |
| `tool:end` | Tool call finishes | `node`, `name`, `text`, `narration` |
| `caption` | Free narration line | `text` |
| `run:end` | Real run or tour completed | `mode`, `narration`, `interrupted`, `output` (sanitised final state), `stats`, `endIds` |
| `run:error` | The graph raised | `node`, `error`, `narration` (`Run stopped — …`) |
| `run:cancel` | `stop()` cancelled a live run | `narration` (`Run stopped.`), state becomes idle |
| `sync` | Snapshot for a connecting/late-joining client | `scene`, `runtime`, `state` |
| `control` | Playback state changed | `paused`, `speed`, `running`, `mode` |
| `scene` | Topology changed at runtime (dynamic nodes) | `scene` |

Every paced event also has `runId`, `seq` (monotonic per stage), `ts` (epoch ms) and `hold` (ms). `run:end` stats:

- real run: `{agentSteps, handoffs, agents, edges}` — agent steps performed, edges traversed, agents and edges in the scene. `interrupted` is true when LangGraph stops at an interrupt.
- explore tour: `{agents, edges, conditional, loops, complete: true}` and `output = {"tour": {agents, edges, conditional, loops}, "complete": true}`.

The scene's `stats` object is `{nodes, agents, edges, conditional, loops}` where `nodes` counts every node including `__start__`/`__end__`, and `edges` counts all routed edges including start and end edges.

`run:error` leaves the stage in `running=False, mode="run"` with the error caption; `run:cancel` resolves to `mode="idle"`. Completion does not reset `mode` until the next run or stop.

---

## Auto-explore

`auto_explore=True` (or `{"loop": True, "delay": 2.7}`) starts a looping tour as soon as the stage is created. Each cycle is independent and gets a fresh `explore_…` run ID.

What one tour performs, computed from the scene in Python (`langanim.explore.build_explore_beats`):

1. enters every agent in layout order with its auto/override persona beat,
2. performs every persona's tool badge (`tool:start` → `tool:end`) if it has one,
3. enters the next agent along an edge, traversing **every edge** — forward handoffs, fan-out branches, joins and loop-backs; branch labels are included,
4. replays loop-back edges a second time with dedicated nesting so the audience sees the cycle,
5. exits each agent, reaches every end terminal, then posts a summary event with `complete: true` covering 100% of nodes and edges.

Tours never execute graph code (`last_result` is untouched), work for display-only stages, need no API keys, and can be paused, sped up or stopped like real runs. `stop()` during the rest between cycles (or after the summary) cancels the loop and returns the stage to idle without another cycle starting.

---

## CLI

```bash
# Tour any compiled graph in the built-in viewer
langanim serve my_agent.graph:graph --auto-explore --speed 1.2

# Tune the tour: no loop, 3.5s rest between cycles
langanim serve my_agent.graph:graph --auto-explore --no-loop --loop-delay 3.5

# Inspect what LangAnim discovered — nodes, personas, layout
langanim inspect my_agent.graph:graph          # table
langanim inspect my_agent.graph:graph --json   # full scene JSON

# Launch the LangAnim sample website + playground
langanim demo            # same as: python -m showcase

# Serve on another host/port and keep the browser closed
langanim serve app:graph --host 0.0.0.0 --port 8080 --no-open

# Programmatic equivalent
python -c "from langanim import langanim; langanim(graph, auto_explore=True).show()"
```

`python -m langanim ...` is equivalent to `langanim ...`. The target is `module:attribute`; the module is imported from the current directory. With no attribute, `graph`, `app`, `workflow` then `agent` are tried in that order. A builder is compiled automatically. `serve` options: `--host` (127.0.0.1), `--port` (8765), `--no-open`, `--auto-explore`, `--no-loop`, `--loop-delay` (2.4 s), `--name`, `--title`, `--speed` (1.0). `demo` options: `--host`, `--port` (8000), `--no-open`.

---

## Showcase website

A polished, runnable sample site lives in `showcase/` and runs with **no API keys and no Node at runtime**.

```bash
python -m showcase                 # → [http://127.0.0.1:8000/](http://127.0.0.1:8000/)
python -m showcase --no-open --port 8011
```

- **Hero:** “Watch your LangGraph think.” with a live, looping auto-explore of the five-agent Research Crew graph, plus pause and replay controls.
- **Features, cast, quickstart code tabs, API reference, CTA.**
- **Interactive playground:** four real deterministic LangGraph workflows you can run for real, explore completely, or auto-cycle:

  | Stage ID | Workflow | Agents / edges | Branching |
  | --- | --- | --- | --- |
  | `research` | Research Crew — plan, search (`web.search` tool beats), draft, review, revise, publish | 5 / 7 | `revise` loop-back or `ship` |
  | `support` | Support Triage — triage routes billing / technical / general, specialist tool beats, reply + QA loop | 6 / 10 | 3-way branch + `revise`/`send` |
  | `review` | Code Review — lead, parallel security + performance scans, synthesis, approver loop | 5 / 8 | `request_changes`/`approve` |
  | `trip` | Trip Studio — intake, flights, stays, budgeter, itinerary, concierge loop (budget extra input) | 6 / 9 | `revise`/`approve` |

  Every run uses the real workflow graph, including its loop-backs and tool events. Each workflow is deterministic — the same input always produces the same result — and the output panel shows the final state with a copy button; the trace lists every beat and loops read `loop-back`.
- **SDK assets shared with the built-in viewer:** `/sdk/langanim-stage.js` and `/sdk/langanim-stage.css` are served straight from `src/langanim/static/`, so the site exercises the same renderer users get.

Showcase routes:

| Route | Purpose |
| --- | --- |
| `/` | Landing page (`showcase/static/index.html`). |
| `/static/*` | Site CSS/JS. |
| `/sdk/*` | SDK stage renderer, viewer assets and fonts. |
| `/api/health` | `{"ok": true}`. |
| `/api/bootstrap` | `{hero, workflows, version}` — hero scene + stats, each workflow's meta, `score`, `scene`, `defaultInput`. |
| `/api/stages/{id}/events` | SSE for stage `id` (`hero`, `research`, `support`, `review`, `trip`). |
| `/api/stages/{id}/runtime` | `sync` snapshot for a stage. |
| `/api/stages/{id}/scene` | Scene JSON for a stage. |
| `/api/stages/{id}/run` | POST — run a workflow for real. Accepts `{"input": "<text>"}` (mapped to the workflow's input key), `{"prompt": "<text>"}`, or a raw state body such as `{"trip": "...", "budget": 2400}` or `{"message": "..."}`. |
| `/api/stages/{id}/explore` | POST `{"loop": false, "delay"?: 2.7}` — complete tour. |
| `/api/stages/{id}/control` | POST — `pause`, `resume`, `toggle`, `speed`, `stop`, `replay`, `explore`. |

Unknown stage ids return `404 {"ok": false, "error": "Unknown stage"}`. The hero stage starts with `auto_explore={"loop": True, "delay": 2.7}`; the four playground stages start idle.

`showcase.app` exposes `create_app()`, a cached `get_app()`, and a lazy module-level `app` (for `uvicorn showcase.app:app`). `python -m showcase [--host --port --no-open]` runs the site and opens the browser.

---

## Examples

- [`examples/research_crew.py`](examples/research_crew.py) — a complete five-agent Research Crew with `activity()` beats, a revise loop and `web.search` tool beats. Deterministic and offline.

  ```bash
  python examples/research_crew.py                 # prints the published brief
  python examples/research_crew.py --serve         # built-in viewer on :8765
  python examples/research_crew.py --auto-explore  # headless run + looping tour
  python -m langanim serve examples.research_crew:graph --auto-explore --speed 1.5
  ```

- [`examples/starlette_app.py`](examples/starlette_app.py) — mounts the Research Crew viewer at `/langanim` inside a Starlette app (FastAPI works the same way):

  ```bash
  python examples/starlette_app.py                 # → [http://127.0.0.1:8000/langanim/](http://127.0.0.1:8000/langanim/)
  uvicorn examples.starlette_app:app --reload
  ```

The source package also ships a standalone viewer (`langanim-stage.js`, `langanim-stage.css`, `viewer.html`, `viewer.js`, `viewer.css`, fonts) used by `stage.show()` and `stage.asgi()`.

---

## Development

```bash
pip install -e ".[demo]"
python -m showcase                                        # run the sample website
python examples/research_crew.py                          # print a real graph result
python -m langanim serve examples.research_crew:graph --auto-explore
```

The SDK is pure Python (Starlette + uvicorn) with static browser assets bundled in `src/langanim/static/`. The showcase is a plain static JS/CSS frontend served by `showcase/app.py`.

---

## Project layout

```
langanim/
├── pyproject.toml
├── README.md
├── .gitignore
├── src/langanim/
│   ├── __init__.py        public exports
│   ├── __main__.py        python -m langanim
│   ├── cli.py             langanim demo | serve | inspect
│   ├── graph.py           topology inspection (compiled graphs, builders, specs, fallbacks)
│   ├── personas.py        auto personas, titleising, overrides
│   ├── icons.py           icon library
│   ├── layout.py          layered layout + edge routing
│   ├── scene.py           personas + topology + layout → scene JSON
│   ├── events.py          timing defaults, activity kinds, output sanitising, run ids
│   ├── harness.py         activity(), custom-payload parsing, LangChain callback harness
│   ├── explore.py         complete auto-explore choreography
│   ├── stage.py           LangAnimStage, langanim(), create_stage()
│   ├── server.py          Starlette viewer/SSE/run/control routes, serve_app/serve_stage
│   └── static/            langanim-stage.js/css, viewer.html/js/css, fonts/
├── showcase/
│   ├── app.py             Starlette showcase app + API
│   ├── workflows.py       four real deterministic LangGraph workflows + metadata
│   ├── __main__.py        python -m showcase
│   └── static/            index.html, styles.css, app.js
└── examples/
    ├── research_crew.py
    └── starlette_app.py
```

### Design notes

- **Python owns everything.** Topology, personas, geometry, timing, the event log and exploration beats are Python data structures; the browser is a renderer that replays an ordered event list and never infers graph behaviour.
- **Pacing lives in the pacer, not the graph.** Real graph code runs at full speed on a worker while each beat holds for its timing (divided by speed) before the next event is published. Pausing freezes publishing, so pausing a slow beat pauses the animation, not the computation already finished by the graph.
- **Passive tracing.** The harness is a normal LangChain callback handler plus LangGraph's own stream writer. It never blocks, retries or alters graph execution.
- **Serialisable by construction.** Everything sent to the browser or stored in `runtime` is JSON-safe; large or exotic values in the final state are sanitised (`str` truncated, depth and item limits) for `run:end`.

---

## License

MIT
````[cite: 1]
