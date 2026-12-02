"""Visualize the validated, concept-specific wiring of a study."""

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from graphlib import CycleError, TopologicalSorter
from itertools import cycle, islice, pairwise
from statistics import median

import altair as alt

from ..concepts import Concept
from ..models import Metric, Model
from ..study import Study
from .theme import DEFAULT_THEME, Theme

_KINDS = ("Parameter", "Model", "Output port", "Metric")
_BOX_WIDTH, _BOX_HEIGHT = 144, 42
_COLUMN_GAP, _ROW_GAP = 40, 16
_WIRE_GAP = 10
_MARGIN = 8

type _Key = tuple[str, str]
type _Edge = tuple[_Key, _Key]
type _Lane = _Key | _Edge
type _Link = tuple[_Lane, _Lane]
type _Neighbors = dict[_Lane, list[_Lane]]
type _Vertex = tuple[int, _Lane]
type _Spacing = tuple[_Vertex, _Vertex, int]
type _Positions = dict[_Vertex, tuple[float, float]]
type _Row = dict[str, float | str]


@dataclass(frozen=True)
class _Node:
    key: _Key
    label: str
    units: str = ""
    details: str = ""

    def row(self, x: float, y: float) -> _Row:
        role, identifier = self.key
        return {
            "id": identifier,
            "role": role,
            "node": _node_id(self.key),
            "label": self.label,
            "caption": f"{role} · {self.units}" if self.units else role,
            "units": self.units,
            "details": self.details,
            "x": x,
            "y": y,
            "left": x - _BOX_WIDTH / 2,
            "right": x + _BOX_WIDTH / 2,
            "top": y - _BOX_HEIGHT / 2,
            "bottom": y + _BOX_HEIGHT / 2,
        }


def model_dag(
    study: Study,
    *,
    concept: Concept | None = None,
    theme: Theme = DEFAULT_THEME,
) -> alt.LayerChart:
    """Draw data dependencies from declared parameters through models to metrics.

    Args:
        study: Study definition. The view uses the runner's validation and
            wiring without drawing samples or calling model functions.
        concept: Complete concept to show. Required if any model has a
            conditional selector; only models active for this concept are
            drawn. Without selectors or a supplied concept, the first
            compatible concept is used to validate the common wiring.
        theme: Category colors, edge styling, and label color.

    Returns:
        A native Altair chart. Arrows point from producer to consumer.
        Parameter, model, output-port, and metric nodes have separate roles;
        hover on nodes for IDs, units, and declared details. Scenario overrides
        change input values, not wiring, and are not shown here.

    Raises:
        ValueError: No compatible concept or declared nodes exist, a concept
            is required or invalid, or the selected model wiring is invalid.
    """
    selected = _select_concept(study, concept)
    plan = study._plan(selected)
    nodes, edges = _wiring(study, plan.models)
    if not nodes:
        raise ValueError(
            "The study has no parameters, models, or metrics to draw"
        )
    rows, segments, heads, width, height = _layout(nodes, edges)
    subtitle = (
        f"{selected.design_id} · {selected.id}"
        if concept is not None
        else "Parameters and outputs feed models and reported metrics"
    )
    return _draw(rows, segments, heads, width, height, theme).properties(
        width=width,
        height=height,
        title=alt.Title(f"Model DAG · {study.id}", subtitle=subtitle),
    )


def _select_concept(study: Study, concept: Concept | None) -> Concept:
    if concept is not None:
        candidate = study.design_space.screen(concept)
        if not candidate.compatible:
            reasons = "; ".join(rule.reason for rule in candidate.rejected_by)
            raise ValueError(f"Incompatible concept {concept.id!r}: {reasons}")
        return candidate.concept
    if any(model.when for model in study.models):
        raise ValueError(
            "Supply a concept to show the active conditional models"
        )
    for candidate in study.design_space.candidates():
        if candidate.compatible:
            return candidate.concept
    raise ValueError("The study has no compatible concepts")


