"""Present precomputed architectural importance as report tables."""

from ..importance import ArchitecturalImportance
from .report import Section
from .tables import Column, Table


def architectural_importance_section(
    result: ArchitecturalImportance,
) -> Section:
    """Build first-order, per-option, and decision-pair tables for one analysis.

    Args:
        result: One scenario/metric result from `paretorium.architectural_importance`.
            The tables use its selected weighting and preserve signed remainders.

    Returns:
        A section reusable in an interactive HTML or static PDF report.
    """
    metric = result.metric
    units = "" if metric.units == "1" else metric.units
    variance_units = f"({units})²" if units else ""
    decisions = sorted(result.decisions, key=lambda d: -(d.importance or 0))
    pairs = sorted(
        result.pairs, key=lambda p: -(p.second_order_importance or 0)
    )
    weighting = (
        "Every observed design has equal weight."
        if result.weighting == "concept"
        else "Every evaluation has equal weight."
    )
    description = (
        f"{metric.name or metric.id} in {result.scenario_id}: "
        f"{result.concepts} designs, {result.samples} evaluations. {weighting} "
        "Limit failures are included. These are associations in the evaluated "
        "design space, not causal effects."
    )
    if result.variance == 0:
        description += (
            " The outcome is constant; normalized values are undefined."
        )
    return Section(
        "Architectural importance",
        (
            Table(
                (
                    Column("decision", "Decision"),
                    Column(
                        "variance", "Explained variance", variance_units, ".4g"
                    ),
                    Column("importance", "Importance", format_spec=".1%"),
                ),
                tuple(
                    {
                        "decision": d.decision,
                        "variance": d.explained_variance,
                        "importance": d.importance,
                    }
                    for d in decisions
                ),
                caption="First order: fraction of outcome variance explained by option means.",
            ),
            Table(
                (
                    Column("decision", "Decision"),
                    Column("option", "Option"),
                    Column("concepts", "Designs"),
                    Column("share", "Weight", format_spec=".1%"),
                    Column("mean", "Mean", units, ".4g"),
                    Column("variance", "Variance", variance_units, ".4g"),
                    Column("contribution", "Contribution", format_spec=".1%"),
                ),
                tuple(
                    {
                        "decision": d.decision,
                        "option": o.option,
                        "concepts": o.concepts,
                        "share": o.share,
                        "mean": o.mean,
                        "variance": o.variance,
                        "contribution": o.importance_contribution,
                    }
                    for d in decisions
                    for o in d.options
                ),
                caption="Per option: contributions add up to the first-order importance within each decision.",
            ),
            Table(
                (
                    Column("a", "Decision A"),
                    Column("b", "Decision B"),
                    Column("observed", "Observed pairs"),
                    Column("possible", "Possible pairs"),
                    Column("joint", "Joint", format_spec=".1%"),
                    Column("second_order", "Second order", format_spec=".1%"),
                ),
                tuple(
                    {
                        "a": p.decision_a,
                        "b": p.decision_b,
                        "observed": p.observed_pairs,
                        "possible": p.possible_pairs,
                        "joint": p.joint_importance,
                        "second_order": p.second_order_importance,
                    }
                    for p in pairs
                ),
                caption="Decision pairs: joint importance minus both first-order importances. "
                "A negative remainder can indicate overlapping effects.",
            ),
        ),
        introduction=description,
    )
