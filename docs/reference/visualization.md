# Visualization

Public imports from `systemeng.visualization`. Install with
`uv sync --locked --extra visualization`. Start with
[Create your first tradespace](../visualization-tutorial.md), or see
[How visualization is organized](../visualization-concepts.md) to choose a view.

## Summary comparisons

Use `ConceptSummary` records from `summarize()`. Choose a scenario and
two objective metrics per panel. An atlas returns a report section.

::: systemeng.visualization.tradespace
    options:
      heading_level: 3

::: systemeng.visualization.tradespace_table
    options:
      heading_level: 3

::: systemeng.visualization.comparison_grid
    options:
      heading_level: 3

::: systemeng.visualization.decision_atlas
    options:
      heading_level: 3

## Sample-level outcome views

Use individual `EvaluationResult` records, not summaries. The
coordinates of each scatter point come from the same evaluation.

::: systemeng.visualization.outcome_tradespace
    options:
      heading_level: 3

::: systemeng.visualization.joint_outcomes
    options:
      heading_level: 3

::: systemeng.visualization.joint_outcome_atlas
    options:
      heading_level: 3

## Assumptions, utility, and importance

Parameter views read declared assumptions. Utility curves read a metric's
utility callable. The importance section formats a precomputed analysis.

::: systemeng.visualization.parameter_distribution
    options:
      heading_level: 3

::: systemeng.visualization.parameter_atlas
    options:
      heading_level: 3

::: systemeng.visualization.utility_curve
    options:
      heading_level: 3

::: systemeng.visualization.architectural_importance_section
    options:
      heading_level: 3

## Chart options and styling

Choose grouping, overlays, and encodings explicitly. A theme styles those
choices without changing the analysis.

::: systemeng.visualization.DecisionColor
    options:
      heading_level: 3

::: systemeng.visualization.TradespaceOverlays
    options:
      heading_level: 3

::: systemeng.visualization.ReferenceDesign
    options:
      heading_level: 3

::: systemeng.visualization.Theme
    options:
      heading_level: 3

::: systemeng.visualization.DEFAULT_THEME
    options:
      heading_level: 3

## Report objects and publishers

Wrap Altair charts as figures, combine them with tables in sections, and
publish a report. `export_chart()` instead exports a standalone chart.

::: systemeng.visualization.Figure
    options:
      heading_level: 3

::: systemeng.visualization.Column
    options:
      heading_level: 3

::: systemeng.visualization.Table
    options:
      heading_level: 3

::: systemeng.visualization.Section
    options:
      heading_level: 3

::: systemeng.visualization.Report
    options:
      heading_level: 3

::: systemeng.visualization.export_chart
    options:
      heading_level: 3

::: systemeng.visualization.export_html
    options:
      heading_level: 3

::: systemeng.visualization.export_pdf
    options:
      heading_level: 3

## Interactive notebook display

Install with `uv sync --locked --extra notebook`. See the
[Colab tutorial](../colab.md) for a walkthrough. The same function works
in Jupyter and other IPython notebook frontends that allow scripted HTML.

::: systemeng.visualization.display_notebook
    options:
      heading_level: 3

## Composable chart layers

Use these native Altair layers when you want to supply your own data and
encodings or combine built-in marks with custom charts.

::: systemeng.visualization.plot_dots
    options:
      heading_level: 3

::: systemeng.visualization.interval_bars
    options:
      heading_level: 3

::: systemeng.visualization.pareto_front_layer
    options:
      heading_level: 3

::: systemeng.visualization.metric_limit_layer
    options:
      heading_level: 3

::: systemeng.visualization.reference_design_layer
    options:
      heading_level: 3

::: systemeng.visualization.ideal_direction_layer
    options:
      heading_level: 3