def _metric_details(metric: Metric) -> str:
    parts = {
        "min": ["Minimize"],
        "max": ["Maximize"],
        None: [],
    }[metric.objective]
    if metric.minimum is not None:
        parts.append(f"≥ {metric.minimum:g}")
    if metric.maximum is not None:
        parts.append(f"≤ {metric.maximum:g}")
    return "; ".join(parts) or "Reported only"


def _wiring(
    study: Study, models: Iterable[Model]
) -> tuple[list[_Node], list[_Edge]]:
    nodes = [
        _Node(("Parameter", p.id), p.name or p.id, p.units, p.source)
        for p in study.parameters
    ]
    value_keys = {node.key[1]: node.key for node in nodes}
    edges: list[_Edge] = []
    for model in models:  # The runner's plan is already topologically sorted.
        key = ("Model", model.id)
        selector = ", ".join(f"{k}={v}" for k, v in sorted(model.when.items()))
        nodes.append(_Node(key, model.id, details=selector or "Unconditional"))
        edges.extend((value_keys[port.id], key) for port in model.inputs)
        for port in model.outputs:
            value = ("Output port", port.id)
            nodes.append(_Node(value, port.id, port.units))
            value_keys[port.id] = value
            edges.append((key, value))
    for metric in study.metrics:
        key = ("Metric", metric.id)
        nodes.append(
            _Node(
                key,
                metric.name or metric.id,
                metric.units,
                _metric_details(metric),
            )
        )
        edges.append((value_keys[metric.id], key))
    return nodes, edges


def _ranks(nodes: list[_Node], edges: list[_Edge]) -> dict[_Key, int]:
    ranks = dict.fromkeys((node.key for node in nodes), 0)
    for source, target in edges:
        ranks[target] = max(ranks[target], ranks[source] + 1)
    # Report sinks occupy a common final column, even for a direct parameter metric.
    last = max(rank for key, rank in ranks.items() if key[0] != "Metric") + 1
    return {
        key: last if key[0] == "Metric" else rank
        for key, rank in ranks.items()
    }


def _layer_graph(
    ranks: dict[_Key, int], edges: list[_Edge]
) -> tuple[list[list[_Lane]], list[list[_Link]]]:
    last_rank = max(ranks.values())
    columns: list[list[_Lane]] = [[] for _ in range(last_rank + 1)]
    gaps: list[list[_Link]] = [[] for _ in range(last_rank)]
    for key, rank in ranks.items():
        columns[rank].append(key)
    for edge in edges:
        source, target = edge
        previous: _Lane = source
        for rank in range(ranks[source] + 1, ranks[target]):
            # Long edges get a slot in each intervening column.
            columns[rank].append(edge)
            gaps[rank - 1].append((previous, edge))
            previous = edge
        gaps[ranks[target] - 1].append((previous, target))
    return columns, gaps


def _crossings(columns: list[list[_Lane]], gaps: list[list[_Link]]) -> int:
    indices = [{node: i for i, node in enumerate(col)} for col in columns]
    total = 0
    for gap, links in enumerate(gaps):
        # Sorting by both endpoints means edges sharing a source don't
        # count as crossings. Query only strictly larger previous targets.
        ordered = sorted(
            (indices[gap][a], indices[gap + 1][b]) for a, b in links
        )
        tree = [0] * (len(columns[gap + 1]) + 1)
        for seen, (_, target) in enumerate(ordered):
            i = target + 1
            prefix = 0
            while i:
                prefix += tree[i]
                i -= i & -i
            total += seen - prefix
            i = target + 1
            while i < len(tree):
                tree[i] += 1
                i += i & -i
    return total


def _adjacent_delta(
    left: _Lane, right: _Lane, neighbors: _Neighbors, index: dict[_Lane, int]
) -> int:
    return sum(
        (index[a] > index[b]) - (index[a] < index[b])
        for a in neighbors.get(left, ())
        for b in neighbors.get(right, ())
    )


