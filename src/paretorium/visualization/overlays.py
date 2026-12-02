"""Reference and limit marks that can be layered on a tradespace."""

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Literal

import altair as alt

from ..models import Metric
from ..parameters import finite_number
from .theme import DEFAULT_THEME, Theme

type Domain = tuple[float, float]

_UTOPIA_NOTE = "Star: utopia point (preferred direction, not a design)"


@dataclass(frozen=True)
class ReferenceDesign:
    """An external benchmark at explicit coordinates, not a Pareto candidate.

    Args:
        label: Name drawn next to the reference marker.
        x: Horizontal coordinate in the chart metric's units.
        y: Vertical coordinate in the chart metric's units.
    """

    label: str
    x: float
    y: float

    def __post_init__(self) -> None:
        if not self.label.strip():
            raise ValueError("Reference design needs a label")
        finite_number(self.x, "Reference x")
        finite_number(self.y, "Reference y")


@dataclass(frozen=True)
class TradespaceOverlays:
    """Optional contextual marks, independent of the Pareto calculation.

    Args:
        show_limits: Shade values outside the displayed metrics' limits.
        references: External benchmark points in the displayed units.
        show_ideal: Show the utopia star in the preferred corner by default.
            It indicates objective directions, not a design or an estimate
            of the ideal objective vector.
    """

    show_limits: bool = False
    references: tuple[ReferenceDesign, ...] = ()
    show_ideal: bool = True

    def __post_init__(self) -> None:
        object.__setattr__(self, "references", tuple(self.references))


def padded_domain(values: Iterable[float]) -> Domain:
    """Leave room around observed data, including a constant-valued axis."""
    values = tuple(values)
    lo, hi = min(values), max(values)
    pad = (hi - lo) * 0.04 if hi > lo else max(abs(lo) * 0.04, 0.5)
    return lo - pad, hi + pad


def _validated_domain(domain: Domain, axis: str) -> Domain:
    lo, hi = domain
    lo = finite_number(lo, f"{axis} domain lower bound")
    hi = finite_number(hi, f"{axis} domain upper bound")
    if lo >= hi:
        raise ValueError(f"{axis} domain must be increasing")
    return lo, hi


def _limit_values(metric: Metric) -> tuple[float, ...]:
    return tuple(v for v in (metric.minimum, metric.maximum) if v is not None)


def _acceptable(metric: Metric, domain: Domain) -> Domain:
    lo, hi = domain
    inside_lo = (
        lo if metric.minimum is None else max(lo, min(hi, metric.minimum))
    )
    inside_hi = (
        hi if metric.maximum is None else max(lo, min(hi, metric.maximum))
    )
    return inside_lo, inside_hi


def metric_limit_layer(
    x: Metric,
    y: Metric,
    *,
    x_domain: Domain,
    y_domain: Domain,
    x_title: str | None = None,
    y_title: str | None = None,
    theme: Theme = DEFAULT_THEME,
) -> alt.LayerChart:
    """Draw dashed boundaries and nonoverlapping no-go shading.

    Args:
        x: Metric with the horizontal axis's inclusive limits.
        y: Metric with the vertical axis's inclusive limits.
        x_domain: Visible horizontal range, also used by the main chart.
        y_domain: Visible vertical range, also used by the main chart.
        x_title: Horizontal axis title, if overriding the metric label.
        y_title: Vertical axis title, if overriding the metric label.
        theme: Boundary and region styling.

    Returns:
        Layers that mark out-of-limit coordinates on the displayed axes.
        Each rule spans only the portion allowed by the other axis's limits.
        These marks do not represent joint feasibility over samples.
    """
    x0, x1 = _validated_domain(x_domain, "x")
    y0, y1 = _validated_domain(y_domain, "y")
    ax0, ax1 = _acceptable(x, x_domain)
    ay0, ay1 = _acceptable(y, y_domain)
    # Cover x failures first. Shade y failures only in the x-acceptable
    # portion so that an overlapping violation has the same opacity.
    rectangles = [
        {"x0": a, "x1": b, "y0": c, "y1": d}
        for a, b, c, d in (
            (x0, ax0, y0, y1),
            (ax1, x1, y0, y1),
            (ax0, ax1, y0, ay0),
            (ax0, ax1, ay1, y1),
        )
        if a < b and c < d
    ]
    xs = alt.Scale(domain=list(x_domain), nice=False)
    ys = alt.Scale(domain=list(y_domain), nice=False)
    xt = x_title if x_title is not None else f"{x.name or x.id} ({x.units})"
    yt = y_title if y_title is not None else f"{y.name or y.id} ({y.units})"
    layers = [
        alt.Chart(alt.InlineData(values=rectangles))
        .mark_rect(
            color=theme.limit_color,
            opacity=theme.limit_opacity,
            clip=True,
            description="Outside the displayed metric limits",
        )
        .encode(
            x=alt.X("x0:Q", scale=xs, title=xt),
            x2="x1",
            y=alt.Y("y0:Q", scale=ys, title=yt),
            y2="y1",
        )
    ]
    for metric, domain, span, axis in (
        (x, x_domain, (ay0, ay1), "x"),
        (y, y_domain, (ax0, ax1), "y"),
    ):
        start, end = span
        if start >= end:
            continue
        rows = [
            {
                "bound": limit,
                "start": start,
                "end": end,
                "label": f"{metric.name or metric.id} {kind}: {limit:g} {metric.units}",
            }
            for kind, limit in (
                ("minimum", metric.minimum),
                ("maximum", metric.maximum),
            )
            if limit is not None and domain[0] <= limit <= domain[1]
        ]
        if not rows:
            continue
        rule = (
            alt.Chart(alt.InlineData(values=rows))
            .mark_rule(
                color=theme.limit_color,
                strokeDash=[5, 3],
                strokeWidth=theme.stroke_width_scale,
                clip=True,
            )
            .encode(tooltip=alt.Tooltip("label:N", title="Metric limit"))
        )
        layers.append(
            rule.encode(
                x=alt.X("bound:Q", scale=xs, title=xt),
                y=alt.Y("start:Q", scale=ys, title=yt),
                y2="end",
            )
            if axis == "x"
            else rule.encode(
                x=alt.X("start:Q", scale=xs, title=xt),
                x2="end",
                y=alt.Y("bound:Q", scale=ys, title=yt),
            )
        )
    return alt.LayerChart(layer=layers)


