"""Trade-study views built from reusable visualization layers."""

from collections.abc import Iterable, Mapping, Sequence
from itertools import combinations
from typing import cast

import altair as alt

from ..analysis import ConceptSummary, Statistic, pareto_front
from ..models import Metric
from ._labels import design_labels
from .decisions import DecisionColor, _decision_dots, _decision_names
from .layers import interval_bars, pareto_front_layer, plot_dots
from .overlays import (
    _UTOPIA_NOTE,
    Domain,
    TradespaceOverlays,
    _limit_values,
    _utopia_marker,
    _validated_domain,
    metric_limit_layer,
    padded_domain,
    reference_design_layer,
)
from .report import Figure, Section
from .tables import Cell, Column, Table
from .theme import DEFAULT_THEME, Theme

_PARETO = "Pareto"
_ELIGIBLE = "Eligible"
_INELIGIBLE = "Below eligibility threshold"
_DEFAULT_OVERLAYS = TradespaceOverlays()
_STATUSES = [_PARETO, _ELIGIBLE, _INELIGIBLE]


def tradespace(
    summaries: Iterable[ConceptSummary],
    *,
    scenario: str,
    x: Metric,
    y: Metric,
    x_domain: Domain | None = None,
    y_domain: Domain | None = None,
    statistic: Statistic = "p50",
    min_feasibility: float = 1.0,
    intervals: bool = False,
    limit_metrics: Iterable[Metric] = (),
    decision_color: DecisionColor | None = None,
    color: Metric | None = None,
    size: Metric | None = None,
    label_designs: Sequence[str] = (),
    overlays: TradespaceOverlays = _DEFAULT_OVERLAYS,
    theme: Theme = DEFAULT_THEME,
) -> alt.LayerChart:
    """Compose concept dots, optional p05–p95 bars, and a two-metric front.

    Args:
        summaries: Concept summaries, as returned by `paretorium.summarize`.
        scenario: Scenario ID to plot. Results from other scenarios are ignored.
        x: Quantity on the horizontal axis, declared as an objective.
        y: Distinct quantity on the vertical axis, declared as an objective.
        x_domain: Optional exact horizontal bounds in metric units, as an
            increasing (lower, upper) pair. Does not filter Pareto candidates.
        y_domain: Optional exact vertical bounds, with the same semantics.
        statistic: Point and frontier statistic. Interval endpoints are
            still p05 and p95, regardless of this choice.
        min_feasibility: Minimum sampled feasibility for Pareto membership.
            Concepts below the threshold remain visible.
        intervals: Show horizontal and vertical marginal p05–p95 bars.
            Hidden by default. These are neither confidence intervals nor
            joint regions.
        limit_metrics: Metric definitions for labeling failed limits,
            including metrics not plotted. Without a definition, show the
            metric ID. The plotted metrics already supply their definitions.
        decision_color: Optional decision grouping, browser picker, and
            subset highlight. Omit to color by comparison status or a metric.
        color: Metric to encode as a continuous color, using the selected
            statistic. Shapes then show comparison status. Mutually
            exclusive with `decision_color`.
        size: Metric to encode as point area, using the selected statistic.
            Color and size do not enter the Pareto calculation.
        label_designs: Short design IDs or canonical concept keys to annotate
            with their short IDs. Empty by default. Designs outside fixed
            axis bounds are not labeled.
        overlays: Controls displayed-axis limits, benchmarks, and the utopia
            star. By default, only the utopia star is shown.
        theme: Appearance of the dots, comparison colors, Pareto front,
            and optional interval bars.

    Returns:
        A native Altair chart with a frontier computed on the displayed axes.
    """
    if decision_color is not None and color is not None:
        raise ValueError("Choose either metric color or decision_color")
    selected = tuple(s for s in summaries if s.scenario_id == scenario)
    encodings = {
        key: metric
        for key, metric in (("color_value", color), ("size_value", size))
        if metric is not None
    }
    rows = _comparison_rows(
        selected,
        scenario,
        x,
        y,
        statistic,
        min_feasibility,
        limit_metrics,
        encodings=encodings,
    )
    data = alt.InlineData(values=rows)
    x_title, y_title = _axis_title(x), _axis_title(y)
    layers: list[alt.Chart | alt.LayerChart] = []
    notes = []
    show_limits = overlays.show_limits and bool(
        _limit_values(x) or _limit_values(y)
    )
    x_scale, x_range, x_cropped = _comparison_scale(
        rows,
        "x",
        x,
        x_domain,
        intervals,
        overlays,
        show_limits=show_limits,
        pad_for_labels=bool(label_designs),
    )
    y_scale, y_range, y_cropped = _comparison_scale(
        rows,
        "y",
        y,
        y_domain,
        intervals,
        overlays,
        show_limits=show_limits,
        pad_for_labels=bool(label_designs),
    )
    clip = x_domain is not None or y_domain is not None
    if x_cropped or y_cropped:
        notes.append("View clipped; Pareto ranking uses the full comparison")
    if show_limits and x_range is not None and y_range is not None:
        layers.append(
            metric_limit_layer(
                x,
                y,
                x_domain=x_range,
                y_domain=y_range,
                x_title=x_title,
                y_title=y_title,
                theme=theme,
            )
        )
        notes.append("Shading: outside the displayed metric limits")
    x_axis = alt.X("x:Q", title=x_title, scale=x_scale)
    y_axis = alt.Y("y:Q", title=y_title, scale=y_scale)
    if intervals:
        label = "Marginal 5th–95th percentile of modeled outcomes"
        # A collapsed range at the dot adds no information. A collapsed
        # range away from the dot (for example a mean outside it) still does.
        layers.extend(
            (
                interval_bars(
                    data,
                    x=x_axis,
                    y=alt.Y("y_low:Q", title=y_title, scale=y_scale),
                    end="y_high",
                    description=label,
                    clip=clip,
                    theme=theme,
                ).transform_filter(
                    "datum.y_low !== datum.y_high || datum.y_low !== datum.y"
                ),
                interval_bars(
                    data,
                    x=alt.X("x_low:Q", title=x_title, scale=x_scale),
                    y=y_axis,
                    end="x_high",
                    along="x",
                    description=label,
                    clip=clip,
                    theme=theme,
                ).transform_filter(
                    "datum.x_low !== datum.x_high || datum.x_low !== datum.x"
                ),
            )
        )
    front = [row for row in rows if row["status"] == _PARETO]
    if front:
        layers.append(
            pareto_front_layer(
                alt.InlineData(values=front),
                x=x_axis,
                y=y_axis,
                connect=len({(row["x"], row["y"]) for row in front}) > 1,
                clip=clip,
                theme=theme,
            )
        )
    tooltip = (
        alt.Tooltip("design_id:N", title="Design ID"),
        alt.Tooltip("concept:N", title="Concept"),
        alt.Tooltip("x:Q", title=x_title, format=".4g"),
        alt.Tooltip("y:Q", title=y_title, format=".4g"),
        alt.Tooltip(
            "feasibility:Q",
            title=f"Feasibility rate (requires {min_feasibility:.1%})",
            format=".1%",
        ),
        alt.Tooltip("status:N", title="Status"),
        alt.Tooltip("limit_violations:N", title="Limit violations (samples)"),
        *(
            alt.Tooltip(
                f"{field}:Q", title=_metric_title(metric), format=".4g"
            )
            for field, metric in encodings.items()
        ),
    )
    area = _metric_size(size, theme) if size is not None else None
    if decision_color is None:
        tone, shape = _point_style(color, theme)
        layers.append(
            plot_dots(
                data,
                x=x_axis,
                y=y_axis,
                tooltip=tooltip,
                color=tone,
                shape=shape,
                size=area,
                clip=clip,
                theme=theme,
            )
        )
    else:
        layers.append(
            _decision_dots(
                decision_color,
                selected,
                rows,
                x=x_axis,
                y=y_axis,
                tooltip=tooltip,
                size=area,
                clip=clip,
                theme=theme,
            )
        )
        if decision_color.highlight:
            subset_layer, note = _subset_front(
                selected,
                decision_color.highlight,
                scenario,
                x,
                y,
                statistic,
                min_feasibility,
                x_axis,
                y_axis,
                clip,
                theme,
            )
            notes.append(note)
            if subset_layer is not None:
                layers.append(subset_layer)
    if overlays.references:
        layers.append(
            reference_design_layer(
                overlays.references, x=x_axis, y=y_axis, clip=clip, theme=theme
            )
        )
    if (
        overlays.show_ideal
        and (ideal := _utopia_marker(x, y, theme=theme)) is not None
    ):
        layers.append(ideal)
        notes.append(_UTOPIA_NOTE)
    if label_designs and x_range is not None and y_range is not None:
        layers.append(
            design_labels(
                rows,
                label_designs,
                x=x_axis,
                y=y_axis,
                x_domain=x_range,
                y_domain=y_range,
                theme=theme,
            )
        )
    subtitle = [_comparison_label(scenario, statistic, min_feasibility)]
    if intervals:
        subtitle.append("Bars: marginal p05–p95 modeled outcomes")
    if not front:
        subtitle.append("No concept meets the Pareto eligibility threshold")
    return alt.LayerChart(layer=layers).properties(
        title=alt.Title("Tradespace", subtitle=[*subtitle, *notes]),
        width=460,
        height=320,
    )


