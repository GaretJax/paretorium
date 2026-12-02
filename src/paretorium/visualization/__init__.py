"""Reusable Altair visualization components (requires the visualization extra)."""

from .dag import model_dag
from .decisions import DecisionColor
from .export import export_chart
from .grid import comparison_grid
from .html import export_html
from .importance import architectural_importance_section
from .layers import interval_bars, pareto_front_layer, plot_dots
from .notebook import display_notebook
from .outcomes import joint_outcome_atlas, joint_outcomes, outcome_tradespace
from .overlays import (
    ReferenceDesign,
    TradespaceOverlays,
    ideal_direction_layer,
    metric_limit_layer,
    reference_design_layer,
)
from .parameters import parameter_atlas, parameter_distribution
from .pdf import export_pdf
from .report import Figure, Report, Section
from .tables import Column, Table
from .theme import DEFAULT_THEME, Theme
from .utility import utility_curve
from .views import decision_atlas, tradespace, tradespace_table

__all__ = [
    "DEFAULT_THEME",
    "Column",
    "DecisionColor",
    "Figure",
    "ReferenceDesign",
    "Report",
    "Section",
    "Table",
    "Theme",
    "TradespaceOverlays",
    "architectural_importance_section",
    "comparison_grid",
    "decision_atlas",
    "display_notebook",
    "export_chart",
    "export_html",
    "export_pdf",
    "ideal_direction_layer",
    "interval_bars",
    "joint_outcome_atlas",
    "joint_outcomes",
    "metric_limit_layer",
    "model_dag",
    "outcome_tradespace",
    "parameter_atlas",
    "parameter_distribution",
    "pareto_front_layer",
    "plot_dots",
    "reference_design_layer",
    "tradespace",
    "tradespace_table",
    "utility_curve",
]
