"""The page that ``python -m public_page`` makes of the warehouse, and what its fault table says."""

import pytest

from pipeline import checks, db
from pipeline.files import finish_run, start_run
from public_page.data import FaultRow
from public_page.numbers import page_data, read_truth
from tests.public_page.command import AS_OF, command, planted, report, stops, total, write_truth
from tests.public_page.test_render import DIFFERENCE, FIRST_SCREEN, PAGES, Page

pytestmark = pytest.mark.db


def worked_truth():
    """A truth about the worked example: its net sales, and reports that its warehouse does and does not have."""
    amount_differs = report("AMOUNT_DIFFERS", month="2026-03", opportunity_id="D9")
    return {
        "as_of": AS_OF.isoformat(),
        # March in two records; May only has a target.
        "totals": [
            total("2026-03", "1918.80"),
            total("2026-03", "738.00"),
            total("2026-04", "414.10"),
            total("2026-05", "0.00", units=0),
        ],
        "planted": [
            # Only a failed run after the published one found this week missing.
            planted("F1", report("MISSING_FILE", contract="erp_returns", period="2026-W12")),
            planted(
                "F2",
                report("FILE_REPLACED", contract="erp_invoice_lines", period="2026-W11"),
                report("UNEXPLAINED_DIFFERENCE", month="2026-03"),
                amount_differs,
            ),
            planted("F7", report("INVOICE_CANCELLED", month="2026-03", opportunity_id="D3")),
            planted("F10"),
            planted(
                "F12",
                report("NOT_INVOICED", month="2026-03", opportunity_id="D5"),
                report("PARTIAL_INVOICE", month="2026-03", opportunity_id="D4"),
                report("NO_DEAL", month="2026-03", invoice_number="001002"),
                amount_differs,
            ),
            planted(
                "F12",
                report("TIMING", month="2026-03", opportunity_id="D2", invoice_number="001005"),
                report("TIMING", month="2026-04", opportunity_id="D2", invoice_number="001005"),
                amount_differs,
            ),
        ],
    }


@pytest.fixture(scope="module")
def published(worked_example_marts):
    """The worked example with two failed checks in its published run, and one in a failed run after it."""
    connection = worked_example_marts
    [run_id] = connection.execute("select run_id from ops.run where status = 'published'").fetchone()
    checks.write(connection, run_id, "FILE_REPLACED", [("erp_invoice_lines|2026-W11", 2, None)])
    checks.write(connection, run_id, "UNEXPLAINED_DIFFERENCE", [("2026-03", 1, None)])
    failed = start_run(connection, AS_OF)
    checks.write(connection, failed, "MISSING_FILE", [("erp_returns|2026-W12", 1, None)])
    finish_run(connection, failed, "failed")
    return connection


@pytest.fixture(scope="module")
def site(published, tmp_path_factory):
    folder = tmp_path_factory.mktemp("numbers")
    result = command(write_truth(folder, worked_truth()), folder / "site")
    assert result.returncode == 0, result.stdout + result.stderr
    return {lang: Page((folder / "site" / path).read_text(encoding="utf-8")) for lang, path in PAGES.items()}


def faults_of(connection, folder, content):
    data = page_data(connection, read_truth(write_truth(folder, content)))
    return {row.fault: row for row in data.faults}


@pytest.mark.parametrize("lang", PAGES)
def test_the_page_shows_march_of_the_warehouse(site, lang):
    text = site[lang].text
    # The sample of the render tests holds the numbers of the worked example, worked out by hand.
    places = [text.index(item) for item in FIRST_SCREEN[lang] + DIFFERENCE[lang]]

    assert places == sorted(places)


@pytest.mark.parametrize(("lang", "header", "total", "rows"), [
    ("pt", "Motivo Valor", "Diferença explicada", [
        "Faturado em outro mês R$ 600,00",
        "Nota cancelada R$ 300,00",
        "Só uma parte foi faturada R$ 225,00",
        "Negócio ganho sem nota R$ 400,00",
        "Nota sem negócio ganho -R$ 500,00",
        "Valor diferente, motivo desconhecido R$ 20,00",
    ]),
    ("en", "Reason Amount", "Explained difference", [
        "Invoiced in another month R$ 600.00",
        "Invoice was cancelled R$ 300.00",
        "Only part was invoiced R$ 225.00",
        "Won deal without an invoice R$ 400.00",
        "Invoice without a won deal -R$ 500.00",
        "Different amount, reason unknown R$ 20.00",
    ]),
])  # fmt: skip
def test_the_reasons_table_of_march_has_exactly_these_rows(site, lang, header, total, rows):
    table = site[lang].rows
    start = table.index(header) + 1
    end = next(place for place, row in enumerate(table) if row.startswith(total))

    # No row for the matched amounts, which are no difference.
    assert table[start:end] == rows


