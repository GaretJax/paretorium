"""Monte Carlo sample views. A dot always represents one complete evaluation."""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from itertools import chain
from math import isfinite
from textwrap import wrap
from typing import Literal, TypedDict

import altair as alt
import numpy as np

from ..models import Metric
from ..study import EvaluationResult
from ._density import (
    ContourPoint,
    JointDensity,
    joint_density,
    marginal_density,
)
from .overlays import (
    _UTOPIA_NOTE,
    Domain,
    _limit_values,
    _utopia_marker,
    _validated_domain,
    metric_limit_layer,
    padded_domain,
)
from .report import Figure, Section
from .theme import DEFAULT_THEME, Theme

_WIDTH, _HEIGHT, _SIDE = 425, 290, 95


class _Sample(TypedDict):
    concept: str
    design_id: str | None
    series: str
    sample: int
    x: float
    y: float
    violations: str


def outcome_tradespace(
    evaluations: Iterable[EvaluationResult],
    *,
    scenario: str,
    x: Metric,
    y: Metric,
    concepts: Sequence[str],
    x_domain: Domain | None = None,
    y_domain: Domain | None = None,
    show_limits: bool = False,
    show_ideal: bool = True,
    theme: Theme = DEFAULT_THEME,
) -> alt.ConcatChart:
    """Compare concept-wise sample clouds with aligned marginal box plots.

    Args:
        evaluations: Individual evaluations, not concept summaries.
        scenario: Scenario whose evaluations should be drawn.
        x: Horizontal metric; need not be an objective.
        y: Distinct vertical metric; need not be an objective.
        concepts: Compatible design IDs or canonical concept keys in
            legend order. Provide at least one, without duplicates.
        x_domain: Optional exact horizontal bounds in metric units, as an
            increasing (lower, upper) pair. Crops the view, not the samples
            used by the box plots.
        y_domain: Optional exact vertical bounds, with the same semantics.
        show_limits: Show no-go regions for limits on the displayed axes.
        show_ideal: Mark the preferred corner when both axes have an
            objective direction. Shown by default.
        theme: Shared mark styling.

    Returns:
        A sample scatterplot with one box per concept on each margin.
    """
    rows, series = _samples(evaluations, scenario, x, y, concepts)
    show_limits = show_limits and bool(_limit_values(x) or _limit_values(y))
    x_range = _sample_domain(
        (row["x"] for row in rows), x, x_domain, "x", show_limits
    )
    y_range = _sample_domain(
        (row["y"] for row in rows), y, y_domain, "y", show_limits
    )
    ideal = _utopia_marker(x, y, theme=theme) if show_ideal else None
    middle = _sample_plot(
        rows,
        x,
        y,
        x_range,
        y_range,
        show_limits,
        theme,
        series=series,
        ideal=ideal,
    )
    margin = max(70, 21 * len(series))
    top = _box_margin(rows, "x", x_range, margin, series, theme)
    side = _box_margin(rows, "y", y_range, margin, series, theme)
    notes = [
        f"{scenario} · {len(rows)} evaluations",
        "Boxes: quartiles and median; whiskers: Tukey 1.5× IQR",
        *_clipping_notes(rows, x_range, y_range),
    ]
    if show_limits:
        notes.append(
            "Shading applies only to the limits of the displayed metrics"
        )
    if ideal is not None:
        notes.append(_UTOPIA_NOTE)
    return _panels(
        top,
        middle,
        side,
        title="Monte Carlo tradespace",
        notes=notes,
        top_height=margin,
        side_width=margin,
    )