def _order_columns(
    columns: list[list[_Lane]], gaps: list[list[_Link]]
) -> list[list[_Lane]]:
    """Try median sweeps and local swaps, retaining the lowest crossing count."""
    before: list[_Neighbors] = [defaultdict(list) for _ in columns]
    after: list[_Neighbors] = [defaultdict(list) for _ in columns]
    for i, links in enumerate(gaps):
        for a, b in links:
            before[i + 1][b].append(a)
            after[i][a].append(b)
    order = [col.copy() for col in columns]
    best, best_count = columns, _crossings(columns, gaps)
    for sweep in range(8):
        if best_count == 0:
            break
        direction = 1 if sweep % 2 == 0 else -1
        ranks = (
            range(len(order))
            if direction == 1
            else range(len(order) - 1, -1, -1)
        )
        for i in ranks:
            previous = i - direction
            if 0 <= previous < len(order):
                indices = {n: j for j, n in enumerate(order[previous])}
                neighbors = before[i] if direction == 1 else after[i]
                old = {n: j for j, n in enumerate(order[i])}
                scores = {
                    n: median(indices[p] for p in neighbors[n])
                    if neighbors.get(n)
                    else old[n]
                    for n in order[i]
                }
                order[i].sort(key=scores.__getitem__)
        _transpose(order, before, after, ranks)
        _untangle_metric_tails(order, before)
        if (count := _crossings(order, gaps)) < best_count:
            best, best_count = [col.copy() for col in order], count
    return best


def _transpose(
    order: list[list[_Lane]],
    before: list[_Neighbors],
    after: list[_Neighbors],
    ranks: range,
) -> None:
    for i in ranks:
        prev = {n: j for j, n in enumerate(order[i - 1])} if i > 0 else {}
        foll = (
            {n: j for j, n in enumerate(order[i + 1])}
            if i + 1 < len(order)
            else {}
        )
        column = order[i]
        for j in range(len(column) - 1):
            a, b = column[j], column[j + 1]
            delta = _adjacent_delta(a, b, before[i], prev)
            delta += _adjacent_delta(a, b, after[i], foll)
            if delta > 0:
                column[j], column[j + 1] = b, a


def _untangle_metric_tails(
    order: list[list[_Lane]], before: list[_Neighbors]
) -> None:
    # Swapping only two terminal labels can move a crossing to the last
    # gap. Swap their adjacent wire segments and labels as a unit instead.
    last = len(order) - 1
    for j in range(len(order[last]) - 1):
        a, b = order[last][j : j + 2]
        if a[0] != "Metric" or b[0] != "Metric":
            continue
        swaps = _metric_tail_swaps(order, before, a, b)
        for rank, upper, lower in swaps:
            column = order[rank]
            column[upper], column[lower] = column[lower], column[upper]


def _metric_tail_swaps(
    order: list[list[_Lane]], before: list[_Neighbors], a: _Lane, b: _Lane
) -> list[tuple[int, int, int]]:
    swaps = []
    for rank in range(len(order) - 1, 0, -1):
        column = order[rank]
        upper, lower = sorted((column.index(a), column.index(b)))
        if lower != upper + 1:
            break
        swaps.append((rank, upper, lower))
        (upstream_a,) = before[rank][column[upper]]
        (upstream_b,) = before[rank][column[lower]]
        previous = order[rank - 1]
        if previous.index(upstream_a) > previous.index(upstream_b):
            # Both rows are adjacent throughout the suffix, and each lane
            # has just one incoming/outgoing link. Other edge orders don't
            # change; reversing this boundary pair removes one crossing.
            return swaps
        if not (_is_wire(upstream_a) and _is_wire(upstream_b)):
            break
        a, b = upstream_a, upstream_b
    return []


def _is_wire(lane: _Lane) -> bool:
    return isinstance(lane[0], tuple)


