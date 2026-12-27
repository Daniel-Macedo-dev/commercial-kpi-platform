"""The weekly Excel report. Everything it writes is in Portuguese."""

from copy import copy
from datetime import date
from decimal import Decimal
from pathlib import Path

from openpyxl import Workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import DEFAULT_FONT, Alignment
from openpyxl.styles.colors import Color
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.table import Table, TableStyleInfo

from pipeline.labels import label
from report.data import ReportData

TITLE = "Relatório comercial semanal"
NOTICE = "Os dados deste relatório são fictícios."
NO_MONTH = "ainda não há mês fechado"
NONE = "nenhum"
ABSENT = "sem dado"
# Some reasons are about the whole deal and carry no invoice number although one exists, so the mark says nothing
# about why: the name of the reason already says when there is no invoice.
NO_INVOICE = "–"

DATE_FORMAT = "mm-dd-yy"  # built in: Excel shows it the way the reader writes dates
MONTH_FORMAT = "mmm/yyyy"
# kind of number: number format
NUMBERS = {"money": "#,##0.00", "percent": "0.00%", "count": "#,##0"}

# Colours only: a named style or a fill on a table cell would hide the lines and stripes of the table.
PASSED_COLOR = "006100"
FAILED_COLOR = "9C0006"  # red is only for a failed check that blocks publication
WARNING_COLOR = "7F4F00"  # a failed check that is a warning
TITLE_COLOR = Color(theme=3)

WIDEST_COLUMN = 60
# Excel draws the filter button over the right edge of a title: a right-aligned column is indented to stay clear.
RIGHT_INDENT = 2
INDENT_ROOM = 3 * RIGHT_INDENT  # characters of width: one level of indent is three spaces


def write_workbook(data: ReportData, folder) -> Path:
    """Writes the report of `data` into `folder` and returns the path of the file."""
    book = Workbook()
    _summary_sheet(book.active, data)
    _reps_sheet(book.create_sheet(), data)
    _differences_sheet(book.create_sheet(), data)
    _checks_sheet(book.create_sheet(), data)
    for sheet in book:
        _footer(sheet, data.as_of)
    path = Path(folder) / f"commercial-kpi-report_{data.as_of.isoformat()}.xlsx"
    path.parent.mkdir(parents=True, exist_ok=True)
    book.save(path)
    return path


def _summary_sheet(sheet, data):
    _start(sheet, "Resumo", TITLE)
    _put(sheet["A2"], "Data de referência")
    _put(sheet["B2"], data.as_of)
    _put(sheet["A3"], "Último mês fechado")
    _put(sheet["B3"], data.month, absent=NO_MONTH)
    sheet["B3"].number_format = MONTH_FORMAT
    _put(sheet["A4"], NOTICE)
    lines = [[(line.name,), (line.value, line.kind, line.empty_text)] for line in data.summary]
    _table(sheet, "tblResumo", 6, ["Indicador", "Valor"], lines, align={"Valor": "right"})
    _finish(sheet, overflowing={"A4": NOTICE})


def _reps_sheet(sheet, data):
    _start(sheet, "Vendedores", "Vendedores")
    _month_line(sheet, data.month)
    titles = [
        "Código",
        "Vendedor",
        "Região",
        "Canal",
        "Venda líquida com meta",
        "Venda líquida sem meta",
        "Meta",
        "Atingimento",
        "Diferença para a meta",
    ]
    lines = []
    for rep in data.reps if data.month else []:
        no_target = "sem meta" if rep.target is None else ABSENT
        lines.append(
            [
                (rep.code,),
                (rep.name,),
                (rep.region,),
                (rep.channel,),
                (rep.net_sales_with_target, "money"),
                (rep.net_sales_without_target, "money"),
                (rep.target, "money", no_target),
                (rep.achievement, "percent", no_target),
                (rep.gap_to_target, "money", no_target),
            ]
        )
    _table(sheet, "tblVendedores", 4, titles, lines, align=dict.fromkeys(titles[4:], "right"))
    _finish(sheet, landscape=True)