@pytest.mark.parametrize(("lang", "rows"), [
    ("pt", [
        "Arquivo uma semana atrasado 1 0 de 1 não encontrada",
        "Semana reenviada com correções 1 3 de 3 encontrada",
        "Coluna trocada ou ausente 0 não havia o que encontrar testada à parte",
        "CRM falha e repete dados 1 nada precisava ser apontado números iguais aos verdadeiros",
        "Negócios e notas que não batem 2 6 de 6 encontrada",
    ]),
    ("en", [
        "File one week late 1 0 of 1 not found",
        "Week sent again with corrections 1 3 of 3 found",
        "Column renamed or missing 0 there was nothing to find tested separately",
        "CRM fails and repeats data 1 nothing had to be reported numbers equal the truth",
        "Deals and invoices that do not match 2 6 of 6 found",
    ]),
])  # fmt: skip
def test_the_page_has_the_fault_table_of_the_truth_file(site, lang, rows):
    assert [row for row in site[lang].rows if row in rows] == rows


def test_the_fault_table_counts_entries_and_different_reports(published, tmp_path):
    faults = faults_of(published, tmp_path, worked_truth())

    assert list(faults.values()) == [
        FaultRow("F1", 1, 1, 0, "not_found"),
        FaultRow("F2", 1, 3, 3, "found"),
        FaultRow("F3", 0, 0, 0, "not_planted"),
        FaultRow("F4", 0, 0, 0, "not_planted"),
        FaultRow("F5", 0, 0, 0, "not_planted"),
        FaultRow("F6", 0, 0, 0, "not_planted"),
        FaultRow("F7", 1, 1, 1, "found"),
        FaultRow("F9", 0, 0, 0, "not_planted"),
        FaultRow("F10", 1, 0, 0, "same_numbers"),
        FaultRow("F11", 0, 0, 0, "not_planted"),
        FaultRow("F12", 2, 6, 6, "found"),
        FaultRow("F13", 0, 0, 0, "not_planted"),
        FaultRow("F14", 0, 0, 0, "not_planted"),
    ]


def test_one_changed_report_is_not_found(published, tmp_path):
    truth = worked_truth()
    truth["planted"][4]["reports"][0]["opportunity_id"] = "D55"

    assert faults_of(published, tmp_path, truth)["F12"] == FaultRow("F12", 2, 6, 5, "not_found")


@pytest.mark.parametrize("totals", [
    [total("2026-03", "2656.81"), total("2026-04", "414.10")],
    [total("2026-02", "0.00"), total("2026-03", "2656.80"), total("2026-04", "414.10")],
    [total("2026-03", "2656.80")],
], ids=["one cent", "a month only in the truth", "a month only in the warehouse"])  # fmt: skip
def test_other_net_sales_are_different_numbers(published, tmp_path, totals):
    faults = faults_of(published, tmp_path, worked_truth() | {"totals": totals})

    assert faults["F10"] == FaultRow("F10", 1, 0, 0, "different_numbers")


def test_without_a_closed_month_there_are_no_figures(published, tmp_path):
    truth = read_truth(write_truth(tmp_path, worked_truth()))
    with db.connect() as connection:
        connection.execute("update marts.fct_month_close set is_closed = false")
        data = page_data(connection, truth)
        connection.rollback()

    assert (data.month, data.figures, data.reasons, len(data.faults)) == (None, {}, [], 13)


def test_a_truth_file_of_another_date_writes_nothing(published, tmp_path):
    truth = write_truth(tmp_path, worked_truth() | {"as_of": "2026-04-20"})

    stops(truth, tmp_path / "site", "as of 2026-04-20, but the published data is as of 2026-04-27")


@pytest.mark.parametrize(("database", "words"), [
    ("postgres", "Nothing is published"),  # Every server has it, and it has no marts.
    ("kpi_no_such_database", "The database cannot be used"),
])  # fmt: skip
def test_a_database_without_the_warehouse_writes_nothing(published, tmp_path, database, words):
    truth = write_truth(tmp_path, worked_truth())

    stops(truth, tmp_path / "site", words, KPI_DB_NAME=database)


def test_without_a_published_run_nothing_is_written(published, tmp_path):
    truth = write_truth(tmp_path, worked_truth())
    set_status = "update ops.run set status = %s where status = %s returning run_id"
    [run_id] = published.execute(set_status, ["failed", "published"]).fetchone()
    try:
        stops(truth, tmp_path / "site", "Nothing is published")
    finally:
        published.execute("update ops.run set status = 'published' where run_id = %s", [run_id])
