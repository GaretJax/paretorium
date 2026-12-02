"""Scenario-local variance analysis of architectural decisions."""

from collections import defaultdict
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from itertools import combinations
from math import fsum, isfinite, sqrt
from typing import Literal

from .concepts import Concept
from .models import Metric
from .parameters import finite_number
from .study import EvaluationResult

type Weighting = Literal["concept", "sample"]


@dataclass(frozen=True)
class OptionImportance:
    """Outcome statistics for one option within its decision.

    Args:
        option: Observed option ID.
        concepts: Number of distinct designs using this option.
        samples: Number of evaluations of those designs.
        share: Probability of the option under the selected weighting.
        mean: Conditional mean, in the metric's units.
        variance: Conditional population variance, in squared metric units.
        standardized_mean: Mean shift in overall outcome standard deviations.
            None when overall variance is zero.
        variance_ratio: Conditional variance divided by overall variance,
            or None when overall variance is zero.
        importance_contribution: Share times squared mean shift, divided by
            overall variance. Contributions sum to the decision's importance.
            None when overall variance is zero.
    """

    option: str
    concepts: int
    samples: int
    share: float
    mean: float
    variance: float
    standardized_mean: float | None
    variance_ratio: float | None
    importance_contribution: float | None


@dataclass(frozen=True)
class DecisionImportance:
    """First-order association between a decision and an outcome.

    Args:
        decision: Decision ID.
        explained_variance: Variance of the option-conditional means.
        importance: Explained variance divided by total outcome variance,
            or None for a constant outcome.
        options: Observed options in option-ID order.
    """

    decision: str
    explained_variance: float
    importance: float | None
    options: tuple[OptionImportance, ...]


@dataclass(frozen=True)
class PairImportance:
    """Joint association and second-order remainder for two decisions.

    Args:
        decision_a: First decision ID.
        decision_b: Second decision ID.
        observed_pairs: Number of option pairs represented in the data.
        possible_pairs: Product of the two observed option counts, including
            pairings not present in the data.
        explained_variance: Variance of the option-pair-conditional means.
        joint_importance: Explained variance divided by total outcome variance,
            or None for a constant outcome.
        second_order_importance: Joint importance minus the two first-order
            importances. Signed; may be negative for dependent decisions.
            None for a constant outcome.
    """

    decision_a: str
    decision_b: str
    observed_pairs: int
    possible_pairs: int
    explained_variance: float
    joint_importance: float | None
    second_order_importance: float | None


@dataclass(frozen=True)
class ArchitecturalImportance:
    """Variance-based decision statistics for one scenario and metric.

    Args:
        scenario_id: Operating scenario analyzed.
        metric: Definition of the outcome measured, including its units.
        weighting: Whether designs or individual evaluations have equal weight.
        concepts: Number of evaluated designs represented.
        samples: Number of evaluations represented.
        mean: Overall outcome mean in metric units.
        variance: Overall population variance in squared metric units.
        decisions: First-order results in decision-ID order.
        pairs: Second-order results in decision-pair ID order.
    """

    scenario_id: str
    metric: Metric
    weighting: Weighting
    concepts: int
    samples: int
    mean: float
    variance: float
    decisions: tuple[DecisionImportance, ...]
    pairs: tuple[PairImportance, ...]


@dataclass
class _Moments:
    count: int = 0
    mean: float = 0.0
    m2: float = 0.0

    def add(self, value: float) -> None:
        self.count += 1
        delta = value - self.mean
        self.mean += delta / self.count
        self.m2 += delta * (value - self.mean)


@dataclass
class _Design:
    concept: Concept
    moments: _Moments = field(default_factory=_Moments)


@dataclass(frozen=True)
class _Group:
    weight: int
    concepts: int
    samples: int
    mean: float
    variance: float

    @classmethod
    def mix(cls, designs: list[_Design], weighting: Weighting) -> "_Group":
        counts = [d.moments.count for d in designs]
        weights = [1] * len(counts) if weighting == "concept" else counts
        weight = sum(weights)
        shares = [w / weight for w in weights]
        center = designs[0].moments.mean
        # Work relative to an observed mean to retain small differences
        # even when metric values have a large common offset.
        offsets = [d.moments.mean - center for d in designs]
        shift = fsum(p * dx for p, dx in zip(shares, offsets, strict=True))
        variance = fsum(
            p * (d.moments.m2 / n + (dx - shift) ** 2)
            for p, dx, d, n in zip(
                shares, offsets, designs, counts, strict=True
            )
        )
        return cls(weight, len(designs), sum(counts), center + shift, variance)


