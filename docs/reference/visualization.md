# Visualization

Public imports from `paretorium.visualization`. Install with
`python -m pip install "paretorium[visualization]"`. Start with
[Create your first tradespace](../visualization-tutorial.md), or see
[How visualization is organized](../visualization-concepts.md) to choose a view.

## Model wiring

Added in Paretorium 0.2.0.
See [Inspect the model DAG](../visualization.md#inspect-the-model-dag).

::: paretorium.visualization.model_dag
    options:
      heading_level: 3

## Summary comparisons

Use `ConceptSummary` records from `summarize()`. Choose a scenario and
two objective metrics per panel. An atlas returns a report section.

::: paretorium.visualization.tradespace
    options:
      heading_level: 3

::: paretorium.visualization.tradespace_table
    options:
      heading_level: 3

::: paretorium.visualization.comparison_grid
    options:
      heading_level: 3

::: paretorium.visualization.decision_atlas
    options:
      heading_level: 3

## Sample-level outcome views

Use individual `EvaluationResult` records, not summaries. The
coordinates of each scatter point come from the same evaluation.

::: paretorium.visualization.outcome_tradespace
    options:
      heading_level: 3

::: paretorium.visualization.joint_outcomes
    options:
      heading_level: 3

::: paretorium.visualization.joint_outcome_atlas
    options:
      heading_level: 3

## Assumptions, utility, and importance

Parameter views read declared assumptions. Utility curves read a metric's
utility callable. The importance section formats a precomputed analysis.

::: paretorium.visualization.parameter_distribution
    options:
      heading_level: 3

::: paretorium.visualization.parameter_atlas
    options:
      heading_level: 3

::: paretorium.visualization.utility_curve
    options:
      heading_level: 3

::: paretorium.visualization.architectural_importance_section
    options:
      heading_level: 3

## Chart options and styling

Choose grouping, overlays, and encodings explicitly. A theme styles those
choices without changing the analysis.

::: paretorium.visualization.DecisionColor
    options:
      heading_level: 3

::: paretorium.visualization.TradespaceOverlays
    options:
      heading_level: 3

::: paretorium.visualization.ReferenceDesign
    options:
      heading_level: 3

::: paretorium.visualization.Theme
    options:
      heading_level: 3

::: paretorium.visualization.DEFAULT_THEME
    options:
      heading_level: 3

## Report objects and publishers

Wrap Altair charts as figures, combine them with tables in sections, and
publish a report. `export_chart()` instead exports a standalone chart.

::: paretorium.visualization.Figure
    options:
      heading_level: 3

::: paretorium.visualization.Column
    options:
      heading_level: 3

::: paretorium.visualization.Table
    options:
      heading_level: 3

::: paretorium.visualization.Section
    options:
      heading_level: 3

::: paretorium.visualization.Report
    options:
      heading_level: 3

::: paretorium.visualization.export_chart
    options:
      heading_level: 3

::: paretorium.visualization.export_html
    options:
      heading_level: 3

::: paretorium.visualization.export_pdf
    options:
      heading_level: 3

## Interactive notebook display

For local Jupyter, install with `python -m pip install "paretorium[notebook]"`.
In [Colab](../colab.md), install only `paretorium[visualization]` to keep the
runtime's built-in IPython. The same function works in IPython notebook
frontends that allow scripted HTML.

::: paretorium.visualization.display_notebook
    options:
      heading_level: 3

## Composable chart layers

Use these native Altair layers when you want to supply your own data and
encodings or combine built-in marks with custom charts.

::: paretorium.visualization.plot_dots
    options:
      heading_level: 3

::: paretorium.visualization.interval_bars
    options:
      heading_level: 3

::: paretorium.visualization.pareto_front_layer
    options:
      heading_level: 3

::: paretorium.visualization.metric_limit_layer
    options:
      heading_level: 3

::: paretorium.visualization.reference_design_layer
    options:
      heading_level: 3

::: paretorium.visualization.ideal_direction_layer
    options:
      heading_level: 3
