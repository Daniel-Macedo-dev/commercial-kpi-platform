"""The workbook, built from the March 2026 numbers of the worked example and read back with openpyxl."""

from dataclasses import replace
from datetime import date, datetime
from decimal import Decimal

import openpyxl
import pytest
from openpyxl.styles import DEFAULT_FONT
from openpyxl.utils import get_column_letter, range_boundaries

from pipeline.labels import REASONS, TERMS
from report.data import CheckLine, DifferenceLine, RepLine, ReportData, SummaryLine
from report.workbook import write_workbook

SHEETS = ["Resumo", "Vendedores", "CRM x ERP", "Verificações"]

GREEN, RED, AMBER = "006100", "9C0006", "7F4F00"

# What a cell of a table is printed on: the white rows and the row stripe of TableStyleMedium2 in the default theme.
TABLE_BACKGROUNDS = ("FFFFFF", "DCE6F1")

# A right-aligned column keeps clear of the filter button. One level of indent is three spaces wide.
INDENT = 2
INDENT_ROOM = 3 * INDENT

REP_NUMBERS = ("net_sales_with_target", "net_sales_without_target", "target", "achievement", "gap_to_target")

# The columns of each sheet that are not left to the default alignment.
ALIGNED = {
    "Resumo": {"Valor": "right"},
    "Vendedores": {TERMS[term]["pt"]: "right" for term in REP_NUMBERS},
    "CRM x ERP": {"Valor": "right"},
    "Verificações": {"Esperado": "right", "Encontrado": "right", "Situação": "center"},
}


def money(name, value, empty_text="sem dado"):
    return SummaryLine(name, None if value is None else Decimal(value), "money", empty_text)


def percent(name, value, empty_text="sem dado"):
    return SummaryLine(name, None if value is None else Decimal(value), "percent", empty_text)


def count(name, value):
    return SummaryLine(name, value, "count", "sem dado")


SUMMARY = [
    money("Venda bruta", "3700.00"),
    money("Desconto", "170.00"),
    percent("Taxa de desconto", "0.0459"),
    money("Imposto", "635.40"),
    money("Devoluções", "237.80"),
    money("Venda líquida", "2656.80"),
    money("Valor faturado", "3530.00"),
    count("Notas válidas", 4),
    money("Meta", "2100.00", "sem meta"),
    percent("Atingimento", "0.9137", "sem meta"),
    money("Diferença para a meta", "-181.20", "sem meta"),
    money("Venda líquida sem meta", "738.00"),
    count("Unidades", 22),
    percent("Crescimento", None),
    money("Venda líquida no fechamento", "2673.20"),
    money("Mudança após o fechamento", "-16.40"),
]

REPS = [
    RepLine(
        "R16", "Representante 16", "Sudeste", "Hospital",
        Decimal("1918.80"), Decimal("0.00"), Decimal("2100.00"), Decimal("0.9137"), Decimal("-181.20"),
    ),
    RepLine("R23", "Representante 23", "Sul", "Varejo", Decimal("0.00"), Decimal("738.00"), None, None, None),
]

DIFFERENCES = [
    DifferenceLine("D2", "001005", "R16", "Faturado em outro mês", Decimal("600.00")),
    DifferenceLine("D3", None, "R16", "Nota cancelada", Decimal("300.00")),
    DifferenceLine("D4", None, "R16", "Só uma parte foi faturada", Decimal("225.00")),
    DifferenceLine("D5", None, "R16", "Negócio ganho sem nota", Decimal("400.00")),
    DifferenceLine("D9", None, "R16", "Valor diferente, motivo desconhecido", Decimal("20.00")),
    DifferenceLine(None, "001002", "R16", "Nota sem negócio ganho", Decimal("-500.00")),
]

LONG_DETAIL = "A devolução D0002 cita uma nota fiscal que não está em nenhum arquivo recebido até a data. " * 3

BLOCKS = "Bloqueia a publicação"

ROWS_LOST = "Linhas perdidas entre arquivo e tabela"

CHECKS = [
    CheckLine(ROWS_LOST, "all", BLOCKS, Decimal("0"), Decimal("0"), "Passou", "Conferido", False),
    CheckLine("Devolução sem a nota", "D0002|1", "Aviso", None, None, "Falhou", LONG_DETAIL, True),
    CheckLine("Chave repetida", "all", BLOCKS, 0, 0, "Passou", "", False),
    CheckLine("Arquivo trocado por nova versão", "erp|2026-W10", "Aviso", 1, 2, "Falhou", "Versão 2", True),
]

