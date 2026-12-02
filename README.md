# Paretorium

A Python framework for defining and evaluating your own architecture trade studies. You supply the choices, parameters, model equations, scenarios, and decision criteria; the framework assembles compatible concepts, resolves model dependencies, propagates uncertainty, and compares the results.

## Install

Requires Python 3.13+. In a virtual environment:

```bash
python -m pip install paretorium
```

Use `paretorium[visualization]` for charts, reports, and Google Colab.
For local Jupyter, use `paretorium[notebook]`. See the
[installation guide](https://paretorium.stoppani.name/install/) for the
extras and downloadable examples.

## Documentation

Browse the [Paretorium documentation](https://paretorium.stoppani.name/),
or start with the [workshop tutorial](docs/example.md) or the
[Colab tutorial](docs/colab.md) in this repository. See
[local build and deployment instructions](docs-deployment.md) to preview
the site.

## Add a study

With Paretorium installed, run from a folder containing the
[downloaded examples](https://paretorium.stoppani.name/install/#download-the-examples)
or from the repository root:

```bash
python -m paretorium studies.example_backup --check
python -m paretorium studies.example_backup \
  --samples 100 --seed 42 --summary-only --out runs/example-backup.json
```

Copy `studies/example_backup.py` to `studies/my_study.py` and replace
its assumptions and equations. Run `studies.my_study` in place of
`studies.example_backup`. Your module can live anywhere Python can
import it and expose a `Study` object; there is no registry to edit.
You can also import your `study` and call `study.run(samples=100, seed=42)`.

See the [study authoring guide](docs/authoring.md) for the interfaces, units, assumptions, and output semantics. The core is independent of PEARL, Google, and the course workbooks, and has no third-party runtime dependencies on Python 3.13+.

## Export tabular results

Use `--format csv --out runs/backup-csv` for a CSV bundle. JSON remains
the default. The optional `excel` extra writes Excel workbooks from
architectural-importance results. See the
[export guide](docs/evaluation.md#export-a-run-as-csv).

## Visualize a study

The optional visualization package includes composable Altair layers,
tradespaces and tables, a parameter atlas, and interactive HTML and PDF
report publishers. Generate the workshop or synthetic satellite review:

```bash
python -m pip install "paretorium[visualization]"
python -m studies.visualize_backup
python -m studies.visualize_satellite
```

Reports go under `runs/workshop-visualization/` and `runs/satellite-review/`.
Start with [Create your first tradespace](docs/visualization-tutorial.md),
or see [How visualization is organized](docs/visualization-concepts.md)
to choose a view.

## Work in a notebook

Install with `python -m pip install "paretorium[notebook]"` for local
Jupyter. In Colab, use `%pip install "paretorium[visualization]"` to keep its
built-in IPython. Use `paretorium.visualization.display_notebook` to show
interactive charts, sortable tables, atlases, or reports in a cell. Follow
the [Colab speed–power tutorial](docs/colab.md) to build a study step by step.

## License and releases

Paretorium is distributed under the [MIT License](LICENSE). See the
[release guide](publishing.md) for the PyPI Trusted Publishing setup.

## Tests

From the source checkout, use the lockfile for reproducible tests:

```bash
uv run --locked python -m unittest discover -s tests -p test_framework.py -v
uv run --locked --all-extras python -m unittest discover -s tests -v
```
