"""Architectural importance against small populations with known answers."""

import unittest
from dataclasses import replace
from itertools import product
from math import sqrt

from paretorium import (
    Concept,
    EvaluationResult,
    Metric,
    architectural_importance,
)

_METRIC = Metric("score", "1", minimum=0)


def _record(choices, value, *, sample=0, scenario="nominal"):
    return EvaluationResult(
        Concept(choices),
        scenario,
        sample,
        {},
        {},
        {_METRIC.id: value},
        (_METRIC.id,) if value < 0 else (),
    )


class ArchitecturalImportanceTest(unittest.TestCase):
    def test_balanced_additive_effects_and_within_design_variance(self):
        records = (
            _record(
                {"a": str(a), "b": str(b)}, 2 * a + 4 * b + noise, sample=i
            )
            for a, b in product((0, 1), repeat=2)
            for i, noise in enumerate((-1, 1))
        )
        result = architectural_importance(
            records, scenario="nominal", metric=_METRIC
        )
        self.assertEqual((result.concepts, result.samples), (4, 8))
        self.assertEqual(result.mean, 3)
        self.assertEqual(result.variance, 6)
        a, b = result.decisions
        self.assertEqual((a.decision, b.decision), ("a", "b"))
        self.assertEqual(a.importance, 1 / 6)
        self.assertEqual(b.importance, 4 / 6)
        low, high = a.options
        self.assertEqual((low.mean, high.mean), (2, 4))
        self.assertEqual((low.concepts, low.samples, low.share), (2, 4, 0.5))
        self.assertEqual(low.variance, 5)
        self.assertEqual(low.variance_ratio, 5 / 6)
        self.assertEqual(low.standardized_mean, -1 / sqrt(6))
        self.assertEqual(low.importance_contribution, 0.5 / 6)
        self.assertEqual(high.importance_contribution, 0.5 / 6)
        (pair,) = result.pairs
        self.assertEqual(pair.joint_importance, 5 / 6)
        self.assertEqual(pair.second_order_importance, 0)
        self.assertEqual((pair.observed_pairs, pair.possible_pairs), (4, 4))

    def test_pair_interaction_and_dependent_decisions(self):
        xor = architectural_importance(
            (
                _record({"a": str(a), "b": str(b)}, a ^ b)
                for a, b in product((0, 1), repeat=2)
            ),
            scenario="nominal",
            metric=_METRIC,
        )
        self.assertEqual([d.importance for d in xor.decisions], [0, 0])
        self.assertEqual(xor.pairs[0].second_order_importance, 1)

        linked = architectural_importance(
            (_record({"a": str(a), "b": str(a)}, a) for a in (0, 1)),
            scenario="nominal",
            metric=_METRIC,
        )
        self.assertEqual([d.importance for d in linked.decisions], [1, 1])
        (pair,) = linked.pairs
        self.assertEqual(pair.joint_importance, 1)
        self.assertEqual(pair.second_order_importance, -1)
        self.assertEqual((pair.observed_pairs, pair.possible_pairs), (2, 4))

    def test_unequal_sample_counts_weighting_and_scenario_scope(self):
        records = (
            _record({"a": "low"}, 0),
            *(_record({"a": "high"}, 4, sample=i) for i in range(3)),
            replace(_record({}, 100, scenario="other"), metrics={}),
        )
        by_design = architectural_importance(
            records, scenario="nominal", metric=_METRIC
        )
        by_sample = architectural_importance(
            records, scenario="nominal", metric=_METRIC, weighting="sample"
        )
        self.assertEqual((by_design.mean, by_design.variance), (2, 4))
        self.assertEqual((by_sample.mean, by_sample.variance), (3, 3))
        high = by_design.decisions[0].options[0]
        self.assertEqual(
            (high.option, high.concepts, high.samples, high.share),
            ("high", 1, 3, 0.5),
        )
        self.assertEqual(by_sample.decisions[0].options[0].share, 0.75)
        self.assertEqual(by_design.pairs, ())

    def test_constant_outcomes_and_baseline_without_decisions(self):
        records = (_record({"a": str(i), "b": str(i)}, 77) for i in (0, 1))
        result = architectural_importance(
            records, scenario="nominal", metric=_METRIC
        )
        self.assertEqual(result.variance, 0)
        self.assertIsNone(result.decisions[0].importance)
        self.assertIsNone(
            result.decisions[0].options[0].importance_contribution
        )
        self.assertIsNone(result.decisions[0].options[0].standardized_mean)
        self.assertIsNone(result.decisions[0].options[0].variance_ratio)
        self.assertIsNone(result.pairs[0].joint_importance)
        self.assertIsNone(result.pairs[0].second_order_importance)

        baseline = architectural_importance(
            (_record({}, 2), _record({}, 4, sample=1)),
            scenario="nominal",
            metric=_METRIC,
        )
        self.assertEqual((baseline.mean, baseline.variance), (3, 1))
        self.assertEqual((baseline.decisions, baseline.pairs), ((), ()))

    def test_importance_is_stable_with_a_large_common_offset(self):
        records = (_record({"a": str(i)}, 1e16 + i) for i in (0, 2))
        result = architectural_importance(
            records, scenario="nominal", metric=_METRIC
        )
        self.assertEqual(result.variance, 1)
        self.assertEqual(result.decisions[0].importance, 1)

    def test_invalid_inputs(self):
        valid = _record({}, 4)
        for records, message in (
            ((), "No evaluations"),
            ((replace(valid, metrics={}),), "Missing metric 'score'"),
            ((_record({}, float("nan")),), "must be a finite number"),
            ((valid, _record({"a": "1"}, 4)), "Inconsistent decision sets"),
        ):
            with (
                self.subTest(message=message),
                self.assertRaisesRegex(ValueError, message),
            ):
                architectural_importance(
                    records, scenario="nominal", metric=_METRIC
                )


if __name__ == "__main__":
    unittest.main()
