"""The proof: with every fault but F4, the numbers equal the truth file and the findings are the planted ones."""

from datetime import date
from decimal import Decimal

import pytest

from tests.end_to_end.helpers import AS_OF, crm_api, pipeline, simulated
from tests.warehouse.conftest import drop_schemas, module_warehouse_db  # noqa: F401
from tests.warehouse.test_simulated import FIGURES, TOTALS, exact

pytestmark = pytest.mark.db

EARLIER = date(2026, 10, 5)
# The keys of each report, in the order of its subject. The last five are rows of the comparison.
KEYS = {
    "MISSING_FILE": ("contract", "period"),
    "FILE_REPLACED": ("contract", "period"),
    "OLD_ENCODING": ("contract", "period"),
    "QUARANTINED_ROWS": ("contract", "period"),
    "DUPLICATE_LINES": ("contract", "period", "invoice_number", "line_number"),
    "RETURN_WITHOUT_INVOICE": ("return_number", "line_number"),
    "SHARED_TAX_ID": ("tax_id",),
    "INFERRED_CUSTOMER": ("tax_id",),
    "NO_TAX_ID": ("account_id",),
    "NO_TARGET": ("month", "sales_rep_code", "product_line_code"),
    "UNEXPLAINED_DIFFERENCE": ("month",),
    "INVOICE_CANCELLED": ("month", "opportunity_id"),
    "NOT_INVOICED": ("month", "opportunity_id"),
    "PARTIAL_INVOICE": ("month", "opportunity_id"),
    "AMOUNT_DIFFERS": ("month", "opportunity_id"),
    "TIMING": ("month", "opportunity_id", "invoice_number"),
    "NO_DEAL": ("month", "invoice_number"),
}
COMPARISON = ("INVOICE_CANCELLED", "NOT_INVOICED", "PARTIAL_INVOICE", "AMOUNT_DIFFERS", "TIMING", "NO_DEAL")


def run_on_simulated(connection, folder, as_of):
    """Deliveries, API and one run of the command on an empty database."""
    drop_schemas(connection)
    landing, truth = simulated(folder / "simulation", as_of)
    with crm_api(as_of, folder / "crm.log", faults="all") as url:
        result = pipeline(landing, url, as_of)
    assert result.returncode == 0, result.stdout + result.stderr
    return truth


@pytest.fixture(scope="module")
def published(module_warehouse_db, tmp_path_factory):  # noqa: F811
    return module_warehouse_db, run_on_simulated(module_warehouse_db, tmp_path_factory.mktemp("proof"), AS_OF)


def expected_reports(truth):
    return {
        (report["code"], "|".join(str(report[key]) for key in KEYS[report["code"]]))
        for planted in truth["planted"]
        for report in planted["reports"]
    }


def found_reports(connection):
    checks = connection.execute(
        "select check_code, subject from marts.fct_quality_check where status = 'fail'"
    ).fetchall()
    rows = connection.execute(
        "select reason_code, to_char(month_start, 'YYYY-MM'), opportunity_id, invoice_number "
        "from marts.fct_crm_erp_match where reason_code <> 'MATCHED'"
    ).fetchall()
    matches = set()
    for code, month, opportunity_id, invoice_number in rows:
        values = {"month": month, "opportunity_id": opportunity_id, "invoice_number": invoice_number}
        matches.add((code, "|".join(values[key] for key in KEYS[code])))
    return set(checks) | matches


def month_of(code, subject):
    """The month of a report, or ``None`` for one without a month."""
    return subject.split("|")[0] if "month" in KEYS.get(code, ()) else None


def test_totals_equal_the_truth_to_the_cent(published):
    connection, truth = published

    found = {tuple(row[:3]): tuple(row[3:]) for row in connection.execute(TOTALS, [AS_OF])}

    expected = {
        (row["month"], row["sales_rep_code"], row["product_line_code"]): tuple(exact(row[name]) for name in FIGURES)
        for row in truth["totals"]
    }
    assert found == expected


def test_the_figures_of_each_month_agree(published):
    connection, truth = published
    query = """
        with invoiced as (
            select to_char(invoice_date, 'YYYY-MM') as month, sum(gross_amount - discount_amount) as amount,
                count(distinct invoice_number) as invoices
            from marts.fct_invoice_line where status = 'valid' group by 1
        ),
        deals as (
            select to_char(closed_on, 'YYYY-MM') as month,
                coalesce(sum(amount) filter (where stage = 'won'), 0) as amount,
                count(*) filter (where stage = 'won') as won, count(*) filter (where stage = 'lost') as lost
            from marts.fct_opportunity where closed_on is not null group by 1
        )
        select month, coalesce(invoiced.amount, 0), coalesce(invoices, 0), coalesce(deals.amount, 0),
            coalesce(won, 0), coalesce(lost, 0)
        from invoiced full join deals using (month)
    """

    found = {month: tuple(figures) for month, *figures in connection.execute(query)}

    names = ("invoiced_amount", "valid_invoices", "crm_won_amount", "deals_won", "deals_lost")
    for row in truth["months"]:
        expected = tuple(Decimal(row[name]) if name.endswith("amount") else row[name] for name in names)
        assert found.pop(row["month"], (0, 0, 0, 0, 0)) == expected, row["month"]
    assert found == {}


def test_every_planted_report_appears(published):
    connection, truth = published

    assert expected_reports(truth) - found_reports(connection) == set()


def test_nothing_else_is_reported_in_closed_months_and_without_a_month(published):
    connection, truth = published
    closed = {
        month
        for (month,) in connection.execute("select to_char(month_start, 'YYYY-MM') from marts.fct_month_close "
                                           "where is_closed")
    }

    others = found_reports(connection) - expected_reports(truth)

    assert {report for report in others if month_of(*report) is None or month_of(*report) in closed} == set()


def test_the_late_file_is_missing_before_it_arrives(module_warehouse_db, published, tmp_path):  # noqa: F811
    # After the tests of the later date: this one empties the database.
    truth = run_on_simulated(module_warehouse_db, tmp_path, EARLIER)

    expected = {report for report in expected_reports(truth) if report[0] == "MISSING_FILE"}
    assert expected
    assert expected_reports(truth) - found_reports(module_warehouse_db) == set()
    missing = {report for report in found_reports(module_warehouse_db) if report[0] == "MISSING_FILE"}
    assert missing == expected
