"""Auto-discovery of LangGraph topology.

``inspect_graph`` accepts a compiled LangGraph (or a StateGraph builder, which
is compiled for you), a drawable graph, or a plain ``{"nodes": [...], "edges":
[...]}`` specification. It never requires hand-written node lists or edges.
"""

from __future__ import annotations

import inspect
from dataclasses import dataclass, field
from typing import Any, Iterable, Mapping

START_IDS = {"__start__", "__start", "start", "START"}
END_IDS = {"__end__", "__end", "end", "END"}


@dataclass
class TopologyNode:
    id: str
    kind: str = "agent"  # "agent" | "start" | "end"
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class TopologyEdge:
    id: str
    source: str
    target: str
    label: str | None = None
    conditional: bool = False


@dataclass
class Topology:
    name: str | None
    nodes: list[TopologyNode]
    edges: list[TopologyEdge]

    def node_ids(self) -> list[str]:
        return [n.id for n in self.nodes]

    def starts(self) -> list[str]:
        return [n.id for n in self.nodes if n.kind == "start"]

    def ends(self) -> list[str]:
        return [n.id for n in self.nodes if n.kind == "end"]

    def agents(self) -> list[str]:
        return [n.id for n in self.nodes if n.kind == "agent"]

    def get(self, node_id: str) -> TopologyNode | None:
        for n in self.nodes:
            if n.id == node_id:
                return n
        return None

    def edges_from(self, source: str) -> list[TopologyEdge]:
        return [e for e in self.edges if e.source == source]

    def edges_to(self, target: str) -> list[TopologyEdge]:
        return [e for e in self.edges if e.target == target]

    def find_edges(self, source: str, target: str) -> list[TopologyEdge]:
        return [e for e in self.edges if e.source == source and e.target == target]


def _classify_node(node_id: str, raw: Any) -> str:
    meta = getattr(raw, "metadata", None) or {}
    if isinstance(meta, Mapping) and meta.get("kind") in ("start", "end", "agent"):
        return str(meta["kind"])
    lowered = node_id.lower()
    if node_id in START_IDS or lowered in ("__start__",) or lowered.endswith("__start__"):
        return "start"
    if node_id in END_IDS or lowered in ("__end__",) or lowered.endswith("__end__"):
        return "end"
    return "agent"


def _node_id_of(raw: Any) -> str:
    if isinstance(raw, str):
        return raw
    if isinstance(raw, Mapping):
        return str(raw.get("id") or raw.get("name") or "")
    return str(getattr(raw, "id", None) or getattr(raw, "name", ""))


def _label_from_data(data: Any) -> str | None:
    if data is None:
        return None
    if isinstance(data, str):
        return data or None
    if isinstance(data, Mapping):
        for key in ("label", "name", "branch", "condition"):
            if data.get(key):
                return str(data[key])
        return None
    # Some versions wrap branch data in objects with a name attribute.
    name = getattr(data, "name", None) or getattr(data, "label", None)
    return str(name) if name else None


def _topology_from_drawable(drawable: Any, *, name: str | None = None) -> Topology:
    nodes_raw = getattr(drawable, "nodes", None)
    edges_raw = getattr(drawable, "edges", None)
    if nodes_raw is None and isinstance(drawable, Mapping):
        nodes_raw = drawable.get("nodes")
        edges_raw = drawable.get("edges")

    nodes_iter: Iterable[Any]
    if isinstance(nodes_raw, Mapping):
        nodes_iter = list(nodes_raw.values())
    elif nodes_raw is not None:
        nodes_iter = list(nodes_raw)
    else:
        nodes_iter = []

    nodes: list[TopologyNode] = []
    seen: set[str] = set()
    for raw in nodes_iter:
        node_id = _node_id_of(raw)
        if not node_id or node_id in seen:
            continue
        seen.add(node_id)
        meta = dict(getattr(raw, "metadata", None) or {}) if not isinstance(raw, Mapping) else dict(raw.get("metadata") or {})
        kind = _classify_node(node_id, raw)
        if kind == "start":
            # Stabilise start node ids so events and edges always agree.
            node_id = "__start__" if node_id in START_IDS else node_id
        elif kind == "end":
            node_id = "__end__" if node_id in END_IDS else node_id
        nodes.append(TopologyNode(id=node_id, kind=kind, metadata=meta))

    edges: list[TopologyEdge] = []
    seen_edges: set[tuple[str, str, str | None, bool]] = set()
    raw_edges = list(edges_raw or [])
    for raw in raw_edges:
        if isinstance(raw, Mapping):
            source = str(raw.get("source") or raw.get("from") or "")
            target = str(raw.get("target") or raw.get("to") or "")
            conditional = bool(raw.get("conditional", False))
            label = raw.get("label") or _label_from_data(raw.get("data"))
        elif isinstance(raw, (tuple, list)):
            source = str(raw[0]) if len(raw) > 0 else ""
            target = str(raw[1]) if len(raw) > 1 else ""
            label = str(raw[2]) if len(raw) > 2 and raw[2] else None
            conditional = bool(raw[3]) if len(raw) > 3 else bool(label)
        else:
            source = str(getattr(raw, "source", "") or "")
            target = str(getattr(raw, "target", "") or "")
            conditional = bool(getattr(raw, "conditional", False))
            label = _label_from_data(getattr(raw, "data", None))
        if not source or not target:
            continue
        # LangGraph drops the branch name when a conditional branch key equals its
        # target node's name (e.g. {"billing": "billing"}). Restore a readable pill.
        if conditional and not label and target not in END_IDS and target not in START_IDS:
            label = target
        # Normalise terminal ids (LangChain may name them __start__/__end__).
        if source in START_IDS or source == "__start__":
            source = "__start__"
        if target in END_IDS or target == "__end__":
            target = "__end__"
        key = (source, target, label, conditional)
        if key in seen_edges:
            continue
        seen_edges.add(key)
        edges.append(TopologyEdge(id="", source=source, target=target, label=label, conditional=conditional))

    # Ensure edge endpoints exist even if a drawable graph forgot to list them.
    known = {n.id for n in nodes}
    for edge in edges:
        for endpoint in (edge.source, edge.target):
            if endpoint not in known:
                known.add(endpoint)
                nodes.append(TopologyNode(id=endpoint, kind=_classify_node(endpoint, None)))

    # Put start first and end last for stable, readable mapping.
    order = {"start": 0, "agent": 1, "end": 2}
    nodes.sort(key=lambda n: order.get(n.kind, 1))
    for i, edge in enumerate(edges):
        edge.id = f"e{i}:{edge.source}->{edge.target}"
    return Topology(name=name, nodes=nodes, edges=edges)


