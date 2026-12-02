"""Tests of study authoring contracts, independent of application code."""

import json
import subprocess
import sys
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from random import Random

from paretorium import (
    Beta,
    Binomial,
    Concept,
    Decision,
    DesignSpace,
    Discrete,
    EvaluationError,
    EvaluationResult,
    Lognormal,
    Metric,
    Model,
    Option,
    Parameter,
    ParameterCase,
    Port,
    Scenario,
    Study,
    Triangular,
    Uniform,
    pareto_front,
    summarize,
)
from studies.example_backup import study as backup


class StudyTest(unittest.TestCase):
    def test_separates_concepts_scenarios_and_shared_draws(self):
        run = backup.run(samples=7, seed=101)
        self.assertEqual(len(run.rejected), 1)
        self.assertEqual(run.rejected[0].rejected_by[0].id, "charger_rating")
        self.assertEqual(len(run.evaluations), 3 * 2 * 7)
        grouped = {}
        for row in run.evaluations:
            grouped.setdefault((row.scenario_id, row.sample_index), set()).add(
                row.parameters["load_w"]
            )
            self.assertEqual(
                row.concept.id,
                Concept(dict(reversed(list(row.concept.choices.items())))).id,
            )
        self.assertTrue(all(len(draws) == 1 for draws in grouped.values()))
        self.assertEqual(run, backup.run(samples=7, seed=101))
        self.assertNotEqual(
            run.evaluations, backup.run(samples=7, seed=102).evaluations
        )
        reordered = replace(
            backup,
            models=backup.models[::-1],
            parameters=backup.parameters[::-1],
        )
        self.assertEqual(run, reordered.run(samples=7, seed=101))

    def test_design_ids_are_unique_and_stable_across_screening_and_runs(self):
        space = backup.design_space
        all_designs = {
            c.concept.id: c.concept.design_id for c in space.candidates()
        }
        self.assertEqual(
            [all_designs[key] for key in sorted(all_designs)],
            ["D-001", "D-002", "D-003", "D-004"],
        )
        reordered = replace(
            space,
            decisions=tuple(
                replace(d, name="New label", options=d.options[::-1])
                for d in reversed(space.decisions)
            ),
            rules=(),
        )
        self.assertEqual(
            all_designs,
            {
                c.concept.id: c.concept.design_id
                for c in reordered.candidates()
            },
        )
        self.assertEqual(
            DesignSpace().screen(Concept()).concept.design_id, "D-001"
        )

        full = backup.run(seed=11)
        for row in (*full.evaluations, *full.rejected):
            self.assertEqual(
                row.concept.design_id, all_designs[row.concept.id]
            )
        concept = Concept(full.evaluations[0].concept.choices)
        expected = all_designs[concept.id]
        subset = backup.run(samples=2, seed=29, concepts=[concept])
        self.assertEqual(
            {r.concept.design_id for r in subset.evaluations}, {expected}
        )
        self.assertEqual(backup.evaluate(concept).concept.design_id, expected)
        self.assertIsNone(concept.design_id)

    def test_adds_model_without_modifying_the_runner(self):
        additional = Model(
            "coverage",
            (Port("reserve_wh", "Wh"), Port("load_w", "W")),
            (Port("extra_time", "h"),),
            lambda _c, x: {"extra_time": x["reserve_wh"] / x["load_w"]},
        )
        study = replace(
            backup,
            models=(additional, *backup.models),
            metrics=(Metric("extra_time", "h", objective="max"),),
        )
        row = study.evaluate(
            Concept({"battery": "small", "charger": "regulated"})
        )
        self.assertAlmostEqual(
            row.metrics["extra_time"],
            row.outputs["reserve_wh"] / row.parameters["load_w"],
        )

    def test_model_and_parameter_alternatives(self):
        source = DesignSpace((Decision("route", (Option("a"), Option("b"))),))
        models = tuple(
            Model(
                f"route_{option}",
                (Port("gain", "1"),),
                (Port("value", "m"),),
                lambda _c, x, multiplier=multiplier: {
                    "value": x["gain"] * multiplier
                },
                when={"route": option},
            )
            for option, multiplier in (("a", 2), ("b", 3))
        )
        study = Study(
            "routing",
            source,
            (
                Parameter(
                    "gain",
                    "Gain",
                    "1",
                    1,
                    cases=(ParameterCase({"route": "b"}, 4),),
                ),
            ),
            models,
            (Metric("value", "m"),),
            (Scenario("normal"), Scenario("override", {"gain": 5})),
        )
        study.validate()
        self.assertEqual(
            [r.metrics["value"] for r in study.run().evaluations],
            [2, 10, 12, 15],
        )
        with self.assertRaisesRegex(ValueError, "Overlapping parameter cases"):
            double = replace(
                study.parameters[0], cases=study.parameters[0].cases * 2
            )
            replace(study, parameters=(double,)).validate()

    def test_preflight_reports_wiring_errors(self):
        p = Parameter("x", "Input", "m", 1)
        step = Model(
            "a",
            (Port("x", "m"),),
            (Port("y", "m"),),
            lambda _c, x: {"y": x["x"]},
        )
        for pattern, models, parameters in (
            ("Missing producer", (step,), ()),
            ("Duplicate producer", (step, replace(step, id="b")), (p,)),
            ("Unit mismatch", (step,), (replace(p, units="s"),)),
            (
                "dependency cycle",
                (replace(step, inputs=(Port("y", "m"),)),),
                (p,),
            ),
        ):
            with (
                self.subTest(pattern=pattern),
                self.assertRaisesRegex(ValueError, pattern),
            ):
                Study(
                    "invalid", parameters=parameters, models=models
                ).validate()

    def test_bad_model_output_is_not_a_limit_failure(self):
        model = Model(
            "calculation",
            (),
            (Port("energy", "Wh"),),
            lambda _c, _x: {"energy": float("nan")},
        )
        study = Study(
            "invalid",
            models=(model,),
            metrics=(Metric("energy", "Wh", maximum=20),),
        )
        with self.assertRaisesRegex(
            EvaluationError,
            "calculation.*baseline / baseline / sample 0.*finite number",
        ):
            study.run()

    def test_pareto_mixed_objectives_limits_scenarios_and_ties(self):
        values = {"a": (3, 6), "b": (4, 9), "c": (5, 5), "tie": (3, 6)}
        study = Study(
            "trade",
            design_space=DesignSpace(
                (Decision("design", tuple(Option(k) for k in values)),)
            ),
            parameters=(Parameter("floor", "Forecast floor", "1", 5),),
            models=(
                Model(
                    "metrics",
                    (Port("floor", "1"),),
                    (
                        Port("cost", "USD"),
                        Port("benefit", "1"),
                        Port("margin", "1"),
                    ),
                    lambda c, x: {
                        "cost": values[c["design"]][0],
                        "benefit": values[c["design"]][1],
                        "margin": values[c["design"]][1] - x["floor"],
                    },
                ),
            ),
            metrics=(
                Metric("cost", "USD", "min"),
                Metric("benefit", "1", "max"),
                Metric("margin", "1", minimum=0),
            ),
            scenarios=(Scenario("nominal"), Scenario("strict", {"floor": 8})),
        )
        summary = summarize(study.run(samples=3).evaluations)
        for scenario, expected in (
            ("nominal", {"a", "b", "tie"}),
            ("strict", {"b"}),
        ):
            self.assertEqual(
                {
                    s.concept["design"]
                    for s in pareto_front(
                        summary, study.metrics, scenario=scenario
                    )
                },
                expected,
            )
        self.assertEqual(summary[0].metrics["cost"].p95, 3)

    def test_summary_counts_each_failed_metric_separately_from_joint_feasibility(
        self,
    ):
        concept = Concept()
        records = (
            EvaluationResult(
                concept,
                "baseline",
                i,
                {},
                {},
                {"mass": mass, "power": power},
                failed,
            )
            for i, (mass, power, failed) in enumerate(
                (
                    (360, -20, ("mass", "power")),
                    (348, -2, ("power",)),
                    (345, 1, ()),
                    (344, 15, ()),
                )
            )
        )
        (summary,) = summarize(records)
        self.assertEqual(summary.feasibility_rate, 0.5)
        self.assertEqual(summary.metrics["mass"].violation_count, 1)
        self.assertEqual(summary.metrics["power"].violation_count, 2)

    def test_builtin_distributions(self):
        rng = Random(7)
        self.assertTrue(2 <= Uniform(2, 5).sample(rng) <= 5)
        self.assertTrue(2 <= Triangular(2, 3, 5).sample(rng) <= 5)
        self.assertEqual(Lognormal(2, 0).sample(rng), 2)
        self.assertEqual(Discrete((0, 1), (0, 1)).sample(rng), 1)
        self.assertTrue(6 <= Beta(2, 5, 6, 8).sample(rng) <= 8)
        self.assertEqual(Binomial(9, 1).sample(rng), 9)

    def test_cli_accepts_new_study_outside_checkout(self):
        with tempfile.TemporaryDirectory() as directory:
            Path(directory, "area_study.py").write_text(
                "from paretorium import Study, Metric, Parameter, Port, Model\n"
                "def area(concept, inputs): return {'area': inputs['side'] ** 2}\n"
                "custom = Study('tile_area', parameters=(Parameter('side', 'Side', 'm', 3),),\n"
                "  models=(Model('area', (Port('side', 'm'),), (Port('area', 'm2'),), area),),\n"
                "  metrics=(Metric('area', 'm2', objective='max', utility=lambda x: x / 10),))\n",
                encoding="utf-8",
            )
            command = (sys.executable, "-m", "paretorium", "area_study:custom")
            check = subprocess.run(
                (*command, "--check"),
                cwd=directory,
                capture_output=True,
                text=True,
                check=True,
            )
            self.assertEqual(check.stdout.strip(), "Validated tile_area")
            process = subprocess.run(
                (*command, "--samples", "2"),
                cwd=directory,
                capture_output=True,
                text=True,
                check=True,
            )
            data = json.loads(process.stdout)
            self.assertEqual(
                data["summaries"][0]["metrics"]["area"]["mean"], 9
            )
            self.assertNotIn("utility", data["metrics"][0])
            self.assertEqual(data["metrics"][0]["units"], "m2")
            self.assertEqual(
                data["summaries"][0]["metrics"]["area"]["violation_count"], 0
            )
            self.assertEqual(
                data["pareto"]["by_scenario"], {"baseline": ["baseline"]}
            )
            self.assertEqual(
                data["pareto"]["design_ids_by_scenario"],
                {"baseline": ["D-001"]},
            )
            self.assertEqual(data["summaries"][0]["design_id"], "D-001")
            self.assertEqual(len(data["evaluations"]), 2)
            self.assertEqual(
                {r["design_id"] for r in data["evaluations"]}, {"D-001"}
            )


if __name__ == "__main__":
    unittest.main()