DATA = ReportData(date(2026, 4, 27), date(2026, 3, 1), SUMMARY, REPS, DIFFERENCES, CHECKS)

EMPTY_LISTS = ReportData(date(2026, 4, 27), date(2026, 3, 1), [], [], [], [])

every_shape = pytest.mark.parametrize(
    "data", [DATA, replace(DATA, month=None), EMPTY_LISTS], ids=["full", "no-month", "empty-lists"]
)


def open_report(tmp_path, data=DATA):
    return openpyxl.load_workbook(write_workbook(data, tmp_path))


def header_row(sheet):
    """The frozen header row is the one just above the first row that scrolls."""
    return int(sheet.freeze_panes[1:]) - 1


def rows(sheet):
    """The cells below the header, one dictionary per row, keyed by the column title."""
    titles = [cell.value for cell in sheet[header_row(sheet)]]
    return [dict(zip(titles, row, strict=True)) for row in sheet.iter_rows(min_row=header_row(sheet) + 1)]


def values(sheet):
    return [[cell.value for cell in row] for row in sheet.iter_rows()]


def texts(sheet):
    return [value for row in values(sheet) for value in row if isinstance(value, str)]


def summary_cells(book):
    return {row["Indicador"].value: row["Valor"] for row in rows(book["Resumo"])}


def test_the_file_is_named_after_as_of_and_has_four_sheets(tmp_path):
    path = write_workbook(DATA, tmp_path)

    assert path == tmp_path / "commercial-kpi-report_2026-04-27.xlsx"
    assert openpyxl.load_workbook(path).sheetnames == SHEETS


def test_resumo_has_the_worked_example_as_numbers_in_the_order_received(tmp_path):
    book = open_report(tmp_path)
    cells = summary_cells(book)

    assert list(cells) == [line.name for line in SUMMARY]
    expected = {
        "Venda líquida": (2656.80, "#,##0.00"),
        "Meta": (2100.00, "#,##0.00"),
        "Atingimento": (0.9137, "0.00%"),
        "Venda líquida sem meta": (738.00, "#,##0.00"),
        "Venda líquida no fechamento": (2673.20, "#,##0.00"),
        "Mudança após o fechamento": (-16.40, "#,##0.00"),
        "Unidades": (22, "#,##0"),
    }
    for name, (value, number_format) in expected.items():
        assert (cells[name].data_type, cells[name].value, cells[name].number_format) == ("n", value, number_format)
    assert cells["Crescimento"].value == "sem dado"


@pytest.mark.parametrize("kind", ["money", "percent", "count"])
def test_a_summary_line_without_value_says_why(tmp_path, kind):
    line = SummaryLine("Meta", None, kind, "sem meta")

    cell = summary_cells(open_report(tmp_path, replace(DATA, summary=[line])))["Meta"]

    assert (cell.data_type, cell.value) == ("s", "sem meta")


def test_resumo_shows_the_dates_and_that_the_data_is_fictitious(tmp_path):
    sheet = open_report(tmp_path)["Resumo"]

    assert (sheet["A2"].value, sheet["B2"].value) == ("Data de referência", datetime(2026, 4, 27))
    assert (sheet["A3"].value, sheet["B3"].value) == ("Último mês fechado", datetime(2026, 3, 1))
    assert (sheet["B2"].number_format, sheet["B3"].number_format) == ("mm-dd-yy", "mmm/yyyy")
    assert any("fictícios" in text for text in texts(sheet))


def test_vendedores_has_the_column_titles_of_the_project(tmp_path):
    sheet = open_report(tmp_path)["Vendedores"]

    terms = ("net_sales_with_target", "net_sales_without_target", "target", "achievement", "gap_to_target")
    assert [cell.value for cell in sheet[header_row(sheet)]] == [
        "Código",
        "Vendedor",
        "Região",
        "Canal",
        *[TERMS[term]["pt"] for term in terms],
    ]


def test_vendedores_says_sem_meta_for_a_rep_without_target(tmp_path):
    first, second = rows(open_report(tmp_path)["Vendedores"])

    assert first["Meta"].value == 2100.00
    assert (first["Atingimento"].value, first["Atingimento"].number_format) == (0.9137, "0.00%")
    assert first["Diferença para a meta"].value == -181.20
    assert [second[name].value for name in ("Meta", "Atingimento", "Diferença para a meta")] == ["sem meta"] * 3
    assert second["Venda líquida sem meta"].value == 738.00