def _extent(lane: _Lane) -> int:
    return 0 if _is_wire(lane) else _BOX_HEIGHT // 2


def _minimum_offsets(column: list[_Lane]) -> list[int]:
    offsets = [0]
    for a, b in pairwise(column):
        gap = _WIRE_GAP if _is_wire(a) or _is_wire(b) else _ROW_GAP
        offsets.append(offsets[-1] + _extent(a) + gap + _extent(b))
    return offsets


def _fit_offsets(targets: list[tuple[float, float]]) -> Iterable[float]:
    # Weighted isotonic regression: merge adjacent groups until their means
    # are nondecreasing. Adding each lane's minimum offset restores spacing.
    groups: list[tuple[int, float, float]] = []
    for target, weight in targets:
        groups.append((1, weight, target * weight))
        while len(groups) > 1:
            n, w, total = groups[-2]
            m, v, next_total = groups[-1]
            if total / w <= next_total / v:
                break
            groups[-2:] = [(n + m, w + v, total + next_total)]
    for count, weight, total in groups:
        for _ in range(count):
            yield total / weight


def _vertical_positions(
    columns: list[list[_Lane]], gaps: list[list[_Link]]
) -> tuple[dict[_Vertex, float], int]:
    offsets = [_minimum_offsets(column) for column in columns]
    spans = [
        _extent(col[0]) + required[-1] + _extent(col[-1])
        for col, required in zip(columns, offsets, strict=True)
    ]
    height = max(spans) + 2 * _MARGIN
    rows = [[(rank, lane) for lane in col] for rank, col in enumerate(columns)]
    center = {
        vertex: (height - spans[rank]) / 2 + _extent(columns[rank][0]) + offset
        for rank, row in enumerate(rows)
        for vertex, offset in zip(row, offsets[rank], strict=True)
    }
    neighbors: dict[_Vertex, list[_Vertex]] = defaultdict(list)
    for rank, gap in enumerate(gaps):
        for a, b in gap:
            neighbors[rank, a].append((rank + 1, b))
            neighbors[rank + 1, b].append((rank, a))
    aligned = center.copy()
    for sweep in range(16):
        order = (
            range(len(rows)) if sweep % 2 == 0 else reversed(range(len(rows)))
        )
        for rank in order:
            _align_rank(
                rows[rank], offsets[rank], height, aligned, center, neighbors
            )
    return _straighten_runs(rows, gaps, offsets, aligned, height)


def _straighten_runs(
    rows: list[list[_Vertex]],
    gaps: list[list[_Link]],
    offsets: list[list[int]],
    preferred: dict[_Vertex, float],
    height: int,
) -> tuple[dict[_Vertex, float], int]:
    spacing = [
        (a, b, bottom - top)
        for row, required in zip(rows, offsets, strict=True)
        for (a, b), (top, bottom) in zip(
            pairwise(row), pairwise(required), strict=True
        )
    ]
    wires: dict[_Lane, list[_Vertex]] = defaultdict(list)
    for row in rows:
        for vertex in row:
            if _is_wire(vertex[1]):
                wires[vertex[1]].append(vertex)
    links = [
        ((rank, a), (rank + 1, b))
        for rank, gap in enumerate(gaps)
        for a, b in gap
    ]
    parameter_fanout = defaultdict(int)
    for source, _ in links:
        if source[1][0] == "Parameter":
            parameter_fanout[source] += 1
    candidates: list[list[_Vertex] | tuple[_Vertex, _Vertex]] = [
        *(edge for edge in links if parameter_fanout[edge[0]] == 1),
        *sorted(wires.values(), key=len, reverse=True),
        *sorted(
            links,
            key=lambda edge: abs(preferred[edge[0]] - preferred[edge[1]]),
        ),
    ]
    group, best = _join_rows(
        {vertex: vertex for vertex in preferred},
        preferred,
        preferred,
        candidates,
        spacing,
        height,
    )
    # Try one extra box row of headroom. Keep it only if it permits more
    # straight transitions; don't make a graph taller just to soften a slope.
    expanded = height + _BOX_HEIGHT + _ROW_GAP
    relaxed, alternative = _join_rows(
        group, best, preferred, candidates, spacing, expanded
    )
    if relaxed != group:
        group, best, height = relaxed, alternative, expanded
    return _soften_slopes(group, best, spacing, links, height), height


