"""Tests for utility curves, metric metadata, and ordinary MAU models."""

import unittest
from collections.abc import Callable
from itertools import pairwise
from typing import cast

from paretorium import Metric, Model, Parameter, Port, Study, summarize
from paretorium.utility import (
    LinearUtility,
    PchipUtility,
    PiecewiseLinearUtility,
    weighted_geometric_mean,
)
from studies import example_satellite as satellite


class UtilityTest(unittest.TestCase):
    def test_linear_clamps_in_both_directions(self):
        rising = LinearUtility(zero_at=0, one_at=10)
        falling = LinearUtility(zero_at=10, one_at=0)
        self.assertEqual(
            [rising(x) for x in (-1, 0, 4, 10, 12)], [0, 0, 0.4, 1, 1]
        )
        self.assertEqual(
            [falling(x) for x in (-1, 0, 4, 10, 12)], [1, 1, 0.6, 0, 0]
        )
        self.assertEqual(LinearUtility(-1e308, 1e308)(0), 0.5)

    def test_piecewise_preserves_anchors_and_allows_nonmonotonic_preferences(
        self,
    ):
        curve = PiecewiseLinearUtility(((0, 0.2), (10, 1), (30, 0.4)))
        self.assertEqual(
            [curve(x) for x in (-1, 0, 10, 30, 31)], [0.2, 0.2, 1, 0.4, 0.4]
        )
        self.assertAlmostEqual(curve(5), 0.6)
        self.assertAlmostEqual(curve(20), 0.7)

    def test_pchip_passes_through_anchors_and_has_a_smooth_interior_slope(
        self,
    ):
        curve = PchipUtility(((0, 0), (10, 0.6), (30, 1)))
        self.assertEqual(
            [curve(x) for x in (-1, 0, 10, 30, 31)], [0, 0, 0.6, 1, 1]
        )
        self.assertAlmostEqual(curve(5), 0.3519607843137255)
        self.assertAlmostEqual(curve(15), 0.7518382352941176)
        h = 1e-4
        self.assertAlmostEqual(
            (curve(10) - curve(10 - h)) / h,
            (curve(10 + h) - curve(10)) / h,
            places=6,
        )

    def test_pchip_preserves_extrema_and_flat_spans(self):
        points = ((-1, 0.1), (3, 0.9), (4, 0.9), (9, 0.15), (10, 0.4))
        curve = PchipUtility(points)
        for (x0, u0), (x1, u1) in pairwise(points):
            scores = [curve(x0 + (x1 - x0) * i / 40) for i in range(41)]
            self.assertEqual((scores[0], scores[-1]), (u0, u1))
            self.assertEqual(scores, sorted(scores, reverse=u0 > u1))

    def test_pchip_two_anchors_and_extreme_widths(self):
        for points in (
            ((0, 0.9), (7, 0.15)),
            ((-1e308, 0), (1e308, 1)),
        ):
            linear = PiecewiseLinearUtility(points)
            cubic = PchipUtility(points)
            self.assertEqual(cubic(3), linear(3))
        wide = PchipUtility(((-1e308, 0), (1e308, 0.7), (1.5e308, 1)))
        self.assertLess(0, wide(0))
        self.assertLess(wide(0), 0.7)

    def test_invalid_curves(self):
        with self.assertRaisesRegex(ValueError, "distinct"):
            LinearUtility(1, 1)
        with self.assertRaisesRegex(ValueError, "finite number"):
            LinearUtility(float("inf"), 1)
        for points, message in (
            (((0, 0),), "at least two"),
            (((0, 0), (0, 1)), "strictly increasing"),
            (((1, 0), (0, 1)), "strictly increasing"),
            (((0, 0), (1, 2)), "scores must be"),
            (((0, 0), (1, float("nan"))), "finite number"),
        ):
            for curve_type in (PiecewiseLinearUtility, PchipUtility):
                with (
                    self.subTest(curve=curve_type, points=points),
                    self.assertRaisesRegex(ValueError, message),
                ):
                    curve_type(points)
        for curve in (
            LinearUtility(0, 1),
            PiecewiseLinearUtility(((0, 0), (1, 1))),
            PchipUtility(((0, 0), (1, 1))),
        ):
            with self.assertRaisesRegex(ValueError, "finite number"):
                curve(float("nan"))

    def test_geometric_mean_normalizes_relative_weights(self):
        result = weighted_geometric_mean(iter((0.25, 1)), iter((3, 1)))
        self.assertAlmostEqual(result, 0.25**0.75)
        self.assertEqual(
            result, weighted_geometric_mean((0.25, 1), (0.75, 0.25))
        )
        self.assertEqual(weighted_geometric_mean((0.01, 0.01), (2, 3)), 0.01)

    def test_geometric_mean_avoids_overflow_and_product_underflow(self):
        score = weighted_geometric_mean((1e-300, 1e-200), (1e308, 1e308))
        self.assertAlmostEqual(score / 1e-250, 1.0, places=12)

    def test_geometric_mean_handles_zero_scores_and_weights(self):
        self.assertEqual(weighted_geometric_mean((0, 0.8), (2, 1)), 0.0)
        self.assertEqual(weighted_geometric_mean((0, 0.8), (0, 1)), 0.8)
        self.assertEqual(weighted_geometric_mean((0, 1), (5e-324, 1e308)), 0.0)

    def test_geometric_mean_rejects_invalid_inputs(self):
        for scores, weights, message in (
            ((0.5,), (1, 2), "same length"),
            ((0.5, 0.6), (1,), "same length"),
            ((), (), "one weight must be positive"),
            ((0.5,), (0,), "one weight must be positive"),
            ((0.5,), (-1,), "nonnegative"),
            ((-0.1,), (1,), r"\[0, 1\]"),
            ((1.1,), (1,), r"\[0, 1\]"),
            ((True,), (1,), "Utility score.*finite number"),
            ((0.5,), (float("inf"),), "Weight.*finite number"),
            ((0, float("nan")), (1, 0), "Utility score.*finite number"),
        ):
            with (
                self.subTest(scores=scores, weights=weights),
                self.assertRaisesRegex(ValueError, message),
            ):
                weighted_geometric_mean(scores, weights)

    def test_geometric_mean_in_an_ordinary_model(self):
        curve = LinearUtility(0, 10)
        margin = Metric("margin", "W", minimum=-2, utility=curve)
        score = Metric("value", "1")
        model = Model(
            "score",
            (margin.port(),),
            (score.port(),),
            lambda _, values: {
                score.id: weighted_geometric_mean(
                    (curve(values[margin.id]), 0.8), (3, 1)
                )
            },
        )
        study = Study(
            "example",
            parameters=(Parameter("margin", "Margin", "W", -1),),
            models=(model,),
            metrics=(margin, score),
        )
        (row,) = study.run().evaluations
        self.assertEqual(row.metrics, {"margin": -1, "value": 0.0})
        self.assertEqual(row.violations, ())

    def test_metric_utility_is_only_called_by_explicit_consumers(self):
        def unexpected(_value: float) -> float:
            raise AssertionError("the study must not call metric.utility")

        metric = Metric("margin", "W", minimum=0, utility=unexpected)
        self.assertIs(metric.utility, unexpected)
        self.assertEqual(metric.port(), Port("margin", "W"))
        study = Study(
            "example",
            parameters=(Parameter("margin", "Margin", "W", -2),),
            metrics=(metric,),
        )
        (row,) = study.run().evaluations
        self.assertEqual(row.metrics, {"margin": -2})
        self.assertEqual(row.violations, ("margin",))
        with self.assertRaisesRegex(TypeError, "must be callable"):
            Metric(
                "margin", "W", utility=cast("Callable[[float], float]", 123)
            )

    def test_satellite_delivered_area_limit_and_utility_share_boundary(self):
        area = satellite.area
        curve = area.utility
        assert curve is not None
        self.assertEqual(area.minimum, 3_000)
        self.assertFalse(area.satisfied_by(2_999))
        self.assertTrue(area.satisfied_by(3_000))
        self.assertEqual(curve(2_999), 0)
        self.assertEqual(curve(3_000), 0)
        self.assertEqual(curve(9_000), 0.5)
        self.assertEqual(curve(15_000), 1)

    def test_two_satellite_maus_score_each_draw_without_changing_objectives(
        self,
    ):
        result = satellite.study.run(samples=4, seed=42)
        self.assertEqual(
            {m.id for m in satellite.study.metrics if m.objective},
            {"cost", "delivered_area", "resolution"},
        )
        coverage, detail, margin = (
            satellite.area.utility,
            satellite.resolution.utility,
            satellite.power_margin.utility,
        )
        assert (
            coverage is not None and detail is not None and margin is not None
        )
        self.assertIsInstance(margin, PchipUtility)
        self.assertEqual([margin(w) for w in (0, 10, 30)], [0, 0.6, 1])
        for row in result.evaluations:
            values = row.metrics
            u = coverage(values["delivered_area"])
            self.assertAlmostEqual(
                values["science_value"],
                0.70 * u + 0.30 * detail(values["resolution"]),
            )
            self.assertAlmostEqual(
                values["operations_value"],
                0.30 * u + 0.70 * margin(values["power_margin"]),
            )
            self.assertEqual(
                "power_margin" in row.violations, values["power_margin"] < 0
            )
            self.assertEqual(
                "delivered_area" in row.violations,
                values["delivered_area"] < 3_000,
            )
            self.assertTrue(
                set(row.violations)
                <= {"launch_mass", "power_margin", "delivered_area"}
            )
        summary = summarize(result.evaluations)[0]
        samples = [
            r
            for r in result.evaluations
            if r.concept.id == summary.concept.id
            and r.scenario_id == summary.scenario_id
        ]
        self.assertEqual(len(samples), 4)
        for key in ("science_value", "operations_value"):
            expected = sum(row.metrics[key] for row in samples) / 4
            self.assertAlmostEqual(summary.metrics[key].mean, expected)
