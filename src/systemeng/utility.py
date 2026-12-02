"""Reusable utility curves and aggregation for study authors."""

from bisect import bisect_right
from collections.abc import Iterable
from dataclasses import dataclass, field
from fractions import Fraction
from itertools import pairwise
from math import exp, fsum, isfinite, log
from operator import itemgetter

from .parameters import finite_number

type _Points = tuple[tuple[float, float], ...]


def weighted_geometric_mean(
    scores: Iterable[float], weights: Iterable[float]
) -> float:
    """Combine utility scores with a weighted geometric mean.

    Args:
        scores: Finite utility scores in [0, 1], one per weight. All scores
            are validated, even those with zero weight.
        weights: Finite, nonnegative relative weights. At least one must
            be positive. Weights are normalized internally to sum to one.

    Returns:
        A utility in [0, 1]. Any zero score with positive weight makes the
        result zero. A zero weight contributes nothing, even for a zero score.

    Raises:
        ValueError: The lengths differ, a score or weight is invalid, or
            there is no positive weight.
    """
    scores, weights = tuple(scores), tuple(weights)
    if len(scores) != len(weights):
        raise ValueError("Scores and weights must have the same length")
    active = []
    for i, (score, weight) in enumerate(zip(scores, weights, strict=True)):
        score = finite_number(score, f"Utility score at index {i}")
        weight = finite_number(weight, f"Weight at index {i}")
        if not 0 <= score <= 1:
            raise ValueError(f"Utility score at index {i} must be in [0, 1]")
        if weight < 0:
            raise ValueError(f"Weight at index {i} must be nonnegative")
        if weight > 0:
            active.append((score, weight))
    if not active:
        raise ValueError("At least one weight must be positive")
    lo = min(score for score, _ in active)
    if lo == 0:
        return 0.0
    # Avoid overflow in the weight sum and underflow in products of scores.
    largest = max(weight for _, weight in active)
    scaled = [(score, weight / largest) for score, weight in active]
    log_mean = fsum(weight * log(score) for score, weight in scaled) / fsum(
        weight for _, weight in scaled
    )
    hi = max(score for score, _ in active)
    return float(min(hi, max(lo, exp(log_mean))))


def _validated_points(points: _Points) -> _Points:
    anchors = tuple(
        (
            float(finite_number(value, "Utility anchor")),
            float(finite_number(score, "Utility score")),
        )
        for value, score in points
    )
    if len(anchors) < 2:
        raise ValueError("A piecewise utility needs at least two anchors")
    if any(a[0] >= b[0] for a, b in pairwise(anchors)):
        raise ValueError("Utility anchor values must be strictly increasing")
    if any(not 0 <= score <= 1 for _, score in anchors):
        raise ValueError("Utility scores must be in [0, 1]")
    return anchors


def _fraction(value: float, start: float, end: float) -> float:
    span = end - start
    # Finite anchors on opposite sides of zero can still overflow on subtraction.
    if not isfinite(span):
        return (value * 0.5 - start * 0.5) / (end * 0.5 - start * 0.5)
    return (value - start) / span


@dataclass(frozen=True)
class LinearUtility:
    """Score a value by linear interpolation between zero and one, clamped beyond the anchors.

    Args:
        zero_at: Finite metric value that scores 0.
        one_at: Distinct finite metric value that scores 1. May be lower than
            `zero_at` when smaller values are preferred.
    """

    zero_at: float
    one_at: float

    def __post_init__(self) -> None:
        zero = float(finite_number(self.zero_at, "Zero-utility anchor"))
        one = float(finite_number(self.one_at, "Full-utility anchor"))
        if zero == one:
            raise ValueError("Utility anchors must be distinct")
        object.__setattr__(self, "zero_at", zero)
        object.__setattr__(self, "one_at", one)

    def __call__(self, value: float) -> float:
        """Return the utility for a finite value in the anchors' units."""
        value = float(finite_number(value, "Utility input"))
        lo, hi = sorted((self.zero_at, self.one_at))
        value = min(hi, max(lo, value))
        return max(0.0, _fraction(value, self.zero_at, self.one_at))


