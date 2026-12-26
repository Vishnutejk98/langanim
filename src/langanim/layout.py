"""Automatic graph layout: layers, crossing reduction, curved edges and loop-backs.

The browser never computes geometry — every coordinate, curve and label position
is produced here in Python and shipped to the renderer as a ready-to-draw scene.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from typing import Iterable

from .graph import Topology, TopologyEdge
from .personas import Persona

AGENT_W = 132
TERMINAL_W = 58
AGENT_HALF_W = 68
TERMINAL_HALF_W = 30
COL_GAP = 110
ROW_GAP = 290
PAD_X = 100
TOP_ROW_Y = 185
ROOMS_PER_ROW = 4


@dataclass
class RoutedEdge:
    edge: TopologyEdge
    is_back: bool
    path: str
    label_x: float
    label_y: float
    accent: str = "#8A93AA"

    def to_dict(self) -> dict:
        return {
            "id": self.edge.id,
            "source": self.edge.source,
            "target": self.edge.target,
            "label": self.edge.label,
            "conditional": self.edge.conditional,
            "isBack": self.is_back,
            "path": self.path,
            "labelX": round(self.label_x, 1),
            "labelY": round(self.label_y, 1),
            "accent": self.accent,
        }


@dataclass
class LayoutResult:
    nodes: list[Persona]
    edges: list[RoutedEdge]
    width: int
    height: int
    layers: list[list[str]] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "width": self.width,
            "height": self.height,
            "layers": self.layers,
            "nodes": [n.to_dict() for n in self.nodes],
            "edges": [e.to_dict() for e in self.edges],
        }


def _node_width(kind: str) -> int:
    return TERMINAL_W if kind in ("start", "end") else AGENT_W


def _half_width(kind: str) -> int:
    return TERMINAL_HALF_W if kind in ("start", "end") else AGENT_HALF_W


def _port_dy(kind: str) -> int:
    return -6 if kind in ("start", "end") else 4


def _bottom_port_dy(kind: str) -> int:
    return 52 if kind in ("start", "end") else 98


def _bottom_extent(kind: str) -> int:
    return 50 if kind in ("start", "end") else 96


def _fmt(v: float) -> str:
    text = f"{v:.1f}".rstrip("0").rstrip(".")
    return text if text not in ("-0", "") else "0"


def find_back_edges(node_ids: Iterable[str], edges: list[TopologyEdge], starts: Iterable[str]) -> set[str]:
    """Classify loop-back edges using DFS; every remaining edge forms a DAG."""
    outgoing: dict[str, list[TopologyEdge]] = {nid: [] for nid in node_ids}
    for edge in edges:
        outgoing.setdefault(edge.source, []).append(edge)
    state: dict[str, int] = {}
    back: set[str] = set()

    def walk(root: str) -> None:
        if root in state:
            return
        state[root] = 1
        stack: list[tuple[str, int]] = [(root, 0)]
        while stack:
            node, idx = stack[-1]
            out = outgoing.get(node, [])
            if idx < len(out):
                edge = out[idx]
                stack[-1] = (node, idx + 1)
                target = edge.target
                if target not in state:
                    state[target] = 1
                    stack.append((target, 0))
                elif state[target] == 1:
                    back.add(edge.id)
            else:
                state[node] = 2
                stack.pop()

    for start in starts:
        walk(start)
    for nid in node_ids:
        walk(nid)
    return back


def _assign_layers(nodes: list[Persona], edges: list[TopologyEdge], back: set[str]) -> tuple[dict[str, int], dict[str, int]]:
    forward = [e for e in edges if e.id not in back]
    outgoing: dict[str, list[TopologyEdge]] = {n.id: [] for n in nodes}
    indegree: dict[str, int] = {n.id: 0 for n in nodes}
    for edge in forward:
        if edge.source in outgoing and edge.target in indegree:
            outgoing[edge.source].append(edge)
            indegree[edge.target] += 1
    layer: dict[str, int] = {n.id: 0 for n in nodes}
    queue = deque(n.id for n in nodes if indegree[n.id] == 0)
    topo_index: dict[str, int] = {}
    while queue:
        nid = queue.popleft()
        topo_index[nid] = len(topo_index)
        for edge in outgoing[nid]:
            layer[edge.target] = max(layer[edge.target], layer[nid] + 1)
            indegree[edge.target] -= 1
            if indegree[edge.target] == 0:
                queue.append(edge.target)
    # Any leftover nodes (should not happen after removing back edges) stay in layer 0.
    for n in nodes:
        topo_index.setdefault(n.id, len(topo_index))
    return layer, topo_index


def _order_layers(
    layers: list[list[str]],
    order: dict[str, int],
    edges: list[TopologyEdge],
    back: set[str],
) -> list[list[str]]:
    if len(layers) <= 1:
        return layers
    incoming: dict[str, list[TopologyEdge]] = {}
    outgoing: dict[str, list[TopologyEdge]] = {}
    for edge in edges:
        if edge.id in back:
            continue
        incoming.setdefault(edge.target, []).append(edge)
        outgoing.setdefault(edge.source, []).append(edge)

    def sweep(forward: bool) -> None:
        if forward:
            indices = range(1, len(layers))
        else:
            indices = range(len(layers) - 2, -1, -1)
        for li in indices:
            neighbour_layer = layers[li - 1] if forward else layers[li + 1]
            neighbour_pos = {nid: i for i, nid in enumerate(neighbour_layer)}
            current_pos = {nid: i for i, nid in enumerate(layers[li])}
            scores: dict[str, float] = {}
            for nid in layers[li]:
                if forward:
                    nbrs = [neighbour_pos[e.source] for e in incoming.get(nid, []) if e.source in neighbour_pos]
                else:
                    nbrs = [neighbour_pos[e.target] for e in outgoing.get(nid, []) if e.target in neighbour_pos]
                if nbrs:
                    scores[nid] = sum(nbrs) / len(nbrs)
                else:
                    scores[nid] = float(current_pos[nid])
            layers[li] = sorted(layers[li], key=lambda nid: (scores[nid], current_pos[nid], order.get(nid, 0)))

    for iteration in range(8):
        sweep(iteration % 2 == 0)
    return layers


def _office_grid_positions(personas: list[Persona], layers: list[list[str]]) -> tuple[int, int]:
    """Place nodes in a spacious office floor plan (wrapped grid, not one cramped row)."""
    node_map: dict[str, Persona] = {p.id: p for p in personas}
    # Flatten in layer order, keeping branch siblings together.
    ordered: list[str] = []
    for ids in layers:
        for nid in ids:
            if nid in node_map:
                ordered.append(nid)
    # include any missing
    for p in personas:
        if p.id not in ordered:
            ordered.append(p.id)

    # If structure is a simple chain/near-chain (most layers have 1 node), wrap into rows.
    max_rows_in_layer = max((len(ids) for ids in layers), default=1)
    total = len(ordered)
    if max_rows_in_layer <= 1 and total > 4:
        # Spacious wrapped office rows.
        per_row = 4 if total > 6 else total
        row_gap = ROW_GAP
        col_gap = COL_GAP
        # compute max node width to place columns
        col_w = AGENT_W + col_gap + 20
        # Precompute total rows
        rows = (total + per_row - 1) // per_row
        total_h = TOP_ROW_Y + (rows - 1) * row_gap + 170
        for idx, nid in enumerate(ordered):
            row = idx // per_row
            col = idx % per_row
            # snake direction for nicer flow
            if row % 2 == 1:
                col = (per_row - 1) - col
            p = node_map[nid]
            # center the last row if partial
            items_in_row = min(per_row, total - row * per_row)
            row_offset = (per_row - items_in_row) * col_w / 2 if items_in_row < per_row else 0
            p.x = round(PAD_X + _half_width(p.kind) + col * col_w + row_offset, 1)
            p.y = round(TOP_ROW_Y + row * row_gap, 1)
            p.layer = row
            p.order = col
        width = PAD_X * 2 + per_row * col_w + 40
        height = total_h
        return width, height

    # Branching / parallel graph: keep layer-based columns but give generous spacing.
    by_layer: dict[int, list[Persona]] = {}
    for layer_idx, ids in enumerate(layers):
        for pos, nid in enumerate(ids):
            p = node_map[nid]
            p.layer = layer_idx
            p.order = pos
            by_layer.setdefault(layer_idx, []).append(p)

    max_rows = max((len(v) for v in by_layer.values()), default=1)
    block_center = TOP_ROW_Y + (max_rows - 1) * ROW_GAP / 2
    for layer_nodes in by_layer.values():
        count = len(layer_nodes)
        for pos, persona in enumerate(layer_nodes):
            persona.y = round(block_center + (pos - (count - 1) / 2) * ROW_GAP, 1)
    return 0, 0


def compute_layout(personas: list[Persona], edges: list[TopologyEdge], layers: list[list[str]], width: int, height: int) -> LayoutResult:
    """Position personas and route every edge. Pure function over the ordered layers."""
    node_map: dict[str, Persona] = {p.id: p for p in personas}
    by_layer: dict[int, list[Persona]] = {}
    for layer_idx, ids in enumerate(layers):
        for pos, nid in enumerate(ids):
            p = node_map[nid]
            p.layer = layer_idx
            p.order = pos
            by_layer.setdefault(layer_idx, []).append(p)

    grid_w, grid_h = _office_grid_positions(personas, layers)
    if grid_w and grid_h:
        width = max(width, grid_w)
        height = max(height, grid_h)

    outgoing: dict[str, list[TopologyEdge]] = {}
    for edge in edges:
        outgoing.setdefault(edge.source, []).append(edge)
    starts = [p.id for p in personas if p.kind == "start"]
    back = find_back_edges([p.id for p in personas], edges, starts)

    base_bottom = max((p.y + _bottom_extent(p.kind) for p in personas), default=0)
    routed: list[RoutedEdge] = []
    routed_back_idx = 0
    for edge in edges:
        source = node_map.get(edge.source)
        target = node_map.get(edge.target)
        if source is None or target is None:
            continue
        if edge.id in back:
            if source.id == target.id:
                # Self-loop: a small arc bulging out to the right of the node.
                sx = source.x + _half_width(source.kind)
                sy = source.y + _port_dy(source.kind) - 14
                ex = source.x + _half_width(source.kind)
                ey = source.y + _port_dy(source.kind) + 18
                cx = source.x + _half_width(source.kind) + 82
                path = (
                    f"M {_fmt(sx)} {_fmt(sy)} C {_fmt(cx)} {_fmt(sy - 46)}, "
                    f"{_fmt(cx)} {_fmt(ey + 58)}, {_fmt(ex)} {_fmt(ey)}"
                )
                label_x, label_y = source.x + _half_width(source.kind) + 54, source.y + 8
                is_back_edge = True
            else:
                route_y = base_bottom + 58 + routed_back_idx * 36
                routed_back_idx += 1
                sx, sy = source.x, source.y + _bottom_port_dy(source.kind)
                tx, ty = target.x, target.y + _bottom_port_dy(target.kind)
                path = (
                    f"M {_fmt(sx)} {_fmt(sy)} C {_fmt(sx)} {_fmt(route_y)}, "
                    f"{_fmt(tx)} {_fmt(route_y)}, {_fmt(tx)} {_fmt(ty)}"
                )
                label_x = (sx + tx) / 2
                label_y = 0.125 * (sy + ty) + 0.75 * route_y
                is_back_edge = True
        else:
            is_back_edge = False
            dx0 = target.x - source.x
            dy0 = target.y - source.y
            same_row = abs(dy0) < 40
            going_right = dx0 >= 0
            if same_row:
                if going_right:
                    sx = source.x + _half_width(source.kind)
                    sy = source.y + _port_dy(source.kind)
                    tx = target.x - _half_width(target.kind)
                    ty = target.y + _port_dy(target.kind)
                else:
                    sx = source.x - _half_width(source.kind)
                    sy = source.y + _port_dy(source.kind)
                    tx = target.x + _half_width(target.kind)
                    ty = target.y + _port_dy(target.kind)
            else:
                # vertical / cross-row connection: go out bottom/side and into top/side
                if dy0 > 0:
                    sx = source.x
                    sy = source.y + _bottom_port_dy(source.kind)
                    tx = target.x
                    ty = target.y - 62
                else:
                    sx = source.x
                    sy = source.y - 62
                    tx = target.x
                    ty = target.y + _bottom_port_dy(target.kind)
            dx = tx - sx
            dy = ty - sy
            if same_row:
                gap = max(28.0, abs(dx) * 0.45)
                sign = 1 if dx >= 0 else -1
                path = (
                    f"M {_fmt(sx)} {_fmt(sy)} C {_fmt(sx + gap * sign)} {_fmt(sy)}, "
                    f"{_fmt(tx - gap * sign)} {_fmt(ty)}, {_fmt(tx)} {_fmt(ty)}"
                )
                label_x = (sx + tx) / 2
                label_y = (sy + ty) / 2 - 14
            else:
                vgap = max(34.0, abs(dy) * 0.45)
                sgn = 1 if dy >= 0 else -1
                path = (
                    f"M {_fmt(sx)} {_fmt(sy)} C {_fmt(sx)} {_fmt(sy + vgap * sgn)}, "
                    f"{_fmt(tx)} {_fmt(ty - vgap * sgn)}, {_fmt(tx)} {_fmt(ty)}"
                )
                label_x = (sx + tx) / 2 + 14
                label_y = (sy + ty) / 2
        routed.append(RoutedEdge(edge=edge, is_back=is_back_edge, path=path, label_x=label_x, label_y=label_y, accent=source.accent))

    if routed_back_idx:
        height = base_bottom + 86 + (routed_back_idx - 1) * 27
    else:
        height = base_bottom + 56
    return LayoutResult(nodes=personas, edges=routed, width=int(round(width)), height=int(round(max(height, 240))), layers=layers)


def layout_topology(personas: list[Persona], topo: Topology) -> LayoutResult:
    """Compute the complete automatic layout for a personas list + topology."""
    if not personas:
        return LayoutResult(nodes=[], edges=[], width=640, height=320, layers=[])
    starts = [p.id for p in personas if p.kind == "start"]
    back = find_back_edges([p.id for p in personas], topo.edges, starts)
    layer_of, topo_index = _assign_layers(personas, topo.edges, back)
    layer_count = max(layer_of.values(), default=0) + 1
    layers: list[list[str]] = [[] for _ in range(layer_count)]
    for p in personas:
        layers[layer_of[p.id]].append(p.id)
    layers = _order_layers(layers, topo_index, topo.edges, back)

    widths = [max((_node_width(next(p.kind for p in personas if p.id == nid)) for nid in ids), default=0) for ids in layers]
    width = 2 * PAD_X + sum(widths) + COL_GAP * (len(layers) - 1)

    # X positions: centre each node in its layer column.
    node_map = {p.id: p for p in personas}
    x_cursor = float(PAD_X)
    for layer_idx, ids in enumerate(layers):
        col_w = widths[layer_idx]
        center_x = x_cursor + col_w / 2
        for nid in ids:
            node_map[nid].x = round(center_x, 1)
        x_cursor += col_w + COL_GAP

    # Lay out with a placeholder height, then use the resulting base to size the viewBox.
    return compute_layout(personas, topo.edges, layers, int(round(width)), 0)


def build_layout(personas: list[Persona], topo: Topology) -> LayoutResult:
    """Public entry point used by scene assembly."""
    return layout_topology(personas, topo)
