"""Shared text and number formatting for report publishers."""

from .tables import Cell, Column


def heading(column: Column) -> str:
    return f"{column.label} ({column.units})" if column.units else column.label


def cell_text(value: Cell, column: Column) -> str:
    return "—" if value is None else format(value, column.format_spec)