@dataclass(frozen=True)
class PiecewiseLinearUtility:
    """Interpolate a utility curve and hold its endpoint scores outside the anchors.

    Args:
        points: At least two `(value, score)` pairs. Values are finite and
            strictly increasing in the metric's units. Scores are finite
            and in [0, 1]; they need not be monotonic or span that interval.
    """

    points: tuple[tuple[float, float], ...]

    def __post_init__(self) -> None:
        object.__setattr__(self, "points", _validated_points(self.points))

    def __call__(self, value: float) -> float:
        """Return the utility for a finite value in the anchors' units."""
        value = float(finite_number(value, "Utility input"))
        right = bisect_right(self.points, value, key=itemgetter(0))
        if right == 0:
            return self.points[0][1]
        if right == len(self.points):
            return self.points[-1][1]
        x0, u0 = self.points[right - 1]
        x1, u1 = self.points[right]
        return u0 + _fraction(value, x0, x1) * (u1 - u0)


@dataclass(frozen=True)
class PchipUtility:
    """Smooth utility interpolation with no overshoot between anchors.

    The piecewise cubic Hermite interpolant (PCHIP) preserves monotone
    segments, plateaus, and local extrema. The slope is continuous at
    interior anchors. Outside the anchors, hold the endpoint scores.
    With two anchors the interpolation is linear.

    Args:
        points: At least two `(value, score)` pairs. Values are finite and
            strictly increasing in the metric's units. Scores are finite
            and in [0, 1]; they need not be monotonic or span that interval.
    """

    points: tuple[tuple[float, float], ...]
    _controls: tuple[tuple[float, float], ...] = field(
        init=False, repr=False, compare=False
    )

    def __post_init__(self) -> None:
        points = _validated_points(self.points)
        object.__setattr__(self, "points", points)
        object.__setattr__(self, "_controls", _pchip_controls(points))

    def __call__(self, value: float) -> float:
        """Return the utility for a finite value in the anchors' units."""
        value = float(finite_number(value, "Utility input"))
        right = bisect_right(self.points, value, key=itemgetter(0))
        if right == 0:
            return self.points[0][1]
        if right == len(self.points):
            return self.points[-1][1]
        x0, u0 = self.points[right - 1]
        x1, u1 = self.points[right]
        t = _fraction(value, x0, x1)
        if len(self.points) == 2:
            return u0 + t * (u1 - u0)
        c0, c1 = self._controls[right - 1]
        s = 1 - t
        score = s**3 * u0 + 3 * s * s * t * c0 + 3 * s * t * t * c1 + t**3 * u1
        # Guard against round-off at flat segments and near either anchor.
        return min(max(u0, u1), max(min(u0, u1), score))


def _pchip_controls(points: _Points) -> tuple[tuple[float, float], ...]:
    if len(points) == 2:
        return ()
    # Exact arithmetic during setup avoids overflow in widths or secants
    # for very large or very closely spaced anchors. Calls use only floats.
    x, u = zip(*((Fraction(x), Fraction(u)) for x, u in points), strict=True)
    widths = [b - a for a, b in pairwise(x)]
    secants = [
        (b - a) / h for (a, b), h in zip(pairwise(u), widths, strict=True)
    ]
    slopes = [_endpoint_slope(widths[0], widths[1], secants[0], secants[1])]
    for (h0, d0), (h1, d1) in pairwise(zip(widths, secants, strict=True)):
        if d0 * d1 <= 0:
            slopes.append(Fraction(0))
        else:
            # Fritsch–Butland weighted harmonic mean of adjacent secants.
            w0, w1 = 2 * h1 + h0, h1 + 2 * h0
            slopes.append((w0 + w1) / (w0 / d0 + w1 / d1))
    slopes.append(
        _endpoint_slope(widths[-1], widths[-2], secants[-1], secants[-2])
    )
    # Convert Hermite endpoint slopes to cubic Bézier control scores.
    return tuple(
        (float(a + h * m0 / 3), float(b - h * m1 / 3))
        for (a, b), h, (m0, m1) in zip(
            pairwise(u), widths, pairwise(slopes), strict=True
        )
    )


def _endpoint_slope(
    h0: Fraction, h1: Fraction, d0: Fraction, d1: Fraction
) -> Fraction:
    estimate = ((2 * h0 + h1) * d0 - h0 * d1) / (h0 + h1)
    if estimate * d0 <= 0:
        return Fraction(0)
    if d0 * d1 <= 0 and abs(estimate) > 3 * abs(d0):
        return 3 * d0
    return estimate
