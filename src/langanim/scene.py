"""Scene assembly: topology + personas + layout -> one JSON-serialisable scene."""

from __future__ import annotations

from typing import Any, Mapping

from .graph import Topology, inspect_graph
from .layout import LayoutResult, compute_layout
from .personas import Persona, build_persona


def make_personas(topo: Topology, overrides: Mapping[str, Mapping[str, Any]] | None = None) -> list[Persona]:
    personas: list[Persona] = []
    agent_index = 0
    for node in topo.nodes:
        if node.kind == "agent":
            idx = agent_index
            agent_index += 1
        else:
            idx = 0
        override = overrides.get(node.id) if overrides else None
        personas.append(build_persona(node.id, kind=node.kind, index=idx, overrides=override, metadata=node.metadata))
    return personas


def personas_to_scene(
    personas: list[Persona],
    topo: Topology,
    layout: LayoutResult,
    *,
    graph_name: str | None = None,
    title: str | None = None,
    meta: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    agents = [p for p in personas if p.kind == "agent"]
    scene: dict[str, Any] = {
        "graphName": graph_name or topo.name or "langgraph",
        "title": title or topo.name or graph_name or "LangGraph",
        "width": layout.width,
        "height": layout.height,
        "nodes": [p.to_dict() for p in personas],
        "edges": [e.to_dict() for e in layout.edges],
        "startIds": [p.id for p in personas if p.kind == "start"],
        "endIds": [p.id for p in personas if p.kind == "end"],
        "stats": {
            "nodes": len(personas),
            "agents": len(agents),
            "edges": len(layout.edges),
            "conditional": sum(1 for e in layout.edges if e.edge.conditional),
            "loops": sum(1 for e in layout.edges if e.is_back),
        },
    }
    if meta:
        scene["meta"] = dict(meta)
    return scene


def build_scene(
    graph: Any = None,
    *,
    topo: Topology | None = None,
    title: str | None = None,
    graph_name: str | None = None,
    overrides: Mapping[str, Mapping[str, Any]] | None = None,
    edge_overrides: list[Mapping[str, Any]] | None = None,
    meta: Mapping[str, Any] | None = None,
) -> tuple[dict[str, Any], Topology, LayoutResult]:
    """Return ``(scene_dict, topology, layout)`` for a graph or spec."""
    if topo is None:
        topo = inspect_graph(graph, name=graph_name or title)
    if not topo.nodes:
        # A graph with no discoverable nodes still gets a watchable placeholder scene.
        topo = inspect_graph({"nodes": [{"id": "__start__"}, {"id": "agent"}, {"id": "__end__"}], "edges": [["__start__", "agent"], ["agent", "__end__"]]})
    if edge_overrides:
        for override in edge_overrides:
            source = override.get("from") or override.get("source")
            target = override.get("to") or override.get("target")
            if not source or not target:
                continue
            for edge in topo.find_edges(str(source), str(target)):
                if override.get("label") is not None:
                    edge.label = str(override["label"])
                if override.get("conditional") is not None:
                    edge.conditional = bool(override["conditional"])

    personas = make_personas(topo, overrides)
    layout = _layout(personas, topo)
    scene = personas_to_scene(
        personas,
        topo,
        layout,
        graph_name=graph_name or topo.name,
        title=title or topo.name or graph_name,
        meta=meta,
    )
    return scene, topo, layout


def _layout(personas: list[Persona], topo: Topology) -> LayoutResult:
    from .layout import layout_topology

    has_self_loop = any(e.source == e.target for e in topo.edges)
    result = layout_topology(personas, topo)
    if has_self_loop:
        # Keep a little extra breathing room on the right for self-loop arcs.
        result.width += 86
    return result
