"""Export run results and analyses for use in tabular tools."""

import csv
import platform
from collections.abc import Iterable, Sequence
from dataclasses import fields
from pathlib import Path

from .analysis import Statistic, pareto_front, summarize
from .concepts import Concept
from .importance import (
    ArchitecturalImportance,
    OptionImportance,
    PairImportance,
)
from .study import RunResult, Study

type _Cell = str | bool | int | float | None

_SUMMARY_FIELDS = ("mean", "p05", "p50", "p95", "violation_count")
_ID_COLUMNS = ("design_id", "concept")


def export_run_csv(
    study: Study,
    result: RunResult,
    directory: Path,
    *,
    statistic: Statistic = "mean",
    min_feasibility: float = 1.0,
    include_samples: bool = True,
    module: str = "",
) -> Path:
    """Write a UTF-8 CSV bundle from a completed run without rerunning the study.

    Args:
        study: Study definition that produced the run, for metadata and columns.
        result: In-memory results from `Study.run()`.
        directory: A new or empty directory. An existing nonempty directory
            is rejected so stale files cannot be mistaken for current results.
        statistic: Statistic used to compute Pareto membership.
        min_feasibility: Minimum joint feasibility for Pareto eligibility.
        include_samples: Include `evaluations.csv` with inputs, outputs,
            metrics, and failed-limit flags. Summaries are always written.
        module: Optional study module reference to record as provenance.

    Returns:
        The directory containing the CSV files. Missing values are blank;
        potentially formula-like text is prefixed with an apostrophe for
        safer spreadsheet use. The CSV bundle is not a saved-run loader.
    """
    if result.study_id != study.id:
        raise ValueError("Run result belongs to a different study")
    if directory.exists() and (
        not directory.is_dir() or any(directory.iterdir())
    ):
        raise ValueError(
            f"CSV output directory must be new or empty: {directory}"
        )
    summaries = summarize(result.evaluations)
    front = {
        (case.id, row.concept.id)
        for case in study.scenarios
        for row in pareto_front(
            summaries,
            study.metrics,
            scenario=case.id,
            statistic=statistic,
            min_feasibility=min_feasibility,
        )
    }
    choices = tuple(
        sorted(decision.id for decision in study.design_space.decisions)
    )
    design_columns = (*_ID_COLUMNS, *(f"choice.{key}" for key in choices))
    metrics = tuple(metric.id for metric in study.metrics)
    directory.mkdir(parents=True, exist_ok=True)
    _run_metadata(
        directory,
        study,
        result,
        statistic,
        min_feasibility,
        include_samples,
        module,
    )
    _write_csv(
        directory / "summaries.csv",
        (
            *design_columns,
            "scenario",
            "samples",
            "feasibility_rate",
            "pareto",
            *(
                f"metric.{key}.{stat}"
                for key in metrics
                for stat in _SUMMARY_FIELDS
            ),
        ),
        (
            (
                *_design(row.concept, choices),
                row.scenario_id,
                row.samples,
                row.feasibility_rate,
                (row.scenario_id, row.concept.id) in front,
                *(
                    getattr(row.metrics[key], stat)
                    for key in metrics
                    for stat in _SUMMARY_FIELDS
                ),
            )
            for row in summaries
        ),
    )
    _write_csv(
        directory / "rejections.csv",
        (*design_columns, "rule_id", "reason"),
        (
            (*_design(candidate.concept, choices), rule.id, rule.reason)
            for candidate in result.rejected
            for rule in candidate.rejected_by
        ),
    )
    if include_samples:
        _write_evaluations(
            directory, study, result, choices, design_columns, metrics
        )
    return directory


def _run_metadata(
    directory: Path,
    study: Study,
    result: RunResult,
    statistic: Statistic,
    min_feasibility: float,
    include_samples: bool,
    module: str,
) -> None:
    _write_csv(
        directory / "run.csv",
        (
            "schema_version",
            "study",
            "module",
            "python",
            "seed",
            "samples_per_concept_scenario",
            "statistic",
            "min_feasibility",
            "include_samples",
        ),
        [
            (
                1,
                study.id,
                module,
                platform.python_version(),
                result.seed,
                result.samples,
                statistic,
                min_feasibility,
                include_samples,
            )
        ],
    )
    _write_csv(
        directory / "metrics.csv",
        ("id", "name", "units", "objective", "minimum", "maximum"),
        (
            (m.id, m.name, m.units, m.objective, m.minimum, m.maximum)
            for m in study.metrics
        ),
    )
    _write_csv(
        directory / "parameters.csv",
        ("id", "name", "units", "source"),
        ((p.id, p.name, p.units, p.source) for p in study.parameters),
    )
    _write_csv(
        directory / "scenarios.csv",
        ("id", "name", "source"),
        ((s.id, s.name, s.source) for s in study.scenarios),
    )
    _write_csv(
        directory / "ports.csv",
        ("model", "id", "units"),
        (
            (m.id, port.id, port.units)
            for m in study.models
            for port in m.outputs
        ),
    )