def tradespace_table(
    summaries: Iterable[ConceptSummary],
    *,
    scenario: str,
    x: Metric,
    y: Metric,
    statistic: Statistic = "p50",
    min_feasibility: float = 1.0,
    limit_metrics: Iterable[Metric] = (),
) -> Table:
    """Tabulate the same concept comparison as `tradespace`.

    Args:
        summaries: Concept summaries, as returned by `paretorium.summarize`.
        scenario: Scenario ID to tabulate.
        x: Objective metric used on the horizontal axis of the chart.
        y: Distinct objective metric used on the vertical axis of the chart.
        statistic: Statistic used for displayed points and Pareto membership.
        min_feasibility: Minimum sampled feasibility for Pareto membership.
        limit_metrics: Definitions used to label limits whose failures are
            shown in the table, as for `tradespace`.

    Returns:
        A table with exact numeric values and separate display formatting.
    """
    return Table(
        columns=(
            Column("design_id", "Design ID"),
            Column("concept", "Concept"),
            Column("x", x.name or x.id, x.units, ".4g"),
            Column("y", y.name or y.id, y.units, ".4g"),
            Column("feasibility", "Feasible", format_spec=".1%"),
            Column("status", "Comparison status"),
            Column("limit_violations", "Limit violations (samples)"),
        ),
        rows=tuple(
            _comparison_rows(
                summaries,
                scenario,
                x,
                y,
                statistic,
                min_feasibility,
                limit_metrics,
            )
        ),
        caption=_comparison_label(scenario, statistic, min_feasibility),
    )