def _join_rows(
    group: dict[_Vertex, _Vertex],
    best: dict[_Vertex, float],
    preferred: dict[_Vertex, float],
    candidates: list[list[_Vertex] | tuple[_Vertex, _Vertex]],
    spacing: list[_Spacing],
    height: int,
) -> tuple[dict[_Vertex, _Vertex], dict[_Vertex, float]]:
    for candidate in candidates:
        joining = {group[vertex] for vertex in candidate}
        if len(joining) < 2:
            continue
        leader = group[candidate[0]]
        merged = {
            vertex: leader if key in joining else key
            for vertex, key in group.items()
        }
        # Enforce equal heights for the whole run, not just a smaller slope.
        # If equality would force overlaps or exceed the canvas, keep the bend.
        if (
            solution := _solve_rows(merged, spacing, preferred, height)
        ) is not None:
            group, best = merged, solution
    return group, best


def _soften_slopes(
    group: dict[_Vertex, _Vertex],
    initial: dict[_Vertex, float],
    spacing: list[_Spacing],
    links: list[tuple[_Vertex, _Vertex]],
    height: int,
) -> dict[_Vertex, float]:
    # Move each shared row toward its neighbors' mean to reduce squared
    # slopes. All horizontal runs from the first pass move as a unit.
    bounds: dict[_Vertex, int] = defaultdict(int)
    for vertex, key in group.items():
        bounds[key] = max(bounds[key], _MARGIN + _extent(vertex[1]))
    placed = {key: initial[key] for key in bounds}
    before: dict[_Vertex, list[tuple[_Vertex, int]]] = defaultdict(list)
    after: dict[_Vertex, list[tuple[_Vertex, int]]] = defaultdict(list)
    for a, b, gap in spacing:
        before[group[b]].append((group[a], gap))
        after[group[a]].append((group[b], gap))
    neighbors: dict[_Vertex, list[_Vertex]] = defaultdict(list)
    for a, b in links:
        if group[a] != group[b]:
            neighbors[group[a]].append(group[b])
            neighbors[group[b]].append(group[a])
    for sweep in range(64):
        change = 0.0
        for key in placed if sweep % 2 == 0 else reversed(placed):
            points = neighbors[key]
            if not points:
                continue
            low = max((placed[a] + gap for a, gap in before[key]), default=0)
            high = min(
                (placed[b] - gap for b, gap in after[key]), default=height
            )
            mean = sum(placed[p] for p in points) / len(points)
            value = min(
                max(mean, low, bounds[key]), high, height - bounds[key]
            )
            change = max(change, abs(value - placed[key]))
            placed[key] = value
        if change < 1e-7:
            break
    return {vertex: placed[key] for vertex, key in group.items()}


