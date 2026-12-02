"""Static planar thrust allocation, independent of any vehicle study."""

from dataclasses import dataclass
from math import cos, isfinite, pi, radians, sin

from scipy.optimize import linprog


@dataclass(frozen=True)
class Wrench:
    """Planar force (N) and yaw moment (N·m) about the mount reference."""

    surge_n: float
    sway_n: float
    yaw_nm: float

    def components(self) -> tuple[float, float, float]:
        return self.surge_n, self.sway_n, self.yaw_nm


@dataclass(frozen=True)
class Thruster:
    """Installed static limits and position; None denotes full azimuth."""

    x_m: float
    y_m: float
    forward_n: float
    reverse_n: float
    fixed_axis_deg: float | None = None

    def __post_init__(self) -> None:
        for value in (self.x_m, self.y_m, self.forward_n, self.reverse_n):
            if not isfinite(value):
                raise ValueError("Thruster inputs must be finite")
        if self.forward_n <= 0 or not 0 <= self.reverse_n <= self.forward_n:
            raise ValueError(
                "Expected 0 <= reverse <= forward and forward > 0"
            )
        if self.fixed_axis_deg is not None and not isfinite(
            self.fixed_axis_deg
        ):
            raise ValueError("Fixed thruster axis must be finite")

    def vertices(self, azimuth_directions: int) -> tuple[Wrench, ...]:
        if self.fixed_axis_deg is None:
            vectors = (
                (self.forward_n, 2 * pi * i / azimuth_directions)
                for i in range(azimuth_directions)
            )
        else:
            axis = radians(self.fixed_axis_deg)
            vectors = iter(((self.forward_n, axis), (-self.reverse_n, axis)))
        return tuple(self._wrench(thrust, angle) for thrust, angle in vectors)

    def _wrench(self, thrust_n: float, angle_rad: float) -> Wrench:
        fx = thrust_n * cos(angle_rad)
        fy = thrust_n * sin(angle_rad)
        return Wrench(fx, fy, self.x_m * fy - self.y_m * fx)


def minimum_utilization(
    thrusters: tuple[Thruster, ...],
    demand: Wrench,
    azimuth_directions: int = 16,
) -> float | None:
    """Minimize peak fractional thrust while balancing all three axes.

    Each thruster uses nonnegative weights on its limiting thrust vectors.
    Their sum is bounded by the common utilization. Fixed vectors span the
    forward/reverse segment; azimuth vectors form an inscribed polygon.
    A result above 1 needs more than installed thrust. None means this
    layout cannot balance the specified wrench even with scaled thrust.
    """
    if azimuth_directions < 4 or azimuth_directions % 4:
        raise ValueError(
            "Azimuth polygon size must be a positive multiple of 4"
        )
    target = demand.components()
    if not all(isfinite(component) for component in target):
        raise ValueError("Wrench components must be finite")
    if not any(target):
        return 0.0
    if not thrusters:
        return None

    groups = [t.vertices(azimuth_directions) for t in thrusters]
    vertices = [w.components() for group in groups for w in group]
    owners = [i for i, group in enumerate(groups) for _ in group]
    # Last LP variable: common peak utilization. Leave it unbounded above
    # to distinguish insufficient thrust from a missing control direction.
    a_ub = [
        [1.0 if owner == i else 0.0 for owner in owners] + [-1.0]
        for i in range(len(groups))
    ]
    a_eq = [[*component, 0.0] for component in zip(*vertices, strict=True)]
    solution = linprog(
        [0.0] * len(vertices) + [1.0],
        A_ub=a_ub,
        b_ub=[0.0] * len(groups),
        A_eq=a_eq,
        b_eq=target,
        bounds=(0.0, None),
        method="highs",
    )
    if solution.status == 2:  # Infeasible.
        return None
    if not solution.success or solution.x is None:
        raise RuntimeError(f"Thrust allocation failed: {solution.message}")

    weights = solution.x[:-1]
    utilization: float = solution.x[-1].item()
    for component, required in zip(a_eq, target, strict=True):
        actual = sum(
            a * b for a, b in zip(component[:-1], weights, strict=True)
        )
        if abs(actual - required) > 1e-5:
            raise RuntimeError("Thrust allocation did not balance its wrench")
    return utilization
