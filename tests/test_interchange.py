"""CSV and workbook exporters preserve run and analysis data."""

import csv
import json
import subprocess
import sys
import tempfile
import unittest
from dataclasses import replace
from importlib.util import find_spec
from pathlib import Path

from paretorium import (
    Concept,
    EvaluationResult,
    Metric,
    Model,
    Port,
    architectural_importance,
)
from paretorium.interchange import export_importance_xlsx, export_run_csv
from studies.example_backup import study


def _csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as source:
        return list(csv.DictReader(source))


class CsvExportTest(unittest.TestCase):
    def test_cli_csv_and_json_preserve_the_same_run(self):
        args = [
            sys.executable,
            "-m",
            "paretorium",
            "studies.example_backup",
            "--samples",
            "3",
            "--seed",
            "42",
            "--statistic",
            "p05",
            "--min-feasibility",
            "0.6",
        ]
        expected = json.loads(subprocess.check_output(args, text=True))
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "run"
            export = subprocess.run(
                [*args, "--format", "csv", "--out", str(root)],
                check=True,
                capture_output=True,
                text=True,
            )
            self.assertEqual(export.stdout, "")
            self.assertEqual(_csv(root / "run.csv")[0]["statistic"], "p05")
            self.assertEqual(
                _csv(root / "run.csv")[0]["min_feasibility"], "0.6"
            )
            self.assertEqual(_csv(root / "metrics.csv")[-1]["minimum"], "0")
            self.assertEqual(_csv(root / "ports.csv")[0]["units"], "Wh")
            for row, item in zip(
                _csv(root / "summaries.csv"),
                expected["summaries"],
                strict=True,
            ):
                self.assertEqual(row["design_id"], item["design_id"])
                self.assertEqual(row["scenario"], item["scenario"])
                self.assertEqual(
                    float(row["feasibility_rate"]), item["feasibility_rate"]
                )
                self.assertEqual(
                    row["pareto"] == "true",
                    item["concept"]
                    in expected["pareto"]["by_scenario"][item["scenario"]],
                )
                self.assertEqual(
                    float(row["metric.reserve_wh.mean"]),
                    item["metrics"]["reserve_wh"]["mean"],
                )
            for row, item in zip(
                _csv(root / "evaluations.csv"),
                expected["evaluations"],
                strict=True,
            ):
                self.assertEqual(row["concept"], item["concept"])
                self.assertEqual(int(row["sample"]), item["sample"])
                self.assertEqual(
                    float(row["parameter.load_w"]),
                    item["parameters"]["load_w"],
                )
                self.assertEqual(
                    float(row["output.reserve_wh"]),
                    item["outputs"]["reserve_wh"],
                )
                self.assertEqual(
                    row["violated.reserve_wh"] == "true",
                    "reserve_wh" in item["violations"],
                )
            (rejection,) = _csv(root / "rejections.csv")
            self.assertEqual(
                rejection["design_id"], expected["rejected"][0]["design_id"]
            )
            self.assertEqual(
                rejection["rule_id"], expected["rejected"][0]["rules"][0]["id"]
            )

    def test_summary_only_and_nonempty_output_guard(self):
        result = study.run()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.assertEqual(
                export_run_csv(study, result, root, include_samples=False),
                root,
            )
            self.assertFalse((root / "evaluations.csv").exists())
            self.assertTrue((root / "summaries.csv").exists())
            self.assertEqual(
                _csv(root / "run.csv")[0]["include_samples"], "false"
            )
            with self.assertRaisesRegex(ValueError, "new or empty"):
                export_run_csv(study, result, root)

    def test_inactive_model_outputs_are_blank_not_zero(self):
        optional = Model(
            "indicator",
            (),
            (Port("indicator", "1"),),
            lambda *_: {"indicator": 0},
            when={"charger": "regulated"},
        )
        example = replace(study, models=(*study.models, optional))
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            export_run_csv(example, example.run(), root)
            for row in _csv(root / "evaluations.csv"):
                value = "0" if row["choice.charger"] == "regulated" else ""
                self.assertEqual(row["output.indicator"], value)

    def test_csv_keeps_numbers_and_escapes_formula_like_text(self):
        study_with_note = replace(
            study,
            scenarios=(
                replace(
                    study.scenarios[-1],
                    source='=illustrative, "quoted"\nnotes',
                ),
            ),
        )
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            export_run_csv(study_with_note, study_with_note.run(seed=42), root)
            self.assertEqual(
                _csv(root / "scenarios.csv")[0]["source"],
                '\'=illustrative, "quoted"\nnotes',
            )
            self.assertTrue(
                any(
                    float(row["metric.reserve_wh"]) < 0
                    for row in _csv(root / "evaluations.csv")
                )
            )


@unittest.skipUnless(find_spec("openpyxl"), "install the excel extra")
class ExcelExportTest(unittest.TestCase):
    def test_workbook_keeps_numeric_signs_and_blank_undefined_statistics(self):
        from openpyxl import load_workbook

        for constant in (False, True):
            with (
                self.subTest(constant=constant),
                tempfile.TemporaryDirectory() as tmp,
            ):
                metric = Metric("score", "1", name="=Text, not a formula")
                records = (
                    EvaluationResult(
                        Concept({"a": str(i), "b": str(i)}),
                        "nominal",
                        0,
                        {},
                        {},
                        {"score": 1 if constant else i},
                        (),
                    )
                    for i in (0, 1)
                )
                result = architectural_importance(
                    records, metric=metric, scenario="nominal"
                )
                target = Path(tmp) / "importance.xlsx"
                self.assertEqual(
                    export_importance_xlsx(result, target), target
                )
                workbook = load_workbook(target)
                self.assertEqual(
                    workbook.sheetnames,
                    ["Analysis", "Decisions", "Options", "Pairs"],
                )
                self.assertEqual(workbook["Analysis"]["B4"].value, metric.name)
                self.assertEqual(workbook["Analysis"]["B4"].data_type, "s")
                self.assertEqual(workbook["Options"]["E2"].value, 0.5)
                self.assertEqual(
                    workbook["Options"]["E2"].number_format, "0.0%"
                )
                pair = dict(
                    zip(
                        next(workbook["Pairs"].values),
                        next(
                            workbook["Pairs"].iter_rows(
                                min_row=2, values_only=True
                            )
                        ),
                        strict=True,
                    )
                )
                self.assertEqual(
                    pair["second_order_importance"], None if constant else -1
                )
                self.assertEqual(
                    workbook["Decisions"]["C2"].value, None if constant else 1
                )
                workbook.close()