def _comparison_rows(
    summaries: Iterable[ConceptSummary],
    scenario: str,
    x: Metric,
    y: Metric,
    statistic: Statistic,
    min_feasibility: float,
    limit_metrics: Iterable[Metric],
    *,
    encodings: Mapping[str, Metric] | None = None,
) -> list[dict[str, Cell]]:
    if x.id == y.id or x.objective is None or y.objective is None:
        raise ValueError("Tradespace axes must be distinct objective metrics")
    selected = tuple(s for s in summaries if s.scenario_id == scenario)
    if not selected:
        raise ValueError(f"No summaries for scenario {scenario!r}")
    encodings = encodings or {}
    required = (x, y, *encodings.values())
    missing = {
        m.id for m in required if any(m.id not in s.metrics for s in selected)
    }
    if missing:
        raise ValueError(f"Missing tradespace metrics: {sorted(missing)}")

    front_ids = {
        s.concept.id
        for s in pareto_front(
            selected,
            (x, y),
            scenario=scenario,
            statistic=statistic,
            min_feasibility=min_feasibility,
        )
    }
    limit_labels = {m.id: _limit_label(m) for m in (x, y, *limit_metrics)}
    rows = []
    for s in selected:
        a, b = s.metrics[x.id], s.metrics[y.id]
        if s.concept.id in front_ids:
            status = _PARETO
        elif s.feasibility_rate >= min_feasibility:
            status = _ELIGIBLE
        else:
            status = _INELIGIBLE
        rows.append(
            {
                "concept": s.concept.id,
                "design_id": s.concept.design_id,
                "x": a.value(statistic),
                "x_low": a.p05,
                "x_high": a.p95,
                "y": b.value(statistic),
                "y_low": b.p05,
                "y_high": b.p95,
                "feasibility": s.feasibility_rate,
                "status": status,
                "limit_violations": _violation_text(s, limit_labels),
                **{
                    field: s.metrics[metric.id].value(statistic)
                    for field, metric in encodings.items()
                },
            }
        )
    return rows