def _differences_sheet(sheet, data):
    _start(sheet, "CRM x ERP", "Diferenças entre CRM e ERP")
    _month_line(sheet, data.month)
    differences = data.differences if data.month else []
    lines = [
        [
            (line.deal, None, "sem negócio"),
            (line.invoice, None, NO_INVOICE),
            (line.rep,),
            (line.reason,),
            (line.amount, "money"),
        ]
        for line in differences
    ]
    titles = ["Negócio", "Nota fiscal", "Vendedor", "Motivo", "Valor"]
    last = _table(sheet, "tblDiferencas", 4, titles, lines, align={"Valor": "right"})
    if differences:
        # Below the table, so that sorting or filtering the rows never moves the total.
        total = last + 1
        _put(sheet.cell(total, 1), "Total")
        sheet.merge_cells(start_row=total, start_column=2, end_row=total, end_column=4)
        _put(sheet.cell(total, 5), sum((line.amount for line in differences), Decimal("0")), "money")
        for column in (1, 5):
            sheet.cell(total, column).font = _font(b=True)
        sheet.cell(total, 5).alignment = _alignment("right")
    _finish(sheet)


def _checks_sheet(sheet, data):
    _start(sheet, "Verificações", "Verificações")
    titles = ["Verificação", "Item", "Severidade", "Esperado", "Encontrado", "Situação", "Detalhe"]
    checks = sorted(data.checks, key=lambda check: not check.failed)  # stable: the order received otherwise
    lines = [
        [
            (check.name,),
            (check.subject,),
            (check.severity,),
            (check.expected, None, "sem valor esperado"),
            (check.found, None, "sem valor encontrado"),
            (check.status,),
            (check.detail, None, "sem detalhe"),
        ]
        for check in checks
    ]
    align = {"Esperado": "right", "Encontrado": "right", "Situação": "center"}
    _table(sheet, "tblVerificacoes", 3, titles, lines, align=align)
    warning = label("severity", "warn", "pt")
    for row, check in enumerate(checks, start=4):
        color = PASSED_COLOR
        if check.failed:
            color = WARNING_COLOR if check.severity == warning else FAILED_COLOR
        sheet.cell(row, 6).font = _font(color=Color(color))
    _finish(sheet, landscape=True)


def _font(**changes):
    """The default font of the workbook with only `changes` made to it."""
    font = copy(DEFAULT_FONT)
    for attribute, value in changes.items():
        setattr(font, attribute, value)
    return font


def _start(sheet, name, title):
    sheet.title = name
    _put(sheet["A1"], title)
    sheet["A1"].font = _font(b=True, sz=18, color=TITLE_COLOR)


def _month_line(sheet, month):
    if month is None:
        _put(sheet["A2"], NO_MONTH.capitalize())
    else:
        _put(sheet["A2"], "Mês")
        _put(sheet["B2"], month)
        sheet["B2"].number_format = MONTH_FORMAT


def _put(cell, value, kind=None, absent=ABSENT):
    """Writes a value: text as text, a number or date as such, and `absent` where there is none."""
    if isinstance(value, str):
        value = ILLEGAL_CHARACTERS_RE.sub("", value)
    if value is None or value == "":
        value = absent
    if isinstance(value, str):
        cell.value = value
        cell.data_type = "s"  # openpyxl would read "=..." as a formula and "#N/A" as an error
    elif isinstance(value, date):
        cell.value = value
        cell.number_format = DATE_FORMAT
    else:
        if kind is None:
            whole = isinstance(value, int) or value.as_tuple().exponent >= 0
            kind = "count" if whole else "money"
        cell.value = value
        cell.number_format = NUMBERS[kind]


def _alignment(horizontal):
    return Alignment(horizontal=horizontal, vertical="top", indent=RIGHT_INDENT if horizontal == "right" else 0)