def _solve_rows(
    group: dict[_Vertex, _Vertex],
    spacing: list[_Spacing],
    preferred: dict[_Vertex, float],
    height: int,
) -> dict[_Vertex, float] | None:
    extents: dict[_Vertex, int] = defaultdict(int)
    wants: dict[_Vertex, list[float]] = defaultdict(list)
    for vertex, key in group.items():
        extents[key] = max(extents[key], _extent(vertex[1]))
        wants[key].append(preferred[vertex])
    parents: dict[_Vertex, dict[_Vertex, int]] = {key: {} for key in extents}
    for above, below, separation in spacing:
        a, b = group[above], group[below]
        parents[b][a] = max(parents[b].get(a, 0), separation)
    try:
        order = tuple(TopologicalSorter(parents).static_order())
    except CycleError:
        return None

    # Reserve room for successors, then place each shared row as close to its
    # smoothed position as the ordering and spacing constraints allow.
    latest = {
        key: height - _MARGIN - extent for key, extent in extents.items()
    }
    for key in reversed(order):
        for parent, gap in parents[key].items():
            latest[parent] = min(latest[parent], latest[key] - gap)
    placed = {}
    for key in order:
        lower = max(
            _MARGIN + extents[key],
            max(
                (placed[parent] + gap for parent, gap in parents[key].items()),
                default=0,
            ),
        )
        if lower > latest[key]:
            return None
        placed[key] = min(max(median(wants[key]), lower), latest[key])
    return {vertex: placed[key] for vertex, key in group.items()}


def _align_rank(
    row: list[_Vertex],
    offsets: list[int],
    height: int,
    aligned: dict[_Vertex, float],
    center: dict[_Vertex, float],
    neighbors: dict[_Vertex, list[_Vertex]],
) -> None:
    lower = _MARGIN + _extent(row[0][1])
    upper = height - _MARGIN - _extent(row[-1][1]) - offsets[-1]
    targets = []
    for vertex, offset in zip(row, offsets, strict=True):
        points = neighbors[vertex]
        if len(points) == 1:
            targets.append((aligned[points[0]] - offset, 1.0))
            continue
        # Preserve nearly straight runs rather than distributing a large
        # displacement into a small bend at every intervening column.
        weight, total = 0.04, 0.04 * center[vertex]
        for point in points:
            value = aligned[point]
            strength = 3 if _is_wire(vertex[1]) or _is_wire(point[1]) else 1
            w = strength / max(abs(value - aligned[vertex]), 6)
            weight += w
            total += w * value
        targets.append((total / weight - offset, weight))
    for vertex, offset, value in zip(
        row, offsets, _fit_offsets(targets), strict=True
    ):
        aligned[vertex] = offset + min(max(value, lower), upper)


def _layout(
    nodes: list[_Node], edges: list[_Edge]
) -> tuple[list[_Row], list[_Row], list[_Row], int, int]:
    ranks = _ranks(nodes, edges)
    columns, gaps = _layer_graph(ranks, edges)
    columns = _order_columns(columns, gaps)
    ys, height = _vertical_positions(columns, gaps)
    col_step = _BOX_WIDTH + _COLUMN_GAP
    width = 2 * _MARGIN + _BOX_WIDTH + max(ranks.values()) * col_step
    positions: _Positions = {
        vertex: (_MARGIN + _BOX_WIDTH / 2 + vertex[0] * col_step, y)
        for vertex, y in ys.items()
    }
    rows = [node.row(*positions[ranks[node.key], node.key]) for node in nodes]
    segments, heads = _routes(edges, ranks, positions)
    return rows, segments, heads, width, height


def _node_id(key: _Key) -> str:
    return ":".join(key)


def _routes(
    edges: list[_Edge],
    ranks: dict[_Key, int],
    positions: _Positions,
) -> tuple[list[_Row], list[_Row]]:
    segments: list[_Row] = []
    heads: list[_Row] = []
    half = _BOX_WIDTH / 2
    for index, edge in enumerate(edges):
        source, target = edge
        x, y = positions[ranks[source], source]
        points = [(x + half, y)]
        for rank in range(ranks[source] + 1, ranks[target]):
            x, y = positions[rank, edge]
            points.extend(((x - half - 12, y), (x + half, y)))
        x, y = positions[ranks[target], target]
        points.extend(((x - half - 12, y), (x - half - 4, y)))
        identity = {
            "edge": index,
            "source": _node_id(source),
            "target": _node_id(target),
        }
        segments.extend(
            {**identity, "step": step, "x": px, "y": py}
            for step, (px, py) in enumerate(points)
        )
        heads.append({**identity, "x": points[-1][0], "y": y})
    return segments, heads


