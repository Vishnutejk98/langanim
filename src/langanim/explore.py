"""Auto-explore: a complete, scripted simulation of the entire graph.

Unlike a real run (which follows one path), the tour deliberately visits:

* every start, agent and end terminal,
* every forward and conditional edge (including all branches),
* every join edge converging on a node,
* every loop-back edge, with a short replay of the refinement loop.

The Python stage paces these beats and streams them to the browser.
"""

from __future__ import annotations

import heapq
from typing import Any

from .events import DEFAULT_TIMING


def _node_map(scene: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {n["id"]: n for n in scene.get("nodes", [])}


def _ordered_agents(scene: dict[str, Any]) -> list[str]:
    nodes = scene.get("nodes", [])
    node_map = {n["id"]: n for n in nodes}
    agents = [n["id"] for n in nodes if n.get("kind") == "agent"]
    agent_set = set(agents)
    forward = [e for e in scene.get("edges", []) if not e.get("isBack")]
    indegree: dict[str, int] = {a: 0 for a in agents}
    outgoing: dict[str, list[str]] = {a: [] for a in agents}
    for edge in forward:
        if edge["target"] in agent_set:
            indegree[edge["target"]] += 1
            if edge["source"] in agent_set:
                outgoing[edge["source"]].append(edge["target"])
    index = {n["id"]: i for i, n in enumerate(nodes)}
    heap: list[tuple[int, int, str]] = []
    for a in agents:
        if indegree[a] == 0:
            heapq.heappush(heap, (int(node_map[a].get("layer", 0)), index[a], a))
    order: list[str] = []
    while heap:
        _, _, nid = heapq.heappop(heap)
        order.append(nid)
        for nxt in outgoing[nid]:
            indegree[nxt] -= 1
            if indegree[nxt] == 0:
                heapq.heappush(heap, (int(node_map[nxt].get("layer", 0)), index[nxt], nxt))
    for a in agents:  # safety for malformed graphs
        if a not in order:
            order.append(a)
    return order


def _forward_path(start: str, goal: str, scene: dict[str, Any]) -> list[dict[str, Any]] | None:
    """Shortest path of forward edges (agents only) from ``start`` to ``goal``."""
    if start == goal:
        return []
    nodes = _node_map(scene)
    outgoing: dict[str, list[dict[str, Any]]] = {}
    for edge in scene.get("edges", []):
        if edge.get("isBack"):
            continue
        if edge["source"] in nodes and edge["target"] in nodes:
            outgoing.setdefault(edge["source"], []).append(edge)
    queue: list[tuple[str, list[dict[str, Any]]]] = [(start, [])]
    seen = {start}
    while queue:
        current, path = queue.pop(0)
        for edge in outgoing.get(current, []):
            nxt = edge["target"]
            if nxt == goal:
                return path + [edge]
            if nxt not in seen and nodes[nxt].get("kind") == "agent":
                seen.add(nxt)
                queue.append((nxt, path + [edge]))
    return None


def _describe_enter(node: dict[str, Any]) -> str:
    description = str(node.get("description") or "").strip()
    if description:
        return description if description.endswith((".", "!", "?")) else description + "."
    return f"{node['name']} {node.get('verb') or 'moves the mission forward'}."


def _incoming_edges_by_target(scene: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
    nodes = _node_map(scene)
    index = {n["id"]: i for i, n in enumerate(scene.get("nodes", []))}
    grouped: dict[str, list[dict[str, Any]]] = {}
    for edge in scene.get("edges", []):
        if edge.get("isBack"):
            continue
        if edge["source"] not in nodes or edge["target"] not in nodes:
            continue
        grouped.setdefault(edge["target"], []).append(edge)
    for edges in grouped.values():
        edges.sort(key=lambda e: (int(nodes[e["source"]].get("layer", 0)), index[e["source"]], e["id"]))
    return grouped


def build_explore_beats(scene: dict[str, Any], timing: dict[str, int] | None = None) -> list[dict[str, Any]]:
    """Return the ordered, paced beats for a complete auto-explore tour."""
    t = dict(DEFAULT_TIMING)
    if timing:
        t.update({k: int(v) for k, v in timing.items() if isinstance(v, (int, float))})
    nodes = _node_map(scene)
    agents = [n for n in scene.get("nodes", []) if n.get("kind") == "agent"]
    if not agents:
        return []
    incoming = _incoming_edges_by_target(scene)
    order = _ordered_agents(scene)
    end_ids = {n["id"] for n in scene.get("nodes", []) if n.get("kind") == "end"}
    beats: list[dict[str, Any]] = []
    active: list[str] = []

    def exit_active(hold: int) -> None:
        while active:
            nid = active.pop(0)
            beats.append({"type": "node:exit", "node": nid, "status": "done", "hold": hold})

    def traverse(edge: dict[str, Any], narration: str, hold: int) -> None:
        beats.append(
            {
                "type": "edge:traverse",
                "edgeId": edge["id"],
                "from": edge["source"],
                "to": edge["target"],
                "label": edge.get("label"),
                "narration": narration,
                "hold": hold,
            }
        )

    visited: set[str] = set(start_ids := set(scene.get("startIds") or []))
    # ---- Phase 1: every agent and every forward / conditional / join edge ----
    for agent_id in order:
        node = nodes[agent_id]
        exit_active(t["explore_exit"])
        for edge in incoming.get(agent_id, []):
            target_name = node["name"]
            if edge["source"] in start_ids:
                narration = f"Launching {target_name}."
            elif edge.get("label"):
                narration = f"Branch “{edge['label']}” — handing off to {target_name}."
            else:
                narration = f"Handing off from {nodes[edge['source']]['name']} to {target_name}."
            traverse(edge, narration, t["explore_edge"])
        beats.append(
            {
                "type": "node:enter",
                "node": agent_id,
                "activity": node.get("activity") or "Working on its part",
                "kind": "think",
                "narration": _describe_enter(node),
                "hold": t["explore_enter"],
            }
        )
        active.append(agent_id)
        visited.add(agent_id)
        tool = node.get("tool")
        if tool:
            beats.append(
                {
                    "type": "tool:start",
                    "node": agent_id,
                    "name": tool,
                    "text": tool,
                    "narration": f"{node['name']} calls {tool} to get what it needs.",
                    "hold": t["explore_tool"],
                }
            )

    # ---- Phase 2: every loop-back edge, replayed end to end ----
    back_edges = [e for e in scene.get("edges", []) if e.get("isBack") and e["source"] in nodes and e["target"] in nodes]
    for edge in back_edges:
        source = nodes[edge["source"]]
        target = nodes[edge["target"]]
        if target.get("kind") != "agent":
            continue
        label = edge.get("label") or "again"
        exit_active(t["explore_loop_exit"])
        traverse(edge, f"Loop back “{label}” — {target['name']} gets another pass.", t["explore_loop_edge"])
        beats.append(
            {
                "type": "node:enter",
                "node": target["id"],
                "activity": "Refining with feedback",
                "kind": "think",
                "narration": f"{target['name']} loops back to refine the work with feedback.",
                "hold": t["explore_loop_enter"],
            }
        )
        active.append(target["id"])
        path = _forward_path(target["id"], source["id"], scene) or []
        for step_edge in path:
            exit_active(t["explore_loop_exit"])
            step_node = nodes[step_edge["target"]]
            if step_edge["target"] == source["id"]:
                narration = f"{step_node['name']} re-checks the revision."
                activity = "Re-checking the revision"
            else:
                narration = f"{step_node['name']} updates the work with the new feedback."
                activity = "Updating with the feedback"
            label_part = f"“{step_edge['label']}” — " if step_edge.get("label") else ""
            traverse(step_edge, f"{label_part}passing the revision to {step_node['name']}.", t["explore_loop_edge"])
            beats.append(
                {
                    "type": "node:enter",
                    "node": step_node["id"],
                    "activity": activity,
                    "kind": "think",
                    "narration": narration,
                    "hold": t["explore_loop_enter"],
                }
            )
            active.append(step_node["id"])

    # ---- Phase 3: every edge into the finish line ----
    end_edges = [
        e
        for e in scene.get("edges", [])
        if e["target"] in end_ids and not e.get("isBack") and e["source"] in nodes and e["source"] not in end_ids
    ]
    exit_active(t["explore_exit"])
    for edge in end_edges:
        label = edge.get("label")
        if label:
            narration = f"“{label}” — crossing the finish line."
        else:
            narration = "Passing the finished work to the finish line."
        traverse(edge, narration, t["explore_edge"])
    return beats


def explore_summary(scene: dict[str, Any]) -> dict[str, int]:
    stats = scene.get("stats") or {}
    return {
        "agents": int(stats.get("agents", 0)),
        "edges": int(stats.get("edges", 0)),
        "conditional": int(stats.get("conditional", 0)),
        "loops": int(stats.get("loops", 0)),
    }
