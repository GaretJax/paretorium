"""Compose declared models and evaluate discrete concepts under uncertainty."""

import json
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass, field
from graphlib import CycleError, TopologicalSorter
from random import Random
from types import MappingProxyType

from .concepts import (
    Candidate,
    Concept,
    DesignSpace,
    require_id,
    require_unique,
)
from .models import Metric, Model
from .parameters import (
    Parameter,
    ParameterValue,
    finite_number,
    validate_value,
)


@dataclass(frozen=True)
class Scenario:
    """Named operating conditions with overrides keyed by parameter ID. Overrides take precedence over concept-specific and base values.

    Args:
        id: Unique scenario identifier.
        overrides: Parameter IDs mapped to constants or distributions in
            their original units.
        name: Optional display label.
        source: Optional provenance note.
    """

    id: str
    overrides: Mapping[str, ParameterValue] = field(default_factory=dict)
    name: str = ""
    source: str = ""

    def __post_init__(self) -> None:
        require_id(self.id)
        object.__setattr__(
            self, "overrides", MappingProxyType(dict(self.overrides))
        )
        for key, value in self.overrides.items():
            validate_value(value, key)


class EvaluationError(RuntimeError):
    """A study model or parameter failed; not an engineering limit violation."""


@dataclass(frozen=True)
class EvaluationResult:
    """One concept–scenario evaluation. Includes parameter draws, model outputs, metric values, and the IDs of violated limits.

    Args:
        concept: Evaluated architecture.
        scenario_id: Operating scenario ID.
        sample_index: Zero-based sample index.
        parameters: Numeric draws and constants by parameter ID.
        outputs: Model results by output port ID.
        metrics: Reported values by metric ID.
        violations: Metric IDs outside their inclusive bounds.
    """

    concept: Concept
    scenario_id: str
    sample_index: int
    parameters: Mapping[str, float]
    outputs: Mapping[str, float]
    metrics: Mapping[str, float]
    violations: tuple[str, ...]

    @property
    def feasible(self) -> bool:
        return not self.violations


@dataclass(frozen=True)
class RunResult:
    """Collected evaluations and compatibility rejections for one seeded run.

    Args:
        study_id: Identifier of the study.
        seed: Seed used for sampling.
        samples: Requested sample count per concept and scenario.
        evaluations: Completed sample evaluations.
        rejected: Concepts rejected by static rules.
    """

    study_id: str
    seed: int
    samples: int
    evaluations: tuple[EvaluationResult, ...]
    rejected: tuple[Candidate, ...]


@dataclass(frozen=True)
class _Plan:
    models: tuple[Model, ...]
    parameters: Mapping[str, ParameterValue]


