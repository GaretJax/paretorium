"""Medium-independent tables with numeric values separate from presentation."""

from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType

type Cell = str | bool | int | float | None


@dataclass(frozen=True)
class Column:
    """A field to display as a table column.

    Args:
        field: Key in the input rows.
        label: Heading to display.
        units: Optional unit to display with the heading.
        format_spec: Optional Python format specifier (e.g. `.1%` for a
            fraction). Does not modify the underlying cell value.
    """

    field: str
    label: str
    units: str = ""
    format_spec: str = ""


@dataclass(frozen=True)
class Table:
    """Ordered columns and rows, ready for a publisher to lay out.

    Args:
        columns: Nonempty sequence of columns in display order.
        rows: Ordered records, each containing every column field. Use
            `None` for a missing cell, not zero. Extra fields are retained
            but not displayed by default.
        caption: Optional text identifying the table or its context.
    """

    columns: tuple[Column, ...]
    rows: tuple[Mapping[str, Cell], ...]
    caption: str = ""

    def __post_init__(self) -> None:
        columns = tuple(self.columns)
        fields = {column.field for column in columns}
        if not fields or len(fields) != len(columns):
            raise ValueError("Table needs nonempty, distinct columns")
        rows = tuple(MappingProxyType(dict(row)) for row in self.rows)
        for i, row in enumerate(rows):
            if missing := fields - row.keys():
                raise ValueError(f"Table row {i} missing {sorted(missing)}")
        object.__setattr__(self, "columns", columns)
        object.__setattr__(self, "rows", rows)
