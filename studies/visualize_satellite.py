"""Publish the same synthetic satellite report to HTML and PDF."""

import argparse
from dataclasses import replace
from pathlib import Path

from paretorium import (
    Concept,
    ConceptSummary,
    EvaluationResult,
    Metric,
    architectural_importance,
    summarize,
)
from paretorium.visualization import (
    DEFAULT_THEME,
    DecisionColor,
    Figure,
    ReferenceDesign,
    Report,
    Section,
    Theme,
    TradespaceOverlays,
    architectural_importance_section,
    comparison_grid,
    export_html,
    export_pdf,
    joint_outcome_atlas,
    model_dag,
    outcome_tradespace,
    parameter_atlas,
    tradespace,
    tradespace_table,
    utility_curve,
)

from .example_satellite import study

_LIMIT_OVERLAYS = TradespaceOverlays(show_limits=True)


def build_report(
    *,
    samples: int = 128,
    seed: int = 42,
    intervals: bool = False,
    theme: Theme = DEFAULT_THEME,
) -> Report:
    """Run once and assemble the review, with optional bars on the grid only."""
    result = study.run(samples=samples, seed=seed)
    summaries = summarize(result.evaluations)
    metrics = {m.id: m for m in study.metrics}
    sections = []
    for scenario in study.scenarios:
        cost, resolution, area = (
            metrics[key] for key in ("cost", "resolution", "delivered_area")
        )
        threshold = 0.9
        sections.append(
            Section(
                scenario.name,
                (
                    Figure(
                        tradespace(
                            summaries,
                            scenario=scenario.id,
                            x=cost,
                            y=area,
                            min_feasibility=threshold,
                            limit_metrics=study.metrics,
                            overlays=_LIMIT_OVERLAYS,
                            theme=theme,
                        ),
                        "Cost and delivered area. To qualify for the front, a design "
                        "must meet the launch mass, power margin, and delivered area "
                        "limits together in at least 90% of draws.",
                    ),
                    Figure(
                        tradespace(
                            summaries,
                            scenario=scenario.id,
                            x=resolution,
                            y=area,
                            min_feasibility=threshold,
                            limit_metrics=study.metrics,
                            overlays=_LIMIT_OVERLAYS,
                            theme=theme,
                        ),
                        "Resolution and delivered area. Smaller metres per pixel "
                        "means finer ground detail; this front answers a different question.",
                    ),
                    tradespace_table(
                        summaries,
                        scenario=scenario.id,
                        x=cost,
                        y=area,
                        min_feasibility=threshold,
                        limit_metrics=study.metrics,
                    ),
                ),
            )
        )
    sections.extend(
        (
            _decision_section(
                summaries, metrics["cost"], metrics["delivered_area"], theme
            ),
            *_outcome_sections(
                result.evaluations,
                # Prefer higher margin on these charts without making it a Pareto objective.
                replace(metrics["power_margin"], objective="max"),
                metrics["delivered_area"],
                theme,
            ),
            architectural_importance_section(
                architectural_importance(
                    result.evaluations,
                    scenario="nominal",
                    metric=metrics["delivered_area"],
                )
            ),
            _stakeholder_section(summaries, metrics, intervals, theme),
        )
    )
    sections.append(
        Section(
            "Model wiring",
            (
                Figure(
                    model_dag(study, theme=theme),
                    "Parameters and outputs feed the engineering models and "
                    "stakeholder scores. Both scenarios use this same wiring.",
                ),
            ),
            introduction="In HTML, scroll across the graph and hover over boxes "
            "or wires to highlight connections. In PDF, zoom in on the vector figure.",
        )
    )
    sections.append(parameter_atlas(study, theme=theme))
    compatible = len(summaries) // len(study.scenarios)
    return Report(
        "Earth-observation satellite trade study",
        tuple(sections),
        introduction=(
            "Synthetic example; not a mission design. "
            f"{compatible} compatible architectures and {len(result.rejected)} "
            f"screened out. {samples} samples per concept and scenario (seed {seed}). "
            "Each Pareto front is computed on the two displayed objectives."
            + (
                " The comparison grid's bars show p05–p95 modeled outcomes, not confidence intervals."
                if intervals
                else ""
            )
        ),
    )