def test_crm_x_erp_adds_up_to_the_difference_of_march(tmp_path):
    lines = rows(open_report(tmp_path)["CRM x ERP"])
    *differences, total = lines

    assert [row["Motivo"].value for row in differences] == [line.reason for line in DIFFERENCES]
    assert (total["Negócio"].value, total["Valor"].value) == ("Total", 1045.00)
    assert total["Valor"].data_type == "n"
    assert [row["Nota fiscal"].value for row in differences] == ["001005", "–", "–", "–", "–", "001002"]
    assert differences[5]["Negócio"].value == "sem negócio"


# Every reason of the project, with each way an invoice number or a deal can be empty.
@pytest.mark.parametrize("empty", [None, "", "\x00"], ids=["none", "blank", "illegal-only"])
def test_an_empty_invoice_is_a_dash_for_every_reason(tmp_path, empty):
    reasons = [names["pt"] for names in REASONS.values()]
    differences = [DifferenceLine("D1", empty, "R16", reason, Decimal("1.00")) for reason in reasons]
    differences.append(DifferenceLine(empty, "001002", "R16", reasons[0], Decimal("1.00")))

    *lines, without_deal, _total = rows(open_report(tmp_path, replace(DATA, differences=differences))["CRM x ERP"])

    assert [(row["Motivo"].value, row["Nota fiscal"].value) for row in lines] == [(reason, "–") for reason in reasons]
    assert without_deal["Negócio"].value == "sem negócio"


def test_failed_checks_come_first_and_keep_their_order(tmp_path):
    lines = rows(open_report(tmp_path)["Verificações"])

    assert [row["Verificação"].value for row in lines] == [
        "Devolução sem a nota",
        "Arquivo trocado por nova versão",
        "Linhas perdidas entre arquivo e tabela",
        "Chave repetida",
    ]
    assert [row["Situação"].font.color.rgb[-6:] for row in lines] == [AMBER, AMBER, GREEN, GREEN]
    assert (lines[0]["Esperado"].value, lines[0]["Encontrado"].value) == ("sem valor esperado", "sem valor encontrado")
    assert (lines[1]["Esperado"].value, lines[1]["Encontrado"].value) == (1, 2)
    assert lines[3]["Detalhe"].value == "sem detalhe"


def contrast(first, second):
    """The contrast ratio of two RRGGBB colours, as WCAG defines it."""

    def luminance(colour):
        parts = [int(colour[start : start + 2], 16) / 255 for start in (0, 2, 4)]
        red, green, blue = [part / 12.92 if part <= 0.04045 else ((part + 0.055) / 1.055) ** 2.4 for part in parts]
        return 0.2126 * red + 0.7152 * green + 0.0722 * blue

    light, dark = sorted((luminance(first), luminance(second)), reverse=True)
    return (light + 0.05) / (dark + 0.05)


def test_red_is_only_for_a_failed_check_that_blocks_publication(tmp_path):
    blocking = replace(CHECKS[0], status="Falhou", failed=True)
    warning, passed = CHECKS[1], CHECKS[2]

    lines = rows(open_report(tmp_path, replace(DATA, checks=[blocking, warning, passed]))["Verificações"])

    assert [(row["Severidade"].value, row["Situação"].value) for row in lines] == [
        (BLOCKS, "Falhou"),
        ("Aviso", "Falhou"),
        (BLOCKS, "Passou"),
    ]
    colours = [row["Situação"].font.color.rgb[-6:] for row in lines]
    assert colours == [RED, AMBER, GREEN]
    for colour in colours:
        for background in TABLE_BACKGROUNDS:
            assert contrast(colour, background) >= 4.5, f"{colour} on {background}"


@pytest.mark.parametrize("number", ["0.50", "-16.40", "1234.5678", "0.00"])
def test_a_fractional_number_of_a_check_keeps_its_decimals(tmp_path, number):
    check = replace(CHECKS[0], expected=Decimal(number), found=Decimal(number))

    [row] = rows(open_report(tmp_path, replace(DATA, checks=[check]))["Verificações"])

    for name in ("Esperado", "Encontrado"):
        assert (row[name].data_type, row[name].value) == ("n", float(number))
        assert row[name].number_format == "#,##0.00"


def test_two_reports_of_the_same_data_have_the_same_values(tmp_path):
    first = open_report(tmp_path / "first")
    second = open_report(tmp_path / "second")

    assert [values(sheet) for sheet in first] == [values(sheet) for sheet in second]


def test_without_a_closed_month_the_month_sheets_show_nenhum(tmp_path):
    book = open_report(tmp_path, replace(DATA, month=None))

    assert book["Resumo"]["B3"].value == "ainda não há mês fechado"
    for name in ("Vendedores", "CRM x ERP"):
        assert [row[0] for row in values(book[name])[header_row(book[name]) :]] == ["nenhum"]
        assert not book[name].tables
    assert len(rows(book["Verificações"])) == len(CHECKS)


