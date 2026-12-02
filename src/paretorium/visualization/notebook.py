"""Show study visualizations in an IPython notebook output cell."""

from html import escape

import altair as alt

from .html import _render_html
from .report import Figure, Report, Section
from .tables import Table


def display_notebook(
    content: alt.TopLevelMixin | Figure | Table | Section | Report,
    *,
    height: int = 520,
) -> None:
    """Display an interactive chart, table, section, or report in a notebook.

    Charts keep their Vega-Lite interactions, and tables keep their sort
    and filter controls. Each call emits one isolated frame with a bundled
    runtime; inline-data visualizations do not need a CDN or output files.

    Args:
        content: Renderable Altair chart (including a composed layer or
            multi-panel chart), figure, table, section, or report. Display
            only charts and external data sources you trust.
        height: Positive frame height in pixels. Taller content, such as
            an atlas or a full report, can scroll inside the frame.

    Raises:
        ImportError: IPython is not installed. Install `paretorium[notebook]`.
        TypeError: The content is not a supported visualization object.
        ValueError: The height is not a positive integer.
    """
    if isinstance(height, bool) or not isinstance(height, int) or height <= 0:
        raise ValueError("height must be a positive integer in pixels")
    if isinstance(content, alt.TopLevelMixin):
        content = Figure(content)
    if not isinstance(content, (Figure, Table, Section, Report)):
        raise TypeError(
            "Expected an Altair chart, Figure, Table, Section, or Report"
        )

    try:
        from IPython.display import HTML, display
    except ImportError as exc:
        raise ImportError(
            "Notebook display needs IPython; install paretorium[notebook]."
        ) from exc

    page = escape(_render_html(content), quote=True)
    iframe = (
        '<div><iframe title="Interactive study visualization" '
        'sandbox="allow-scripts" '
        f'style="width: 100%; height: {height}px; border: 0;" '
        f'srcdoc="{page}"></iframe></div>'
    )
    display(HTML(iframe))
