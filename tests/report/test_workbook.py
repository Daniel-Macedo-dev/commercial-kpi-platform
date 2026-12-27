"""The workbook, built from the March 2026 numbers of the worked example and read back with openpyxl."""

from dataclasses import replace
from datetime import date, datetime
from decimal import Decimal

import openpyxl
import pytest
from openpyxl.utils import get_column_letter, range_boundaries

from pipeline.labels import REASONS, TERMS
from report.data import CheckLine, DifferenceLine, RepLine, ReportData, SummaryLine
from report.workbook import write_workbook

SHEETS = ["Resumo", "Vendedores", "CRM x ERP", "Verificações"]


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
    assert sheet["B2"].number_format == sheet["B3"].number_format == "mm-dd-yy"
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
    assert [row["Situação"].style for row in lines] == ["Bad", "Bad", "Good", "Good"]
    assert (lines[0]["Esperado"].value, lines[0]["Encontrado"].value) == ("sem valor esperado", "sem valor encontrado")
    assert (lines[1]["Esperado"].value, lines[1]["Encontrado"].value) == (1, 2)
    assert lines[3]["Detalhe"].value == "sem detalhe"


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