def architectural_importance(
    evaluations: Iterable[EvaluationResult],
    *,
    scenario: str,
    metric: Metric,
    weighting: Weighting = "concept",
) -> ArchitecturalImportance:
    """Measure how much outcome variance is associated with architectural choices.

    Args:
        evaluations: Evaluations from one design space. Only the selected
            scenario is used. Limit failures are included, not filtered out.
        scenario: Scenario ID to analyze.
        metric: Outcome metric; it need not be an objective.
        weighting: `"concept"` (default) weights each observed design equally,
            then each sample within it equally. `"sample"` weights each
            evaluation equally, giving designs with more draws more weight.

    Returns:
        First-order option statistics and pairwise second-order remainders,
        normalized by the total population variance under the chosen weighting.
        Normalized values are None when the metric is constant.

    Raises:
        ValueError: There are no evaluations for the scenario, a selected
            record has a missing or nonfinite metric, decision sets differ,
            the weighting is unknown, or the variance cannot be represented.

    With screened or uneven designs, decisions can be dependent. These are
    descriptive associations, not an additive or causal variance decomposition.
    A negative pair remainder can indicate overlapping decision effects.
    """
    if weighting not in ("concept", "sample"):
        raise ValueError(f"Unknown architecture weighting: {weighting!r}")
    try:
        designs, decisions, origin = _design_moments(
            evaluations, scenario, metric.id
        )
        overall = _Group.mix(designs, weighting)
        mean = origin + overall.mean
        if not isfinite(mean) or not isfinite(overall.variance):
            raise ValueError("Outcome mean or variance is not finite")
        first = {
            decision: _first_order(
                decision, designs, overall, weighting, origin
            )
            for decision in decisions
        }
        pairs = tuple(_second_order(designs, first, overall, weighting))
    except OverflowError as exc:
        raise ValueError("Outcome variance is too large to represent") from exc
    return ArchitecturalImportance(
        scenario,
        metric,
        weighting,
        overall.concepts,
        overall.samples,
        mean,
        overall.variance,
        tuple(first.values()),
        pairs,
    )


def _design_moments(
    evaluations: Iterable[EvaluationResult], scenario: str, metric_id: str
) -> tuple[list[_Design], tuple[str, ...], float]:
    designs: dict[str, _Design] = {}
    decisions: tuple[str, ...] | None = None
    origin: float | None = None
    for record in evaluations:
        if record.scenario_id != scenario:
            continue
        concept = record.concept
        key = concept.id
        design = designs.get(key)
        if design is None:
            keys = tuple(sorted(concept.choices))
            if decisions is not None and decisions != keys:
                raise ValueError(
                    f"Inconsistent decision sets in scenario {scenario!r}"
                )
            decisions = keys
            design = designs[key] = _Design(concept)
        try:
            value = record.metrics[metric_id]
        except KeyError as exc:
            raise ValueError(
                f"Missing metric {metric_id!r} in {scenario}/{key}"
            ) from exc
        number = finite_number(value, metric_id)
        if origin is None:
            origin = number
        design.moments.add(number - origin)
    if decisions is None or origin is None:
        raise ValueError(f"No evaluations for scenario {scenario!r}")
    return list(designs.values()), decisions, origin


def _first_order(
    decision: str,
    designs: list[_Design],
    overall: _Group,
    weighting: Weighting,
    origin: float,
) -> DecisionImportance:
    partitions: dict[str, list[_Design]] = defaultdict(list)
    for design in designs:
        partitions[design.concept[decision]].append(design)
    options = []
    contributions = []
    for option, members in sorted(partitions.items()):
        group = _Group.mix(members, weighting)
        share = group.weight / overall.weight
        difference = group.mean - overall.mean
        contribution = share * difference**2
        contributions.append(contribution)
        options.append(
            OptionImportance(
                option,
                group.concepts,
                group.samples,
                share,
                origin + group.mean,
                group.variance,
                difference / sqrt(overall.variance)
                if overall.variance
                else None,
                _ratio(group.variance, overall.variance),
                _ratio(contribution, overall.variance),
            )
        )
    explained = fsum(contributions)
    return DecisionImportance(
        decision,
        explained,
        _ratio(explained, overall.variance),
        tuple(options),
    )


def _second_order(
    designs: list[_Design],
    first: dict[str, DecisionImportance],
    overall: _Group,
    weighting: Weighting,
) -> Iterator[PairImportance]:
    for a, b in combinations(first, 2):
        partitions: dict[tuple[str, str], list[_Design]] = defaultdict(list)
        for design in designs:
            partitions[design.concept[a], design.concept[b]].append(design)
        groups = (
            _Group.mix(members, weighting) for members in partitions.values()
        )
        explained = fsum(
            group.weight / overall.weight * (group.mean - overall.mean) ** 2
            for group in groups
        )
        remainder = fsum(
            (
                explained,
                -first[a].explained_variance,
                -first[b].explained_variance,
            )
        )
        yield PairImportance(
            a,
            b,
            len(partitions),
            len(first[a].options) * len(first[b].options),
            explained,
            _ratio(explained, overall.variance),
            _ratio(remainder, overall.variance),
        )


def _ratio(numerator: float, denominator: float) -> float | None:
    return numerator / denominator if denominator else None