def _stakeholder_section(
    summaries: tuple[ConceptSummary, ...],
    metrics: dict[str, Metric],
    intervals: bool,
    theme: Theme,
) -> Section:
    curves = (
        (
            "delivered_area",
            (0, 20_000),
            (
                "Coverage scores zero through 3,000 km²/day and reaches full "
                "utility at 15,000 km²/day. Below 3,000 km²/day also fails "
                "the hard coverage limit."
            ),
        ),
        (
            "resolution",
            (0, 12),
            "The science case rewards finer resolution, up to full utility at 2 m.",
        ),
        (
            "power_margin",
            (-10, 45),
            (
                "The smooth PCHIP curve scores 0.6 at 10 W and 1 at 30 W. "
                "Negative margin still fails the hard power limit."
            ),
        ),
    )
    panels = [
        Figure(
            utility_curve(
                metrics[key], domain=domain, show_limits=True, theme=theme
            ),
            caption,
        )
        for key, domain, caption in curves
    ]
    science = replace(metrics["science_value"], objective="max")
    operations = replace(metrics["operations_value"], objective="max")
    panels.append(
        Figure(
            comparison_grid(
                summaries,
                scenario="nominal",
                pairs=(
                    (metrics["cost"], science),
                    (metrics["cost"], operations),
                ),
                color=metrics["power_margin"],
                size=metrics["delivered_area"],
                label_designs=("D-035", "D-071"),
                domains={science.id: (0, 1), operations.id: (0, 1)},
                statistic="mean",
                min_feasibility=0.9,
                intervals=intervals,
                limit_metrics=study.metrics,
                theme=theme,
            ),
            "Science value weights coverage at 70% and resolution at 30%; "
            "operations value weights coverage at 30% and power margin at 70%. "
            "Follow the two labeled designs from the outcome comparison. "
            "Color shows mean power margin, area shows mean coverage, and shape shows comparison status.",
        )
    )
    return Section(
        "Stakeholder utility",
        tuple(panels),
        introduction="The curves express preferences; they do not set feasibility limits. "
        "Both models score each draw, then the nominal grid compares mean scores "
        "against cost. Each front requires 90% sampled feasibility.",
    )


def _decision_section(
    summaries: tuple[ConceptSummary, ...],
    cost: Metric,
    area: Metric,
    theme: Theme,
) -> Section:
    chart = tradespace(
        summaries,
        scenario="nominal",
        x=cost,
        y=area,
        min_feasibility=0.9,
        limit_metrics=study.metrics,
        decision_color=DecisionColor("imager", interactive=True),
        overlays=TradespaceOverlays(
            show_limits=True,
            references=(ReferenceDesign("Illustrative benchmark", 68, 8200),),
        ),
        theme=theme,
    )
    pair = tradespace(
        summaries,
        scenario="nominal",
        x=cost,
        y=area,
        min_feasibility=0.9,
        limit_metrics=study.metrics,
        decision_color=DecisionColor(
            ("imager", "array"),
            highlight={"imager": "wide"},
        ),
        overlays=_LIMIT_OVERLAYS,
        theme=theme,
    )
    return Section(
        "Decision exploration",
        (
            Figure(
                chart,
                "The HTML Color by menu switches decisions. Static output uses the imager. "
                "The illustrative benchmark is not a candidate and does not affect the front.",
            ),
            Figure(
                pair,
                "Color shows imager and array combinations. The accent front is computed "
                "only among wide-imager concepts; the solid front still covers all eligible concepts.",
            ),
        ),
    )


def _outcome_sections(
    evaluations: tuple[EvaluationResult, ...],
    power: Metric,
    area: Metric,
    theme: Theme,
) -> tuple[Section, Section]:
    designs = (
        ("body", "wide", "standard"),
        ("deployable", "wide", "standard"),
        ("deployable", "detail", "fast"),
    )
    concepts = tuple(
        Concept(
            {
                "orbit": "mid",
                "recorder": "large",
                "array": array,
                "imager": imager,
                "radio": radio,
            }
        ).id
        for array, imager, radio in designs
    )
    ids = {r.concept.id: r.concept.design_id for r in evaluations}
    body_wide, deployable_wide, deployable_detail = (
        ids[key] for key in concepts
    )
    cloud = Section(
        "Monte Carlo outcomes",
        (
            Figure(
                outcome_tradespace(
                    evaluations,
                    scenario="nominal",
                    x=power,
                    y=area,
                    concepts=concepts,
                    show_limits=True,
                    theme=theme,
                ),
                f"{body_wide}: wide imager with body array. "
                f"{deployable_wide}: the same choices except for a deployable array. "
                f"{deployable_detail}: detail imager with deployable array and fast radio. "
                "All use mid orbit and a large recorder.",
            ),
        ),
        introduction="Each dot is one evaluation. Shading marks negative power margin "
        "or delivered area below 3,000 km²/day. It does not show the launch mass limit.",
    )
    atlas = joint_outcome_atlas(
        evaluations,
        panels=(("nominal", concepts[0]), ("nominal", concepts[1])),
        x=power,
        y=area,
        show_limits=True,
        theme=theme,
    )
    return cloud, atlas


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--samples", type=int, default=128)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument(
        "--intervals",
        action="store_true",
        help="show p05–p95 outcome bars on the metric comparison grid only",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=Path("runs/satellite-review"),
        help="output directory",
    )
    args = parser.parse_args()
    if args.samples < 1:
        parser.error("--samples must be positive")
    report = build_report(
        samples=args.samples, seed=args.seed, intervals=args.intervals
    )
    print(export_html(report, args.out / "report.html"))
    print(export_pdf(report, args.out / "report.pdf"))


if __name__ == "__main__":
    main()