def decision_atlas(
    summaries: Iterable[ConceptSummary],
    *,
    scenario: str,
    x: Metric,
    y: Metric,
    x_domain: Domain | None = None,
    y_domain: Domain | None = None,
    pairs: bool = False,
    statistic: Statistic = "p50",
    min_feasibility: float = 1.0,
    limit_metrics: Iterable[Metric] = (),
    overlays: TradespaceOverlays = _DEFAULT_OVERLAYS,
    theme: Theme = DEFAULT_THEME,
) -> Section:
    """Generate a section of tradespaces colored by individual decisions.

    Args:
        summaries: Results to compare, as returned by summarize.
        scenario: Scenario ID to plot throughout the section.
        x: Horizontal objective metric.
        y: Vertical objective metric.
        x_domain: Optional exact horizontal bounds for all figures.
        y_domain: Optional exact vertical bounds for all figures.
        pairs: Include an additional chart for every pair of decisions.
        statistic: Point and frontier statistic.
        min_feasibility: Minimum joint feasibility for Pareto eligibility.
        limit_metrics: Metric definitions for reporting violations.
        overlays: Shared displayed-axis limits, benchmarks, and utopia star settings.
        theme: Shared mark styling.

    Returns:
        Figures in decision ID order followed by any pair figures.
    """
    selected = tuple(s for s in summaries if s.scenario_id == scenario)
    decisions = _decision_names(selected)
    if not decisions:
        raise ValueError(f"No shared decisions for scenario {scenario!r}")
    groupings = [DecisionColor(decision) for decision in decisions]
    if pairs:
        groupings.extend(
            DecisionColor((a, b)) for a, b in combinations(decisions, 2)
        )
    limits = tuple(limit_metrics)
    return Section(
        "Decision-colored tradespaces",
        tuple(
            Figure(
                tradespace(
                    selected,
                    scenario=scenario,
                    x=x,
                    y=y,
                    x_domain=x_domain,
                    y_domain=y_domain,
                    statistic=statistic,
                    min_feasibility=min_feasibility,
                    limit_metrics=limits,
                    decision_color=group,
                    overlays=overlays,
                    theme=theme,
                ),
                caption=f"Color by {group.by if isinstance(group.by, str) else ' and '.join(group.by)}.",
            )
            for group in groupings
        ),
        introduction="Color shows design choices; the comparison policy is the same throughout.",
    )


def _point_style(
    color: Metric | None, theme: Theme
) -> tuple[alt.Color, alt.Shape | None]:
    if color is None:
        return (
            alt.Color(
                "status:N",
                title="Comparison status",
                scale=alt.Scale(
                    domain=_STATUSES,
                    range=[
                        theme.pareto_color,
                        theme.point_color,
                        theme.ineligible_color,
                    ],
                ),
            ),
            None,
        )
    return (
        alt.Color(
            "color_value:Q",
            title=_metric_title(color),
            legend=alt.Legend(orient="bottom", gradientLength=100),
            scale=alt.Scale(
                scheme={"name": theme.metric_color_scheme},
                zero=False,
                nice=False,
            ),
        ),
        alt.Shape(
            "status:N",
            title="Comparison status",
            legend=alt.Legend(orient="bottom"),
            scale=alt.Scale(
                domain=_STATUSES, range=["diamond", "circle", "triangle-down"]
            ),
        ),
    )