def _table(sheet, name, header, titles, lines, *, align) -> int:
    """Writes the titles on row `header` and the lines below, as an Excel table. Returns the last row used.

    `align` gives, by title, the horizontal alignment of a column: its title and its cells.
    """
    alignments = [_alignment(align.get(title)) for title in titles]
    for column, title in enumerate(titles, start=1):
        cell = sheet.cell(header, column)
        _put(cell, title)
        # No colour: the table style's own applies, and a title without a table stays black.
        cell.font = _font(b=True, color=None)
        cell.alignment = alignments[column - 1]
    sheet.freeze_panes = f"A{header + 1}"
    sheet.print_title_rows = f"{header}:{header}"
    if not lines:
        _put(sheet.cell(header + 1, 1), NONE)
        sheet.merge_cells(start_row=header + 1, start_column=1, end_row=header + 1, end_column=len(titles))
        return header + 1
    for row, line in enumerate(lines, start=header + 1):
        for column, value in enumerate(line, start=1):
            cell = sheet.cell(row, column)
            _put(cell, *value)
            cell.alignment = alignments[column - 1]
    last = header + len(lines)
    table = Table(displayName=name, ref=f"A{header}:{get_column_letter(len(titles))}{last}")
    table.tableStyleInfo = TableStyleInfo(name="TableStyleMedium2", showRowStripes=True)
    sheet.add_table(table)
    return last


def _shown_length(cell) -> int:
    value = cell.value
    if value is None:
        return 0
    if isinstance(value, str):
        return max(len(line) for line in value.split("\n"))
    if isinstance(value, date):
        return len("00/00/0000")
    return len(format(value, ".2%" if cell.number_format == "0.00%" else ",.2f"))


def _finish(sheet, *, landscape=False, overflowing=None):
    """Column widths and print setup. `overflowing` texts run over the empty cells beside them."""
    overflowing = overflowing or {}
    widths = []
    for column in range(1, sheet.max_column + 1):
        cells = [sheet.cell(row, column) for row in range(2, sheet.max_row + 1)]
        cells = [cell for cell in cells if cell.coordinate not in overflowing]
        longest = max((_shown_length(cell) for cell in cells), default=0)
        # Room beyond the text for the filter button of a table header, or for the indent that keeps clear of it.
        indented = any(cell.alignment.indent for cell in cells)
        width = min(longest + (INDENT_ROOM if indented else 4), WIDEST_COLUMN)
        widths.append(width)
        for cell in cells:
            fits = width - (INDENT_ROOM if cell.alignment.indent else 1)
            if isinstance(cell.value, str) and (_shown_length(cell) > fits or "\n" in cell.value):
                alignment = copy(cell.alignment)
                alignment.vertical, alignment.wrap_text = "top", True
                cell.alignment = alignment
    # The title, in a larger font, and the overflowing texts must stay inside the printed width.
    needed = max([len(sheet["A1"].value) * 2, *[len(text) + 4 for text in overflowing.values()]])
    widths[-1] += max(0, needed - sum(widths))
    for column, width in enumerate(widths, start=1):
        sheet.column_dimensions[get_column_letter(column)].width = width
    sheet.sheet_properties.pageSetUpPr.fitToPage = True
    sheet.page_setup.fitToWidth = 1
    sheet.page_setup.fitToHeight = 0
    sheet.page_setup.paperSize = sheet.PAPERSIZE_A4
    sheet.page_setup.orientation = "landscape" if landscape else "portrait"


def _footer(sheet, as_of):
    parts = (
        (sheet.oddFooter.left, f"Data de referência: {as_of:%d/%m/%Y}"),
        (sheet.oddFooter.right, "Página &P de &N"),
    )
    for part, text in parts:
        part.text = text
        part.font = f"{DEFAULT_FONT.name},Regular"
        part.size = int(DEFAULT_FONT.sz)
