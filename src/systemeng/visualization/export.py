"""Standalone deliverables for charts; not a document layout engine."""

from pathlib import Path

import altair as alt
import vl_convert as vl


def export_chart(
    chart: alt.TopLevelMixin, directory: Path, *, name: str
) -> tuple[Path, Path]:
    """Save SVG and interactive HTML from the same Vega-Lite spec.

    The HTML bundles the chart runtime. Supply inline data for an offline
    chart; external data and artwork references are not bundled.

    Args:
        chart: Complete Altair chart, optionally with a top-level theme.
        directory: Destination directory, created if needed.
        name: Plain file stem, without a path.

    Returns:
        SVG and HTML paths, in that order.
    """
    if not name or Path(name).name != name or name in {".", ".."}:
        raise ValueError("name must be a plain file stem")
    svg, html = directory / f"{name}.svg", directory / f"{name}.html"
    spec = chart.to_dict()
    artwork = vl.vegalite_to_svg(spec)
    webpage = vl.vegalite_to_html(spec, bundle=True, renderer="svg")
    directory.mkdir(parents=True, exist_ok=True)
    svg.write_text(artwork, encoding="utf-8")
    html.write_text(webpage, encoding="utf-8")
    return svg, html