def _write_evaluations(
    directory: Path,
    study: Study,
    result: RunResult,
    choices: tuple[str, ...],
    design_columns: tuple[str, ...],
    metrics: tuple[str, ...],
) -> None:
    parameters = tuple(p.id for p in study.parameters)
    outputs = sorted(
        {port.id for model in study.models for port in model.outputs}
    )
    bounded = tuple(
        m.id
        for m in study.metrics
        if m.minimum is not None or m.maximum is not None
    )
    _write_csv(
        directory / "evaluations.csv",
        (
            *design_columns,
            "scenario",
            "sample",
            "feasible",
            *(f"parameter.{key}" for key in parameters),
            *(f"output.{key}" for key in outputs),
            *(f"metric.{key}" for key in metrics),
            *(f"violated.{key}" for key in bounded),
        ),
        (
            (
                *_design(row.concept, choices),
                row.scenario_id,
                row.sample_index,
                row.feasible,
                *(row.parameters[key] for key in parameters),
                *(row.outputs.get(key) for key in outputs),
                *(row.metrics[key] for key in metrics),
                *(key in row.violations for key in bounded),
            )
            for row in result.evaluations
        ),
    )


def _design(concept: Concept, choices: Sequence[str]) -> tuple[_Cell, ...]:
    return concept.design_id, concept.id, *(concept[key] for key in choices)


def _csv_cell(value: _Cell) -> _Cell:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, str) and (
        value.lstrip().startswith(("=", "+", "-", "@"))
        or value.startswith(("\t", "\r", "\n"))
    ):
        return "'" + value
    return value


def _write_csv(
    path: Path, headers: Sequence[str], rows: Iterable[Sequence[_Cell]]
) -> None:
    with path.open("w", encoding="utf-8", newline="") as target:
        writer = csv.writer(target)
        writer.writerow(headers)
        writer.writerows([_csv_cell(value) for value in row] for row in rows)


def export_importance_xlsx(
    result: ArchitecturalImportance, path: Path
) -> Path:
    """Write one architectural-importance analysis as an Excel workbook.

    Args:
        result: Precomputed analysis for one scenario and metric. The workbook
            retains its weighting, counts, and signed pair remainders.
        path: Destination `.xlsx` file. Parent directories are created.
            Requires the optional `excel` extra, not the visualization extra.

    Returns:
        The workbook path. The `Analysis`, `Decisions`, `Options`, and
        `Pairs` sheets contain native spreadsheet numbers, not preformatted
        strings. Undefined values are blank.
    """
    if path.suffix.lower() != ".xlsx":
        raise ValueError("Workbook path must end in .xlsx")
    try:
        from openpyxl import Workbook
    except ModuleNotFoundError as exc:
        if exc.name != "openpyxl":
            raise
        raise ImportError(
            "Excel export requires the paretorium[excel] extra"
        ) from exc

    from openpyxl.utils import get_column_letter

    book = Workbook()
    book.remove(book["Sheet"])

    def sheet(
        title: str,
        headers: Sequence[str],
        rows: Iterable[Sequence[_Cell]],
        fractions: frozenset[str] = frozenset(),
    ) -> None:
        table = book.create_sheet(title)
        table.append(list(headers))
        widths = [len(header) + 4 for header in headers]
        for index, row in enumerate(rows, start=2):
            for column, (field, value) in enumerate(
                zip(headers, row, strict=True), start=1
            ):
                cell = table.cell(index, column, value)
                if isinstance(value, str):
                    cell.data_type = "s"
                    widths[column - 1] = max(
                        widths[column - 1], len(value) + 2
                    )
                elif value is not None and field in fractions:
                    cell.number_format = "0.0%"
        for column, width in enumerate(widths, start=1):
            table.column_dimensions[get_column_letter(column)].width = min(
                45, max(13, width)
            )
        table.freeze_panes = "A2"
        table.auto_filter.ref = table.dimensions

    sheet(
        "Analysis",
        ("field", "value"),
        (
            ("scenario", result.scenario_id),
            ("metric", result.metric.id),
            ("metric_name", result.metric.name),
            ("units", result.metric.units),
            ("weighting", result.weighting),
            ("concepts", result.concepts),
            ("samples", result.samples),
            ("mean", result.mean),
            ("variance", result.variance),
        ),
    )
    sheet(
        "Decisions",
        ("decision", "explained_variance", "importance"),
        (
            (d.decision, d.explained_variance, d.importance)
            for d in result.decisions
        ),
        frozenset({"importance"}),
    )
    option_fields = tuple(f.name for f in fields(OptionImportance))
    sheet(
        "Options",
        ("decision", *option_fields),
        (
            (d.decision, *(getattr(o, field) for field in option_fields))
            for d in result.decisions
            for o in d.options
        ),
        frozenset({"share", "importance_contribution"}),
    )
    pair_fields = tuple(f.name for f in fields(PairImportance))
    sheet(
        "Pairs",
        pair_fields,
        (
            tuple(getattr(p, field) for field in pair_fields)
            for p in result.pairs
        ),
        frozenset({"joint_importance", "second_order_importance"}),
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    book.save(path)
    return path
