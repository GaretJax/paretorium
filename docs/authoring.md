# Authoring a study

The public API is imported from `systemeng`. The interface follows the EM.413 pattern: combine discrete options into a concept, evaluate the concept in a scenario using a sample of parameters, and keep the resulting metrics and draws. The framework does not carry over the spacecraft models, two-axis performance/cost restriction, or global random state.

## Define a study

To define a new study, create `studies/my_study.py` in this checkout. For a guided first run, start with the [tutorial](example.md). Use this minimal module as a template:

```python
from systemeng import Metric, Model, Parameter, Port, Study, Triangular


def energy(concept, inputs):
    return {"energy": inputs["power"] * inputs["hours"]}


study = Study(
    id="energy_example",
    parameters=(
        Parameter("power", "Equipment power", "W", Triangular(80, 100, 120)),
        Parameter("hours", "Run time", "h", 2),
    ),
    models=(
        Model(
            "calculate_energy",
            (Port("power", "W"), Port("hours", "h")),
            (Port("energy", "Wh"),),
            energy,
        ),
    ),
    metrics=(Metric("energy", "Wh", objective="min", maximum=220),),
)
```

```bash
uv run --locked python -m systemeng studies.my_study --check
uv run --locked python -m systemeng studies.my_study --samples 100 --seed 42
```

No decisions produces one `baseline` concept; no declared scenarios uses one `baseline` scenario. Use `module:attribute` if the exported object is not named `study`. Only run modules you trust: loading a module executes its Python code.

## What each interface does

| Interface | What you provide |
| --- | --- |
| `Option`, `Decision`, `DesignSpace` | Stable option IDs grouped into decisions. `Concept` picks one option per decision; use `concept["decision_id"]` inside a model. IDs do not depend on option or decision order. |
| `CompatibilityRule(id, check, reason)` | A function that returns **true if allowed**, plus a rejection reason. This is for static architecture compatibility, not uncertain performance. |
| `Parameter(id, name, units, distribution, …)` | A fixed number or a distribution. Add source notes and optional `ParameterCase(when={"decision": "option"}, value=…)` overrides. |
| `Scenario(id, overrides={…})` | A named set of operating conditions. Overrides use existing parameter IDs and units. They take precedence over one matching parameter case, then the base parameter. Overlapping parameter cases are errors. |
| `Model(id, inputs, outputs, evaluate, when={…})` | A function `evaluate(concept, inputs)` returning a mapping of named numeric outputs, with declared `Port(id, units)` inputs and outputs. An optional `when` map activates a model only for matching choices. |
| `Metric(id, units, objective, minimum, maximum)` | A quantity already produced by a model or parameter. Mark it `"min"` or `"max"` for the Pareto comparison; leave the direction unset to just report it or apply limits. |
| `Study` | The collection of these declarations. `validate()` checks all compatible graphs; `evaluate()` runs one named concept/scenario/sample; `run()` collects a study. |

Models can consume parameters or earlier model outputs by ID. The runner checks for missing producers, duplicate producers, unit mismatches, and cycles, and orders the active models. Names and units must match exactly; use `"1"` for dimensionless values. No implicit conversion or coupled feedback solving is performed. A model receives only its declared inputs, not the rest of the study state, and must return all and only its declared outputs. Put conversions and any bounded solver inside a model with explicit contracts. Add a model or alternate implementation by changing your study module, not the runner.

## Run and select results

Use `--summary-only` to omit individual evaluations from the JSON file. Use `--statistic p95` or `--min-feasibility 0.95` to change the comparison policy. Keep your source revisions and seed with the output. For large runs, use [`Study.iter_records()`][systemeng.Study.iter_records] and stream records to your own store.

See [how evaluation works](evaluation.md) for how to interpret samples and frontiers, and the [API reference](reference/studies.md) for callable contracts.
