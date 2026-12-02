"""Small, composable Altair layers. None of these computes a statistic."""

from collections.abc import Sequence
from typing import Literal

import altair as alt

from .theme import DEFAULT_THEME, Theme

type LayerData = alt.Data | alt.InlineData | alt.NamedData | alt.UrlData


def plot_dots(
    data: LayerData,
    *,
    x: alt.X,
    y: alt.Y,
    tooltip: Sequence[alt.Tooltip] = (),
    color: str | alt.Color | None = None,
    size: alt.Size | None = None,
    shape: alt.Shape | None = None,
    clip: bool = False,
    theme: Theme = DEFAULT_THEME,
) -> alt.Chart:
    """Draw one dot per row on caller-supplied axes.

    Args:
        data: Chart-ready rows.
        x: Horizontal encoding.
        y: Vertical encoding.
        tooltip: Optional tooltip fields, in display order.
        color: Optional categorical field name styled with the theme's
            palette, or an explicit Altair color encoding. Omit to use
            the theme's default point color.
        size: Optional explicit size encoding.
        shape: Optional explicit shape encoding. The default is a circle.
        clip: Clip dots at the plot boundary.
        theme: Mark styling; does not choose the color field.

    Returns:
        An unconfigured Altair layer that can be combined with other layers.
    """
    base = alt.Chart(data).encode(x=x, y=y)
    mark = {
        "size": 70 * theme.point_size_scale,
        "color": theme.point_color,
        "clip": clip or alt.Undefined,
    }
    chart = (
        base.mark_circle(**mark)
        if shape is None
        else base.mark_point(filled=True, **mark).encode(shape=shape)
    )
    if size is not None:
        chart = chart.encode(size=size)
    if tooltip:
        chart = chart.encode(tooltip=list(tooltip))
    if isinstance(color, str):
        color = alt.Color(
            field=color,
            type="nominal",
            scale=alt.Scale(range=list(theme.palette)),
        )
    if color is not None:
        chart = chart.encode(color=color)
    return chart


def interval_bars(
    data: LayerData,
    *,
    x: alt.X,
    y: alt.Y,
    end: str,
    along: Literal["x", "y"] = "y",
    description: str = "Interval",
    clip: bool = False,
    theme: Theme = DEFAULT_THEME,
) -> alt.Chart:
    """Draw precomputed intervals on one axis without recomputing bounds.

    Args:
        data: Rows containing the endpoints and an orthogonal coordinate.
        x: Horizontal encoding. Supply the lower endpoint if along x.
        y: Vertical encoding. Supply the lower endpoint if along y.
        end: Field name of the upper endpoint on the interval axis.
        along: Axis along which the interval extends.
        description: Meaning of the interval, for example p05–p95 or a
            confidence interval. The caller supplies the correct endpoints.
        clip: Clip intervals and their end caps at the plot boundary.
        theme: Color, opacity, stroke width, and end-cap style.

    Returns:
        A plain rule or a capped interval layer, using the supplied bounds.
    """
    if along not in ("x", "y"):
        raise ValueError("along must be 'x' or 'y'")
    chart = alt.Chart(data).encode(x=x, y=y)
    if along == "x":
        chart = chart.encode(x2=alt.X2(field=end))
    else:
        chart = chart.encode(y2=alt.Y2(field=end))
    width = theme.interval_stroke_width * theme.stroke_width_scale
    if theme.interval_style == "capped":
        # Ranged x/x2 or y/y2 encodings select Vega-Lite's precomputed
        # errorbar form; it draws the bounds without estimating an interval.
        return chart.mark_errorbar(
            clip=clip or alt.Undefined,
            orient="horizontal" if along == "x" else "vertical",
            color=theme.interval_color,
            thickness=width,
            size=theme.interval_cap_size,
            rule=alt.MarkConfig(
                description=description,
                opacity=theme.interval_opacity,
                strokeWidth=width,
            ),
            ticks=alt.MarkConfig(opacity=theme.interval_opacity),
        )
    return chart.mark_rule(
        clip=clip or alt.Undefined,
        color=theme.interval_color,
        opacity=theme.interval_opacity,
        strokeWidth=width,
        description=description,
    )


def pareto_front_layer(
    data: LayerData,
    *,
    x: alt.X,
    y: alt.Y,
    connect: bool = True,
    subset: bool = False,
    clip: bool = False,
    theme: Theme = DEFAULT_THEME,
) -> alt.Chart:
    """Draw preselected Pareto concepts; does not calculate dominance.

    Args:
        data: Rows of already-selected Pareto concepts.
        x: Horizontal quantitative encoding.
        y: Vertical quantitative encoding.
        connect: Connect points by x for a true two-metric front. Use
            `False` for projections of higher-dimensional fronts. Segments
            are guides, not feasible interpolations.
        subset: Use accent styling to distinguish a selected subset's front.
        clip: Clip front points and lines at the plot boundary.
        theme: Color, stroke width, and symbol size for the frontier.

    Returns:
        A line-and-point front or a point-only overlay.
    """
    chart = alt.Chart(data).encode(x=x, y=y)
    width = 2 * theme.stroke_width_scale
    color = theme.highlight_color if subset else theme.pareto_color
    if connect:
        return chart.mark_line(
            clip=clip or alt.Undefined,
            color=color,
            strokeWidth=width,
            strokeDash=[6, 4] if subset else alt.Undefined,
            point=alt.OverlayMarkDef(
                size=30 * theme.point_size_scale, clip=clip or alt.Undefined
            ),
            description="Subset Pareto front"
            if subset
            else "Two-metric Pareto front",
        )
    return chart.mark_point(
        clip=clip or alt.Undefined,
        color=color,
        size=160 * theme.point_size_scale,
        filled=False,
        strokeWidth=width,
        description="Subset Pareto concepts" if subset else "Pareto concepts",
    )