def test_without_a_difference_row_the_sheet_shows_nenhum(tmp_path):
    sheet = open_report(tmp_path, replace(DATA, differences=[]))["CRM x ERP"]

    assert [row[0] for row in values(sheet)[header_row(sheet) :]] == ["nenhum"]
    assert not sheet.tables


def test_every_empty_list_shows_nenhum_without_a_table(tmp_path):
    book = open_report(tmp_path, ReportData(date(2026, 4, 27), date(2026, 3, 1), [], [], [], []))

    for sheet in book:
        assert [row[0] for row in values(sheet)[header_row(sheet) :]] == ["nenhum"]
        assert not sheet.tables


def test_a_rep_with_a_target_and_no_sale_shows_zeros(tmp_path):
    zero = Decimal("0.00")
    idle = RepLine("R01", "Representante 01", "Norte", "Hospital", zero, zero, Decimal("500.00"), zero, Decimal("-500"))

    [row] = rows(open_report(tmp_path, replace(DATA, reps=[idle]))["Vendedores"])

    for name in ("Venda líquida com meta", "Venda líquida sem meta", "Atingimento"):
        assert (row[name].data_type, row[name].value) == ("n", 0)
    assert row["Atingimento"].number_format == "0.00%"


@pytest.mark.parametrize("name", ['=HYPERLINK("http://example.invalid")', "=1+1", "#N/A"])
def test_a_name_from_the_data_is_never_a_formula(tmp_path, name):
    rep = replace(REPS[0], name=name)

    [row] = rows(open_report(tmp_path, replace(DATA, reps=[rep]))["Vendedores"])

    assert (row["Vendedor"].data_type, row["Vendedor"].value) == ("s", name)


def test_characters_that_excel_refuses_are_dropped(tmp_path):
    rep = replace(REPS[0], name="Ana\x00 \x0bSouza\x1f")

    [row] = rows(open_report(tmp_path, replace(DATA, reps=[rep]))["Vendedores"])

    assert row["Vendedor"].value == "Ana Souza"


def test_tables_cover_the_rows_and_leave_no_blank_cell(tmp_path):
    book = open_report(tmp_path)
    names = []

    for sheet in book:
        [table] = sheet.tables.values()
        names.append(table.name)
        left, top, right, bottom = range_boundaries(table.ref)
        assert (left, top, right) == (1, header_row(sheet), sheet.max_column)
        assert bottom > top
        assert table.tableStyleInfo.name.startswith("TableStyle")
        titles = [column.name for column in table.tableColumns]
        assert titles == [cell.value for cell in sheet[top]] and len(set(titles)) == len(titles)
        assert all(cell.value not in (None, "") for row in sheet[table.ref] for cell in row)
    assert len(set(names)) == len(SHEETS)


def test_each_sheet_is_one_page_wide_and_no_text_is_cut(tmp_path):
    for sheet in open_report(tmp_path):
        assert sheet.sheet_properties.pageSetUpPr.fitToPage
        assert (sheet.page_setup.fitToWidth, sheet.page_setup.fitToHeight) == (1, 0)
        widths = [sheet.column_dimensions[get_column_letter(column)].width for column in range(1, sheet.max_column + 1)]
        # The title is set in a much larger font than the rest.
        assert sum(widths) >= len(sheet["A1"].value) * 1.8
        for row in sheet.iter_rows(min_row=header_row(sheet)):
            for column, cell in enumerate(row):
                if isinstance(cell.value, str) and not cell.alignment.wrap_text:
                    assert len(cell.value) < widths[column], f"{sheet.title}!{cell.coordinate}"


def test_long_details_wrap(tmp_path):
    sheet = open_report(tmp_path)["Verificações"]

    assert rows(sheet)[0]["Detalhe"].alignment.wrap_text
    assert sheet.column_dimensions["G"].width <= 70


@every_shape
def test_every_value_is_in_the_default_font_of_the_workbook(tmp_path, data):
    for sheet in open_report(tmp_path, data):
        for row in sheet.iter_rows():
            for cell in row:
                if cell.value is not None and cell.coordinate != "A1":
                    where = f"{sheet.title}!{cell.coordinate}"
                    assert (cell.font.name, cell.font.sz) == (DEFAULT_FONT.name, DEFAULT_FONT.sz), where


@every_shape
def test_the_sheet_title_is_the_default_font_larger_bold_and_coloured(tmp_path, data):
    for sheet in open_report(tmp_path, data):
        title = sheet["A1"]

        assert (title.font.name, title.font.sz) == (DEFAULT_FONT.name, 18)
        assert (title.font.b, title.font.color.theme) == (True, 3)
        assert title.style == "Normal"


