"""Metric comparison grids and selected visible design IDs."""

import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

from paretorium import (
    ConceptSummary,
    Decision,
    DesignSpace,
    Metric,
    MetricSummary,
    Option,
)

try:
    import vl_convert as vl
    from pypdf import PdfReader

    from paretorium.visualization import (
        DecisionColor,
        Figure,
        Report,
        Section,
        Theme,
        comparison_grid,
        export_chart,
        export_pdf,
        tradespace,
    )
except ModuleNotFoundError as exc:
    if exc.name not in {
        "altair",
        "vl_convert",
        "pypdf",
        "reportlab",
        "numpy",
        "scipy",
        "contourpy",
    }:
        raise
    raise unittest.SkipTest("install the visualization extra") from exc

_COST = Metric("cost", "USD", objective="min")
_GAIN = Metric("gain", "W", objective="max", minimum=5)
_VALUE = Metric("value", "1", objective="max")
_MARGIN = Metric("margin", "W", name="Power margin")
_MASS = Metric("mass", "kg", name="Launch mass")


def _summaries() -> tuple[ConceptSummary, ...]:
    decision = Decision("bus", tuple(Option(key) for key in ("a", "b", "c")))
    screened = DesignSpace((decision,)).candidates()
    return tuple(
        ConceptSummary(
            item.concept,
            "nominal",
            1,
            feasible,
            {
                metric.id: MetricSummary(
                    value, value - 1, value + 0.25, value + 1, 0
                )
                for metric, value in zip(
                    (_COST, _GAIN, _VALUE, _MARGIN, _MASS), values, strict=True
                )
            },
        )
        for item, feasible, values in zip(
            screened,
            (1, 1, 0),
            ((5, 8, 0.9, -20, 40), (7, 12, 0.2, 15, 55), (8, 15, 0.8, 30, 45)),
            strict=True,
        )
    )


def _rows(spec, layer):
    return spec["datasets"][layer["data"]["name"]]


