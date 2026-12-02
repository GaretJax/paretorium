# systemeng

A Python framework for defining and evaluating your own architecture trade studies. You supply the choices, parameters, model equations, scenarios, and decision criteria; the framework assembles compatible concepts, resolves model dependencies, propagates uncertainty, and compares the results.

## Documentation

The Zensical site is configured for `systemeng.pearlfleet.net`. See [local build and deployment instructions](docs-deployment.md).

## Add a study

Copy [the workshop backup example](studies/example_backup.py) to `studies/my_study.py` and replace its input definitions and equations. Your module can live anywhere Python can import it. It only needs to expose a `Study` object; there is no registry to edit.

```bash
uv sync --locked
uv run --locked python -m systemeng studies.example_backup --check
uv run --locked python -m systemeng studies.example_backup \
  --samples 100 --seed 42 --summary-only --out runs/example-backup.json
```

Replace `studies.example_backup` with `studies.my_study` to run your own. The same API works from Python: import your `study` and call `study.run(samples=100, seed=42)`.

See the [study authoring guide](docs/authoring.md) for the interfaces, units, assumptions, and output semantics. The core is independent of PEARL, Google, and the course workbooks, and has no third-party runtime dependencies on Python 3.13+.

```bash
uv run --locked python -m unittest discover -s tests -v
```
