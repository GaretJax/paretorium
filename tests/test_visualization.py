import json
import re
import tempfile
import unittest
from pathlib import Path

from paretorium import summarize
from studies.example_backup import study

try:
    import altair as alt

    from paretorium.visualization import (
        Column,
        Table,
        Theme,
        export_chart,
        interval_bars,
        pareto_front_layer,
        plot_dots,
        tradespace,
        tradespace_table,
    )
except ModuleNotFoundError as exc:
    if exc.name not in {"altair", "vl_convert"}:
        raise
    raise unittest.SkipTest("install the visualization extra") from exc


class TestVisualization(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.summaries = summarize(study.run(samples=100, seed=42).evaluations)
        metrics = {metric.id: metric for metric in study.metrics}
        cls.x, cls.y = metrics["cost_usd"], metrics["reserve_wh"]

    def test_layers_compose_with_native_altair(self):
        data = alt.InlineData(
            values=[
                {"cost": 50, "reserve": 15, "low": 12, "high": 19},
                {"cost": 40, "reserve": 10, "low": 8, "high": 13},
            ]
        )
        x, y = alt.X("cost:Q"), alt.Y("reserve:Q")
        custom_baseline = alt.Chart(alt.InlineData(values=[{"zero": 0}]))
        custom_baseline = custom_baseline.mark_rule().encode(y="zero:Q")
        chart = alt.layer(
            custom_baseline,
            interval_bars(
                data,
                x=x,
                y=alt.Y("low:Q"),
                end="high",
                description="95% confidence interval",
                theme=Theme(interval_style="plain"),
            ),
            pareto_front_layer(data, x=x, y=y),
            plot_dots(data, x=x, y=y),
        )
        layers = chart.to_dict()["layer"]
        self.assertEqual(layers[1]["encoding"]["y2"]["field"], "high")
        self.assertEqual(
            layers[1]["mark"]["description"], "95% confidence interval"
        )
        self.assertEqual(layers[2]["mark"]["type"], "line")
        self.assertEqual(layers[2]["encoding"]["x"]["field"], "cost")
        self.assertEqual(layers[3]["mark"]["type"], "circle")
        projected = pareto_front_layer(data, x=x, y=y, connect=False)
        self.assertEqual(projected.to_dict()["mark"]["type"], "point")

    def test_tradespace_draws_all_concepts_and_only_eligible_front(self):
        spec = tradespace(
            self.summaries,
            scenario="long_outage",
            x=self.x,
            y=self.y,
            intervals=True,
        ).to_dict()
        vertical, horizontal, front, dots, _ = spec["layer"]
        rows = spec["datasets"][dots["data"]["name"]]
        front_rows = spec["datasets"][front["data"]["name"]]
        self.assertEqual(len(rows), 3)
        self.assertEqual(len(front_rows), 1)
        self.assertEqual(front_rows[0]["feasibility"], 1)
        self.assertEqual(front_rows[0]["x"], 850)
        self.assertEqual(vertical["encoding"]["y"]["field"], "y_low")
        self.assertEqual(vertical["encoding"]["y2"]["field"], "y_high")
        self.assertEqual(horizontal["encoding"]["x2"]["field"], "x_high")
        for interval in (vertical, horizontal):
            mark = interval["mark"]
            self.assertEqual(mark["type"], "errorbar")
            self.assertEqual(mark["color"], "#1e293b")
            self.assertEqual(mark["size"], 6)
            self.assertEqual(mark["thickness"], 1)
            self.assertEqual(mark["rule"]["strokeWidth"], 1)
        self.assertEqual(
            horizontal["transform"],
            [
                {
                    "filter": "datum.x_low !== datum.x_high || datum.x_low !== datum.x"
                }
            ],
        )
        self.assertIn("modeled outcomes", spec["title"]["subtitle"][1])

        no_bars = tradespace(
            self.summaries,
            scenario="long_outage",
            min_feasibility=0,
            x=self.x,
            y=self.y,
        ).to_dict()
        self.assertEqual(
            [v["mark"]["type"] for v in no_bars["layer"]],
            ["line", "circle", "point"],
        )
        self.assertNotIn(
            "modeled outcomes", " ".join(no_bars["title"]["subtitle"])
        )

    def test_theme_changes_marks_without_changing_tradespace_data(self):
        theme = Theme(
            point_color="#008800",
            pareto_color="#770077",
            ineligible_color="#555555",
            interval_color="#226688",
            stroke_width_scale=1.5,
            point_size_scale=2,
            interval_style="capped",
            interval_opacity=0.5,
            interval_cap_size=12,
            interval_stroke_width=1.5,
        )
        chart = tradespace(
            self.summaries,
            scenario="long_outage",
            x=self.x,
            y=self.y,
            intervals=True,
            min_feasibility=0,
            theme=theme,
        )
        spec = chart.to_dict()
        default = tradespace(
            self.summaries,
            scenario="long_outage",
            x=self.x,
            y=self.y,
            intervals=True,
            min_feasibility=0,
        ).to_dict()
        self.assertEqual(default["datasets"], spec["datasets"])
        vertical, horizontal, front, dots, _ = spec["layer"]
        for layer, direction in (
            (vertical, "vertical"),
            (horizontal, "horizontal"),
        ):
            self.assertEqual(layer["mark"]["type"], "errorbar")
            self.assertEqual(layer["mark"]["orient"], direction)
            self.assertEqual(layer["mark"]["rule"]["strokeWidth"], 2.25)
            self.assertEqual(layer["mark"]["thickness"], 2.25)
            self.assertEqual(layer["mark"]["ticks"]["opacity"], 0.5)
            self.assertEqual(layer["mark"]["size"], 12)
            self.assertEqual(layer["mark"]["color"], theme.interval_color)
        self.assertEqual(vertical["encoding"]["y2"]["field"], "y_high")
        self.assertEqual(horizontal["encoding"]["x2"]["field"], "x_high")
        self.assertEqual(front["mark"]["strokeWidth"], 3)
        self.assertEqual(front["mark"]["color"], theme.pareto_color)
        self.assertEqual(dots["mark"]["size"], 140)
        self.assertEqual(
            dots["encoding"]["color"]["scale"]["range"],
            [theme.pareto_color, theme.point_color, theme.ineligible_color],
        )
        with tempfile.TemporaryDirectory() as directory:
            svg, _ = export_chart(chart, Path(directory), name="themed")
            artwork = svg.read_text(encoding="utf-8")
            self.assertIn(f'fill="{theme.interval_color}"', artwork)
            self.assertIn(f'stroke="{theme.interval_color}"', artwork)

    def test_theme_styles_a_categorical_field_but_leaves_explicit_encodings(
        self,
    ):
        data = alt.InlineData(values=[{"x": 1, "y": 2, "array": "body"}])
        x, y = alt.X("x:Q"), alt.Y("y:Q")
        theme = Theme(palette=("#112233", "#aabbcc"))
        color = plot_dots(data, x=x, y=y, color="array", theme=theme)
        encoding = color.to_dict()["encoding"]["color"]
        self.assertEqual(encoding["field"], "array")
        self.assertEqual(encoding["scale"]["range"], list(theme.palette))
        explicit = alt.Color("y:Q", scale=alt.Scale(scheme="viridis"))
        color = plot_dots(data, x=x, y=y, color=explicit, theme=theme)
        self.assertEqual(
            color.to_dict()["encoding"]["color"], explicit.to_dict()
        )

    def test_theme_rejects_invalid_styling(self):
        with self.assertRaisesRegex(ValueError, "palette"):
            Theme(palette=())
        with self.assertRaisesRegex(ValueError, "stroke_width_scale"):
            Theme(stroke_width_scale=0)
        with self.assertRaisesRegex(ValueError, "point_size_scale"):
            Theme(point_size_scale=float("inf"))
        with self.assertRaisesRegex(ValueError, "interval_opacity"):
            Theme(interval_opacity=1.5)
        with self.assertRaisesRegex(ValueError, "interval_stroke_width"):
            Theme(interval_stroke_width=0)

    def test_chart_and_table_agree(self):
        chart = tradespace(
            self.summaries,
            scenario="long_outage",
            x=self.x,
            y=self.y,
            statistic="mean",
            min_feasibility=0.25,
        ).to_dict()
        table = tradespace_table(
            self.summaries,
            scenario="long_outage",
            x=self.x,
            y=self.y,
            statistic="mean",
            min_feasibility=0.25,
        )
        dots = next(
            layer
            for layer in chart["layer"]
            if layer["mark"]["type"] == "circle"
        )
        self.assertEqual(
            list(table.rows), chart["datasets"][dots["data"]["name"]]
        )
        self.assertEqual(table.columns[0].field, "design_id")
        self.assertRegex(str(table.rows[0]["design_id"]), r"^D-\d{3}$")
        self.assertIn(
            "design_id",
            {item["field"] for item in dots["encoding"]["tooltip"]},
        )
        self.assertEqual(table.columns[4].format_spec, ".1%")
        self.assertIsInstance(table.rows[1]["feasibility"], float)

    def test_malformed_table_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "missing"):
            Table((Column("cost", "Cost"),), ({"mass": 10},))

    def test_empty_scenario_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "No summaries"):
            tradespace(self.summaries, scenario="missing", x=self.x, y=self.y)

    def test_static_and_interactive_exports(self):
        chart = tradespace(
            self.summaries, scenario="long_outage", x=self.x, y=self.y
        )
        with tempfile.TemporaryDirectory() as directory:
            svg, html = export_chart(chart, Path(directory), name="workshop")
            svg_text = svg.read_text(encoding="utf-8")
            html_text = html.read_text(encoding="utf-8")
        self.assertIn("<svg", svg_text)
        self.assertIn("reserve_wh", svg_text)
        self.assertIn("vegaEmbed('#vega-chart', spec", html_text)
        if (embedded := re.search(r"const spec = (.*);", html_text)) is None:
            self.fail("missing Vega-Lite specification")
        self.assertEqual(json.loads(embedded[1]), chart.to_dict())
        self.assertNotIn("<script src=", html_text)


if __name__ == "__main__":
    unittest.main()