def _metric_size(metric: Metric, theme: Theme) -> alt.Size:
    return alt.Size(
        "size_value:Q",
        title=_metric_title(metric),
        legend=alt.Legend(orient="bottom", tickCount=4),
        scale=alt.Scale(
            range=[35 * theme.point_size_scale, 175 * theme.point_size_scale],
            zero=False,
            nice=False,
        ),
    )


def _subset_front(
    summaries: Sequence[ConceptSummary],
    highlight: Mapping[str, str],
    scenario: str,
    x: Metric,
    y: Metric,
    statistic: Statistic,
    min_feasibility: float,
    x_axis: alt.X,
    y_axis: alt.Y,
    clip: bool,
    theme: Theme,
) -> tuple[alt.Chart | None, str]:
    subset = pareto_front(
        (s for s in summaries if s.concept.matches(highlight)),
        (x, y),
        scenario=scenario,
        statistic=statistic,
        min_feasibility=min_feasibility,
    )
    points = sorted(
        {
            (
                s.metrics[x.id].value(statistic),
                s.metrics[y.id].value(statistic),
            )
            for s in subset
        }
    )
    selection = ", ".join(f"{k}={v}" for k, v in sorted(highlight.items()))
    if not points:
        return None, f"{selection}: no eligible subset front"
    return (
        pareto_front_layer(
            alt.InlineData(values=[{"x": a, "y": b} for a, b in points]),
            x=x_axis,
            y=y_axis,
            connect=len(points) > 1,
            subset=True,
            clip=clip,
            theme=theme,
        ),
        f"{selection}: highlighted subset front",
    )


def _comparison_scale(
    rows: list[dict[str, Cell]],
    axis: str,
    metric: Metric,
    domain: Domain | None,
    intervals: bool,
    overlays: TradespaceOverlays,
    *,
    show_limits: bool,
    pad_for_labels: bool,
) -> tuple[alt.Scale, Domain | None, bool]:
    if domain is None and not (
        show_limits or overlays.references or pad_for_labels
    ):
        return alt.Scale(zero=False), None, False
    keys = (axis, f"{axis}_low", f"{axis}_high") if intervals else (axis,)
    values = [cast(float, row[k]) for row in rows for k in keys]
    values.extend(r.x if axis == "x" else r.y for r in overlays.references)
    cropped = False
    if domain is None:
        if show_limits:
            values.extend(_limit_values(metric))
        domain = padded_domain(values)
    else:
        domain = _validated_domain(domain, axis)
        cropped = min(values) < domain[0] or max(values) > domain[1]
    return alt.Scale(domain=list(domain), nice=False), domain, cropped


def _violation_text(summary: ConceptSummary, labels: Mapping[str, str]) -> str:
    failures = []
    missing_counts = False
    for key, stats in sorted(summary.metrics.items()):
        if stats.violation_count is None:
            missing_counts = True
        elif stats.violation_count:
            failures.append(
                f"{labels.get(key, key)}: {stats.violation_count}/{summary.samples}"
            )
    if missing_counts:
        failures.append("Counts unavailable" if failures else "Not recorded")
    return "; ".join(failures) if failures else "None"


def _limit_label(metric: Metric) -> str:
    name = metric.name or metric.id
    bounds = [
        f"{side} {value:g}"
        for side, value in (("min", metric.minimum), ("max", metric.maximum))
        if value is not None
    ]
    if not bounds:
        return name
    units = "" if metric.units == "1" else f" {metric.units}"
    return f"{name} ({', '.join(bounds)}{units})"


def _metric_title(metric: Metric) -> str:
    name = metric.name or metric.id
    return name if metric.units == "1" else f"{name} ({metric.units})"


def _axis_title(metric: Metric) -> str:
    return f"{metric.name or metric.id} ({metric.units}; {metric.objective})"


def _comparison_label(
    scenario: str, statistic: Statistic, threshold: float
) -> str:
    return f"{scenario} · {statistic} · minimum feasibility {threshold:.3g}"
