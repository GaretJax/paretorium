"""Compose metric-pair tradespaces on consistent scales."""

from collections.abc import Iterable, Mapping, Sequence

import altair as alt

from ..analysis import ConceptSummary, Statistic
from ..models import Metric
from ._labels import _PANEL_HEIGHT, _PANEL_WIDTH
from .overlays import (
    _UTOPIA_NOTE,
    Domain,
    TradespaceOverlays,
    _limit_values,
    _validated_domain,
    padded_domain,
)
from .theme import DEFAULT_THEME, Theme
from .views import _comparison_label, tradespace


def comparison_grid(
    summaries: Iterable[ConceptSummary],
    *,
    scenario: str,
    pairs: Sequence[tuple[Metric, Metric]],
    columns: int = 2,
    statistic: Statistic = "p50",
    min_feasibility: float = 1.0,
    intervals: bool = False,
    color: Metric | None = None,
    size: Metric | None = None,
    label_designs: Sequence[str] = (),
    domains: Mapping[str, Domain] | None = None,
    limit_metrics: Iterable[Metric] = (),
    show_limits: bool = False,
    show_ideal: bool = True,
    theme: Theme = DEFAULT_THEME,
) -> alt.ConcatChart:
    """Compare an ordered set of metric pairs in a native Altair grid.

    Args:
        summaries: Concept summaries, as returned by `paretorium.summarize`.
        scenario: Scenario ID shared by all panels.
        pairs: One or more ordered (horizontal, vertical) pairs of distinct
            objective metrics. Each panel uses only its own pair for Pareto
            ranking. Reuse the same definition wherever a metric appears.
        columns: Positive number of columns before wrapping to the next row.
        statistic: Point statistic used for position, color, area, and ranking.
        min_feasibility: Minimum joint feasibility for Pareto eligibility.
        intervals: Show p05–p95 marginal outcomes on the position axes.
        color: Optional numeric metric for continuous color on a common scale.
            Shapes then distinguish comparison status within each panel.
        size: Optional numeric metric for point area on a common scale.
        label_designs: Selected short design IDs or canonical concept keys.
            Annotate them with their short IDs in every panel where visible.
        domains: Optional exact axis bounds by metric ID. Otherwise ranges
            include the selected summaries, enabled intervals, and shown
            limits. A metric keeps its range even when it changes axes.
        limit_metrics: Metric definitions for reporting limit failures in
            tooltips, including metrics not plotted.
        show_limits: Draw hard bounds and shade no-go regions on each pair.
        show_ideal: Mark the preferred corner in each panel by default.
        theme: Shared styling for all panels, not the choice of encodings.

    Returns:
        A chart ready to export or include as a `Figure` in a report.
    """
    if type(columns) is not int or columns < 1:
        raise ValueError("Comparison grid columns must be a positive integer")
    axes = _grid_metrics(pairs)
    selected = tuple(s for s in summaries if s.scenario_id == scenario)
    if not selected:
        raise ValueError(f"No summaries for scenario {scenario!r}")
    bounds = _grid_domains(
        selected, axes, statistic, intervals, show_limits, domains or {}
    )
    limits = tuple(limit_metrics)
    overlays = TradespaceOverlays(
        show_limits=show_limits, show_ideal=show_ideal
    )
    charts = [
        tradespace(
            selected,
            scenario=scenario,
            x=x,
            y=y,
            x_domain=bounds[x.id],
            y_domain=bounds[y.id],
            statistic=statistic,
            min_feasibility=min_feasibility,
            intervals=intervals,
            limit_metrics=limits,
            color=color,
            size=size,
            label_designs=label_designs,
            overlays=overlays,
            theme=theme,
        ).properties(
            title=f"{y.name or y.id} vs. {x.name or x.id}",
            width=_PANEL_WIDTH,
            height=_PANEL_HEIGHT,
        )
        for x, y in pairs
    ]
    notes = [_comparison_label(scenario, statistic, min_feasibility)]
    if not any(s.feasibility_rate >= min_feasibility for s in selected):
        notes.append("No concept meets the Pareto eligibility threshold")
    else:
        notes.append(
            "Each Pareto front uses only the two displayed objectives"
        )
    if intervals:
        notes.append("Bars: marginal p05–p95 modeled outcomes")
    if show_limits and any(_limit_values(metric) for metric in axes.values()):
        notes.append("Shading: outside the displayed metric limits")
    if domains:
        notes.append("Fixed ranges affect the view, not the Pareto comparison")
    if show_ideal:
        notes.append(_UTOPIA_NOTE)
    return alt.concat(
        *charts,
        columns=min(columns, len(charts)),
        title=alt.Title("Metric comparison grid", subtitle=notes),
    ).resolve_scale(
        x="independent",
        y="independent",
        color="shared",
        size="shared",
        shape="shared",
    )


def _grid_metrics(pairs: Sequence[tuple[Metric, Metric]]) -> dict[str, Metric]:
    if not pairs:
        raise ValueError("Provide at least one comparison grid pair")
    axes: dict[str, Metric] = {}
    seen: set[tuple[str, str]] = set()
    for x, y in pairs:
        if x.id == y.id or x.objective is None or y.objective is None:
            raise ValueError(
                "Comparison grid axes must be distinct objective metrics"
            )
        if (x.id, y.id) in seen:
            raise ValueError(f"Repeated comparison grid pair: {x.id}, {y.id}")
        seen.add((x.id, y.id))
        for metric in (x, y):
            if axes.setdefault(metric.id, metric) != metric:
                raise ValueError(
                    f"Conflicting definitions for grid metric {metric.id!r}"
                )
    return axes


def _grid_domains(
    summaries: Sequence[ConceptSummary],
    axes: Mapping[str, Metric],
    statistic: Statistic,
    intervals: bool,
    show_limits: bool,
    domains: Mapping[str, Domain],
) -> dict[str, Domain]:
    unknown = domains.keys() - axes.keys()
    if unknown:
        raise ValueError(
            f"Grid domains need plotted metric IDs, not {sorted(unknown)}"
        )
    missing = {
        key for key in axes if any(key not in row.metrics for row in summaries)
    }
    if missing:
        raise ValueError(f"Missing tradespace metrics: {sorted(missing)}")
    bounds = {}
    for key, metric in axes.items():
        if key in domains:
            bounds[key] = _validated_domain(domains[key], key)
            continue
        samples = [s.metrics[key] for s in summaries]
        values = [s.value(statistic) for s in samples]
        if intervals:
            values.extend(v for s in samples for v in (s.p05, s.p95))
        if show_limits:
            values.extend(_limit_values(metric))
        bounds[key] = padded_domain(values)
    return bounds