def test_no_cell_of_a_table_hides_the_lines_or_the_stripes_of_its_style(tmp_path):
    book = open_report(tmp_path)

    assert [len(sheet.tables) for sheet in book] == [1] * len(SHEETS)
    for sheet in book:
        [table] = sheet.tables.values()
        assert table.tableStyleInfo.name == "TableStyleMedium2"
        for row in sheet[table.ref]:
            for cell in row:
                where = f"{sheet.title}!{cell.coordinate}"
                sides = (cell.border.left, cell.border.right, cell.border.top, cell.border.bottom)
                assert cell.style == "Normal", where
                assert [side.style for side in sides if side is not None and side.style] == [], where
                assert cell.fill.fill_type is None, where


@pytest.mark.parametrize("data", [DATA, EMPTY_LISTS], ids=["full", "empty-lists"])
def test_a_month_is_shown_as_month_and_year_and_stays_a_date(tmp_path, data):
    book = open_report(tmp_path, data)

    for cell in (book["Resumo"]["B3"], book["Vendedores"]["B2"], book["CRM x ERP"]["B2"]):
        assert (cell.value, cell.number_format) == (datetime(2026, 3, 1), "mmm/yyyy")
    assert (book["Resumo"]["B2"].value, book["Resumo"]["B2"].number_format) == (datetime(2026, 4, 27), "mm-dd-yy")


@every_shape
def test_each_column_is_aligned_by_what_it_holds_title_included(tmp_path, data):
    for sheet in open_report(tmp_path, data):
        top = header_row(sheet)
        bottom = sheet.max_row if sheet.tables else top  # the total below a table included
        for column in range(1, sheet.max_column + 1):
            title = sheet.cell(top, column)
            expected = ALIGNED[sheet.title].get(title.value)
            # No colour of its own, so that the table style keeps its titles legible on their background.
            assert (title.font.b, title.font.color) == (True, None)
            for row in range(top, bottom + 1):
                cell = sheet.cell(row, column)
                indent = INDENT if expected == "right" else 0
                where = f"{sheet.title}!{cell.coordinate}"
                assert (cell.alignment.horizontal, cell.alignment.indent) == (expected, indent), where


@every_shape
def test_a_right_aligned_column_has_room_for_its_title_and_the_indent(tmp_path, data):
    for sheet in open_report(tmp_path, data):
        for title in sheet[header_row(sheet)]:
            if ALIGNED[sheet.title].get(title.value) == "right":
                width = sheet.column_dimensions[title.column_letter].width
                assert width >= len(title.value) + INDENT_ROOM, f"{sheet.title}!{title.coordinate}"


def test_a_total_longer_than_its_title_has_room_for_the_indent(tmp_path):
    differences = [replace(DIFFERENCES[0], amount=Decimal("600000000000.00"))] * 2

    sheet = open_report(tmp_path, replace(DATA, differences=differences))["CRM x ERP"]

    assert sheet.column_dimensions["E"].width >= len("1,200,000,000,000.00") + INDENT_ROOM


# Longer than the widest column, and short enough for it only without the indent.
@pytest.mark.parametrize("length", [90, 55])
def test_a_wrapped_right_aligned_cell_keeps_its_indent(tmp_path, length):
    line = SummaryLine("Meta", None, "money", "sem meta ".ljust(length, "x"))

    cell = summary_cells(open_report(tmp_path, replace(DATA, summary=[line])))["Meta"]

    assert (cell.alignment.wrap_text, cell.alignment.horizontal, cell.alignment.indent) == (True, "right", INDENT)


def test_a_long_status_wraps_and_stays_centred(tmp_path):
    check = replace(CHECKS[0], status="Passou com ressalvas " * 5)

    [row] = rows(open_report(tmp_path, replace(DATA, checks=[check]))["Verificações"])

    assert (row["Situação"].alignment.wrap_text, row["Situação"].alignment.horizontal) == (True, "center")


@every_shape
def test_every_sheet_has_the_reference_date_and_the_page_count_at_its_foot(tmp_path, data):
    for sheet in open_report(tmp_path, data):
        footer = sheet.oddFooter
        parts = [part for part in (footer.left, footer.center, footer.right) if part.text]

        assert [part.text for part in parts] == ["Data de referência: 27/04/2026", "Página &P de &N"], sheet.title
        for part in parts:
            assert (part.font.split(",")[0], part.size) == (DEFAULT_FONT.name, DEFAULT_FONT.sz)