def joint_outcomes(
    evaluations: Iterable[EvaluationResult],
    *,
    scenario: str,
    concept: str,
    x: Metric,
    y: Metric,
    x_domain: Domain | None = None,
    y_domain: Domain | None = None,
    bins: int = 16,
    probability_levels: Sequence[float] = (0.50, 0.75, 0.90),
    show_limits: bool = False,
    show_ideal: bool = True,
    theme: Theme = DEFAULT_THEME,
) -> alt.ConcatChart:
    """Show the paired outcomes of one concept, with marginal distributions.

    Args:
        evaluations: Individual evaluations, not concept summaries.
        scenario: Scenario to show.
        concept: Compatible design ID or canonical concept key to show.
        x: Horizontal metric.
        y: Distinct vertical metric.
        x_domain: Optional exact horizontal bounds in metric units, as an
            increasing (lower, upper) pair. Crops the view without refitting
            density curves or renormalizing histograms to visible samples.
        y_domain: Optional exact vertical bounds, with the same semantics.
        bins: Positive number of equal-width bins in each marginal histogram.
        probability_levels: Approximate enclosed probability masses for
            Gaussian KDE contours. Pass an empty sequence to omit contours.
            Sparse, constant, or collinear data do not get joint contours.
        show_limits: Show no-go regions for limits on the displayed axes.
        show_ideal: Mark the preferred corner when both axes have an
            objective direction. Shown by default.
        theme: Shared mark styling.

    Returns:
        A paired cloud with marginal density histograms, smoothed marginal
        curves when supported, and optional joint outcome contours. Contours
        are estimates of outcome concentration, not confidence intervals.
    """
    levels = _joint_levels(bins, probability_levels)
    rows, _ = _samples(evaluations, scenario, x, y, (concept,))
    (chart,) = _joint_charts(
        (_joint_panel(scenario, rows, levels),),
        x,
        y,
        x_domain=x_domain,
        y_domain=y_domain,
        bins=bins,
        levels=levels,
        show_limits=show_limits,
        show_ideal=show_ideal,
        theme=theme,
    )
    return chart


def joint_outcome_atlas(
    evaluations: Iterable[EvaluationResult],
    *,
    panels: Sequence[tuple[str, str]],
    x: Metric,
    y: Metric,
    x_domain: Domain | None = None,
    y_domain: Domain | None = None,
    bins: int = 16,
    probability_levels: Sequence[float] = (0.50, 0.75, 0.90),
    show_limits: bool = False,
    show_ideal: bool = True,
    theme: Theme = DEFAULT_THEME,
) -> Section:
    """Build a report section of joint outcome figures on common scales.

    Args:
        evaluations: Individual evaluations, read once.
        panels: One or more (scenario ID, design ID or canonical concept key)
            pairs, in figure order. Each pair must select evaluations.
        x: Horizontal metric.
        y: Distinct vertical metric.
        x_domain: Optional exact horizontal bounds in metric units, as an
            increasing (lower, upper) pair. When omitted, includes all
            selected samples, contour grid extents, and any enabled limits.
        y_domain: Optional exact vertical bounds, with the same semantics.
        bins: Positive number of equal-width histogram bins per margin.
            Bin edges and density scales are shared between figures.
        probability_levels: Joint KDE contour levels, as in `joint_outcomes`.
            Pass an empty sequence to omit contours.
        show_limits: Show no-go regions for limits on the displayed axes.
        show_ideal: Mark the preferred corner when both axes have objectives.
        theme: Shared mark styling.

    Returns:
        A section with one figure per pair. Each panel uses its own full
        sample set to fit densities and normalize histograms.
    """
    levels = _joint_levels(bins, probability_levels)
    groups = _panel_records(evaluations, panels)
    selected = []
    for (scenario, concept), records in groups.items():
        rows, _ = _samples(records, scenario, x, y, (concept,))
        selected.append(_joint_panel(scenario, rows, levels))
    charts = _joint_charts(
        selected,
        x,
        y,
        x_domain=x_domain,
        y_domain=y_domain,
        bins=bins,
        levels=levels,
        show_limits=show_limits,
        show_ideal=show_ideal,
        theme=theme,
    )
    return Section(
        "Joint outcome comparison",
        tuple(Figure(chart) for chart in charts),
        introduction=(
            "Figures share metric ranges, histogram bins, and marginal density scales. "
            "Each distribution is computed from its own evaluations."
        ),
    )


def _joint_levels(
    bins: int, probabilities: Sequence[float]
) -> tuple[float, ...]:
    if type(bins) is not int or bins < 1:
        raise ValueError("bins must be a positive integer")
    levels = tuple(sorted(set(probabilities)))
    if any(not isfinite(p) or not 0 < p < 1 for p in levels):
        raise ValueError("Contour probabilities must be in (0, 1)")
    return levels


def _panel_records(
    evaluations: Iterable[EvaluationResult], panels: Sequence[tuple[str, str]]
) -> dict[tuple[str, str], list[EvaluationResult]]:
    groups = {panel: [] for panel in panels}
    if not groups or len(groups) != len(panels):
        raise ValueError("Provide at least one outcome panel, without repeats")
    for record in evaluations:
        scenario = record.scenario_id
        canonical = (scenario, record.concept.id)
        short = (scenario, record.concept.design_id or record.concept.id)
        if canonical != short and canonical in groups and short in groups:
            raise ValueError(
                f"Design {short[1]} selected twice in {scenario!r}"
            )
        key = canonical if canonical in groups else short
        if key in groups:
            groups[key].append(record)
    return groups


