"""A portable document structure without page or viewport settings."""

from dataclasses import dataclass

import altair as alt

from .tables import Table


@dataclass(frozen=True)
class Figure:
    """A native Vega-Lite chart and its surrounding text.

    Args:
        chart: Complete Altair chart, possibly with layers or panels.
        caption: Optional plain-text explanation, shown below the chart.
    """

    chart: alt.TopLevelMixin
    caption: str = ""


@dataclass(frozen=True)
class Section:
    """An ordered group of figures and tables.

    Args:
        title: Section heading.
        blocks: Figures and tables in reading order.
        introduction: Optional plain text shown before the blocks.
    """

    title: str
    blocks: tuple[Figure | Table, ...]
    introduction: str = ""

    def __post_init__(self) -> None:
        object.__setattr__(self, "blocks", tuple(self.blocks))


@dataclass(frozen=True)
class Report:
    """A document that can be published through multiple media.

    Args:
        title: Document title.
        sections: Sections in reading order.
        introduction: Optional plain text shown before the first section.
    """

    title: str
    sections: tuple[Section, ...]
    introduction: str = ""

    def __post_init__(self) -> None:
        object.__setattr__(self, "sections", tuple(self.sections))
