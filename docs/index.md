# Paretorium

A Python framework for architecture trade studies. Define decisions, model dependencies, and uncertain inputs, then compare compatible concepts under explicit scenarios.

[GitHub repository](https://github.com/GaretJax/paretorium) · [PyPI project](https://pypi.org/project/paretorium/)

## What you can do with Paretorium

- **Compose studies in Python.** Declare the design space, parameters, models, metrics, and scenarios in one importable module. No registration required.
- **Explore architectures systematically.** Combine decision options, screen out incompatible designs before simulation, and activate models only for the architectures that use them.
- **Model uncertainty and compare scenarios.** Use fixed values, discrete or continuous distributions, and scenario-specific overrides. Seeded Monte Carlo draws are paired across designs for reproducible comparisons.
- **Chain models automatically.** Connect named inputs and outputs with checked units. Paretorium resolves the execution order and flags missing producers, unit mismatches, and dependency cycles.
- **Find Pareto-efficient designs under uncertainty.** Set objective directions and hard limits, then compare scenario-specific fronts and see which limits each design misses. Require designs to meet all hard limits in a chosen fraction of draws before they qualify for the front.
- **Make stakeholder preferences explicit.** Define single-attribute utility curves on metrics. A custom multi-attribute utility (MAU) score is just another model, so you can compare different stakeholders without a separate scoring pipeline.
- **See which decisions matter most.** Break down architectural importance by decision, option, and decision pair. These are descriptive comparisons, not causal claims.
- **Visualize results out of the box.** Plot parameter distributions, utility curves, Pareto tradespaces, Monte Carlo outcomes, joint outcome contours, and optional percentile ranges. Trace model wiring in a hoverable DAG and explore results in sortable, filterable tables.
- **Publish and export.** Use the same report definition for interactive HTML and paginated PDF; export individual charts as SVG or display them in Jupyter or Colab. Export study runs to JSON or CSV and importance tables to Excel.

## Examples

Open a finished report without installing anything, or browse the study
and visualization source on GitHub.

| Example | Source code | Finished reports |
| --- | --- | --- |
| [Workshop backup power](visualization-tutorial.md) — a short first study | [Study](https://github.com/GaretJax/paretorium/blob/main/studies/example_backup.py) · [Visualization](https://github.com/GaretJax/paretorium/blob/main/studies/visualize_backup.py) | [Interactive HTML](downloads/examples/workshop/report.html) · [PDF](downloads/examples/workshop/report.pdf) |
| [Earth-observation satellite](satellite.md) — a larger study with scenario comparisons, utilities, and model wiring | [Study](https://github.com/GaretJax/paretorium/blob/main/studies/example_satellite.py) · [Visualization](https://github.com/GaretJax/paretorium/blob/main/studies/visualize_satellite.py) | [Interactive HTML](downloads/examples/satellite/report.html) · [PDF](downloads/examples/satellite/report.pdf) |

To run either example locally, [download both sets of modules as a ZIP](downloads/paretorium-examples.zip)
and follow the [installation guide](install.md#download-the-examples).

## Where to start

| What you need | Where to start |
| --- | --- |
| Install from PyPI and download examples | [Install Paretorium](install.md) |
| Learn by running a complete study | [Tutorial: workshop backup](example.md) |
| Define and run your own study | [How-to: author a study](authoring.md) |
| Build your first chart and report | [Tutorial: create your first tradespace](visualization-tutorial.md) |
| Explore a study step by step in a notebook | [Tutorial: compare speed and power in Colab](colab.md) |
| Publish interactive HTML or a paginated PDF | [How-to: publish a study report](reports.md) |
| Look up a class, function, or signature | [API reference](reference/studies.md) |
| Understand why the framework has decisions, scenarios, models, and metrics | [Explanation: concepts](concepts.md) |
| Understand sampling and comparison | [Explanation: how evaluation works](evaluation.md) |
| Choose a chart, understand its marks, or look up an argument | [Visualization explanation](visualization-concepts.md) and [API reference](reference/visualization.md) |

The site follows [Divio’s four-part documentation system](https://docs.divio.com/documentation-system/).
