"""Visualize declared uncertainty assumptions without sampling a study."""

from collections.abc import Iterable
from math import exp, isfinite, lgamma, log, log1p, pi, sqrt
from typing import Literal

import altair as alt

from ..parameters import (
    Beta,
    Discrete,
    Lognormal,
    Parameter,
    ParameterValue,
    Triangular,
    Uniform,
)
from ..study import Scenario, Study
from .report import Figure, Section
from .theme import DEFAULT_THEME, Theme

type _Kind = Literal["density", "mass", "fixed"]


def parameter_distribution(
    parameter: Parameter,
    *,
    scenarios: Iterable[Scenario] = (),
    theme: Theme = DEFAULT_THEME,
) -> Figure:
    """Show a parameter's base assumption, option cases, and scenario overrides.

    Args:
        parameter: Declared numeric input. Supports fixed values, Uniform,
            Triangular, Beta, Lognormal, and Discrete distributions.
        scenarios: Scenarios whose explicit overrides should be shown.
            A scenario that inherits the default is not duplicated.
        theme: Palette and mark styling for the assumption panels.

    Returns:
        A figure with separate panels for density, probability mass, and
        fixed values when these coexist. The value scale is shared.

    Raises:
        ValueError: An assumption uses an unsupported distribution type.
    """
    assumptions = [("Base", parameter.distribution, parameter.source)]
    for case in parameter.cases:
        selector = ", ".join(f"{k}={v}" for k, v in sorted(case.when.items()))
        assumptions.append((f"Option: {selector}", case.value, case.source))
    for scenario in scenarios:
        if parameter.id in scenario.overrides:
            assumptions.append(
                (
                    f"Scenario: {scenario.id}",
                    scenario.overrides[parameter.id],
                    scenario.source,
                )
            )

    panels: dict[_Kind, list[dict[str, str | float]]] = {
        "density": [],
        "mass": [],
        "fixed": [],
    }
    notes = []
    for name, value, source in assumptions:
        try:
            kind, coordinates = _coordinates(value)
            if not all(isfinite(x) and isfinite(y) for x, y in coordinates):
                raise ValueError(
                    "Distribution produced nonfinite plot coordinates"
                )
        except (ValueError, OverflowError) as exc:
            raise ValueError(
                f"Parameter {parameter.id!r}, {name}: {exc}"
            ) from exc
        if note := _density_note(value, kind):
            notes.append(f"{name}: {note}")
        panels[kind].extend(
            {"assumption": name, "value": x, "ordinate": y, "source": source}
            for x, y in coordinates
        )

    label = parameter.name or parameter.id
    value_label = f"{label} ({parameter.units})"
    x_axis = alt.X("value:Q", title=value_label, scale=alt.Scale(zero=False))
    tooltip = [
        alt.Tooltip("assumption:N", title="Assumption"),
        alt.Tooltip("value:Q", title=value_label, format=".5g"),
        alt.Tooltip("source:N", title="Source"),
    ]
    charts: list[alt.Chart] = []
    for kind, rows in panels.items():
        if not rows:
            continue
        names = list(dict.fromkeys(str(row["assumption"]) for row in rows))
        max_height = 145 if kind != "fixed" else max(65, len(names) * 25)
        chart = alt.Chart(
            alt.InlineData(values=rows), width=390, height=max_height
        )
        if kind == "fixed":
            charts.append(
                chart.mark_tick(
                    color=theme.point_color,
                    orient="vertical",
                    thickness=3 * theme.stroke_width_scale,
                    size=16,
                ).encode(
                    x=x_axis,
                    y=alt.Y("assumption:N", title="Fixed values", sort=names),
                    tooltip=tooltip,
                )
            )
            continue
        y_label = (
            "Probability mass"
            if kind == "mass"
            else f"Density (per {parameter.units})"
            if parameter.units != "1"
            else "Density"
        )
        chart = chart.encode(
            x=x_axis,
            y=alt.Y("ordinate:Q", title=y_label, scale=alt.Scale(zero=True)),
            color=alt.Color(
                "assumption:N",
                title="Assumption",
                sort=names,
                scale=alt.Scale(range=list(theme.palette)),
            ),
            tooltip=[
                *tooltip,
                alt.Tooltip("ordinate:Q", title=y_label, format=".4g"),
            ],
        )
        charts.append(
            chart.mark_line(
                strokeWidth=2 * theme.stroke_width_scale,
                point=alt.OverlayMarkDef(size=30 * theme.point_size_scale)
                if len(rows) <= 12
                else False,
            )
            if kind == "density"
            else chart.mark_circle(size=85 * theme.point_size_scale)
        )

    common_title = alt.Title(label, subtitle="Declared assumptions")
    composed = (
        charts[0].properties(title=common_title)
        if len(charts) == 1
        else alt.vconcat(*charts, title=common_title).resolve_scale(
            x="shared", y="independent", color="independent"
        )
    )
    sources = "; ".join(
        f"{name} — {source}" for name, _, source in assumptions if source
    )
    if sources:
        notes.insert(0, f"Sources: {sources.rstrip('.')}.")
    return Figure(composed, " ".join(notes))


