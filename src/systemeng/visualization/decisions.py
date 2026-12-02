"""Semantic options for coloring and highlighting a tradespace."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from types import MappingProxyType

import altair as alt

from ..analysis import ConceptSummary
from .layers import plot_dots
from .tables import Cell
from .theme import Theme


@dataclass(frozen=True)
class DecisionColor:
    """Color concept points by a decision or by a pair of decisions.

    Args:
        by: Decision ID, or two decision IDs to color by their option pairs.
        interactive: With a single decision, add a browser dropdown to switch
            among decisions. Static output uses `by`. Not used with pairs.
        highlight: Optional decision-to-option selector. Every entry must
            match. Other concepts remain visible but dimmed. The view also
            shows the Pareto front within the matching subset.
    """

    by: str | tuple[str, str]
    interactive: bool = False
    highlight: Mapping[str, str] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not isinstance(self.by, str):
            if len(self.by) != 2 or self.by[0] == self.by[1]:
                raise ValueError(
                    "A decision pair needs two distinct decisions"
                )
            if self.interactive:
                raise ValueError(
                    "The dropdown requires a single default decision"
                )
            object.__setattr__(self, "by", tuple(self.by))
        object.__setattr__(
            self, "highlight", MappingProxyType(dict(self.highlight))
        )


def _decision_names(summaries: Sequence[ConceptSummary]) -> list[str]:
    if not summaries:
        return []
    names = set(summaries[0].concept.choices)
    for summary in summaries[1:]:
        names.intersection_update(summary.concept.choices)
    return sorted(names)


def _decision_dots(
    grouping: DecisionColor,
    summaries: Sequence[ConceptSummary],
    rows: list[dict[str, Cell]],
    *,
    x: alt.X,
    y: alt.Y,
    tooltip: Sequence[alt.Tooltip],
    size: alt.Size | None,
    clip: bool,
    theme: Theme,
) -> alt.Chart:
    names = _decision_names(summaries)
    keys = (grouping.by,) if isinstance(grouping.by, str) else grouping.by
    unknown = (set(keys) | set(grouping.highlight)) - set(names)
    if unknown:
        raise ValueError(f"Unknown tradespace decisions: {sorted(unknown)}")
    by_id = {summary.concept.id: summary.concept for summary in summaries}
    grouped = []
    for row in rows:
        concept = by_id[str(row["concept"])]
        grouped.append(
            {
                **row,
                "decision_group": " / ".join(
                    f"{key}={concept[key]}" for key in keys
                ),
                "decision_options": {
                    key: f"{key}={concept[key]}" for key in names
                }
                if grouping.interactive
                else {},
                "highlighted": concept.matches(grouping.highlight),
            }
        )
    chart = plot_dots(
        alt.InlineData(values=grouped),
        x=x,
        y=y,
        tooltip=(*tooltip, alt.Tooltip("decision_group:N", title="Option")),
        size=size,
        clip=clip,
        color=alt.Color(
            "decision_group:N",
            title="Option",
            scale=alt.Scale(range=list(theme.palette)),
        ),
        theme=theme,
    )
    if grouping.interactive:
        selector = alt.param(
            name="color_decision",
            value=keys[0],
            bind=alt.binding_select(options=names, name="Color by: "),
        )
        chart = chart.transform_calculate(
            decision_group="datum.decision_options[color_decision]"
        ).add_params(selector)
    if grouping.highlight:
        chart = chart.encode(
            opacity=alt.condition(
                alt.datum.highlighted, alt.value(1), alt.value(0.18)
            )
        )
    return chart
