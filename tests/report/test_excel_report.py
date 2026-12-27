"""`python -m report` on the published worked example, read back with openpyxl. These tests only read."""

import subprocess
import sys
from datetime import datetime
from decimal import Decimal
from pathlib import Path

import openpyxl
import pytest

from pipeline.labels import REASONS, TERMS
from pipeline.measures import measures

pytestmark = pytest.mark.db

ROOT = Path(__file__).resolve().parents[2]
MARCH = datetime(2026, 3, 1)

# The order of the terms table in docs/definitions.md, then the two values of the close.
SUMMARY = [
    "gross_sales",
    "discounts",
    "discount_rate",
    "taxes",
    "returns",
    "net_sales",
    "invoiced_amount",
    "valid_invoices",
    "target",
    "achievement",
    "gap_to_target",
    "net_sales_without_target",
    "units",
    "average_order_value",
    "average_price_per_unit",
    "win_rate",
    "crm_won_amount",
    "crm_minus_erp",
    "explained_difference",
    "unexplained_difference",
    "year_to_date",
    "same_month_last_year",
    "growth",
    "net_sales_at_close",
    "change_after_close",
]


def run_report(folder):
    """Run the command and open the file whose path it prints."""
    done = subprocess.run(
        [sys.executable, "-m", "report", "--output", str(folder)],
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=120,
    )
    assert done.returncode == 0, done.stdout + done.stderr
    path = Path(done.stdout.strip())
    assert path.parent == Path(folder)
    return openpyxl.load_workbook(path)


def rows(sheet):
    """The rows below the frozen header, by column title."""
    header = int(sheet.freeze_panes[1:]) - 1
    titles = [cell.value for cell in sheet[header]]
    return [
        dict(zip(titles, (cell.value for cell in row), strict=True)) for row in sheet.iter_rows(min_row=header + 1)
    ]


def values(book):
    return [[[cell.value for cell in row] for row in sheet.iter_rows()] for sheet in book]


def summary(book):
    return {row["Indicador"]: row["Valor"] for row in rows(book["Resumo"])}


def cents(value):
    return Decimal(str(value)).quantize(Decimal("0.01"))


def same_number(shown, measure):
    return shown == pytest.approx(float(measure), abs=1e-9)


@pytest.fixture(scope="module")
def book(worked_example_marts, tmp_path_factory):
    return run_report(tmp_path_factory.mktemp("report"))


def test_the_report_has_four_sheets_for_the_last_closed_month(book):
    assert book.sheetnames == ["Resumo", "Vendedores", "CRM x ERP", "Verificações"]
    assert book["Resumo"]["B2"].value == datetime(2026, 4, 27)
    assert book["Resumo"]["B3"].value == MARCH


def test_resumo_has_the_terms_in_order_with_the_numbers_of_the_worked_example(book):
    cells = summary(book)

    assert list(cells) == [TERMS[term]["pt"] for term in SUMMARY]
    by_term = dict(zip(SUMMARY, cells.values(), strict=True))
    assert cents(by_term["net_sales"]) == Decimal("2656.80")
    assert cents(by_term["target"]) == Decimal("2100.00")
    assert round(by_term["achievement"], 4) == 0.9137
    assert cents(by_term["net_sales_without_target"]) == Decimal("738.00")
    assert cents(by_term["net_sales_at_close"]) == Decimal("2673.20")
    assert cents(by_term["change_after_close"]) == Decimal("-16.40")
    assert by_term["same_month_last_year"] == by_term["growth"] == "sem dado"


def test_every_number_of_resumo_equals_the_measures(book, worked_example_marts):
    [figures] = measures(worked_example_marts, [MARCH.date()])

    for term, shown in zip(SUMMARY, summary(book).values(), strict=True):
        if figures[term] is None:
            assert shown == "sem dado", term
        else:
            assert same_number(shown, figures[term]), term


def test_vendedores_equals_the_measures_of_each_rep(book, worked_example_marts):
    by_rep = {
        figures["sales_rep_code"]: figures
        for figures in measures(worked_example_marts, [MARCH.date()], group_by=("sales_rep_code",))
        if figures["gross_sales"] is not None or figures["target"] is not None
    }
    lines = {row["Código"]: row for row in rows(book["Vendedores"])}

    assert list(lines) == sorted(by_rep)
    for code, row in lines.items():
        figures = by_rep[code]
        for term in ("net_sales_with_target", "net_sales_without_target"):
            assert same_number(row[TERMS[term]["pt"]], figures[term] or 0), (code, term)
        for term in ("target", "achievement", "gap_to_target"):
            if figures["target"] is None:
                assert row[TERMS[term]["pt"]] == "sem meta", (code, term)
            else:
                assert same_number(row[TERMS[term]["pt"]], figures[term]), (code, term)
    assert lines["R23"]["Meta"] == "sem meta"
    assert cents(lines["R23"]["Venda líquida sem meta"]) == Decimal("738.00")
    assert (lines["R16"]["Região"], lines["R16"]["Canal"]) != (None, None)


def test_crm_x_erp_adds_up_to_crm_minus_erp_without_matched_rows(book, worked_example_marts):
    *differences, total = rows(book["CRM x ERP"])

    assert (total["Negócio"], cents(total["Valor"])) == ("Total", Decimal("1045.00"))
    assert sum(cents(row["Valor"]) for row in differences) == Decimal("1045.00")
    assert REASONS["MATCHED"]["pt"] not in [row["Motivo"] for row in differences]
    [expected] = worked_example_marts.execute(
        "select count(*) from marts.fct_crm_erp_match where month_start = %s and reason_code <> 'MATCHED'",
        [MARCH.date()],
    ).fetchone()
    assert len(differences) == expected


def test_two_reports_of_the_same_run_have_the_same_values(book, tmp_path):
    assert values(run_report(tmp_path)) == values(book)
