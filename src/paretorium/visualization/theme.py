"""Shared visual styling for the visualization components."""

from dataclasses import dataclass
from typing import Literal

from ..parameters import finite_number


@dataclass(frozen=True)
class Theme:
    """Translate visual roles into mark styling without changing chart data.

    Args:
        point_color: Default point color, also used for eligible concepts.
        pareto_color: Color for a Pareto front and its member points.
        ineligible_color: Color for concepts below a feasibility threshold.
        interval_color: Color for uncertainty bars and their caps.
        palette: Ordered colors for categorical series. The chart, not the
            theme, chooses the field that defines those series.
        stroke_width_scale: Positive multiplier for line widths and tick
            thicknesses, including uncertainty bars.
        point_size_scale: Positive multiplier for symbol areas.
        interval_style: Plain lines or lines with a cap at each endpoint
            (the default). Does not decide whether the chart shows intervals.
        interval_opacity: Opacity of interval marks, between zero and one.
        interval_cap_size: Length of an interval cap in chart pixels, when
            caps are enabled. Thickness uses the stroke width multiplier.
        limit_color: Color of metric boundaries and no-go regions.
        limit_opacity: Fill opacity for no-go regions, between zero and one.
        reference_color: Color of reference markers and labels.
        ideal_color: Color of the ideal-direction marker.
        highlight_color: Accent color for highlighted subset fronts and DAG connections.
        sample_opacity: Opacity of individual sample points, between zero and one.
        metric_color_scheme: Named Vega color scheme for quantitative color.
        design_label_color: Text color for visible design IDs.
        interval_stroke_width: Base width in pixels of interval lines and
            thickness of caps, before applying `stroke_width_scale`.
    """

    point_color: str = "#0369a1"
    pareto_color: str = "#92400e"
    ineligible_color: str = "#64748b"
    interval_color: str = "#1e293b"
    palette: tuple[str, ...] = (
        "#4c78a8",
        "#f58518",
        "#e45756",
        "#72b7b2",
        "#54a24b",
        "#eeca3b",
        "#b279a2",
        "#ff9da6",
        "#9d755d",
        "#bab0ac",
    )
    stroke_width_scale: float = 1.0
    point_size_scale: float = 1.0
    interval_style: Literal["plain", "capped"] = "capped"
    interval_opacity: float = 0.7
    interval_cap_size: float = 6.0
    limit_color: str = "#b91c1c"
    limit_opacity: float = 0.1
    reference_color: str = "#6d28d9"
    ideal_color: str = "#a16207"
    highlight_color: str = "#0f766e"
    sample_opacity: float = 0.48
    metric_color_scheme: str = "viridis"
    design_label_color: str = "#1e293b"
    interval_stroke_width: float = 1.0

    def __post_init__(self) -> None:
        object.__setattr__(self, "palette", tuple(self.palette))
        if not self.palette or any(
            not isinstance(color, str) or not color.strip()
            for color in (
                *self.palette,
                self.point_color,
                self.pareto_color,
                self.ineligible_color,
                self.interval_color,
                self.limit_color,
                self.reference_color,
                self.ideal_color,
                self.highlight_color,
                self.design_label_color,
            )
        ):
            raise ValueError("Theme needs nonempty color strings and palette")
        if (
            not isinstance(self.metric_color_scheme, str)
            or not self.metric_color_scheme.strip()
        ):
            raise ValueError("Theme needs a named metric color scheme")
        for name in (
            "stroke_width_scale",
            "point_size_scale",
            "interval_cap_size",
            "interval_stroke_width",
        ):
            if finite_number(getattr(self, name), name) <= 0:
                raise ValueError(f"{name} must be positive")
        if self.interval_style not in ("plain", "capped"):
            raise ValueError("interval_style must be 'plain' or 'capped'")
        for name in ("interval_opacity", "limit_opacity", "sample_opacity"):
            if not 0 <= finite_number(getattr(self, name), name) <= 1:
                raise ValueError(f"{name} must be in [0, 1]")


DEFAULT_THEME = Theme()
"""The default mark styling used by built-in layers and views."""
