import unittest
from collections import defaultdict
from itertools import pairwise
from unittest.mock import Mock, patch

from paretorium import (
    CompatibilityRule,
    Concept,
    Decision,
    DesignSpace,
    Metric,
    Model,
    Option,
    Parameter,
    Port,
    Study,
)

try:
    import vl_convert

    from paretorium.visualization import model_dag
    from paretorium.visualization.dag import (
        _crossings,
        _extent,
        _is_wire,
        _layer_graph,
        _order_columns,
        _ranks,
        _select_concept,
        _vertical_positions,
        _wiring,
    )
    from studies.example_satellite import study as satellite
except ModuleNotFoundError as exc:
    if exc.name not in {"altair", "vl_convert", "reportlab", "pypdf"}:
        raise
    raise unittest.SkipTest("install the visualization extra") from exc


def layer_rows(spec, mark):
    layer = next(
        layer for layer in spec["layer"] if layer["mark"]["type"] == mark
    )
    return spec["datasets"][layer["data"]["name"]]


def wiring_from_chart(spec):
    nodes = layer_rows(spec, "rect")
    exit_points = {(n["right"], n["y"]): (n["role"], n["id"]) for n in nodes}
    entry_points = {
        (n["left"] - 4, n["y"]): (n["role"], n["id"]) for n in nodes
    }
    paths = defaultdict(list)
    for row in layer_rows(spec, "line"):
        paths[row["edge"]].append((row["x"], row["y"]))
    return {
        (exit_points[points[0]], entry_points[points[-1]])
        for points in paths.values()
    }


