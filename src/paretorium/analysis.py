"""Scenario-local uncertainty summaries and multiobjective comparison."""

from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from math import floor
from statistics import mean
from types import MappingProxyType
from typing import Literal

from .concepts import Concept
from .models import Metric
from .study import EvaluationResult

type Statistic = Literal["mean", "p05", "p50", "p95"]


@dataclass(frozen=True)
class MetricSummary:
    """Statistics and limit failures for one metric.

    Args:
        mean: Arithmetic mean.
        p05: Interpolated fifth percentile.
        p50: Interpolated median.
        p95: Interpolated 95th percentile.
        violation_count: Number of samples outside this metric's limits.
            Zero means no violations; `None` means counts were not supplied.
    """

    mean: float
    p05: float
    p50: float
    p95: float
    violation_count: int | None = None

    def value(self, statistic: Statistic) -> float:
        match statistic:
            case "mean":
                return self.mean
            case "p05":
                return self.p05
            case "p50":
                return self.p50
            case "p95":
                return self.p95
            case _:
                raise ValueError(f"Unknown summary statistic: {statistic}")


@dataclass(frozen=True)
class ConceptSummary:
    """Sample count, joint feasibility rate, and metric summaries for one concept in one scenario.

    Args:
        concept: Architecture summarized.
        scenario_id: Operating scenario ID.
        samples: Number of evaluations included.
        feasibility_rate: Fraction of samples meeting all metric limits.
        metrics: Summary statistics keyed by metric ID.
    """

    concept: Concept
    scenario_id: str
    samples: int
    feasibility_rate: float
    metrics: Mapping[str, MetricSummary]


def _quantile(values: list[float], fraction: float) -> float:
    index = fraction * (len(values) - 1)
    lo = floor(index)
    f = index - lo
    return values[lo] * (1 - f) + values[min(lo + 1, len(values) - 1)] * f


def summarize(
    evaluations: Iterable[EvaluationResult],
) -> tuple[ConceptSummary, ...]:
    groups: dict[tuple[str, str], list[EvaluationResult]] = defaultdict(list)
    for record in evaluations:
        groups[(record.scenario_id, record.concept.id)].append(record)
    summaries = []
    for (scenario, _), records in groups.items():
        stats = {}
        metric_ids = records[0].metrics.keys()
        if any(record.metrics.keys() != metric_ids for record in records):
            raise ValueError(
                f"Inconsistent metric sets for {scenario}/{records[0].concept.id}"
            )
        violations = Counter(
            key for record in records for key in set(record.violations)
        )
        for metric_id in metric_ids:
            values = sorted(r.metrics[metric_id] for r in records)
            stats[metric_id] = MetricSummary(
                mean(values),
                _quantile(values, 0.05),
                _quantile(values, 0.50),
                _quantile(values, 0.95),
                violations[metric_id],
            )
        summaries.append(
            ConceptSummary(
                records[0].concept,
                scenario,
                len(records),
                sum(r.feasible for r in records) / len(records),
                MappingProxyType(stats),
            )
        )
    return tuple(summaries)


def pareto_front(
    summaries: Iterable[ConceptSummary],
    metrics: Iterable[Metric],
    *,
    scenario: str,
    statistic: Statistic = "mean",
    min_feasibility: float = 1.0,
) -> tuple[ConceptSummary, ...]:
    """Non-dominated alternatives in one scenario, retaining exact ties."""
    if not 0 <= min_feasibility <= 1:
        raise ValueError("min_feasibility must be in [0, 1]")
    objectives = [m for m in metrics if m.objective is not None]
    if not objectives:
        return ()
    eligible = [
        row
        for row in summaries
        if row.scenario_id == scenario
        and row.feasibility_rate >= min_feasibility
    ]
    points = [
        tuple(
            row.metrics[m.id].value(statistic)
            * (1 if m.objective == "min" else -1)
            for m in objectives
        )
        for row in eligible
    ]

    def dominates(a: tuple[float, ...], b: tuple[float, ...]) -> bool:
        pairs = tuple(zip(a, b, strict=True))
        return all(x <= y for x, y in pairs) and any(x < y for x, y in pairs)

    return tuple(
        row
        for row, point in zip(eligible, points, strict=True)
        if not any(dominates(other, point) for other in points)
    )
