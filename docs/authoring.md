# Authoring a study

The public API is imported from `systemeng`. The interface follows the EM.413 pattern: combine discrete options into a concept, evaluate the concept in a scenario using a sample of parameters, and keep the resulting metrics and draws. The framework does not carry over the spacecraft models, two-axis performance/cost restriction, or global random state.

## Smallest complete study

Create `studies/my_study.py` in this checkout:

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

## Uncertainty and comparisons

- Use a number for a constant. Built-ins are `Uniform`, `Triangular`, `Lognormal` (arithmetic mean and coefficient of variation), `Discrete`, scaled `Beta`, and `Binomial`. Custom distributions implement `sample(rng: random.Random)` and return a finite number.
- Samples are reproducible for the same study, Python version, and seed, provided your functions use only their inputs and the supplied RNG. The stream for each parameter is keyed by seed, scenario ID, and sample index, so changing model order does not change a draw and concepts see paired draws for shared uncertainty. Different parameter IDs have independent streams; this is not a correlation model.
- Every evaluation retains the inputs sampled, model outputs, metric values, and limit violations. Incompatible concepts retain their rule IDs and reasons and are not sampled. A bad output, missing input, or model exception is an error with context, not a failed limit. The framework does not silently replace or discard failed samples.
- Summaries report mean and p05/p50/p95 by concept **within each scenario**. Feasibility rate is the fraction of samples meeting **all** declared limits. Pareto comparison uses only marked objectives and defaults to mean metrics for concepts with 100% sampled feasibility. `--statistic` and `--min-feasibility` change that comparison policy. Neither finite-sample feasibility nor a summary frontier is proof of reliability or robust dominance.
- CLI JSON includes rejects, summaries, Pareto IDs, and, by default, the raw samples. Use `--summary-only` to omit raw samples from the file. The CLI and `Study.run()` collect in memory; for large studies use `Study.iter_records()` and batch or stream to your own store. Preserve the study code and input revisions along with the run output.

The [workshop example](example.md) exercises discrete choices, a compatibility exclusion, option-conditioned parameters, multiple scenarios, and three connected models.