@dataclass(frozen=True)
class _JointPanel:
    scenario: str
    rows: list[_Sample]
    xv: list[float]
    yv: list[float]
    contour: JointDensity | None


def _joint_panel(
    scenario: str, rows: list[_Sample], levels: tuple[float, ...]
) -> _JointPanel:
    xv, yv = [row["x"] for row in rows], [row["y"] for row in rows]
    return _JointPanel(
        scenario,
        rows,
        xv,
        yv,
        joint_density(xv, yv, levels) if levels else None,
    )


def _joint_charts(
    panels: Sequence[_JointPanel],
    x: Metric,
    y: Metric,
    *,
    x_domain: Domain | None,
    y_domain: Domain | None,
    bins: int,
    levels: tuple[float, ...],
    show_limits: bool,
    show_ideal: bool,
    theme: Theme,
) -> list[alt.ConcatChart]:
    show_limits = show_limits and bool(_limit_values(x) or _limit_values(y))
    xx = chain.from_iterable(
        chain(p.xv, p.contour[1] if p.contour else ()) for p in panels
    )
    yy = chain.from_iterable(
        chain(p.yv, p.contour[2] if p.contour else ()) for p in panels
    )
    x_range = _sample_domain(xx, x, x_domain, "x", show_limits)
    y_range = _sample_domain(yy, y, y_domain, "y", show_limits)
    x_margins = [_marginal_data(p.xv, x_range, bins) for p in panels]
    y_margins = [_marginal_data(p.yv, y_range, bins) for p in panels]
    x_peak = max(m.peak for m in x_margins) if len(panels) > 1 else None
    y_peak = max(m.peak for m in y_margins) if len(panels) > 1 else None
    ideal = _utopia_marker(x, y, theme=theme) if show_ideal else None
    charts = []
    for panel, top, side in zip(panels, x_margins, y_margins, strict=True):
        contours = panel.contour[0] if panel.contour else []
        middle = _sample_plot(
            panel.rows,
            x,
            y,
            x_range,
            y_range,
            show_limits,
            theme,
            contours=contours,
            ideal=ideal,
        )
        charts.append(
            _panels(
                _hist_margin(top, "x", x_range, x_peak, theme),
                middle,
                _hist_margin(side, "y", y_range, y_peak, theme),
                title="Joint outcomes",
                notes=_joint_notes(
                    panel,
                    levels,
                    x_range,
                    y_range,
                    has_ideal=ideal is not None,
                ),
            )
        )
    return charts


def _joint_notes(
    panel: _JointPanel,
    levels: tuple[float, ...],
    x_domain: Domain,
    y_domain: Domain,
    *,
    has_ideal: bool,
) -> list[str]:
    name = panel.rows[0]["concept"]
    if design_id := panel.rows[0]["design_id"]:
        name = f"{design_id} · {name}"
    notes = [
        f"{panel.scenario} · {len(panel.rows)} evaluations",
        *wrap(name, width=72),
        "Margins: density histograms with smooth curves where supported",
        *_clipping_notes(panel.rows, x_domain, y_domain),
    ]
    if panel.contour:
        notes.append(
            "Contour labels: approximate joint outcome probability mass"
        )
        if any(
            not (
                x_domain[0] <= row["x"] <= x_domain[1]
                and y_domain[0] <= row["y"] <= y_domain[1]
            )
            for row in panel.contour[0]
        ):
            notes.append("View clips contours; labels refer to the full fit")
    elif levels:
        notes.append(
            "Joint contours omitted: insufficient variation or density resolution"
        )
    if has_ideal:
        notes.append(_UTOPIA_NOTE)
    return notes


