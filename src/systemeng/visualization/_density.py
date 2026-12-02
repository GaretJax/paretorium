"""Numerical helpers to prepare joint density paths before rendering."""

from collections.abc import Sequence
from typing import TypedDict, cast

import numpy as np
from contourpy import LineType, contour_generator
from numpy.typing import NDArray
from scipy.stats import gaussian_kde

from .overlays import Domain

_GRID = 96
_MIN_SAMPLES = 20
_MIN_UNIQUE = 8


class ContourPoint(TypedDict):
    x: float
    y: float
    path: str
    order: int
    coverage: float


type JointDensity = tuple[list[ContourPoint], Domain, Domain]


def marginal_density(
    values: list[float], domain: Domain
) -> list[tuple[float, float]]:
    if len(values) < _MIN_SAMPLES or len(set(values)) < _MIN_UNIQUE:
        return []
    try:
        kde = gaussian_kde(values)
    except (ValueError, np.linalg.LinAlgError):
        return []
    grid = np.linspace(*domain, _GRID)
    return list(zip(grid.tolist(), kde(grid).tolist(), strict=True))


def joint_density(
    x: list[float], y: list[float], levels: Sequence[float]
) -> JointDensity | None:
    if len(x) < _MIN_SAMPLES or min(len(set(x)), len(set(y))) < _MIN_UNIQUE:
        return None
    values = np.array((x, y), dtype=float)
    center, scale = values.mean(axis=1), values.std(axis=1)
    if not np.isfinite(scale).all() or np.any(scale <= 0):
        return None
    standardized = (values - center[:, None]) / scale[:, None]
    if np.linalg.matrix_rank(standardized) < 2:
        return None
    try:
        kde = gaussian_kde(standardized)
    except (ValueError, np.linalg.LinAlgError):
        return None

    # Integrate on a uniform grid covering all samples and four Gaussian
    # bandwidths on each side, not just the displayed sample extent.
    padding = 4 * np.sqrt(kde.covariance.diagonal())
    lower = standardized.min(axis=1) - padding
    upper = standardized.max(axis=1) + padding
    a, b = (
        np.linspace(lo, hi, _GRID) for lo, hi in zip(lower, upper, strict=True)
    )
    xx, yy = np.meshgrid(a, b)
    density = kde(np.vstack((xx.ravel(), yy.ravel()))).reshape(xx.shape)
    ranked = np.sort(density.ravel())[::-1]
    mass = np.cumsum(ranked) / ranked.sum()
    mass[-1] = 1.0  # account for accumulated floating-point rounding
    x_grid, y_grid = a * scale[0] + center[0], b * scale[1] + center[1]
    contours = contour_generator(
        x=x_grid, y=y_grid, z=density, line_type=LineType.Separate
    )
    rows: list[ContourPoint] = []
    for probability in levels:
        index = int(np.searchsorted(mass, probability))
        if index == 0:
            # A single grid maximum is a point, not a closed probability region.
            return None
        threshold = (ranked[index] + ranked[index - 1]) / 2
        # LineType.Separate returns one N-by-2 array per path.
        paths = cast(
            list[NDArray[np.float64]], contours.lines(float(threshold))
        )
        # An open path at the edge of the grid does not enclose the
        # specified probability mass. Refuse it rather than label it.
        if not paths or any(
            len(path) < 4 or not np.array_equal(path[0], path[-1])
            for path in paths
        ):
            return None
        for part, path in enumerate(paths):
            rows.extend(
                {
                    "x": float(px),
                    "y": float(py),
                    "path": f"{probability}:{part}",
                    "order": i,
                    "coverage": probability,
                }
                for i, (px, py) in enumerate(path)
            )
    if not rows:
        return None
    return (
        rows,
        (float(x_grid[0]), float(x_grid[-1])),
        (float(y_grid[0]), float(y_grid[-1])),
    )
