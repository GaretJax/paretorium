"""Paginate report text and tables; place Vega-Lite PDF artwork as vectors."""

from io import BytesIO
from pathlib import Path
from xml.sax.saxutils import escape

import vl_convert as vl
from pypdf import PageObject, PdfReader, PdfWriter
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import (
    Flowable,
    KeepTogether,
    LongTable,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    TableStyle,
)

from ._format import cell_text, heading
from .report import Figure, Report
from .tables import Table

type _Placement = tuple[int, PageObject, float, float, float]


class _Artwork(Flowable):
    def __init__(
        self, figure: Figure, placements: list[_Placement], max_height: float
    ) -> None:
        super().__init__()
        pdf = vl.vegalite_to_pdf(figure.chart.to_dict())
        self.page = PdfReader(BytesIO(pdf)).pages[0]
        try:
            self.chart_width = float(self.page.mediabox.width)
            self.chart_height = float(self.page.mediabox.height)
        except (TypeError, ValueError) as exc:
            raise ValueError("Invalid size for rendered chart") from exc
        if self.chart_width <= 0 or self.chart_height <= 0:
            raise ValueError(
                "Rendered chart must have nonzero width and height"
            )
        self.placements = placements
        self.max_height = max_height
        self.scale = 1.0

    def wrap(self, aW: float, aH: float) -> tuple[float, float]:
        self.scale = min(
            aW / self.chart_width, self.max_height / self.chart_height, 1
        )
        self.width = self.chart_width * self.scale
        self.height = self.chart_height * self.scale
        return self.width, self.height

    def draw(self) -> None:
        x, y = self.canv.absolutePosition(0, 0)
        self.placements.append(
            (self.canv.getPageNumber() - 1, self.page, self.scale, x, y)
        )


def _footer(canvas: Canvas, doc: SimpleDocTemplate) -> None:
    canvas.setFont("Helvetica", 9)
    canvas.setFillColor(colors.HexColor("#475569"))
    canvas.drawRightString(
        doc.pagesize[0] - doc.rightMargin, 24, f"Page {canvas.getPageNumber()}"
    )


def export_pdf(report: Report, path: Path) -> Path:
    """Render a paginated A4 report with vector charts and repeated table headers.

    Args:
        report: Sections containing charts and tables. Chart interactions
            are not available in PDF.
        path: Output PDF filename. Parent directories are created.

    Returns:
        The output path.
    """
    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        title=report.title,
        topMargin=40,
        bottomMargin=40,
        leftMargin=36,
        rightMargin=36,
    )
    styles = getSampleStyleSheet()
    caption = ParagraphStyle(
        "Caption",
        parent=styles["Normal"],
        fontSize=9,
        leading=12,
        textColor=colors.HexColor("#475569"),
        spaceAfter=8,
    )
    body: list[Flowable] = [Paragraph(escape(report.title), styles["Title"])]
    if report.introduction:
        body.append(Paragraph(escape(report.introduction), styles["BodyText"]))

    placements: list[_Placement] = []
    for section in report.sections:
        prefix: list[Flowable] = [
            Paragraph(escape(section.title), styles["Heading2"])
        ]
        if section.introduction:
            intro = Paragraph(escape(section.introduction), styles["BodyText"])
            intro.keepWithNext = True
            prefix.append(intro)
        for block in section.blocks:
            if isinstance(block, Figure):
                # Reserve room for captions and section headings on a fresh page.
                artwork = _Artwork(block, placements, doc.height * 0.8)
                items = [*prefix, artwork]
                if block.caption:
                    items.append(Paragraph(escape(block.caption), caption))
                body.append(KeepTogether(items))
            else:
                body.extend(prefix)
                if block.caption:
                    label = Paragraph(escape(block.caption), caption)
                    label.keepWithNext = True
                    body.append(label)
                body.append(_pdf_table(block, doc.width - 12))
            prefix.clear()
            body.append(Spacer(1, 10))
        body.extend(prefix)

    doc.build(body, onFirstPage=_footer, onLaterPages=_footer)
    writer = PdfWriter(clone_from=BytesIO(buffer.getvalue()))
    for page_index, artwork, scale, x, y in placements:
        writer.pages[page_index].merge_transformed_page(
            artwork, (scale, 0, 0, scale, x, y)
        )
    path.parent.mkdir(parents=True, exist_ok=True)
    writer.write(path)
    return path


def _pdf_table(table: Table, width: float) -> LongTable:
    base = ParagraphStyle(
        "Cell", fontName="Helvetica", fontSize=8.5, leading=11
    )
    header = ParagraphStyle("Header", parent=base, fontName="Helvetica-Bold")
    number = ParagraphStyle("Number", parent=base, alignment=2)
    data = [
        [
            Paragraph(escape(heading(column)), header)
            for column in table.columns
        ]
    ]
    for row in table.rows:
        data.append(
            [
                Paragraph(
                    escape(cell_text(row[column.field], column)),
                    number
                    if type(row[column.field]) in {int, float}
                    else base,
                )
                for column in table.columns
            ]
        )
    # Give long identifiers and descriptions more room without letting a
    # single column take all of the available width.
    weights = [
        min(3, max(1, max(len(cell.getPlainText()) for cell in col) / 22))
        for col in zip(*data, strict=True)
    ]
    return LongTable(
        data,
        colWidths=[width * weight / sum(weights) for weight in weights],
        repeatRows=1,
        splitInRow=1,
        hAlign="LEFT",
        style=TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e2e8f0")),
                (
                    "ROWBACKGROUNDS",
                    (0, 1),
                    (-1, -1),
                    [colors.white, colors.HexColor("#f8fafc")],
                ),
                (
                    "LINEBELOW",
                    (0, 0),
                    (-1, 0),
                    0.5,
                    colors.HexColor("#94a3b8"),
                ),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ]
        ),
    )