def _hover(field: str) -> alt.Parameter:
    return alt.selection_point(
        fields=[field], on="mouseover", clear="mouseout", toggle=False
    )


def _draw(
    rows: list[_Row],
    segments: list[_Row],
    heads: list[_Row],
    width: int,
    height: int,
    theme: Theme,
) -> alt.LayerChart:
    xs = alt.Scale(domain=(0, width), nice=False)
    ys = alt.Scale(domain=(0, height), nice=False, reverse=True)
    x, y = alt.X("x:Q", axis=None, scale=xs), alt.Y("y:Q", axis=None, scale=ys)
    node_hover = _hover("node")
    edge_hover = _hover("edge")
    selected_nodes = f"({node_hover.name}.node || [])"
    active = (
        f"indexof({selected_nodes}, datum.source) >= 0 || "
        f"indexof({selected_nodes}, datum.target) >= 0 || "
        f"indexof(({edge_hover.name}.edge || []), datum.edge) >= 0"
    )
    color = alt.condition(
        active,
        alt.value(theme.highlight_color),
        alt.value(theme.ineligible_color),
    )
    wires = alt.Chart(alt.InlineData(values=segments)).encode(
        x=x, y=y, detail="edge:N", order="step:Q"
    )
    line = wires.mark_line().encode(
        color=color,
        strokeWidth=alt.condition(
            active,
            alt.value(2.8 * theme.stroke_width_scale),
            alt.value(theme.stroke_width_scale),
        ),
    )
    arrows = (
        alt.Chart(alt.InlineData(values=heads))
        .mark_point(shape="triangle-right", filled=True, opacity=1)
        .encode(
            x=x,
            y=y,
            color=color,
            size=alt.condition(
                active,
                alt.value(60 * theme.point_size_scale),
                alt.value(38 * theme.point_size_scale),
            ),
        )
    )
    wire_hit = wires.mark_line(
        strokeWidth=8, opacity=0, aria=False
    ).add_params(edge_hover)
    base = alt.Chart(alt.InlineData(values=rows))
    tooltip = [
        alt.Tooltip("role:N", title="Role"),
        alt.Tooltip("id:N", title="ID"),
        alt.Tooltip("label:N", title="Label"),
        alt.Tooltip("units:N", title="Units"),
        alt.Tooltip("details:N", title="Details"),
    ]
    boxes = base.mark_rect(
        fill="white",
        cornerRadius=5,
        strokeWidth=1.6 * theme.stroke_width_scale,
    ).encode(
        x=alt.X("left:Q", axis=None, scale=xs),
        x2="right:Q",
        y=alt.Y("top:Q", axis=None, scale=ys),
        y2="bottom:Q",
        stroke=alt.Stroke(
            "role:N",
            legend=None,
            scale=alt.Scale(
                domain=list(_KINDS),
                range=list(islice(cycle(theme.palette), 4)),
            ),
        ),
    )
    labels = base.mark_text(
        dy=-7,
        fontWeight="bold",
        limit=_BOX_WIDTH - 10,
        color=theme.design_label_color,
    ).encode(x=x, y=y, text="label:N")
    captions = base.mark_text(
        dy=9,
        fontSize=10,
        limit=_BOX_WIDTH - 10,
        color=theme.design_label_color,
    ).encode(x=x, y=y, text="caption:N")
    # A topmost hit area covers both text and background of each box.
    node_hit = (
        base.mark_rect(opacity=0)
        .encode(
            x=alt.X("left:Q", axis=None, scale=xs),
            x2="right:Q",
            y=alt.Y("top:Q", axis=None, scale=ys),
            y2="bottom:Q",
            tooltip=tooltip,
        )
        .add_params(node_hover)
    )
    return alt.LayerChart(
        layer=[line, arrows, wire_hit, boxes, labels, captions, node_hit],
        view=alt.ViewBackground(stroke=None),
    )
