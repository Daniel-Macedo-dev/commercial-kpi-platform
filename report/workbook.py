"""The weekly Excel report. Everything it writes is in Portuguese."""

from datetime import date
from decimal import Decimal
from pathlib import Path

from openpyxl import Workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Alignment, Font
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.table import Table, TableStyleInfo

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
# kind of number: (named style, number format)
NUMBERS = {"money": ("Comma", "#,##0.00"), "percent": ("Percent", "0.00%"), "count": (None, "#,##0")}

WIDEST_COLUMN = 60


def write_workbook(data: ReportData, folder) -> Path:
    """Writes the report of `data` into `folder` and returns the path of the file."""
    book = Workbook()
    _summary_sheet(book.active, data)
    _reps_sheet(book.create_sheet(), data)
    _differences_sheet(book.create_sheet(), data)
    _checks_sheet(book.create_sheet(), data)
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
    _put(sheet["A4"], NOTICE)
    lines = [[(line.name,), (line.value, line.kind, line.empty_text)] for line in data.summary]
    _table(sheet, "tblResumo", 6, ["Indicador", "Valor"], lines)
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
    _table(sheet, "tblVendedores", 4, titles, lines)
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
    last = _table(sheet, "tblDiferencas", 4, ["Negócio", "Nota fiscal", "Vendedor", "Motivo", "Valor"], lines)
    if differences:
        # Below the table, so that sorting or filtering the rows never moves the total.
        total = last + 1
        _put(sheet.cell(total, 1), "Total")
        sheet.merge_cells(start_row=total, start_column=2, end_row=total, end_column=4)
        _put(sheet.cell(total, 5), sum((line.amount for line in differences), Decimal("0")), "money")
        for column in (1, 5):
            sheet.cell(total, column).font = Font(bold=True)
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
    _table(sheet, "tblVerificacoes", 3, titles, lines)
    for row, check in enumerate(checks, start=4):
        cell = sheet.cell(row, 6)
        cell.style = "Bad" if check.failed else "Good"
        cell.alignment = Alignment(vertical="top")  # the named style resets it
    _finish(sheet, landscape=True)


def _start(sheet, name, title):
    sheet.title = name
    _put(sheet["A1"], title)
    sheet["A1"].style = "Title"


def _month_line(sheet, month):
    if month is None:
        _put(sheet["A2"], NO_MONTH.capitalize())
    else:
        _put(sheet["A2"], "Mês")
        _put(sheet["B2"], month)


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
        style, number_format = NUMBERS[kind]
        cell.value = value
        if style:
            cell.style = style
        cell.number_format = number_format  # after the style, which carries its own format


def _table(sheet, name, header, titles, lines) -> int:
    """Writes the titles on row `header` and the lines below, as an Excel table. Returns the last row used."""
    for column, title in enumerate(titles, start=1):
        cell = sheet.cell(header, column)
        _put(cell, title)
        cell.font = Font(bold=True)
        cell.alignment = Alignment(vertical="top")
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
            cell.alignment = Alignment(vertical="top")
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
        # Room beyond the text for the filter button of a table header.
        width = min(longest + 4, WIDEST_COLUMN)
        widths.append(width)
        for cell in cells:
            if isinstance(cell.value, str) and (_shown_length(cell) >= width or "\n" in cell.value):
                cell.alignment = Alignment(vertical="top", wrap_text=True)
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
