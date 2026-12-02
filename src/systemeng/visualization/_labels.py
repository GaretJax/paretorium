"""Selected design ID annotations for summary tradespaces."""

from collections.abc import Sequence
from typing import cast

import altair as alt

from .overlays import Domain
from .tables import Cell
from .theme import Theme

# Use the smallest built-in tradespace as a conservative layout canvas.
_PANEL_WIDTH, _PANEL_HEIGHT = 250, 175
_FONT_SIZE, _LINE_HEIGHT = 11, 13

type _Box = tuple[float, float, float, float]


def design_labels(
    rows: list[dict[str, Cell]],
    ids: Sequence[str],
    *,
    x: alt.X,
    y: alt.Y,
    x_domain: Domain,
    y_domain: Domain,
    theme: Theme,
) -> alt.Chart:
    lookup = {str(row["concept"]): row for row in rows}
    lookup.update(
        {
            str(row["design_id"]): row
            for row in rows
            if row["design_id"] is not None
        }
    )
    grouped: dict[tuple[float, float], list[str]] = {}
    seen: set[str] = set()
    x0, x1 = x_domain
    y0, y1 = y_domain
    for key in ids:
        row = lookup.get(key)
        if row is None:
            raise ValueError(f"No design {key!r} in the selected scenario")
        design_id = cast(str | None, row["design_id"])
        if design_id is None:
            raise ValueError(f"Design {key!r} has no short ID to label")
        if design_id in seen:
            continue
        seen.add(design_id)
        a, b = cast(float, row["x"]), cast(float, row["y"])
        if x0 <= a <= x1 and y0 <= b <= y1:
            grouped.setdefault((a, b), []).append(design_id)

    offset = max(8, 7 * theme.point_size_scale**0.5)
    labels: list[dict[str, str | float | bool]] = []
    placed: list[_Box] = []
    for (a, b), group in grouped.items():
        px = (a - x0) / (x1 - x0) * _PANEL_WIDTH
        py = (y1 - b) / (y1 - y0) * _PANEL_HEIGHT
        width = 2 + max(map(len, group)) * _FONT_SIZE * 0.68
        height = 2 + len(group) * _LINE_HEIGHT
        left, below, box = _label_position(
            px, py, width, height, offset, placed
        )
        placed.append(box)
        labels.append(
            {
                "x": a,
                "y": b,
                "ids": "\n".join(group),
                "left": left,
                "below": below,
            }
        )
    return (
        alt.Chart(alt.InlineData(values=labels))
        .mark_text(
            align=alt.ExprRef(expr="datum.left ? 'right' : 'left'"),
            baseline=alt.ExprRef(expr="datum.below ? 'top' : 'bottom'"),
            dx=alt.ExprRef(expr=f"datum.left ? {-offset} : {offset}"),
            dy=alt.ExprRef(expr=f"datum.below ? {offset} : {-offset}"),
            color=theme.design_label_color,
            fontSize=_FONT_SIZE,
            lineHeight=_LINE_HEIGHT,
            fontWeight="bold",
            lineBreak="\n",
            clip=True,
        )
        .encode(x=x, y=y, text=alt.Text("ids:N"))
    )


def _label_position(
    px: float,
    py: float,
    width: float,
    height: float,
    offset: float,
    placed: list[_Box],
) -> tuple[bool, bool, _Box]:
    """Try four nearby positions; keep the inward offset if all are crowded."""

    def box(left: bool, below: bool) -> _Box:
        x = px - offset - width if left else px + offset
        y = py + offset if below else py - offset - height
        return x, y, x + width, y + height

    left, below = px > _PANEL_WIDTH / 2, py < _PANEL_HEIGHT * 0.35
    for l, b in (
        (left, below),
        (not left, below),
        (left, not below),
        (not left, not below),
    ):
        a, c, d, e = candidate = box(l, b)
        if not (0 <= a <= d <= _PANEL_WIDTH and 0 <= c <= e <= _PANEL_HEIGHT):
            continue
        if not any(
            a < right and d > x and c < bottom and e > y
            for x, y, right, bottom in placed
        ):
            return l, b, candidate
    return left, below, box(left, below)
