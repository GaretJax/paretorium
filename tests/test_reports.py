import json
import re
import tempfile
import unittest
from math import isfinite, log1p, pi, sqrt
from pathlib import Path

from paretorium import (
    Beta,
    Discrete,
    Lognormal,
    Metric,
    Parameter,
    ParameterCase,
    Scenario,
    Triangular,
)
from paretorium.utility import PchipUtility, PiecewiseLinearUtility
from studies.example_satellite import study as satellite

try:
    import altair as alt
    from pypdf import PdfReader

    from paretorium.visualization import (
        Column,
        Figure,
        Report,
        Section,
        Table,
        Theme,
        export_html,
        export_pdf,
        parameter_atlas,
        parameter_distribution,
        utility_curve,
    )
    from studies.visualize_satellite import build_report
except ModuleNotFoundError as exc:
    if exc.name not in {"altair", "vl_convert", "pypdf", "reportlab"}:
        raise
    raise unittest.SkipTest("install the visualization extra") from exc


class ReportTest(unittest.TestCase):
    def test_atlas_keeps_density_mass_and_fixed_values_distinct(self):
        parameter = Parameter(
            "contact",
            "Contact time",
            "h",
            Triangular(1, 2, 5),
            cases=(ParameterCase({"radio": "low"}, 1.5),),
        )
        figure = parameter_distribution(
            parameter,
            scenarios=(
                Scenario("inherit"),
                Scenario(
                    "limited",
                    {"contact": Discrete((1, 1, 2), (0.3, 0.2, 0.5))},
                ),
            ),
        )
        spec = figure.chart.to_dict()
        density, mass, fixed = spec["vconcat"]
        self.assertEqual(spec["resolve"]["scale"]["x"], "shared")
        self.assertEqual(spec["resolve"]["scale"]["y"], "independent")
        datasets = spec["datasets"]
        rows = datasets[density["data"]["name"]]
        self.assertEqual(
            [(r["value"], r["ordinate"]) for r in rows],
            [(1, 0), (2, 0.5), (5, 0)],
        )
        rows = datasets[mass["data"]["name"]]
        self.assertEqual(
            [(r["value"], r["ordinate"]) for r in rows], [(1, 0.5), (2, 0.5)]
        )
        self.assertEqual(rows[0]["assumption"], "Scenario: limited")
        rows = datasets[fixed["data"]["name"]]
        self.assertEqual(rows[0]["assumption"], "Option: radio=low")
        self.assertEqual(rows[0]["value"], 1.5)
        self.assertNotIn("inherit", json.dumps(datasets))

    def test_report_passes_one_theme_to_tradespaces_and_atlas(self):
        theme = Theme(
            palette=("#112233", "#aabbcc"),
            pareto_color="#770077",
            stroke_width_scale=2,
            interval_style="capped",
        )
        report = build_report(samples=4, theme=theme)
        chart = report.sections[0].blocks[0]
        assert isinstance(chart, Figure)
        spec = chart.chart.to_dict()
        self.assertNotIn('"errorbar"', json.dumps(spec))
        dots = next(
            layer
            for layer in spec["layer"]
            if layer.get("mark", {}).get("type") == "circle"
        )
        self.assertEqual(
            dots["encoding"]["color"]["scale"]["range"][0], theme.pareto_color
        )
        cloud = report.sections[-1].blocks[1]
        assert isinstance(cloud, Figure)
        spec = cloud.chart.to_dict()
        self.assertEqual(spec["mark"]["strokeWidth"], 4)
        self.assertEqual(
            spec["encoding"]["color"]["scale"]["range"], list(theme.palette)
        )

    def test_scaled_beta_density_and_singular_endpoints(self):
        figure = parameter_distribution(
            Parameter("b", "Beta", "m", Beta(2, 2, 10, 14))
        )
        spec = figure.chart.to_dict()
        rows = spec["datasets"][spec["data"]["name"]]
        self.assertEqual((rows[0]["value"], rows[-1]["value"]), (10, 14))
        self.assertEqual((rows[0]["ordinate"], rows[-1]["ordinate"]), (0, 0))
        peak = max(rows, key=lambda row: row["ordinate"])
        self.assertEqual(peak["value"], 12)
        self.assertAlmostEqual(peak["ordinate"], 0.375)

        singular = parameter_distribution(
            Parameter("b", "Beta", "1", Beta(0.5, 1))
        )
        spec = singular.chart.to_dict()
        rows = spec["datasets"][spec["data"]["name"]]
        self.assertTrue(rows[0]["value"] > 0)
        self.assertTrue(all(isfinite(row["ordinate"]) for row in rows))
        self.assertAlmostEqual(rows[-1]["ordinate"], 0.5)
        self.assertIn(
            "Infinite endpoint densities are not plotted", singular.caption
        )

    def test_lognormal_density_uses_arithmetic_mean_and_cv(self):
        figure = parameter_distribution(
            Parameter("l", "Lognormal", "1", Lognormal(2, 0.5))
        )
        spec = figure.chart.to_dict()
        rows = spec["datasets"][spec["data"]["name"]]
        center = rows[len(rows) // 2]
        median = 2 / sqrt(1 + 0.5**2)
        sigma = sqrt(log1p(0.5**2))
        self.assertAlmostEqual(center["value"], median)
        self.assertAlmostEqual(
            center["ordinate"], 1 / (median * sigma * sqrt(2 * pi))
        )
        self.assertGreater(rows[0]["value"], 0)
        self.assertIn("±4 standard deviations", figure.caption)

        fixed = parameter_distribution(
            Parameter("l", "Lognormal", "1", Lognormal(2, 0))
        )
        spec = fixed.chart.to_dict()
        self.assertEqual(spec["mark"]["type"], "tick")
        self.assertEqual(spec["datasets"][spec["data"]["name"]][0]["value"], 2)

    def test_utility_chart_keeps_anchors_and_clamped_tails(self):
        metric = Metric(
            "margin",
            "W",
            utility=PiecewiseLinearUtility(((0, 0), (10, 0.6), (30, 1))),
        )
        spec = utility_curve(metric, domain=(-5, 35)).to_dict()
        self.assertEqual(spec["encoding"]["y"]["scale"]["domain"], [0, 1])
        self.assertEqual(
            [
                (r["value"], r["utility"])
                for r in spec["datasets"][spec["data"]["name"]]
            ],
            [(-5, 0), (0, 0), (10, 0.6), (30, 1), (35, 1)],
        )
        custom = Metric("custom", "1", utility=lambda x: x**2)
        with self.assertRaisesRegex(ValueError, "needs a chart domain"):
            utility_curve(custom)
        sampled = utility_curve(custom, domain=(0, 1)).to_dict()
        self.assertEqual(
            len(sampled["datasets"][sampled["data"]["name"]]), 101
        )

    def test_cubic_utility_chart_samples_the_curve_without_adding_anchors(
        self,
    ):
        curve = PchipUtility(((0, 0), (10, 0.6), (30, 1)))
        metric = Metric("margin", "W", minimum=0, utility=curve)
        spec = utility_curve(metric, show_limits=True).to_dict()
        overlay, line, anchors = spec["layer"]
        rows = spec["datasets"][line.get("data", spec.get("data"))["name"]]
        self.assertEqual(
            [(r["value"], r["utility"]) for r in rows if r["anchor"]],
            [(0, 0), (10, 0.6), (30, 1)],
        )
        self.assertEqual(
            next(r["utility"] for r in rows if r["value"] == 15), curve(15)
        )
        self.assertFalse(line["mark"]["point"])
        self.assertEqual(anchors["transform"], [{"filter": "datum.anchor"}])
        self.assertEqual(overlay["layer"][1]["mark"]["type"], "rule")

    def test_utility_limits_shade_only_input_values_outside_bounds(self):
        metric = Metric(
            "margin",
            "W",
            minimum=0,
            maximum=20,
            utility=PiecewiseLinearUtility(((0, 0), (10, 0.6), (30, 1))),
        )
        spec = utility_curve(
            metric, domain=(-5, 35), show_limits=True
        ).to_dict()
        overlay, curve = spec["layer"]
        rectangles, rules = overlay["layer"]
        self.assertEqual(
            spec["datasets"][rectangles["data"]["name"]],
            [
                {"x0": -5, "x1": 0, "y0": 0, "y1": 1},
                {"x0": 20, "x1": 35, "y0": 0, "y1": 1},
            ],
        )
        self.assertEqual(
            [
                (r["bound"], r["start"], r["end"])
                for r in spec["datasets"][rules["data"]["name"]]
            ],
            [(0, 0, 1), (20, 0, 1)],
        )
        self.assertEqual(rules["mark"]["strokeDash"], [5, 3])
        plain = utility_curve(metric, domain=(-5, 35)).to_dict()
        self.assertEqual(curve["encoding"], plain["encoding"])
        self.assertEqual(
            spec["datasets"][curve["data"]["name"]],
            plain["datasets"][plain["data"]["name"]],
        )
        auto = utility_curve(metric, show_limits=True).to_dict()
        lo, hi = auto["layer"][1]["encoding"]["x"]["scale"]["domain"]
        self.assertLess(lo, 0)
        self.assertGreater(hi, 30)
        unbounded = Metric("margin", "W", utility=metric.utility)
        self.assertEqual(
            utility_curve(unbounded, show_limits=True).to_dict(),
            utility_curve(unbounded).to_dict(),
        )

    def test_one_report_publishes_to_both_media(self):
        chart = (
            alt.Chart(alt.InlineData(values=[{"x": 1, "y": 2}]))
            .mark_circle()
            .encode(
                x="x:Q",
                y="y:Q",
            )
            .properties(title="Vector artwork")
        )
        table = Table(
            (
                Column("id", "Identifier"),
                Column("rate", "Rate", format_spec=".0%"),
            ),
            tuple({"id": f"Example <{i}>", "rate": 0.42} for i in range(115)),
            caption="Table caption",
        )
        report = Report(
            "Example & review",
            (
                Section(
                    "Results",
                    (Figure(chart, "Figure caption"), table),
                ),
            ),
        )
        with tempfile.TemporaryDirectory() as directory:
            out = Path(directory) / "nested"
            html = export_html(report, out / "report.html").read_text(
                encoding="utf-8"
            )
            pdf = PdfReader(export_pdf(report, out / "report.pdf"))
            pages = [page.extract_text() for page in pdf.pages]
            self.assertTrue(all(not page.images for page in pdf.pages))
        self.assertIn("<caption>Table caption</caption>", html)
        self.assertIn('scope="col"', html)
        self.assertIn("Example &lt;0&gt;", html)
        self.assertIn('class="number" data-number="0.42">42%', html)
        self.assertIn('<div class="table-controls" hidden>', html)
        self.assertIn('<label>Filter rows <input type="search"></label>', html)
        self.assertIn('<option value="1">Rate</option>', html)
        self.assertEqual(html.count("function filterRows()"), 1)
        self.assertNotIn("<script src=", html)
        payload = re.search(r'id="chart-specs">(.*?)</script>', html)
        if payload is None:
            self.fail("missing report chart specifications")
        self.assertEqual(json.loads(payload[1]), [chart.to_dict()])
        self.assertIn("Vector artwork", pages[0])
        self.assertIn("Figure caption", pages[0])
        self.assertGreater(sum("Identifier" in text for text in pages), 1)
        self.assertIn("Example <114>", pages[-1])
        self.assertIn("42%", pages[-1])

    def test_satellite_interval_option_is_grid_only(self):
        report = build_report(samples=4, intervals=True)
        utility = next(
            section
            for section in report.sections
            if section.title == "Stakeholder utility"
        )
        grid = utility.blocks[-1]
        assert isinstance(grid, Figure)
        for section in report.sections:
            for block in section.blocks:
                if isinstance(block, Figure) and block is not grid:
                    self.assertNotIn(
                        '"errorbar"', json.dumps(block.chart.to_dict())
                    )
        spec = grid.chart.to_dict()
        for panel in spec["concat"]:
            bars = [
                layer["mark"]
                for layer in panel["layer"]
                if layer["mark"]["type"] == "errorbar"
            ]
            self.assertEqual(
                {bar["orient"] for bar in bars}, {"horizontal", "vertical"}
            )
            for bar in bars:
                self.assertEqual(bar["thickness"], 1)
                self.assertEqual(bar["color"], "#1e293b")
        self.assertIn("not confidence intervals", report.introduction)

    def test_satellite_report_has_two_distinct_scenario_comparisons(self):
        report = build_report(samples=32)
        (
            nominal,
            constrained,
            decision,
            outcomes,
            joint_atlas,
            importance,
            utilities,
            wiring,
            atlas,
        ) = report.sections
        self.assertEqual(wiring.title, "Model wiring")
        [dag] = wiring.blocks
        assert isinstance(dag, Figure)
        self.assertIn("Model DAG", dag.chart.to_dict()["title"]["text"])
        self.assertEqual(utilities.title, "Stakeholder utility")
        self.assertEqual(len(utilities.blocks), 4)
        grid = utilities.blocks[-1]
        assert isinstance(grid, Figure)
        spec = grid.chart.to_dict()
        self.assertNotIn('"errorbar"', json.dumps(spec))
        self.assertIn("· mean ·", spec["title"]["subtitle"][0])
        for panel, score in zip(
            spec["concat"], ("Science value", "Operations value"), strict=True
        ):
            dots = next(
                layer
                for layer in panel["layer"]
                if "size" in layer.get("encoding", {})
            )
            self.assertEqual(
                dots["encoding"]["y"]["title"], f"{score} (1; max)"
            )
            self.assertEqual(dots["encoding"]["y"]["scale"]["domain"], [0, 1])
            self.assertEqual(
                dots["encoding"]["color"]["title"], "Power margin (W)"
            )
            self.assertEqual(
                dots["encoding"]["size"]["title"], "Delivered area (km²/day)"
            )
            labels = panel["layer"][-1]
            rows = spec["datasets"][labels["data"]["name"]]
            self.assertEqual([row["ids"] for row in rows], ["D-035", "D-071"])
            if score == "Science value":
                # These two selected points would overlap with the same label offset.
                self.assertNotEqual(rows[0]["below"], rows[1]["below"])
        self.assertEqual(decision.title, "Decision exploration")
        self.assertEqual(outcomes.title, "Monte Carlo outcomes")
        self.assertEqual(joint_atlas.title, "Joint outcome comparison")
        self.assertEqual(len(joint_atlas.blocks), 2)
        for figure, design in zip(
            joint_atlas.blocks, ("D-035", "D-071"), strict=True
        ):
            assert isinstance(figure, Figure)
            self.assertTrue(
                any(
                    note.startswith(f"{design} ·")
                    for note in figure.chart.to_dict()["title"]["subtitle"]
                )
            )
        self.assertEqual(importance.title, "Architectural importance")
        self.assertIn(
            "Delivered area in nominal: 45 designs, 1440 evaluations",
            importance.introduction,
        )
        first, options, pairs = importance.blocks
        assert (
            isinstance(first, Table)
            and isinstance(options, Table)
            and isinstance(pairs, Table)
        )
        self.assertEqual(len(first.rows), 5)
        self.assertEqual(len(options.rows), 12)
        self.assertEqual(len(pairs.rows), 10)
        self.assertTrue(
            any(float(str(row["second_order"])) < 0 for row in pairs.rows)
        )
        self.assertIn(
            "45 compatible architectures and 27 screened out",
            report.introduction,
        )
        self.assertEqual(len(atlas.blocks), len(satellite.parameters))
        self.assertEqual(atlas, parameter_atlas(satellite))
        a, b = nominal.blocks[-1], constrained.blocks[-1]
        assert isinstance(a, Table) and isinstance(b, Table)
        self.assertEqual(len(a.rows), 45)
        self.assertEqual(len(b.rows), 45)
        example_id = (
            "array=body,imager=wide,orbit=mid,radio=standard,recorder=large"
        )
        example = next(row for row in a.rows if row["concept"] == example_id)
        self.assertRegex(str(example["design_id"]), r"^D-\d{3}$")
        other = next(row for row in b.rows if row["concept"] == example_id)
        self.assertEqual(other["design_id"], example["design_id"])
        self.assertEqual(example["feasibility"], 0)
        self.assertEqual(
            example["limit_violations"], "Power margin (min 0 W): 32/32"
        )
        low_area = next(row for row in a.rows if row["design_id"] == "D-044")
        self.assertEqual(low_area["feasibility"], 0)
        self.assertEqual(
            low_area["limit_violations"],
            "Delivered area (min 3000 km²/day): 32/32",
        )
        self.assertTrue(
            any(row["limit_violations"] == "None" for row in a.rows)
        )
        figure = nominal.blocks[0]
        assert isinstance(figure, Figure)
        spec = figure.chart.to_dict()
        limit_rule = next(
            layer
            for layer in spec["layer"][0]["layer"]
            if layer["mark"]["type"] == "rule"
        )
        (boundary,) = spec["datasets"][limit_rule["data"]["name"]]
        self.assertEqual(boundary["bound"], 3_000)
        self.assertEqual(
            boundary["label"], "Delivered area minimum: 3000 km²/day"
        )
        self.assertEqual(
            [boundary["start"], boundary["end"]],
            limit_rule["encoding"]["x"]["scale"]["domain"],
        )
        dots = next(
            layer
            for layer in spec["layer"]
            if layer.get("mark", {}).get("type") == "circle"
        )
        row = next(
            row
            for row in spec["datasets"][dots["data"]["name"]]
            if row["concept"] == example_id
        )
        self.assertEqual(row["design_id"], example["design_id"])
        self.assertEqual(row["limit_violations"], example["limit_violations"])
        self.assertIn(
            "limit_violations",
            {enc["field"] for enc in dots["encoding"]["tooltip"]},
        )
        self.assertTrue(
            any(x["y"] != y["y"] for x, y in zip(a.rows, b.rows, strict=True))
        )
        self.assertTrue(
            any(
                x["feasibility"] != y["feasibility"]
                for x, y in zip(a.rows, b.rows, strict=True)
            )
        )