class ComparisonGridTest(unittest.TestCase):
    def test_ordered_panels_share_metric_scales_but_rank_their_own_pair(self):
        data = _summaries()
        other = tuple(
            replace(s, scenario_id="other", feasibility_rate=0) for s in data
        )
        spec = comparison_grid(
            iter((*data, *other)),
            scenario="nominal",
            pairs=((_COST, _GAIN), (_COST, _VALUE), (_GAIN, _VALUE)),
            statistic="mean",
            intervals=True,
            show_limits=True,
            color=_MARGIN,
            size=_MASS,
            theme=Theme(metric_color_scheme="magma", point_size_scale=2),
        ).to_dict()
        self.assertEqual(spec["columns"], 2)
        a, b, c = spec["concat"]
        self.assertEqual(
            [p["title"] for p in (a, b, c)],
            ["gain vs. cost", "value vs. cost", "value vs. gain"],
        )
        scales = []
        for panel, expected in (
            (a, {"D-001", "D-002"}),
            (b, {"D-001"}),
            (c, {"D-001", "D-002"}),
        ):
            dots = next(
                layer
                for layer in panel["layer"]
                if "shape" in layer.get("encoding", {})
            )
            enc = dots["encoding"]
            scales.append(
                (enc["x"]["scale"]["domain"], enc["y"]["scale"]["domain"])
            )
            self.assertEqual(
                enc["color"]["scale"]["scheme"], {"name": "magma"}
            )
            self.assertEqual(enc["size"]["scale"]["range"], [70, 350])
            self.assertEqual(enc["shape"]["field"], "status")
            self.assertEqual(
                {t["field"] for t in enc["tooltip"]}
                & {"color_value", "size_value"},
                {"color_value", "size_value"},
            )
            rows = _rows(spec, dots)
            self.assertEqual(len(rows), 3)
            self.assertEqual(
                {r["design_id"] for r in rows if r["status"] == "Pareto"},
                expected,
            )
            self.assertEqual(
                [(r["color_value"], r["size_value"]) for r in rows],
                [(-20, 40), (15, 55), (30, 45)],
            )
        self.assertEqual(scales[0][0], scales[1][0])
        self.assertEqual(scales[0][1], scales[2][0])
        self.assertLess(scales[0][1][0], _GAIN.minimum)
        self.assertGreater(
            scales[0][1][1], 16
        )  # p95 of the infeasible design is still visible
        vega = vl.vegalite_to_vega(spec)
        self.assertCountEqual(
            [legend["title"] for legend in vega["legends"]],
            ["Power margin (W)", "Launch mass (kg)", "Comparison status"],
        )

    def test_only_selected_in_view_short_ids_render_and_keep_decision_colors(
        self,
    ):
        summaries = _summaries()
        spec = tradespace(
            summaries,
            scenario="nominal",
            x=_COST,
            y=_GAIN,
            decision_color=DecisionColor("bus", interactive=True),
            statistic="mean",
            size=_MASS,
            label_designs=(summaries[0].concept.id, "D-001", "D-002"),
            x_domain=(5, 6),
            y_domain=(0, 8),
            theme=Theme(design_label_color="#008822"),
        ).to_dict()
        labels = spec["layer"][-1]
        self.assertEqual(labels["mark"]["type"], "text")
        self.assertEqual(labels["mark"]["color"], "#008822")
        self.assertEqual(
            _rows(spec, labels),
            [{"x": 5, "y": 8, "ids": "D-001", "left": False, "below": True}],
        )
        dots = next(
            layer
            for layer in spec["layer"]
            if layer["mark"]["type"] == "circle"
        )
        self.assertEqual(dots["encoding"]["size"]["type"], "quantitative")
        self.assertEqual(dots["encoding"]["color"]["field"], "decision_group")
        self.assertEqual(len(_rows(spec, dots)), 3)
        svg = vl.vegalite_to_svg(spec)
        self.assertIn(">D-001</text>", svg)
        self.assertNotIn(">D-002</text>", svg)
        self.assertNotIn(">D-003</text>", svg)

    def test_labels_stack_when_selected_points_coincide_and_export_in_all_formats(
        self,
    ):
        a, b, c = _summaries()
        chart = comparison_grid(
            (a, replace(b, metrics=a.metrics), c),
            scenario="nominal",
            pairs=((_COST, _GAIN), (_COST, _VALUE)),
            domains={"cost": (2, 8)},
            label_designs=("D-001", "D-002"),
        )
        spec = chart.to_dict()
        for panel in spec["concat"]:
            labels = panel["layer"][-1]
            self.assertEqual(
                labels["encoding"]["x"]["scale"]["domain"], [2, 8]
            )
            self.assertEqual(
                [row["ids"] for row in _rows(spec, labels)], ["D-001\nD-002"]
            )
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            svg, html = export_chart(chart, root, name="grid")
            report = Report("Grid", (Section("Comparison", (Figure(chart),)),))
            pdf = PdfReader(export_pdf(report, root / "grid.pdf"))
            text = "\n".join(page.extract_text() for page in pdf.pages)
            for label in ("D-001", "D-002"):
                self.assertEqual(svg.read_text().count(f">{label}</tspan>"), 2)
                self.assertGreaterEqual(text.count(label), 2)
            self.assertIn("Metric comparison grid", html.read_text())
            self.assertNotIn(">D-003</tspan>", svg.read_text())

    def test_invalid_pairs_encodings_and_labels_are_reported(self):
        data = _summaries()
        with self.assertRaisesRegex(ValueError, "at least one"):
            comparison_grid(data, scenario="nominal", pairs=())
        with self.assertRaisesRegex(ValueError, "Repeated"):
            comparison_grid(
                data, scenario="nominal", pairs=((_COST, _GAIN),) * 2
            )
        with self.assertRaisesRegex(ValueError, "positive integer"):
            comparison_grid(
                data, scenario="nominal", pairs=((_COST, _GAIN),), columns=0
            )
        with self.assertRaisesRegex(ValueError, "plotted metric IDs"):
            comparison_grid(
                data,
                scenario="nominal",
                pairs=((_COST, _GAIN),),
                domains={"other": (0, 10)},
            )
        with self.assertRaisesRegex(ValueError, "distinct objective metrics"):
            comparison_grid(
                data, scenario="nominal", pairs=((_COST, _MARGIN),)
            )
        with self.assertRaisesRegex(
            ValueError, "Missing tradespace metrics.*unknown"
        ):
            tradespace(
                data,
                scenario="nominal",
                x=_COST,
                y=_GAIN,
                size=Metric("unknown", "1"),
            )
        with self.assertRaisesRegex(
            ValueError, "either metric color or decision_color"
        ):
            tradespace(
                data,
                scenario="nominal",
                x=_COST,
                y=_GAIN,
                color=_MARGIN,
                decision_color=DecisionColor("bus"),
            )
        with self.assertRaisesRegex(ValueError, "No design 'D-099'"):
            tradespace(
                data,
                scenario="nominal",
                x=_COST,
                y=_GAIN,
                label_designs=("D-099",),
            )
