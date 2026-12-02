"""Validate and run a trusted Python study definition."""

import argparse
import importlib
import json
import platform
from dataclasses import asdict
from pathlib import Path
from typing import Any

from .analysis import Statistic, pareto_front, summarize
from .interchange import export_run_csv
from .study import EvaluationError, RunResult, Study


def load_study(reference: str) -> Study:
    module, sep, attr = reference.partition(":")
    if not module or (sep and not attr):
        raise ValueError("Specify a Python module or module:attribute")
    study = getattr(importlib.import_module(module), attr or "study")
    if not isinstance(study, Study):
        raise TypeError(f"{reference!r} does not refer to a paretorium.Study")
    return study


def document(
    study: Study,
    result: RunResult,
    reference: str,
    *,
    statistic: Statistic,
    min_feasibility: float,
    include_samples: bool,
) -> dict[str, Any]:
    summaries = summarize(result.evaluations)
    fronts = {
        case.id: pareto_front(
            summaries,
            study.metrics,
            scenario=case.id,
            statistic=statistic,
            min_feasibility=min_feasibility,
        )
        for case in study.scenarios
    }
    return {
        "schema_version": 1,
        "study": study.id,
        "module": reference,
        "python": platform.python_version(),
        "seed": result.seed,
        "samples_per_concept_scenario": result.samples,
        # Utility callbacks live in the study source, not the result document.
        "metrics": [
            {
                "id": metric.id,
                "units": metric.units,
                "objective": metric.objective,
                "minimum": metric.minimum,
                "maximum": metric.maximum,
                "name": metric.name,
            }
            for metric in study.metrics
        ],
        "parameters": [
            {"id": p.id, "name": p.name, "units": p.units, "source": p.source}
            for p in study.parameters
        ],
        "scenarios": [
            {"id": s.id, "name": s.name, "source": s.source}
            for s in study.scenarios
        ],
        "rejected": [
            {
                "concept": choice.concept.id,
                "design_id": choice.concept.design_id,
                "choices": dict(choice.concept.choices),
                "rules": [
                    {"id": r.id, "reason": r.reason}
                    for r in choice.rejected_by
                ],
            }
            for choice in result.rejected
        ],
        "summaries": [
            {
                "concept": row.concept.id,
                "design_id": row.concept.design_id,
                "choices": dict(row.concept.choices),
                "scenario": row.scenario_id,
                "samples": row.samples,
                "feasibility_rate": row.feasibility_rate,
                "metrics": {k: asdict(v) for k, v in row.metrics.items()},
            }
            for row in summaries
        ],
        "pareto": {
            "statistic": statistic,
            "min_feasibility": min_feasibility,
            "by_scenario": {
                case: [row.concept.id for row in front]
                for case, front in fronts.items()
            },
            "design_ids_by_scenario": {
                case: [row.concept.design_id for row in front]
                for case, front in fronts.items()
            },
        },
        **(
            {
                "evaluations": [
                    {
                        "concept": row.concept.id,
                        "design_id": row.concept.design_id,
                        "scenario": row.scenario_id,
                        "sample": row.sample_index,
                        "parameters": dict(row.parameters),
                        "outputs": dict(row.outputs),
                        "metrics": dict(row.metrics),
                        "violations": row.violations,
                    }
                    for row in result.evaluations
                ]
            }
            if include_samples
            else {}
        ),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "study", help="Python module[:attribute]; default attribute: study"
    )
    parser.add_argument(
        "--check", action="store_true", help="validate without sampling"
    )
    parser.add_argument("--samples", type=int, default=1)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument(
        "--statistic", choices=("mean", "p05", "p50", "p95"), default="mean"
    )
    parser.add_argument("--min-feasibility", type=float, default=1.0)
    parser.add_argument("--summary-only", action="store_true")
    parser.add_argument("--format", choices=("json", "csv"), default="json")
    parser.add_argument(
        "--out",
        type=Path,
        help="JSON output file (default: stdout) or CSV output directory",
    )
    args = parser.parse_args()
    out: Path | None = args.out
    try:
        study = load_study(args.study)
        if args.check:
            study.validate()
            print(f"Validated {study.id}")
            return
        if not 0 <= args.min_feasibility <= 1:
            raise ValueError("min-feasibility must be in [0, 1]")
        csv_directory = out if args.format == "csv" else None
        if args.format == "csv" and csv_directory is None:
            parser.error("--format csv requires --out DIRECTORY")
        result = study.run(samples=args.samples, seed=args.seed)
        if csv_directory is not None:
            export_run_csv(
                study,
                result,
                csv_directory,
                statistic=args.statistic,
                min_feasibility=args.min_feasibility,
                include_samples=not args.summary_only,
                module=args.study,
            )
            return
        rendered = json.dumps(
            document(
                study,
                result,
                args.study,
                statistic=args.statistic,
                min_feasibility=args.min_feasibility,
                include_samples=not args.summary_only,
            ),
            indent=2,
            allow_nan=False,
        )
        if out is None:
            print(rendered)
        else:
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(rendered + "\n", encoding="utf-8")
    except (
        ImportError,
        AttributeError,
        OSError,
        ValueError,
        TypeError,
        EvaluationError,
    ) as exc:
        parser.exit(2, f"paretorium: {exc}\n")


if __name__ == "__main__":
    main()