def reference_design_layer(
    references: Iterable[ReferenceDesign],
    *,
    x: alt.X,
    y: alt.Y,
    clip: bool = False,
    theme: Theme = DEFAULT_THEME,
) -> alt.LayerChart:
    """Label benchmark points without adding them to the candidate set.

    Args:
        references: Benchmarks in the same units as the chart.
        x: Horizontal encoding for the field `x`.
        y: Vertical encoding for the field `y`.
        clip: Clip markers and labels at the plot boundary.
        theme: Reference point and label styling.
    """
    data = alt.InlineData(
        values=[{"x": r.x, "y": r.y, "label": r.label} for r in references]
    )
    base = alt.Chart(data).encode(x=x, y=y)
    point = base.mark_point(
        clip=clip or alt.Undefined,
        shape="diamond",
        filled=True,
        color=theme.reference_color,
        size=120 * theme.point_size_scale,
    ).encode(tooltip=alt.Tooltip("label:N", title="Reference design"))
    label = base.mark_text(
        align="left",
        dx=8,
        dy=-7,
        color=theme.reference_color,
        clip=clip or alt.Undefined,
    ).encode(text="label:N")
    return alt.LayerChart(layer=[point, label])


def ideal_direction_layer(
    *,
    x: Literal["min", "max"],
    y: Literal["min", "max"],
    theme: Theme = DEFAULT_THEME,
) -> alt.Chart:
    """Mark the preferred corner of the axes, independently of their domain.

    Args:
        x: Whether less or more of the horizontal metric is preferred.
        y: Whether less or more of the vertical metric is preferred.
        theme: Marker color and size.
    """
    if x not in ("min", "max") or y not in ("min", "max"):
        raise ValueError(
            "Ideal direction needs a min or max objective on each axis"
        )
    return (
        alt.Chart(
            alt.InlineData(
                values=[
                    {
                        "label": "Utopia point (preferred direction, not a design)"
                    }
                ]
            )
        )
        .mark_point(
            filled=True,
            shape="M0,-1L0.24,-0.32L0.95,-0.31L0.39,0.13L0.59,0.81L0,0.4L-0.59,0.81L-0.39,0.13L-0.95,-0.31L-0.24,-0.32Z",
            color=theme.ideal_color,
            size=175 * theme.point_size_scale,
            xOffset=13 if x == "min" else -13,
            yOffset=13 if y == "max" else -13,
        )
        .encode(
            x=alt.XValue(0 if x == "min" else "width"),
            y=alt.YValue(0 if y == "max" else "height"),
            tooltip=alt.Tooltip("label:N", title="Marker"),
        )
    )


def _utopia_marker(x: Metric, y: Metric, *, theme: Theme) -> alt.Chart | None:
    if x.objective is None or y.objective is None:
        return None
    return ideal_direction_layer(x=x.objective, y=y.objective, theme=theme)