def _samples(
    evaluations: Iterable[EvaluationResult],
    scenario: str,
    x: Metric,
    y: Metric,
    concepts: Sequence[str],
) -> tuple[list[_Sample], list[str]]:
    if x.id == y.id:
        raise ValueError("Outcome axes must be distinct metrics")
    names = {key: f"C{i + 1}" for i, key in enumerate(concepts)}
    if not names or len(names) != len(concepts):
        raise ValueError(
            "Provide at least one design ID or concept key, without repeats"
        )
    rows: list[_Sample] = []
    seen: dict[str, str] = {}
    for record in evaluations:
        if record.scenario_id != scenario:
            continue
        canonical = record.concept.id
        design_id = record.concept.design_id
        if canonical in names and design_id in names:
            raise ValueError(
                f"Design {design_id} selected twice (also as {canonical})"
            )
        key = canonical if canonical in names else design_id
        if key is None or key not in names:
            continue
        try:
            a, b = record.metrics[x.id], record.metrics[y.id]
        except KeyError as exc:
            raise ValueError(
                f"Missing outcome metric {exc} in {scenario}/{key}"
            ) from exc
        series = design_id or names[key]
        rows.append(
            {
                "concept": canonical,
                "design_id": design_id,
                "series": series,
                "sample": record.sample_index,
                "x": a,
                "y": b,
                "violations": ", ".join(record.violations) or "None",
            }
        )
        seen[key] = series
    missing = names.keys() - seen.keys()
    if missing:
        raise ValueError(
            f"No evaluations for {sorted(missing)} in scenario {scenario!r}"
        )
    return rows, [seen[key] for key in concepts]


def _sample_domain(
    values: Iterable[float],
    metric: Metric,
    domain: Domain | None,
    axis: str,
    show_limits: bool,
) -> Domain:
    if domain is not None:
        return _validated_domain(domain, axis)
    limits = _limit_values(metric) if show_limits else ()
    return padded_domain(chain(values, limits))


def _clipping_notes(
    rows: list[_Sample], x_domain: Domain, y_domain: Domain
) -> list[str]:
    hidden = sum(
        not (
            x_domain[0] <= row["x"] <= x_domain[1]
            and y_domain[0] <= row["y"] <= y_domain[1]
        )
        for row in rows
    )
    if not hidden:
        return []
    return [
        f"View clips {hidden}/{len(rows)} samples; statistics use all samples"
    ]


def _scale(domain: Domain) -> alt.Scale:
    return alt.Scale(domain=list(domain), nice=False)


def _series_color(
    series: list[str], theme: Theme, *, legend: bool
) -> alt.Color:
    return alt.Color(
        "series:N",
        title="Concept",
        sort=series,
        scale=alt.Scale(domain=series, range=list(theme.palette)),
        legend=alt.Legend(orient="bottom") if legend else None,
    )


def _sample_plot(
    rows: list[_Sample],
    x: Metric,
    y: Metric,
    x_domain: Domain,
    y_domain: Domain,
    show_limits: bool,
    theme: Theme,
    *,
    series: list[str] | None = None,
    contours: list[ContourPoint] | None = None,
    ideal: alt.Chart | None = None,
) -> alt.LayerChart:
    xs, ys = _scale(x_domain), _scale(y_domain)
    xt, yt = f"{x.name or x.id} ({x.units})", f"{y.name or y.id} ({y.units})"
    axes = {
        "x": alt.X("x:Q", title=xt, scale=xs),
        "y": alt.Y("y:Q", title=yt, scale=ys),
    }
    dots = (
        alt.Chart(alt.InlineData(values=rows))
        .mark_circle(
            color=theme.point_color,
            size=32 * theme.point_size_scale,
            opacity=theme.sample_opacity,
            clip=True,
        )
        .encode(
            x=axes["x"],
            y=axes["y"],
            tooltip=[
                alt.Tooltip("design_id:N", title="Design ID"),
                alt.Tooltip("concept:N", title="Concept"),
                alt.Tooltip("sample:Q", title="Sample index"),
                alt.Tooltip("x:Q", title=xt, format=".5g"),
                alt.Tooltip("y:Q", title=yt, format=".5g"),
                alt.Tooltip("violations:N", title="Violated limits"),
            ],
        )
    )
    if series:
        dots = dots.encode(color=_series_color(series, theme, legend=True))
    layers: list[alt.Chart | alt.LayerChart] = []
    if show_limits:
        layers.append(
            metric_limit_layer(
                x, y, x_domain=x_domain, y_domain=y_domain, theme=theme
            )
        )
    layers.append(dots)
    if contours:
        layers.append(
            alt.Chart(alt.InlineData(values=contours))
            .mark_line(
                color=theme.reference_color,
                strokeWidth=1.4 * theme.stroke_width_scale,
                clip=True,
            )
            .encode(
                x=axes["x"],
                y=axes["y"],
                detail="path:N",
                order="order:Q",
                strokeDash=alt.StrokeDash(
                    "coverage:O",
                    title="KDE probability mass",
                    legend=alt.Legend(format=".0%", orient="bottom"),
                ),
                tooltip=alt.Tooltip(
                    "coverage:Q",
                    title="Approximate probability mass",
                    format=".1%",
                ),
            )
        )
    if ideal is not None:
        layers.append(ideal)
    return alt.LayerChart(layer=layers).properties(
        width=_WIDTH, height=_HEIGHT
    )