@dataclass(frozen=True)
class Study:
    """A complete trade-study definition. The runner validates each active model graph and evaluates compatible concepts across the declared scenarios.

    Args:
        id: Identifier recorded in run results.
        design_space: Discrete decisions and static compatibility rules.
        parameters: Numeric inputs and uncertainty definitions.
        models: Model declarations; dependencies determine execution
            order.
        metrics: Reported values, objectives, and feasibility limits.
        scenarios: Nonempty operating cases. Defaults to one baseline.
    """

    id: str
    design_space: DesignSpace = field(default_factory=DesignSpace)
    parameters: tuple[Parameter, ...] = ()
    models: tuple[Model, ...] = ()
    metrics: tuple[Metric, ...] = ()
    scenarios: tuple[Scenario, ...] = (Scenario("baseline"),)

    def __post_init__(self) -> None:
        require_id(self.id)
        object.__setattr__(self, "parameters", tuple(self.parameters))
        object.__setattr__(self, "models", tuple(self.models))
        object.__setattr__(self, "metrics", tuple(self.metrics))
        object.__setattr__(self, "scenarios", tuple(self.scenarios))
        require_unique(self.parameters, "parameter")
        require_unique(self.models, "model")
        require_unique(self.metrics, "metric")
        require_unique(self.scenarios, "scenario")
        if not self.scenarios:
            raise ValueError("A study needs at least one scenario")
        for model in self.models:
            self.design_space.validate_selector(model.when)
        for parameter in self.parameters:
            for case in parameter.cases:
                self.design_space.validate_selector(case.when)
        keys = {p.id for p in self.parameters}
        for scenario in self.scenarios:
            unknown = scenario.overrides.keys() - keys
            if unknown:
                raise ValueError(
                    f"Unknown overrides in {scenario.id!r}: {sorted(unknown)}"
                )

    def _plan(self, concept: Concept) -> _Plan:
        active = {m.id: m for m in self.models if concept.matches(m.when)}
        units = {p.id: p.units for p in self.parameters}
        producers: dict[str, str] = {}
        for model in active.values():
            for port in model.outputs:
                if port.id in units:
                    previous = producers.get(port.id, "parameter")
                    raise ValueError(
                        f"Duplicate producer for {port.id!r} in {concept.id}: "
                        f"{previous!r} and {model.id!r}"
                    )
                units[port.id] = port.units
                producers[port.id] = model.id

        def check(port_id: str, expected: str, consumer: str) -> None:
            if port_id not in units:
                raise ValueError(
                    f"Missing producer for {port_id!r} in {concept.id} ({consumer})"
                )
            if units[port_id] != expected:
                raise ValueError(
                    f"Unit mismatch for {port_id!r} in {concept.id} ({consumer}): "
                    f"expected {expected!r}, got {units[port_id]!r}"
                )

        edges = {}
        for model in active.values():
            for port in model.inputs:
                check(port.id, port.units, model.id)
            edges[model.id] = tuple(
                sorted(
                    {
                        producers[p.id]
                        for p in model.inputs
                        if p.id in producers
                    }
                )
            )
        for metric in self.metrics:
            check(metric.id, metric.units, "metric")
        try:
            order = tuple(TopologicalSorter(edges).static_order())
        except CycleError as exc:
            cycle = " -> ".join(exc.args[1])
            raise ValueError(
                f"Model dependency cycle in {concept.id}: {cycle}"
            ) from exc
        return _Plan(
            tuple(active[key] for key in order),
            {p.id: p.for_concept(concept) for p in self.parameters},
        )

    def validate(self) -> None:
        """Check the active graph and parameter cases of each compatible concept."""
        for candidate in self.design_space.candidates():
            if candidate.compatible:
                self._plan(candidate.concept)

    def _evaluate(
        self,
        plan: _Plan,
        concept: Concept,
        scenario: Scenario,
        seed: int,
        sample: int,
    ) -> EvaluationResult:
        context = f"{concept.id} / {scenario.id} / sample {sample}"
        if concept.design_id:
            context = f"{concept.design_id} ({context})"
        parameters = {}
        for key, default in plan.parameters.items():
            value = scenario.overrides.get(key, default)
            try:
                if isinstance(value, (int, float)):
                    draw = value
                else:
                    # The stream is independent of evaluation order. Excluding
                    # concept ID deliberately pairs draws across alternatives.
                    rng = Random(json.dumps([seed, scenario.id, sample, key]))
                    draw = value.sample(rng)
                parameters[key] = finite_number(draw, key)
            except Exception as exc:
                raise EvaluationError(
                    f"Parameter {key!r} failed for {context}: {exc}"
                ) from exc

        values = dict(parameters)
        outputs = {}
        for model in plan.models:
            inputs = MappingProxyType(
                {p.id: values[p.id] for p in model.inputs}
            )
            try:
                raw = model.evaluate(concept, inputs)
                if not isinstance(raw, Mapping):
                    raise TypeError("Expected a mapping of named outputs")
                expected = {p.id for p in model.outputs}
                if set(raw) != expected:
                    raise ValueError(
                        f"expected outputs {sorted(expected)}, got {list(raw)}"
                    )
                checked = {
                    key: finite_number(value, key)
                    for key, value in raw.items()
                }
            except Exception as exc:
                raise EvaluationError(
                    f"Model {model.id!r} failed for {context}: {exc}"
                ) from exc
            values.update(checked)
            outputs.update(checked)
        metrics = {m.id: values[m.id] for m in self.metrics}
        violations = tuple(
            m.id for m in self.metrics if not m.satisfied_by(metrics[m.id])
        )
        return EvaluationResult(
            concept,
            scenario.id,
            sample,
            MappingProxyType(parameters),
            MappingProxyType(outputs),
            MappingProxyType(metrics),
            violations,
        )

    def evaluate(
        self,
        concept: Concept,
        *,
        scenario: str | None = None,
        seed: int = 0,
        sample: int = 0,
    ) -> EvaluationResult:
        """Evaluate one compatible concept for one scenario and sample.

        Args:
            concept: Complete assignment of options to decisions.
            scenario: Scenario ID. If omitted, use the first scenario.
            seed: Integer seed for parameter sampling.
            sample: Zero-based sample index.

        Returns:
            Parameter draws, outputs, metrics, and limit violations.

        Raises:
            ValueError: The concept, scenario, sample, or model wiring is invalid.
            EvaluationError: A parameter draw or model evaluation failed.
        """
        _validate_seed(seed)
        if type(sample) is not int or sample < 0:
            raise ValueError("sample must be a nonnegative integer")
        candidate = self.design_space.screen(concept)
        if not candidate.compatible:
            reasons = "; ".join(r.reason for r in candidate.rejected_by)
            raise ValueError(f"Incompatible concept {concept.id!r}: {reasons}")
        case = (
            self.scenarios[0]
            if scenario is None
            else next((s for s in self.scenarios if s.id == scenario), None)
        )
        if case is None:
            raise ValueError(f"Unknown scenario: {scenario!r}")
        concept = candidate.concept
        return self._evaluate(self._plan(concept), concept, case, seed, sample)

    def iter_records(
        self,
        *,
        samples: int = 1,
        seed: int = 0,
        concepts: Iterable[Concept] | None = None,
    ) -> Iterator[EvaluationResult | Candidate]:
        """Yield evaluations and rejected candidates without buffering results."""
        _validate_seed(seed)
        if type(samples) is not int or samples < 1:
            raise ValueError("samples must be a positive integer")
        candidates = (
            self.design_space.candidates()
            if concepts is None
            else map(self.design_space.screen, concepts)
        )
        for candidate in candidates:
            if not candidate.compatible:
                yield candidate
                continue
            concept = candidate.concept
            plan = self._plan(concept)
            for case in self.scenarios:
                for sample in range(samples):
                    yield self._evaluate(plan, concept, case, seed, sample)

    def run(
        self,
        *,
        samples: int = 1,
        seed: int = 0,
        concepts: Iterable[Concept] | None = None,
    ) -> RunResult:
        """Collect a study run for in-memory analysis or export."""
        evaluations: list[EvaluationResult] = []
        rejected: list[Candidate] = []
        for record in self.iter_records(
            samples=samples, seed=seed, concepts=concepts
        ):
            if isinstance(record, Candidate):
                rejected.append(record)
            else:
                evaluations.append(record)
        return RunResult(
            self.id, seed, samples, tuple(evaluations), tuple(rejected)
        )


def _validate_seed(seed: int) -> None:
    if type(seed) is not int:
        raise ValueError("seed must be an integer")
