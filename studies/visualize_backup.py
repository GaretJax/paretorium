"""Export the workshop tradespace and report with the visualization extra."""

from pathlib import Path

from paretorium import summarize
from paretorium.visualization import (
    Figure,
    Report,
    Section,
    TradespaceOverlays,
    export_chart,
    export_html,
    export_pdf,
    parameter_atlas,
    tradespace,
    tradespace_table,
)

from .example_backup import study


def main() -> None:
    metrics = {metric.id: metric for metric in study.metrics}
    summaries = summarize(study.run(samples=500, seed=42).evaluations)
    scenario = "short_outage"
    cost, reserve = metrics["cost_usd"], metrics["reserve_wh"]
    chart = tradespace(
        summaries,
        scenario=scenario,
        x=cost,
        y=reserve,
        overlays=TradespaceOverlays(show_limits=True),
    )
    table = tradespace_table(summaries, scenario=scenario, x=cost, y=reserve)
    report = Report(
        "Workshop backup review",
        (
            Section("Short outage", (Figure(chart), table)),
            parameter_atlas(study),
        ),
        introduction="500 illustrative samples per concept and scenario (seed 42).",
    )
    directory = Path("runs/workshop-visualization")
    for path in export_chart(chart, directory, name="tradespace"):
        print(path)
    print(export_html(report, directory / "report.html"))
    print(export_pdf(report, directory / "report.pdf"))


if __name__ == "__main__":
    main()
