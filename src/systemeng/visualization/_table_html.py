"""Semantic HTML tables with optional, local browser interactions."""

from html import escape
from math import isfinite

from ._format import cell_text, heading
from .tables import Table

TABLE_STYLE = """
  .report-table { margin: 1.25rem 0; }
  .table-controls:not([hidden]) {
    display: flex; flex-wrap: wrap; align-items: end; gap: .5rem 1rem;
    margin: .5rem 0; font-size: .9rem;
  }
  .table-controls label { display: grid; gap: .15rem; min-width: 0; }
  .table-controls :is(input, select, button) { font: inherit; padding: .25rem; }
  .table-controls :is(input, select) { max-width: 100%; box-sizing: border-box; }
  .table-controls output { align-self: center; color: #475569; }
  .table-wrap { overflow-x: auto; }
  .table-wrap caption { padding: .4rem 0; }
  .table-wrap table { width: 100%; border-collapse: collapse; font-size: .9rem; }
  .table-wrap th, .table-wrap td {
    padding: .45rem .65rem; border-bottom: 1px solid #cbd5e1;
    text-align: left; overflow-wrap: anywhere;
  }
  .table-wrap th { background: #e2e8f0; }
  .table-wrap .number { text-align: right; font-variant-numeric: tabular-nums; }
  .table-sort {
    display: flex; align-items: baseline; justify-content: space-between; gap: .4rem;
    width: 100%; padding: 0; border: 0; background: none; color: inherit;
    font: inherit; text-align: inherit; cursor: pointer;
  }
  .table-sort:hover { text-decoration: underline; }
  .table-sort-icon::before { content: "↕"; }
  th[aria-sort="ascending"] .table-sort-icon::before { content: "↑"; }
  th[aria-sort="descending"] .table-sort-icon::before { content: "↓"; }
"""

TABLE_SCRIPT = r"""
(() => {
  const collator = new Intl.Collator(document.documentElement.lang, {
    numeric: true, sensitivity: 'base'
  });
  function compareCells(a, b, direction) {
    if (a.missing || b.missing) return Number(a.missing) - Number(b.missing);
    if (a.number === null && b.number === null) {
      return direction * collator.compare(a.text, b.text);
    }
    if (a.number === null) return direction;
    if (b.number === null) return -direction;
    return direction * (a.number < b.number ? -1 : a.number > b.number ? 1 : 0);
  }
  for (const block of document.querySelectorAll('.report-table')) {
    const controls = block.querySelector('.table-controls');
    if (!controls) continue;
    const body = block.querySelector('tbody');
    const rows = Array.from(body.rows, (row, index) => ({
      row, index,
      cells: Array.from(row.cells, cell => ({
        text: cell.textContent.toLowerCase(),
        number: cell.hasAttribute('data-integer') ? BigInt(cell.dataset.number) :
          cell.hasAttribute('data-number') ? Number(cell.dataset.number) : null,
        missing: cell.hasAttribute('data-missing')
      }))
    }));
    const search = controls.querySelector('input');
    const scope = controls.querySelector('select');
    const status = controls.querySelector('output');
    const headers = Array.from(block.querySelectorAll('thead th'));
    let sortColumn = -1;
    let direction = 1;

    function orderRows() {
      headers.forEach((th, i) => {
        if (i === sortColumn) {
          th.setAttribute('aria-sort', direction === 1 ? 'ascending' : 'descending');
        } else {
          th.removeAttribute('aria-sort');
        }
      });
      const ordered = sortColumn < 0 ? rows : [...rows].sort((a, b) =>
        compareCells(a.cells[sortColumn], b.cells[sortColumn], direction) || a.index - b.index
      );
      const fragment = document.createDocumentFragment();
      for (const {row} of ordered) fragment.append(row);
      body.append(fragment);
    }

    function filterRows() {
      const terms = search.value.toLowerCase().trim().split(/\s+/).filter(Boolean);
      const column = scope.value === '' ? null : Number(scope.value);
      let visible = 0;
      for (const {row, cells} of rows) {
        const target = column === null ? cells : [cells[column]];
        row.hidden = !terms.every(term => target.some(cell => cell.text.includes(term)));
        if (!row.hidden) visible++;
      }
      status.textContent = visible === 0 && terms.length ?
        `No matching rows (0 of ${rows.length})` : `${visible} of ${rows.length} rows`;
    }

    headers.forEach((th, i) => {
      const button = document.createElement('button');
      button.type = 'button';
      button.className = 'table-sort';
      const icon = document.createElement('span');
      icon.className = 'table-sort-icon';
      icon.setAttribute('aria-hidden', 'true');
      button.append(th.textContent, icon);
      th.replaceChildren(button);
      button.addEventListener('click', () => {
        direction = sortColumn === i ? -direction : 1;
        sortColumn = i;
        orderRows();
      });
    });
    search.addEventListener('input', filterRows);
    scope.addEventListener('change', filterRows);
    controls.querySelector('.table-reset').addEventListener('click', () => {
      search.value = '';
      scope.value = '';
      sortColumn = -1;
      direction = 1;
      orderRows();
      filterRows();
    });
    filterRows();
    controls.hidden = false;
  }
})();
"""


def table_html(table: Table) -> str:
    labels = [escape(heading(column)) for column in table.columns]
    parts = ['<div class="report-table">']
    if table.rows:
        parts.extend(
            (
                '<div class="table-controls" hidden>',
                '<label>Filter rows <input type="search"></label>',
                '<label>Search in <select><option value="">All columns</option>',
                *(
                    f'<option value="{i}">{label}</option>'
                    for i, label in enumerate(labels)
                ),
                '</select></label><button type="button" class="table-reset">Reset</button>',
                '<output aria-live="polite" aria-atomic="true"></output></div>',
            )
        )
    parts.append('<div class="table-wrap"><table>')
    if table.caption:
        parts.append(f"<caption>{escape(table.caption)}</caption>")
    parts.extend(
        (
            "<thead><tr>",
            *(f'<th scope="col">{label}</th>' for label in labels),
            "</tr></thead><tbody>",
        )
    )
    for row in table.rows:
        parts.append("<tr>")
        for column in table.columns:
            value = row[column.field]
            attrs = ""
            if value is None:
                attrs = " data-missing"
            elif type(value) is int:
                attrs = f' class="number" data-number="{value}" data-integer'
            elif type(value) is float:
                attrs = ' class="number"'
                if isfinite(value):
                    attrs += f' data-number="{value!r}"'
            parts.append(f"<td{attrs}>{escape(cell_text(value, column))}</td>")
        parts.append("</tr>")
    parts.append("</tbody></table></div></div>")
    return "".join(parts)
