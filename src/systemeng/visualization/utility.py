"""Charts of the stakeholder preferences attached to metrics."""

from collections.abc import Callable
from itertools import pairwise

import altair as alt

from ..models import Metric
from ..parameters import finite_number
from ..utility import LinearUtility, PchipUtility, PiecewiseLinearUtility
from .overlays import _limit_values, metric_limit_layer, padded_domain
from .theme import DEFAULT_THEME, Theme


def utility_curve(
    metric: Metric,
    *,
    domain: tuple[float, float] | None = None,
    show_limits: bool = False,
    theme: Theme = DEFAULT_THEME,
) -> alt.Chart | alt.LayerChart:
    """Plot a metric's single-attribute utility function.

    Args:
        metric: Metric with a utility callable. It is evaluated at chart
            coordinates, not at study outcomes.
        domain: Increasing finite bounds in metric units. Defaults to the
            anchor span for built-in curves, expanded to show enabled
            limits. Required for other callables, which are plotted
            using 101 evenly spaced values.
        show_limits: Draw dashed rules at visible metric bounds and shade
            out-of-limit input values. Does not change the utility scores.
        theme: Line, boundary, and shading styles.

    Returns:
        A native Altair chart on a fixed [0, 1] utility scale. Built-in
        piecewise curves retain every anchor inside the domain. Cubic
        curves are sampled between visible anchors and mark only the anchors.
    """
    curve = metric.utility
    if curve is None:
        raise ValueError(f"Metric {metric.id!r} has no utility function")
    cubic = isinstance(curve, PchipUtility)
    limits = _limit_values(metric) if show_limits else ()
    (lo, hi), rows = _curve_data(curve, domain, limits)
    name = metric.name or metric.id
    label = name if metric.units == "1" else f"{name} ({metric.units})"
    base = alt.Chart(alt.InlineData(values=rows)).encode(
        x=alt.X(
            "value:Q",
            title=label,
            scale=alt.Scale(domain=[lo, hi], nice=False),
        ),
        y=alt.Y(
            "utility:Q",
            title="Utility",
            scale=alt.Scale(domain=[0, 1], nice=False),
        ),
        tooltip=(
            alt.Tooltip("value:Q", title=label, format=".4g"),
            alt.Tooltip("utility:Q", title="Utility", format=".3f"),
        ),
    )
    curve_chart = base.mark_line(
        color=theme.point_color,
        strokeWidth=2 * theme.stroke_width_scale,
        point=isinstance(curve, (LinearUtility, PiecewiseLinearUtility)),
    )
    title: str | alt.Title = f"Utility: {name}"
    if not limits and not cubic:
        return curve_chart.properties(title=title, width=460, height=220)
    layers: list[alt.Chart | alt.LayerChart] = []
    if limits:
        title = alt.Title(
            title, subtitle="Shading: outside this metric's hard limits"
        )
        layers.append(
            metric_limit_layer(
                metric,
                Metric("utility", "1"),
                x_domain=(lo, hi),
                y_domain=(0, 1),
                x_title=label,
                y_title="Utility",
                theme=theme,
            )
        )
    layers.append(curve_chart)
    if cubic:
        layers.append(
            base.transform_filter(alt.datum.anchor).mark_circle(
                color=theme.point_color, size=45 * theme.point_size_scale
            )
        )
    return alt.LayerChart(layer=layers).properties(
        title=title, width=460, height=220
    )


def _curve_data(
    curve: Callable[[float], float],
    domain: tuple[float, float] | None,
    limits: tuple[float, ...],
) -> tuple[tuple[float, float], list[dict[str, float | bool]]]:
    anchors: tuple[float, ...] = ()
    if isinstance(curve, LinearUtility):
        anchors = (curve.zero_at, curve.one_at)
    elif isinstance(curve, (PiecewiseLinearUtility, PchipUtility)):
        anchors = tuple(x for x, _ in curve.points)
    if domain is None:
        if not anchors:
            raise ValueError("A custom utility function needs a chart domain")
        domain = (
            padded_domain((*anchors, *limits))
            if limits
            else (min(anchors), max(anchors))
        )
    lo = finite_number(domain[0], "Utility domain minimum")
    hi = finite_number(domain[1], "Utility domain maximum")
    if lo >= hi:
        raise ValueError("Utility domain must be increasing")
    interior = (
        sorted(x for x in anchors if lo < x < hi)
        if anchors
        else [lo * (1 - i / 100) + hi * (i / 100) for i in range(1, 100)]
    )
    positions = (lo, *interior, hi)
    if isinstance(curve, PchipUtility):
        positions = _sample_segments(
            positions, (curve.points[0][0], curve.points[-1][0])
        )
    knots = set(anchors)
    rows: list[dict[str, float | bool]] = []
    for value in positions:
        score = finite_number(curve(value), "Utility score")
        if not 0 <= score <= 1:
            raise ValueError("Utility scores must be in [0, 1]")
        rows.append(
            {"value": value, "utility": score, "anchor": value in knots}
        )
    return (lo, hi), rows


def _sample_segments(
    breaks: tuple[float, ...], span: tuple[float, float]
) -> tuple[float, ...]:
    """Retain the knots and sample each visible cubic segment separately."""
    points = set(breaks)
    lo, hi = span
    for a, b in pairwise(breaks):
        if a < hi and b > lo:
            points.update(
                a * (1 - i / 16) + b * (i / 16) for i in range(1, 16)
            )
    return tuple(sorted(points))