def _box_margin(
    rows: list[_Sample],
    axis: Literal["x", "y"],
    domain: Domain,
    size: int,
    series: list[str],
    theme: Theme,
) -> alt.Chart:
    base = (
        alt.Chart(alt.InlineData(values=rows))
        .mark_boxplot(
            extent=1.5,
            size=12,
            outliers=False,
            clip=True,
            rule=alt.MarkConfig(strokeWidth=theme.stroke_width_scale),
        )
        .encode(color=_series_color(series, theme, legend=False))
    )
    if axis == "x":
        return base.encode(
            x=alt.X("x:Q", scale=_scale(domain), axis=None),
            y=alt.Y("series:N", sort=series, axis=None),
        ).properties(width=_WIDTH, height=size)
    return base.encode(
        y=alt.Y("y:Q", scale=_scale(domain), axis=None),
        x=alt.X("series:N", sort=series, axis=None),
    ).properties(width=size, height=_HEIGHT)


@dataclass(frozen=True)
class _MarginalData:
    histogram: list[dict[str, float]]
    smooth: list[dict[str, float]]

    @property
    def peak(self) -> float:
        return max(
            row["density"] for row in chain(self.histogram, self.smooth)
        )


def _marginal_data(
    values: list[float], domain: Domain, bins: int
) -> _MarginalData:
    counts, edges = np.histogram(values, bins=bins, range=domain)
    # Probability density is relative to the full sample set, even in a
    # cropped view. The area of the shown bars can legitimately sum to zero.
    densities = (counts / len(values)) / np.diff(edges)
    return _MarginalData(
        [
            {"lo": a, "hi": b, "density": d}
            for a, b, d in zip(
                edges[:-1].tolist(),
                edges[1:].tolist(),
                densities.tolist(),
                strict=True,
            )
        ],
        [
            {"value": v, "density": d}
            for v, d in marginal_density(values, domain)
        ],
    )


def _hist_margin(
    data: _MarginalData,
    axis: Literal["x", "y"],
    domain: Domain,
    peak: float | None,
    theme: Theme,
) -> alt.LayerChart:
    histogram = alt.Chart(alt.InlineData(values=data.histogram)).mark_bar(
        color=theme.point_color, opacity=0.5
    )
    line = alt.Chart(alt.InlineData(values=data.smooth)).mark_line(
        color=theme.point_color,
        strokeWidth=1.5 * theme.stroke_width_scale,
    )
    scale = _scale(domain)
    density_scale = (
        alt.Scale(zero=True) if peak is None else _scale((0, peak or 1))
    )
    if axis == "x":
        density = alt.Y("density:Q", axis=None, scale=density_scale)
        layers = [
            histogram.encode(
                x=alt.X("lo:Q", axis=None, scale=scale),
                x2="hi",
                y=density,
                y2=alt.Y2Datum(0),
            ),
            line.encode(x=alt.X("value:Q", axis=None, scale=scale), y=density),
        ]
        return alt.LayerChart(layer=layers).properties(
            width=_WIDTH, height=_SIDE
        )
    density = alt.X("density:Q", axis=None, scale=density_scale)
    layers = [
        histogram.encode(
            y=alt.Y("lo:Q", axis=None, scale=scale),
            y2="hi",
            x=density,
            x2=alt.X2Datum(0),
        ),
        line.encode(
            y=alt.Y("value:Q", axis=None, scale=scale),
            x=density,
            order=alt.Order("value:Q", sort="ascending"),
        ),
    ]
    return alt.LayerChart(layer=layers).properties(width=_SIDE, height=_HEIGHT)


def _panels(
    top: alt.Chart | alt.LayerChart,
    middle: alt.LayerChart,
    side: alt.Chart | alt.LayerChart,
    *,
    title: str,
    notes: list[str],
    top_height: int = _SIDE,
    side_width: int = _SIDE,
) -> alt.ConcatChart:
    corner = (
        alt.Chart(alt.InlineData(values=[]))
        .mark_point()
        .properties(
            width=side_width,
            height=top_height,
            view=alt.ViewBackground(stroke=None),
        )
    )
    return alt.concat(
        top,
        corner,
        middle,
        side,
        columns=2,
        spacing=9,
        center=False,
        title=alt.Title(title, subtitle=notes),
    ).resolve_scale(x="independent", y="independent", color="independent")