def _topology_from_spec(spec: Mapping[str, Any], *, name: str | None = None) -> Topology:
    nodes: list[TopologyNode] = []
    for idx, raw in enumerate(spec.get("nodes") or []):
        if isinstance(raw, str):
            raw = {"id": raw}
        if not isinstance(raw, Mapping):
            continue
        node_id = str(raw.get("id") or raw.get("name") or f"node_{idx}")
        kind = str(raw.get("kind") or _classify_node(node_id, raw))
        meta = dict(raw.get("metadata") or {})
        for key in ("name", "role", "icon", "accent", "color", "verb", "activity", "description", "tool"):
            if raw.get(key) is not None:
                meta[key] = raw[key]
        nodes.append(TopologyNode(id=node_id, kind=kind, metadata=meta))

    drawable_like = {
        "nodes": [{"id": n.id, "metadata": n.metadata} for n in nodes],
        "edges": spec.get("edges") or [],
    }
    topo = _topology_from_drawable(drawable_like, name=name or spec.get("name"))
    if topo.nodes:
        return topo
    # Nothing usable: fall back to a single start -> agent -> end scene.
    fallback = {
        "nodes": [{"id": "__start__"}, {"id": "agent"}, {"id": "__end__"}],
        "edges": [["__start__", "agent"], ["agent", "__end__"]],
    }
    return _topology_from_drawable(fallback, name=name)


def _graph_name(graph: Any, explicit_name: str | None) -> str | None:
    if explicit_name:
        return explicit_name
    getter = getattr(graph, "get_name", None)
    if callable(getter):
        try:
            value = getter()
            if isinstance(value, str) and value and value.lower() not in ("langgraph", "compiledstategraph"):
                return value
        except Exception:
            pass
    attr = getattr(graph, "name", None)
    if isinstance(attr, str) and attr and attr.lower() not in ("langgraph", "compiledstategraph"):
        return attr
    return None


def inspect_graph(graph: Any, *, name: str | None = None) -> Topology:
    """Discover nodes and edges from a compiled graph, builder, drawable graph or spec."""
    if isinstance(graph, Mapping):
        return _topology_from_spec(graph, name=name)
    if graph is None:
        return _topology_from_spec({}, name=name)

    graph_name = _graph_name(graph, name)

    # Uncompiled StateGraph builder: compile a throwaway copy for inspection only.
    # This must run before ``get_graph()`` because a builder's pre-compilation
    # drawable does not know about conditional branch edges yet.
    compile_fn = getattr(graph, "compile", None)
    if callable(compile_fn) and not (hasattr(graph, "stream") or hasattr(graph, "invoke")):
        try:
            compiled = compile_fn()
            topo = inspect_graph(compiled, name=name)
            if topo.nodes:
                return topo
        except Exception:
            pass

    # Plain drawable graph object (has .nodes and .edges) or compiled graph.
    for method_name in ("get_graph", "aget_graph"):
        method = getattr(graph, method_name, None)
        if callable(method):
            try:
                drawable = method()
                if inspect.isawaitable(drawable):
                    try:
                        import asyncio

                        drawable = asyncio.run(drawable)
                    except Exception:
                        continue
                topo = _topology_from_drawable(drawable, name=graph_name)
                if topo.nodes:
                    return topo
            except Exception:
                continue

    if hasattr(graph, "nodes") and hasattr(graph, "edges"):
        try:
            topo = _topology_from_drawable(graph, name=graph_name)
            if topo.nodes:
                return topo
        except Exception:
            pass

    # Last resort: try a builder attribute that exposes nodes/edges.
    builder = getattr(graph, "builder", None)
    if builder is not None and builder is not graph:
        try:
            topo = _topology_from_drawable(builder, name=graph_name)
            if topo.nodes:
                return topo
        except Exception:
            pass

    # Nothing recognisable: fall back to a single start -> agent -> end scene so
    # there is always something to watch.
    return _topology_from_spec({}, name=graph_name)


def merge_edge_overrides(topo: Topology, edge_overrides: Iterable[Mapping[str, Any]] | None) -> None:
    """Apply optional ``{"from": ..., "to": ..., "label": ...}`` label overrides in place."""
    if not edge_overrides:
        return
    for override in edge_overrides:
        source = override.get("from") or override.get("source")
        target = override.get("to") or override.get("target")
        if not source or not target:
            continue
        matches = topo.find_edges(str(source), str(target))
        if not matches:
            continue
        label = override.get("label")
        conditional = override.get("conditional")
        for edge in matches:
            if label is not None:
                edge.label = str(label)
            if conditional is not None:
                edge.conditional = bool(conditional)
