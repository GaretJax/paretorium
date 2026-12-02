# systemeng

A Python framework for architecture trade studies. You supply the decisions, parameters, models, scenarios, and metrics. The framework assembles compatible concepts, resolves model dependencies, samples uncertainty, and compares the results.

## Get started

From the repository root, with Python 3.13 and `uv` installed:

```bash
uv sync --locked
uv run --locked python -m systemeng studies.example_backup --check
uv run --locked python -m systemeng studies.example_backup \
  --samples 100 --seed 42 --summary-only --out runs/example-backup.json
```

Use the [authoring guide](authoring.md) to define your own study, or start with the [workshop backup example](example.md). Studies are regular Python modules: no registry, cloud service, or domain-specific code is required.
