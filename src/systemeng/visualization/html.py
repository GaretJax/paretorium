"""Publish charts and semantic tables as a standalone HTML report."""

import json
from html import escape
from pathlib import Path

import vl_convert as vl

from ._table_html import TABLE_SCRIPT, TABLE_STYLE, table_html
from .report import Figure, Report, Section
from .tables import Table

_STYLE = """
  body { margin: 0; background: #fff; color: #162435; font: 1rem/1.55 system-ui, sans-serif; }
  main { max-width: 70rem; padding: 2rem; margin: 0 auto; }
  h1, h2 { line-height: 1.25; }
  h2 { border-bottom: 1px solid #cbd5e1; padding-bottom: .4rem; }
  section { margin-top: 2.5rem; }
  figure { margin: 1.25rem 0; }
  .chart { overflow-x: auto; }
  figcaption, caption { color: #475569; font-size: .925rem; text-align: left; }

  /* Vega Tooltip normally makes value cells blocks, not table cells. */
  #vg-tooltip-element.visible table { border-collapse: collapse; }
  #vg-tooltip-element.visible table tr + tr { border-top: 1px solid #e2e8f0; }
  #vg-tooltip-element.visible table td { vertical-align: top; }
  #vg-tooltip-element.visible table td.value {
    display: table-cell;
    overflow-wrap: anywhere;
  }
"""


def export_html(report: Report, path: Path) -> Path:
    """Render HTML with interactive Vega-Lite charts and sortable, searchable tables.

    Args:
        report: Sections containing charts and tables. Chart tooltips and
            other Vega-Lite interactions remain available.
        path: Output HTML filename. Parent directories are created.

    Returns:
        The output path. The runtime is bundled once; use inline chart data
        for an offline report.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(_render_html(report), encoding="utf-8")
    return path


def _render_html(content: Report | Section | Figure | Table) -> str:
    body = ["<main>"]
    specs = []
    has_table_controls = False

    def add_block(block: Figure | Table) -> None:
        nonlocal has_table_controls
        if isinstance(block, Figure):
            chart_id = f"chart-{len(specs) + 1}"
            specs.append(block.chart.to_dict())
            body.append(f'<figure><div class="chart" id="{chart_id}"></div>')
            if block.caption:
                body.append(
                    f"<figcaption>{escape(block.caption)}</figcaption>"
                )
            body.append("</figure>")
        else:
            body.append(table_html(block))
            has_table_controls = has_table_controls or bool(block.rows)

    def add_section(section: Section) -> None:
        body.append(f"<section><h2>{escape(section.title)}</h2>")
        if section.introduction:
            body.append(f"<p>{escape(section.introduction)}</p>")
        for block in section.blocks:
            add_block(block)
        body.append("</section>")

    if isinstance(content, Report):
        title = content.title
        body.append(f"<h1>{escape(title)}</h1>")
        if content.introduction:
            body.append(f"<p>{escape(content.introduction)}</p>")
        for section in content.sections:
            add_section(section)
    elif isinstance(content, Section):
        title = content.title
        add_section(content)
    else:
        title = content.caption or "Study visualization"
        add_block(content)
    body.append("</main>")

    scripts = f"<script>{TABLE_SCRIPT}</script>" if has_table_controls else ""
    if specs:
        payload = json.dumps(specs, allow_nan=False).replace("<", "\\u003c")
        bundle = vl.javascript_bundle("window.vegaEmbed = vegaEmbed;")
        scripts += (
            f"<script>{bundle}</script>"
            f'<script type="application/json" id="chart-specs">{payload}</script>'
            "<script>"
            "JSON.parse(document.getElementById('chart-specs').textContent)"
            ".forEach((spec, i) => {"
            "const el = document.getElementById('chart-' + (i + 1));"
            "vegaEmbed(el, spec, {renderer: 'svg', actions: false})"
            ".catch(error => {el.textContent = 'Chart could not be rendered.';"
            "console.error(error);});"
            "});"
            "</script>"
        )

    return (
        '<!doctype html>\n<html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        f"<title>{escape(title)}</title>"
        f"<style>{_STYLE}{TABLE_STYLE}</style></head>"
        f"<body>{'\n'.join(body)}{scripts}</body></html>"
    )
