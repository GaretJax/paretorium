"""Numeric parameters and explicit, reproducible uncertainty inputs."""

from collections.abc import Mapping
from dataclasses import dataclass
from math import isclose, isfinite, log, log1p, sqrt
from random import Random
from types import MappingProxyType
from typing import Protocol

from .concepts import Concept, require_id


def finite_number(value: object, label: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{label} must be a finite number, got {value!r}")
    try:
        finite = isfinite(value)
    except OverflowError:
        finite = False
    if not finite:
        raise ValueError(f"{label} must be a finite number, got {value!r}")
    return value


def require_units(units: str) -> None:
    if not isinstance(units, str) or not units.strip():
        raise ValueError(
            "Units must be nonempty; use '1' for dimensionless values"
        )


class Distribution(Protocol):
    """Protocol for sampling a finite number using the supplied random generator."""

    def sample(self, rng: Random) -> float: ...


type ParameterValue = float | Distribution


def validate_value(value: ParameterValue, label: str) -> None:
    if not callable(getattr(value, "sample", None)):
        finite_number(value, label)


@dataclass(frozen=True)
class Uniform:
    """Uniform distribution over finite bounds with `low < high`.

        Args:
            low: Lower bound.
            high: Upper bound, strictly above the lower bound.
    """

    low: float
    high: float

    def __post_init__(self) -> None:
        _bounded(self.low, self.high)

    def sample(self, rng: Random) -> float:
        return rng.uniform(self.low, self.high)


@dataclass(frozen=True)
class Triangular:
    """Bounded distribution with a specified mode between its bounds.

        Args:
            low: Lower bound.
            mode: Most likely value, within the bounds inclusive.
            high: Upper bound, strictly above the lower bound.
    """

    low: float
    mode: float
    high: float

    def __post_init__(self) -> None:
        _bounded(self.low, self.high)
        if not self.low <= finite_number(self.mode, "mode") <= self.high:
            raise ValueError("Triangular mode must lie inside the bounds")

    def sample(self, rng: Random) -> float:
        return rng.triangular(self.low, self.high, self.mode)


@dataclass(frozen=True)
class Lognormal:
    """Lognormal parameterized by arithmetic mean and coefficient of variation.

        Args:
            mean: Positive arithmetic mean, not the log-space mean.
            cv: Nonnegative coefficient of variation (standard deviation
                divided by mean).
    """

    mean: float
    cv: float

    def __post_init__(self) -> None:
        if (
            finite_number(self.mean, "mean") <= 0
            or finite_number(self.cv, "cv") < 0
        ):
            raise ValueError("Lognormal requires mean > 0 and cv >= 0")

    def sample(self, rng: Random) -> float:
        variance = log1p(self.cv**2)
        return rng.lognormvariate(
            log(self.mean) - variance / 2, sqrt(variance)
        )


@dataclass(frozen=True)
class Discrete:
    """Finite numeric outcomes with nonnegative probabilities summing to one.

        Args:
            values: Nonempty finite numeric outcomes.
            probabilities: Nonnegative probabilities corresponding to
                outcomes, summing to one.
    """

    values: tuple[float, ...]
    probabilities: tuple[float, ...]

    def __post_init__(self) -> None:
        object.__setattr__(self, "values", tuple(self.values))
        object.__setattr__(self, "probabilities", tuple(self.probabilities))
        if not self.values or len(self.values) != len(self.probabilities):
            raise ValueError("Discrete needs one probability per value")
        for value in self.values:
            finite_number(value, "discrete value")
        if any(
            finite_number(p, "probability") < 0 for p in self.probabilities
        ):
            raise ValueError("Discrete probabilities must be nonnegative")
        if not isclose(sum(self.probabilities), 1.0):
            raise ValueError("Discrete probabilities must sum to 1")

    def sample(self, rng: Random) -> float:
        return rng.choices(self.values, self.probabilities, k=1)[0]


@dataclass(frozen=True)
class Beta:
    """Beta distribution with positive shape parameters, scaled to the specified bounds.

        Args:
            alpha: Positive first shape parameter.
            beta: Positive second shape parameter.
            low: Lower bound of the scaled distribution.
            high: Upper bound, strictly above the lower bound.
    """

    alpha: float
    beta: float
    low: float = 0
    high: float = 1

    def __post_init__(self) -> None:
        _bounded(self.low, self.high)
        if (
            min(
                finite_number(self.alpha, "alpha"),
                finite_number(self.beta, "beta"),
            )
            <= 0
        ):
            raise ValueError("Beta shape parameters must be positive")

    def sample(self, rng: Random) -> float:
        return self.low + (self.high - self.low) * rng.betavariate(
            self.alpha, self.beta
        )


@dataclass(frozen=True)
class Binomial:
    """Number of successes in `n` trials with success probability `p`.

        Args:
            n: Nonnegative integer trial count.
            p: Probability of success in each trial, between zero and one
                inclusive.
    """

    n: int
    p: float

    def __post_init__(self) -> None:
        if (
            type(self.n) is not int
            or self.n < 0
            or not 0 <= finite_number(self.p, "p") <= 1
        ):
            raise ValueError("Binomial needs integer n >= 0 and 0 <= p <= 1")

    def sample(self, rng: Random) -> int:
        return rng.binomialvariate(self.n, self.p)


def _bounded(low: float, high: float) -> None:
    if not finite_number(low, "low") < finite_number(high, "high"):
        raise ValueError(
            "Distribution requires low < high; use a constant for equality"
        )


@dataclass(frozen=True)
class ParameterCase:
    """Replace a parameter for a matching architecture; units stay unchanged.

        Args:
            when: Nonempty decision-ID to option-ID selector.
            value: Constant or distribution in the original parameter's
                units.
            source: Optional provenance note for the replacement.
    """

    when: Mapping[str, str]
    value: ParameterValue
    source: str = ""

    def __post_init__(self) -> None:
        if not self.when:
            raise ValueError("Parameter case needs a non-empty selector")
        object.__setattr__(self, "when", MappingProxyType(dict(self.when)))
        validate_value(self.value, "parameter case")


@dataclass(frozen=True)
class Parameter:
    """A named, unit-bearing constant or distribution with optional concept-specific cases.

        Args:
            id: Unique parameter identifier.
            name: Display label.
            units: Unit string matching consumer ports.
            distribution: Base constant or sampling distribution.
            source: Optional provenance note.
            cases: Option-specific replacements. At most one may match a
                concept.
    """

    id: str
    name: str
    units: str
    distribution: ParameterValue
    source: str = ""
    cases: tuple[ParameterCase, ...] = ()

    def __post_init__(self) -> None:
        require_id(self.id)
        require_units(self.units)
        validate_value(self.distribution, self.id)
        object.__setattr__(self, "cases", tuple(self.cases))

    def for_concept(self, concept: Concept) -> ParameterValue:
        matching = [case for case in self.cases if concept.matches(case.when)]
        if len(matching) > 1:
            raise ValueError(
                f"Overlapping parameter cases for {self.id!r} in {concept.id}"
            )
        return matching[0].value if matching else self.distribution