class ModelDagTest(unittest.TestCase):
    def test_view_uses_validated_ports_without_running_models(self):
        simulate = Mock(side_effect=AssertionError("must not evaluate"))
        source = Port("source", "W")
        intermediate = Port("intermediate", "W")
        final = Port("final", "W")
        study = Study(
            "ordered_by_dependencies",
            parameters=(Parameter("source", "Source", "W", 3),),
            models=(
                Model("consumer", (intermediate,), (final,), simulate),
                Model("source", (source,), (intermediate,), simulate),
            ),
            metrics=(
                Metric("source", "W"),
                Metric("final", "W", objective="max", minimum=1, maximum=4),
            ),
        )
        spec = model_dag(study).to_dict()
        simulate.assert_not_called()
        self.assertEqual(
            wiring_from_chart(spec),
            {
                (("Parameter", "source"), ("Model", "source")),
                (("Parameter", "source"), ("Metric", "source")),
                (("Model", "source"), ("Output port", "intermediate")),
                (("Output port", "intermediate"), ("Model", "consumer")),
                (("Model", "consumer"), ("Output port", "final")),
                (("Output port", "final"), ("Metric", "final")),
            },
        )
        nodes = layer_rows(spec, "rect")
        final_metric = next(
            n
            for n in nodes
            if n["caption"] == "Metric · W" and n["id"] == "final"
        )
        self.assertEqual(final_metric["details"], "Maximize; ≥ 1; ≤ 4")
        svg = vl_convert.vegalite_to_svg(spec)
        self.assertIn("Model DAG", svg)
        self.assertIn("Output port · W", svg)

    def test_hover_uses_distinct_node_ids_and_styles_arrowheads(self):
        spec = model_dag(satellite).to_dict()
        self.assertEqual(
            {tuple(param["select"]["fields"]) for param in spec["params"]},
            {("node",), ("edge",)},
        )
        nodes = {row["node"] for row in layer_rows(spec, "rect")}
        self.assertIn("Output port:resolution", nodes)
        self.assertIn("Metric:resolution", nodes)
        arrows = {
            row["edge"]: (row["source"], row["target"])
            for row in layer_rows(spec, "point")
        }
        for row in layer_rows(spec, "line"):
            self.assertEqual(
                arrows[row["edge"]], (row["source"], row["target"])
            )
            self.assertIn(row["source"], nodes)
            self.assertIn(row["target"], nodes)
        for mark in ("line", "point"):
            layer = next(l for l in spec["layer"] if l["mark"]["type"] == mark)
            self.assertIn("condition", layer["encoding"]["color"])

    def test_conditional_models_need_a_selected_compatible_concept(self):
        output = Port("power", "W")
        design = DesignSpace(
            decisions=(
                Decision("kind", (Option("a"), Option("b"), Option("c"))),
            ),
            rules=(
                CompatibilityRule(
                    "ban_c", lambda c: c["kind"] != "c", "C is disabled"
                ),
            ),
        )
        study = Study(
            "conditional",
            design_space=design,
            models=(
                Model(
                    "model_a",
                    (),
                    (output,),
                    lambda _, __: {"power": 4},
                    when={"kind": "a"},
                ),
                Model(
                    "model_b",
                    (),
                    (output,),
                    lambda _, __: {"power": 5},
                    when={"kind": "b"},
                ),
            ),
            metrics=(Metric("power", "W"),),
        )
        with self.assertRaisesRegex(ValueError, "Supply a concept"):
            model_dag(study)
        with self.assertRaisesRegex(
            ValueError, "Incompatible concept.*C is disabled"
        ):
            model_dag(study, concept=Concept({"kind": "c"}))
        spec = model_dag(study, concept=Concept({"kind": "b"})).to_dict()
        self.assertIn("D-002", spec["title"]["subtitle"])
        models = [n for n in layer_rows(spec, "rect") if n["role"] == "Model"]
        self.assertEqual([n["id"] for n in models], ["model_b"])
        self.assertEqual(models[0]["details"], "kind=b")

    def test_reduces_crossings_in_satellite_wiring(self):
        concept = _select_concept(satellite, None)
        nodes, edges = _wiring(satellite, satellite._plan(concept).models)
        columns, gaps = _layer_graph(_ranks(nodes, edges), edges)
        baseline = _crossings(columns, gaps)
        optimized = _order_columns(columns, gaps)
        self.assertGreater(baseline, 0)
        self.assertLess(_crossings(optimized, gaps), baseline / 4)
        self.assertEqual(optimized, _order_columns(columns, gaps))
        for original, reordered in zip(columns, optimized, strict=True):
            self.assertCountEqual(original, reordered)
        self.assertEqual(_crossings(columns, gaps), baseline)

    def test_compact_satellite_routes_keep_metric_tails_untangled(self):
        concept = _select_concept(satellite, None)
        nodes, edges = _wiring(satellite, satellite._plan(concept).models)
        ranks = _ranks(nodes, edges)
        columns, gaps = _layer_graph(ranks, edges)
        ordered = _order_columns(columns, gaps)
        y, height = _vertical_positions(ordered, gaps)
        self.assertLess(height, 0.75 * max(map(len, columns)) * 58)
        for rank, column in enumerate(ordered):
            for a, b in pairwise(column):
                space = y[rank, b] - y[rank, a] - _extent(a) - _extent(b)
                gap = 10 if _is_wire(a) or _is_wire(b) else 16
                self.assertGreaterEqual(space + 1e-9, gap)

        area = (
            ("Output port", "delivered_area"),
            ("Metric", "delivered_area"),
        )
        res = (("Output port", "resolution"), ("Metric", "resolution"))
        for rank in range(ranks[area[0]], ranks[area[1]] + 1):
            a = area[0] if rank == ranks[area[0]] else area
            b = res
            if rank == ranks[area[1]]:
                a, b = area[1], res[1]
            self.assertLess(y[rank, a], y[rank, b])

        for key in ("launch_mass", "cost"):
            source = ("Output port", key)
            sink = ("Metric", key)
            track = (source, sink)
            levels = [y[ranks[source], source], y[ranks[sink], sink]]
            levels.extend(
                y[rank, track]
                for rank in range(ranks[source] + 1, ranks[sink])
            )
            self.assertEqual(len(set(levels)), 1)

        inputs = {
            "clear_fraction",
            "imaging_hours",
            "contact_hours",
            "coding_factor",
        }
        exits = [
            abs(y[0, a] - y[1, b])
            for a, b in gaps[0]
            if a[0] == "Parameter" and a[1] in inputs
        ]
        self.assertEqual(len(exits), len(inputs))
        self.assertEqual(max(exits), 0)

    def test_satellite_softens_slopes_without_adding_bends(self):
        concept = _select_concept(satellite, None)
        nodes, edges = _wiring(satellite, satellite._plan(concept).models)
        ranks = _ranks(nodes, edges)
        columns, gaps = _layer_graph(ranks, edges)
        ordered = _order_columns(columns, gaps)
        with patch(
            "paretorium.visualization.dag._soften_slopes",
            side_effect=lambda group, initial, *args: initial,
        ):
            straightened, _ = _vertical_positions(ordered, gaps)
        final, _ = _vertical_positions(ordered, gaps)
        before, after = [], []
        for rank, gap in enumerate(gaps):
            for a, b in gap:
                before.append(
                    straightened[rank, a] - straightened[rank + 1, b]
                )
                after.append(final[rank, a] - final[rank + 1, b])
        for previous, current in zip(before, after, strict=True):
            if previous == 0:
                self.assertEqual(current, 0)
        self.assertLess(sum(v**2 for v in after), sum(v**2 for v in before))

        hardware = ("Model", "hardware")
        altitude = ("Parameter", "altitude_km")
        self.assertEqual(
            final[ranks[hardware], hardware], final[ranks[altitude], altitude]
        )
        delivery = ("Model", "delivery")
        coding = ("Parameter", "coding_factor")
        positions = {final[ranks[coding], coding]}
        positions.update(
            final[rank, (coding, delivery)]
            for rank in range(ranks[coding] + 1, ranks[delivery])
        )
        self.assertEqual(len(positions), 1)
        for key in ("operations_value", "science_value"):
            port, metric = ("Output port", key), ("Metric", key)
            self.assertEqual(
                final[ranks[port], port], final[ranks[metric], metric]
            )

    def test_rejects_invalid_wiring(self):
        bad_metric = Study(
            "missing_metric_producer", metrics=(Metric("absent", "1"),)
        )
        with self.assertRaisesRegex(ValueError, "Missing producer.*absent"):
            model_dag(bad_metric)
        port = Port("loop", "1")
        cycle = Study(
            "cycle",
            models=(
                Model("loop", (port,), (port,), lambda _, values: values),
            ),
        )
        with self.assertRaisesRegex(ValueError, "Model dependency cycle"):
            model_dag(cycle)
        with self.assertRaisesRegex(
            ValueError, "no parameters, models, or metrics"
        ):
            model_dag(Study("empty"))
