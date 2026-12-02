"""Render-ready tests independent of any coursework files."""

import unittest
from dataclasses import replace
from random import Random

from paretorium import (
    Concept,
    ConceptSummary,
    Decision,
    DesignSpace,
    EvaluationResult,
    Metric,
    MetricSummary,
    Option,
)

try:
    import vl_convert as vl

    from paretorium.visualization import (
        DecisionColor,
        Figure,
        ReferenceDesign,
        TradespaceOverlays,
        decision_atlas,
        joint_outcome_atlas,
        joint_outcomes,
        metric_limit_layer,
        outcome_tradespace,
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


_COST = Metric("cost", "USD", objective="min", maximum=6)
_SCORE = Metric("score", "1", objective="max", minimum=4)
_A = Concept({"array": "body", "imager": "detail"})
_B = Concept({"array": "deploy", "imager": "wide"})


def _summary(concept: Concept, cost: float, score: float) -> ConceptSummary:
    return ConceptSummary(
        concept,
        "nominal",
        4,
        1,
        {
            "cost": MetricSummary(cost, cost, cost, cost, 0),
            "score": MetricSummary(score, score, score, score, 0),
        },
    )


def _record(
    concept: Concept,
    sample: int,
    a: float,
    b: float,
    scenario: str = "nominal",
) -> EvaluationResult:
    values = {_COST.id: a, _SCORE.id: b}
    violations = tuple(
        m.id for m in (_COST, _SCORE) if not m.satisfied_by(values[m.id])
    )
    return EvaluationResult(
        concept, scenario, sample, {}, {}, values, violations
    )


class CourseworkViewsTest(unittest.TestCase):
    def test_cloud_preserves_paired_values_and_uses_aligned_margins(self):
        records = (
            _record(_A, 0, 2, 4),
            _record(_A, 1, 3, 6),
            _record(_B, 0, 4, 8),
            _record(_A, 0, 99, 99, "other"),
        )
        chart = outcome_tradespace(
            records,
            scenario="nominal",
            x=_COST,
            y=_SCORE,
            concepts=(_B.id, _A.id),
            show_limits=True,
        )
        spec = chart.to_dict()
        svg = vl.vegalite_to_svg(spec)
        self.assertIn("X-axis titled 'cost (USD)'", svg)
        self.assertIn("Y-axis titled 'score (1)'", svg)
        top, _, body, side = spec["concat"]
        dots = next(
            layer
            for layer in body["layer"]
            if layer.get("mark", {}).get("type") == "circle"
        )
        dataset = dots.get("data", body.get("data", spec.get("data")))["name"]
        rows = spec["datasets"][dataset]
        self.assertEqual(
            [(r["series"], r["sample"], r["x"], r["y"]) for r in rows],
            [("C2", 0, 2, 4), ("C2", 1, 3, 6), ("C1", 0, 4, 8)],
        )
        self.assertEqual(top["mark"]["type"], "boxplot")
        self.assertEqual(side["mark"]["type"], "boxplot")
        self.assertEqual(
            top["encoding"]["x"]["scale"], dots["encoding"]["x"]["scale"]
        )
        self.assertEqual(
            side["encoding"]["y"]["scale"], dots["encoding"]["y"]["scale"]
        )
        self.assertEqual(
            top["encoding"]["color"]["scale"]["domain"], ["C1", "C2"]
        )

    def test_box_margins_crop_the_view_without_removing_samples(self):
        records = (
            _record(_A, 0, 2, 4),
            _record(_A, 1, 3, 6),
            _record(_A, 2, 8, 7),
        )
        auto = outcome_tradespace(
            records,
            scenario="nominal",
            x=_COST,
            y=_SCORE,
            concepts=(_A.id,),
        ).to_dict()
        spec = outcome_tradespace(
            records,
            scenario="nominal",
            x=_COST,
            y=_SCORE,
            concepts=(_A.id,),
            x_domain=(2, 4),
        ).to_dict()
        top, _, middle, side = spec["concat"]
        dots = middle["layer"][0]
        self.assertEqual(top["encoding"]["x"]["scale"]["domain"], [2, 4])
        self.assertEqual(
            top["encoding"]["x"]["scale"], dots["encoding"]["x"]["scale"]
        )
        self.assertEqual(
            side["encoding"]["y"]["scale"],
            auto["concat"][3]["encoding"]["y"]["scale"],
        )
        self.assertEqual(
            side["encoding"]["y"]["scale"], dots["encoding"]["y"]["scale"]
        )
        self.assertEqual(spec["datasets"], auto["datasets"])
        self.assertIn(
            "View clips 1/3 samples", " ".join(spec["title"]["subtitle"])
        )
        vega = vl.vegalite_to_vega(spec)
        self.assertTrue(
            all(mark.get("clip") for mark in vega["marks"][0]["marks"])
        )

    def test_outcome_views_accept_and_display_stable_design_ids(self):
        space = DesignSpace(
            (
                Decision("array", (Option("body"), Option("deploy"))),
                Decision("imager", (Option("detail"), Option("wide"))),
            ),
        )
        a, b = (space.screen(c).concept for c in (_A, _B))
        records = (_record(a, 0, 2, 4), _record(b, 0, 3, 5))
        options = {"scenario": "nominal", "x": _COST, "y": _SCORE}
        chart = outcome_tradespace(
            records, concepts=("D-004", a.id), **options
        )
        body = chart.to_dict()["concat"][2]
        self.assertEqual(
            body["layer"][0]["encoding"]["color"]["scale"]["domain"],
            ["D-004", "D-001"],
        )
        joint = joint_outcomes(records, concept="D-004", **options).to_dict()
        self.assertIn(f"D-004 · {b.id}", joint["title"]["subtitle"])
        with self.assertRaisesRegex(ValueError, "selected twice"):
            outcome_tradespace(records, concepts=("D-001", a.id), **options)

    def test_joint_view_draws_requested_probability_levels_and_normalized_histograms(
        self,
    ):
        rng = Random(42)
        records = tuple(
            _record(_A, i, rng.gauss(4, 1), rng.gauss(7, 1)) for i in range(90)
        )
        spec = joint_outcomes(
            records, scenario="nominal", concept=_A.id, x=_COST, y=_SCORE
        ).to_dict()
        top, _, middle, side = spec["concat"]
        contour = next(
            layer
            for layer in middle["layer"]
            if layer["mark"]["type"] == "line"
        )
        rows = spec["datasets"][contour["data"]["name"]]
        self.assertEqual({r["coverage"] for r in rows}, {0.50, 0.75, 0.90})
        self.assertEqual(top["layer"][0]["encoding"]["y2"]["datum"], 0)
        self.assertEqual(side["layer"][0]["encoding"]["x2"]["datum"], 0)
        self.assertEqual(
            side["layer"][1]["encoding"]["order"]["field"], "value"
        )
        for margin in (top, side):
            histogram, smooth = margin["layer"]
            self.assertEqual(histogram["mark"]["type"], "bar")
            self.assertEqual(smooth["mark"]["type"], "line")
            rows = spec["datasets"][histogram["data"]["name"]]
            self.assertAlmostEqual(
                sum((row["hi"] - row["lo"]) * row["density"] for row in rows),
                1,
            )

        cropped = joint_outcomes(
            records,
            scenario="nominal",
            concept=_A.id,
            x=_COST,
            y=_SCORE,
            x_domain=(3.5, 4.5),
            y_domain=(6.5, 7.5),
        ).to_dict()
        cropped_contour = next(
            layer
            for layer in cropped["concat"][2]["layer"]
            if layer["mark"]["type"] == "line"
        )
        self.assertTrue(cropped_contour["mark"]["clip"])
        self.assertEqual(
            spec["datasets"][contour["data"]["name"]],
            cropped["datasets"][cropped_contour["data"]["name"]],
        )
        self.assertIn(
            "View clips contours", " ".join(cropped["title"]["subtitle"])
        )

    def test_cropped_histograms_use_total_sample_count_even_with_no_visible_samples(
        self,
    ):
        records = (
            _record(_A, 0, 0, 10),
            _record(_A, 1, 2, 12),
            _record(_A, 2, 3, 13),
        )
        spec = joint_outcomes(
            records,
            scenario="nominal",
            concept=_A.id,
            x=_COST,
            y=_SCORE,
            x_domain=(1, 3),
            y_domain=(0, 2),
            bins=2,
            probability_levels=(),
        ).to_dict()
        for index, fraction in ((0, 2 / 3), (3, 0)):
            hist = spec["concat"][index]["layer"][0]
            rows = spec["datasets"][hist["data"]["name"]]
            self.assertAlmostEqual(
                sum((r["hi"] - r["lo"]) * r["density"] for r in rows),
                fraction,
            )
        self.assertIn("View clips 3/3 samples", vl.vegalite_to_svg(spec))

    def test_joint_outcome_atlas_uses_selected_panels_and_shared_scales(self):
        space = DesignSpace(
            (
                Decision("array", (Option("body"), Option("deploy"))),
                Decision("imager", (Option("detail"), Option("wide"))),
            ),
        )
        concept = space.screen(_A).concept
        rng = Random(32)
        records = tuple(
            _record(
                concept, i, rng.gauss(cost, 1), rng.gauss(score, 1), scenario
            )
            for scenario, cost, score in (
                ("nominal", 12, 10),
                ("constrained", 18, 8),
            )
            for i in range(40)
        ) + (_record(_B, 0, 10_000, 10_000),)
        atlas = joint_outcome_atlas(
            iter(records),
            panels=(("constrained", "D-001"), ("nominal", concept.id)),
            x=_COST,
            y=_SCORE,
            show_limits=True,
            bins=4,
        )
        self.assertEqual(len(atlas.blocks), 2)
        baseline = []
        for scenario, block in zip(
            ("constrained", "nominal"), atlas.blocks, strict=True
        ):
            assert isinstance(block, Figure)
            spec = block.chart.to_dict()
            self.assertIn(
                f"{scenario} · 40 evaluations", spec["title"]["subtitle"]
            )
            top, _, middle, side = spec["concat"]
            dots, contour = middle["layer"][1:3]
            for index, (axis, density, margin, limit) in enumerate(
                (("x", "y", top, 6), ("y", "x", side, 4))
            ):
                hist = margin["layer"][0]
                scale = hist["encoding"][axis]["scale"]
                self.assertEqual(scale, dots["encoding"][axis]["scale"])
                lo, hi = scale["domain"]
                self.assertLess(lo, limit)
                self.assertLess(hi, 100)
                self.assertTrue(
                    all(
                        lo < r[axis] < hi
                        for r in spec["datasets"][contour["data"]["name"]]
                    )
                )
                edges = [
                    (r["lo"], r["hi"])
                    for r in spec["datasets"][hist["data"]["name"]]
                ]
                actual = (scale, hist["encoding"][density]["scale"], edges)
                if scenario == "constrained":
                    baseline.append(actual)
                else:
                    self.assertEqual(actual, baseline[index])
            self.assertIn("Joint outcomes", vl.vegalite_to_svg(spec))

    def test_atlas_respects_explicit_ranges_and_validates_panel_selection(
        self,
    ):
        records = (_record(_A, 0, 3, 5), _record(_B, 0, 8, 15))
        atlas = joint_outcome_atlas(
            records,
            panels=(("nominal", _A.id), ("nominal", _B.id)),
            x=_COST,
            y=_SCORE,
            x_domain=(1, 7),
            probability_levels=(),
        )
        for block in atlas.blocks:
            assert isinstance(block, Figure)
            spec = block.chart.to_dict()
            margin = spec["concat"][0]["layer"][0]
            self.assertEqual(
                margin["encoding"]["x"]["scale"]["domain"], [1, 7]
            )
        for panels, error in (
            ((), "at least one outcome panel"),
            ((("nominal", _A.id),) * 2, "without repeats"),
            ((("unknown", _A.id),), "No evaluations.*unknown"),
        ):
            with (
                self.subTest(panels=panels),
                self.assertRaisesRegex(ValueError, error),
            ):
                joint_outcome_atlas(records, panels=panels, x=_COST, y=_SCORE)

    def test_joint_view_explains_why_degenerate_data_have_no_contours(self):
        for records in (
            tuple(_record(_A, i, 4, i) for i in range(32)),
            tuple(_record(_A, i, i, 2 * i + 3) for i in range(32)),
            (_record(_A, 0, 4, 5),),
        ):
            with self.subTest(samples=len(records)):
                spec = joint_outcomes(
                    records,
                    scenario="nominal",
                    concept=_A.id,
                    x=_COST,
                    y=_SCORE,
                ).to_dict()
                self.assertIn(
                    "Joint contours omitted",
                    " ".join(spec["title"]["subtitle"]),
                )
                self.assertEqual(
                    [
                        layer["mark"]["type"]
                        for layer in spec["concat"][2]["layer"]
                    ],
                    ["circle", "point"],
                )

    def test_outcome_utopia_marker_renders_in_the_main_panel(self):
        records = (_record(_A, 0, 2, 4), _record(_A, 1, 3, 5))
        # Right and bottom use the subpanel's width and height.
        for chart in (
            outcome_tradespace(
                records,
                scenario="nominal",
                x=_SCORE,
                y=_COST,
                concepts=(_A.id,),
            ),
            joint_outcomes(
                records, scenario="nominal", x=_SCORE, y=_COST, concept=_A.id
            ),
        ):
            self.assertRegex(
                vl.vegalite_to_svg(chart.to_dict()),
                r'<path[^>]*aria-label="[^"]*Utopia point[^"]*"[^>]*transform="translate\(412,277\)"',
            )

        for chart in (
            outcome_tradespace(
                records,
                scenario="nominal",
                x=_SCORE,
                y=_COST,
                concepts=(_A.id,),
                show_ideal=False,
            ),
            joint_outcomes(
                records,
                scenario="nominal",
                x=replace(_SCORE, objective=None),
                y=_COST,
                concept=_A.id,
            ),
        ):
            spec = chart.to_dict()
            self.assertEqual(
                [
                    layer["mark"]["type"]
                    for layer in spec["concat"][2]["layer"]
                ],
                ["circle"],
            )
            self.assertNotIn(
                "utopia point", " ".join(spec["title"]["subtitle"])
            )

    def test_dropdown_is_semantic_and_pair_has_a_separate_front(self):
        summaries = (_summary(_A, 5, 5), _summary(_B, 3, 7))
        picker = tradespace(
            summaries,
            scenario="nominal",
            x=_COST,
            y=_SCORE,
            decision_color=DecisionColor("imager", interactive=True),
        ).to_dict()
        (parameter,) = picker["params"]
        self.assertEqual(parameter["value"], "imager")
        self.assertEqual(parameter["bind"]["options"], ["array", "imager"])
        picker_dots = next(
            layer
            for layer in picker["layer"]
            if layer["mark"]["type"] == "circle"
        )
        self.assertIn(
            "color_decision", picker_dots["transform"][0]["calculate"]
        )
        pair = tradespace(
            summaries,
            scenario="nominal",
            x=_COST,
            y=_SCORE,
            decision_color=DecisionColor(
                ("imager", "array"), highlight={"array": "body"}
            ),
        ).to_dict()
        overall, dots, subset, _ = pair["layer"]
        self.assertEqual(
            pair["datasets"][overall["data"]["name"]][0]["concept"], _B.id
        )
        self.assertEqual(
            pair["datasets"][subset["data"]["name"]], [{"x": 5, "y": 5}]
        )
        self.assertIn("condition", dots["encoding"]["opacity"])
        self.assertIn("imager=detail / array=body", str(pair["datasets"]))
        atlas = decision_atlas(
            summaries,
            scenario="nominal",
            x=_COST,
            y=_SCORE,
            pairs=True,
            overlays=TradespaceOverlays(show_limits=True),
        )
        self.assertEqual(len(atlas.blocks), 3)
        for block in atlas.blocks:
            assert isinstance(block, Figure)
            spec = block.chart.to_dict()
            self.assertEqual(
                [part["mark"]["type"] for part in spec["layer"][0]["layer"]],
                ["rect", "rule", "rule"],
            )

    def test_summary_crop_keeps_hidden_concepts_in_pareto_ranking(self):
        spec = tradespace(
            (_summary(_A, 5, 5), _summary(_B, 3, 7)),
            scenario="nominal",
            x=_COST,
            y=_SCORE,
            x_domain=(4, 8),
            intervals=True,
            overlays=TradespaceOverlays(
                show_limits=True, references=(ReferenceDesign("Ref", 5, 10),)
            ),
            decision_color=DecisionColor("imager", interactive=True),
        ).to_dict()
        limits, xbar, ybar, front, dots, references, _ = spec["layer"]
        self.assertEqual(
            spec["datasets"][front["data"]["name"]][0]["concept"], _B.id
        )
        self.assertTrue(
            all(
                layer["mark"]["clip"]
                for layer in (xbar, ybar, front, dots, *references["layer"])
            )
        )
        self.assertEqual(dots["encoding"]["x"]["scale"]["domain"], [4, 8])
        self.assertGreater(dots["encoding"]["y"]["scale"]["domain"][1], 10)
        self.assertEqual(
            limits["layer"][0]["encoding"]["x"]["scale"]["domain"], [4, 8]
        )
        self.assertIn(
            "View clipped; Pareto ranking uses the full comparison",
            vl.vegalite_to_svg(spec),
        )

    def test_axis_bounds_must_be_finite_and_ordered(self):
        records = (_record(_A, 0, 3, 5),)
        with self.assertRaisesRegex(ValueError, "x domain must be increasing"):
            outcome_tradespace(
                records,
                scenario="nominal",
                x=_COST,
                y=_SCORE,
                concepts=(_A.id,),
                x_domain=(2, 2),
            )
        with self.assertRaisesRegex(ValueError, "y domain upper bound"):
            joint_outcomes(
                records,
                scenario="nominal",
                x=_COST,
                y=_SCORE,
                concept=_A.id,
                y_domain=(0, float("inf")),
            )
        with self.assertRaisesRegex(ValueError, "x domain must be increasing"):
            tradespace(
                (_summary(_A, 3, 5),),
                scenario="nominal",
                x=_COST,
                y=_SCORE,
                x_domain=(7, 3),
            )

    def test_no_go_regions_do_not_overlap_and_benchmarks_are_not_candidates(
        self,
    ):
        spec = metric_limit_layer(
            _COST, _SCORE, x_domain=(0, 10), y_domain=(0, 10)
        ).to_dict()
        rect, vertical, horizontal = spec["layer"]
        self.assertEqual(
            spec["datasets"][rect["data"]["name"]],
            [
                {"x0": 6, "x1": 10, "y0": 0, "y1": 10},
                {"x0": 0, "x1": 6, "y0": 0, "y1": 4},
            ],
        )
        self.assertEqual(vertical["encoding"]["x"]["field"], "bound")
        self.assertEqual(vertical["encoding"]["y"]["field"], "start")
        self.assertEqual(vertical["encoding"]["y2"]["field"], "end")
        self.assertEqual(horizontal["encoding"]["y"]["field"], "bound")
        self.assertEqual(horizontal["encoding"]["x"]["field"], "start")
        self.assertEqual(horizontal["encoding"]["x2"]["field"], "end")
        for rule, expected in (
            (vertical, (6, 4, 10)),
            (horizontal, (4, 0, 6)),
        ):
            (row,) = spec["datasets"][rule["data"]["name"]]
            self.assertEqual(
                (row["bound"], row["start"], row["end"]), expected
            )
        chart = tradespace(
            (_summary(_A, 5, 5),),
            scenario="nominal",
            x=_COST,
            y=_SCORE,
            overlays=TradespaceOverlays(
                show_limits=True,
                references=(ReferenceDesign("Ideal benchmark", 2, 9),),
            ),
        ).to_dict()
        _, front, _, refs, ideal = chart["layer"]
        self.assertEqual(len(chart["datasets"][front["data"]["name"]]), 1)
        self.assertEqual(refs["layer"][1]["mark"]["type"], "text")
        self.assertEqual(ideal["encoding"]["x"]["value"], 0)
        self.assertEqual(ideal["encoding"]["y"]["value"], 0)
        self.assertEqual(ideal["mark"]["xOffset"], 13)
        self.assertEqual(ideal["mark"]["yOffset"], 13)

    def test_limits_omit_rules_in_a_fully_excluded_view(self):
        spec = metric_limit_layer(
            _COST, _SCORE, x_domain=(7, 10), y_domain=(0, 10)
        ).to_dict()
        (shading,) = spec["layer"]
        self.assertEqual(shading["mark"]["type"], "rect")
        data = shading.get("data", spec.get("data"))
        self.assertEqual(
            spec["datasets"][data["name"]],
            [{"x0": 7, "x1": 10, "y0": 0, "y1": 10}],
        )

    def test_utopia_point_is_shown_by_default_and_can_be_hidden(self):
        summaries = (_summary(_A, 5, 5), _summary(_B, 3, 7))
        options = {"scenario": "nominal", "x": _SCORE, "y": _COST}
        default = tradespace(summaries, **options).to_dict()
        without_star = tradespace(
            summaries, **options, overlays=TradespaceOverlays(show_ideal=False)
        ).to_dict()

        self.assertEqual(default["layer"][:-1], without_star["layer"])
        self.assertRegex(
            vl.vegalite_to_svg(default),
            r'<path[^>]*aria-label="[^"]*Utopia point[^"]*"[^>]*transform="translate\(447,307\)"',
        )
        self.assertNotIn("Utopia point", vl.vegalite_to_svg(without_star))
