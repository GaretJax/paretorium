import json
import runpy
import unittest
from html.parser import HTMLParser
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import cast
from unittest.mock import patch

try:
    import altair as alt
    import IPython.display  # noqa: F401 - skip tests without the notebook extra

    from paretorium.visualization import (
        Column,
        Figure,
        Report,
        Section,
        Table,
        display_notebook,
    )
except ModuleNotFoundError as exc:
    if exc.name not in {
        "IPython",
        "altair",
        "vl_convert",
        "reportlab",
        "pypdf",
    }:
        raise
    raise unittest.SkipTest("install the notebook extra") from exc


class _FrameParser(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.frames = []
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        if tag == "iframe":
            self.frames.append(dict(attrs))


class NotebookDisplayTest(unittest.TestCase):
    def test_display_accepts_all_visualization_types(self):
        chart = (
            alt.Chart(alt.InlineData(values=[{"x": 1}]))
            .mark_point()
            .encode(x="x:Q")
        )
        figure = Figure(chart, "<caption to escape>")
        table = Table((Column("name", "Design"),), ({"name": "D-001"},))
        section = Section("Comparison", (figure, table))
        report = Report("Review", (section,))
        for content in (chart, figure, table, section, report):
            with (
                self.subTest(kind=type(content).__name__),
                patch("IPython.display.display") as emit,
            ):
                self.assertIsNone(display_notebook(content, height=400))
                emit.assert_called_once()
                [frame] = _FrameParser(emit.call_args.args[0].data).frames
                self.assertEqual(frame["sandbox"], "allow-scripts")
                self.assertIn("height: 400px", frame["style"])
                page = frame["srcdoc"]
                self.assertEqual(
                    'id="chart-specs"' in page, content is not table
                )
                self.assertEqual(
                    (
                        'class="table-controls"' in page
                        and "function orderRows()" in page
                    ),
                    isinstance(content, (Table, Section, Report)),
                )
                self.assertNotIn("<script src=", page)
                if isinstance(content, (Figure, Section, Report)):
                    self.assertIn("&lt;caption to escape&gt;", page)

    def test_rejects_invalid_height_and_content(self):
        table = Table((Column("name", "Design"),), ())
        for height in (0, -1, 1.5, True):
            with (
                self.subTest(height=height),
                self.assertRaisesRegex(ValueError, "height"),
            ):
                display_notebook(table, height=cast(int, height))
        with self.assertRaisesRegex(TypeError, "Altair chart"):
            display_notebook(cast(Table, object()))

    def test_colab_download_contains_no_saved_results(self):
        root = Path(__file__).resolve().parents[1]
        path = root / "docs/downloads/pearl-speed-power.ipynb"
        notebook = json.loads(path.read_text(encoding="utf-8"))
        for cell in notebook["cells"]:
            self.assertIn(cell["cell_type"], ("code", "markdown"))
            if cell["cell_type"] == "code":
                self.assertEqual(cell["outputs"], [])
                self.assertIsNone(cell["execution_count"])

    def test_colab_lesson_runs_without_the_install_cell(self):
        root = Path(__file__).resolve().parents[1]
        path = root / "docs/downloads/pearl-speed-power.ipynb"
        notebook = json.loads(path.read_text(encoding="utf-8"))
        lesson = "\n\n".join(
            "".join(cell["source"])
            for cell in notebook["cells"]
            if cell["cell_type"] == "code"
            and "skip-execution" not in cell["metadata"].get("tags", [])
        )
        with (
            TemporaryDirectory() as directory,
            patch("IPython.display.display") as emit,
        ):
            script = Path(directory) / "lesson.py"
            script.write_text(lesson, encoding="utf-8")
            namespace = runpy.run_path(str(script))
        self.assertEqual(emit.call_count, 7)
        self.assertEqual(namespace["selected"], ("D-003", "D-004"))
        self.assertEqual(len(namespace["result"].evaluations), 8 * 2 * 128)
        d3 = {
            row.scenario_id: row.feasibility_rate
            for row in namespace["summaries"]
            if row.concept.design_id == "D-003"
        }
        self.assertEqual(d3, {"calm": 120 / 128, "head_sea": 0})