def parameter_atlas(
    study: Study,
    *,
    title: str = "Parameter atlas",
    theme: Theme = DEFAULT_THEME,
) -> Section:
    """Generate a section containing one assumption figure per parameter.

    Args:
        study: Study supplying parameter declarations and scenario overrides.
            The atlas does not evaluate concepts or call a sampler.
        title: Heading for the generated section.
        theme: Mark styling shared by all figures in the atlas.

    Returns:
        Figures in study parameter order.
    """
    return Section(
        title,
        tuple(
            parameter_distribution(p, scenarios=study.scenarios, theme=theme)
            for p in study.parameters
        ),
        introduction=(
            "These charts show declared inputs, not realized draws. "
            "A matching option case replaces the base assumption; "
            "an explicit scenario override takes precedence over both."
        ),
    )


def _coordinates(
    value: ParameterValue,
) -> tuple[_Kind, list[tuple[float, float]]]:
    if isinstance(value, (int, float)):
        return "fixed", [(value, 0)]
    if isinstance(value, Uniform):
        density = 1 / (value.high - value.low)
        return "density", [(value.low, density), (value.high, density)]
    if isinstance(value, Triangular):
        peak = 2 / (value.high - value.low)
        return "density", [
            (x, peak if x == value.mode else 0)
            for x in sorted({value.low, value.mode, value.high})
        ]
    if isinstance(value, Beta):
        return "density", _beta_coordinates(value)
    if isinstance(value, Lognormal):
        variance = log1p(value.cv**2)
        if variance == 0:
            return "fixed", [(value.mean, 0)]
        return "density", _lognormal_coordinates(value, variance)
    if isinstance(value, Discrete):
        mass: dict[float, float] = {}
        for x, probability in zip(
            value.values, value.probabilities, strict=True
        ):
            mass[x] = mass.get(x, 0) + probability
        return "mass", sorted(mass.items())
    raise ValueError(f"No assumption plot for {type(value).__name__}")


def _density_note(value: ParameterValue, kind: _Kind) -> str:
    if isinstance(value, Beta):
        note = f"Scaled beta (alpha={value.alpha:g}, beta={value.beta:g})."
        if min(value.alpha, value.beta) < 1:
            note += " Infinite endpoint densities are not plotted."
        return note
    if isinstance(value, Lognormal) and kind == "density":
        return (
            f"Lognormal (mean={value.mean:g}, CV={value.cv:g}). "
            "Curve shows ±4 standard deviations in log space."
        )
    return ""


def _beta_coordinates(value: Beta) -> list[tuple[float, float]]:
    a, b = value.alpha, value.beta
    span = value.high - value.low
    log_normalizer = lgamma(a + b) - lgamma(a) - lgamma(b) - log(span)
    positions = {i / 100 for i in range(1, 100)}
    if a > 1 and b > 1:
        mode = (a - 1) / ((a - 1) + (b - 1))
        if 0 < mode < 1:
            positions.add(mode)
    rows = [
        (
            value.low + span * t,
            exp(log_normalizer + (a - 1) * log(t) + (b - 1) * log1p(-t)),
        )
        for t in sorted(positions)
    ]
    # The limit at each end is zero or finite unless that shape is below 1.
    if a >= 1:
        rows.insert(0, (value.low, b / span if a == 1 else 0))
    if b >= 1:
        rows.append((value.high, a / span if b == 1 else 0))
    return rows


def _lognormal_coordinates(
    value: Lognormal,
    variance: float,
) -> list[tuple[float, float]]:
    mu, sigma = log(value.mean) - variance / 2, sqrt(variance)
    log_normalizer = log(sigma) + 0.5 * log(2 * pi)
    # Grid in log space: same finite tail coverage regardless of mean or CV.
    rows = []
    for i in range(-80, 81):
        z = i / 20
        log_x = mu + sigma * z
        rows.append((exp(log_x), exp(-0.5 * z**2 - log_x - log_normalizer)))
    return rows
