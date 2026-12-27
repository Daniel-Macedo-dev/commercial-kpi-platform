"""The published tables as deliveries arrive: their columns, a second build, a failed one, and late data."""

import hashlib
from datetime import date
from decimal import Decimal

import openpyxl
import pytest

from tests.warehouse.helpers import (
    build,
    build_as_of,
    copy_warehouse,
    load_landing,
    load_worked_example,
    month_closes,
    status_of,
)
from tests.worked_example_files import write_landing

pytestmark = pytest.mark.db

AS_OF = date(2026, 4, 27)
KNOWN_TAX_ID, UNKNOWN_TAX_ID = "11222333000100", "99888777000100"
MONEY = "numeric(14,2)"
COLUMNS = {
    "dim_date": {
        "date_day": "date",
        "month_start": "date",
        "month_number": "integer",
        "quarter": "integer",
        "year": "integer",
        "month_is_closed": "boolean",
        "closes_on": "date",
    },
    "dim_customer": {
        "customer_key": "text",
        "customer_id": "text",
        "tax_id": "text",
        "name": "text",
        "territory_code": "text",
        "valid_from": "date",
        "valid_to": "date",
        "is_current": "boolean",
        "is_inferred": "boolean",
    },
    "dim_product_line": {"product_line_code": "text", "name_en": "text", "name_pt": "text"},
    "dim_product": {"product_code": "text", "name": "text", "product_line_code": "text"},
    "dim_sales_rep": {
        "sales_rep_code": "text",
        "name": "text",
        "region_code": "text",
        "region_en": "text",
        "region_pt": "text",
        "channel_code": "text",
        "channel_en": "text",
        "channel_pt": "text",
    },
    "fct_invoice_line": {
        "invoice_number": "text",
        "line_number": "integer",
        "invoice_date": "date",
        "customer_key": "text",
        "product_code": "text",
        "product_line_code": "text",
        "sales_rep_code": "text",
        "units": "integer",
        "unit_price": MONEY,
        "gross_amount": MONEY,
        "discount_amount": MONEY,
        "tax_amount": MONEY,
        "status": "text",
        "cancelled_on": "date",
        "deal_ref": "text",
        "received_on": "date",
        "file_version": "integer",
    },
    "fct_return_line": {
        "return_number": "text",
        "line_number": "integer",
        "posted_on": "date",
        "customer_key": "text",
        "product_code": "text",
        "product_line_code": "text",
        "sales_rep_code": "text",
        "units": "integer",
        "gross_amount": MONEY,
        "discount_amount": MONEY,
        "tax_amount": MONEY,
        "net_amount": MONEY,
        "invoice_number": "text",
        "invoice_found": "boolean",
    },
    "fct_target_month": {
        "month_start": "date",
        "sales_rep_code": "text",
        "product_line_code": "text",
        "target_amount": MONEY,
    },
    "fct_month_close": {
        "month_start": "date",
        "closes_on": "date",
        "is_closed": "boolean",
        "net_sales_at_close": MONEY,
        "net_sales_now": MONEY,
        "change_after_close": MONEY,
    },
    "fct_opportunity": {
        "opportunity_id": "text",
        "customer_key": "text",
        "sales_rep_code": "text",
        "stage": "text",
        "created_on": "date",
        "closed_on": "date",
        "amount": MONEY,
    },
    "fct_crm_erp_match": {
        "match_key": "text",
        "month_start": "date",
        "opportunity_id": "text",
        "invoice_number": "text",
        "sales_rep_code": "text",
        "reason_code": "text",
        "difference_amount": MONEY,
        "is_explained": "boolean",
    },
    "fct_quality_check": {
        "run_id": "bigint",
        "check_code": "text",
        "subject": "text",
        "severity": "text",
        "expected": "numeric(None,None)",
        "found": "numeric(None,None)",
        "status": "text",
        "detail": "text",
        "run_status": "text",
        "as_of": "date",
        "started_at": "timestamp with time zone",
        "is_latest_run": "boolean",
    },
}


def key_of(customer_id, valid_from="2000-01-01"):
    return hashlib.md5(f"{customer_id}|{valid_from}".encode()).hexdigest()


def write_changed_copy(source, target, changes):
    """Write the text file ``source`` as ``target``, with some of its values replaced."""
    text = source.read_text(encoding="utf-8")
    for old, new in changes.items():
        assert old in text
        text = text.replace(old, new)
    target.write_text(text, encoding="utf-8", newline="")


def write_next_year_targets(landing):
    [source] = landing.glob("targets/*/targets_2026_v1.xlsx")
    workbook = openpyxl.load_workbook(source)
    for cell in workbook["Targets"][1]:
        cell.value = cell.value.replace("2026-", "2027-")
    folder = landing / "targets" / "2026-12-28"
    folder.mkdir()
    workbook.save(folder / "targets_2027_v1.xlsx")


def snapshot(connection):
    """The rows of every published table as dictionaries, in a fixed order, and the identity of one table."""
    tables = {
        table: [row for (row,) in connection.execute(f"select to_jsonb(t) from marts.{table} as t order by t::text")]
        for table in COLUMNS
    }
    return tables, month_closes(connection), connection.execute("select 'marts.dim_date'::regclass::oid").fetchone()


@pytest.fixture(scope="module")
def history(module_warehouse_db, tmp_path_factory):
    """What was published after each step in the life of one database."""
    connection = module_warehouse_db
    folder = tmp_path_factory.mktemp("history")
    landing = write_landing(folder / "landing")
    erp = landing / "erp"
    # A sale of 410.00 net in April to a tax ID that the CRM does not have.
    write_changed_copy(
        erp / "2026-03-23" / "invoice_lines_2026-W12_v1.csv",
        erp / "2026-04-20" / "invoice_lines_2026-W16_v1.csv",
        {"001002": "001099", "2026-03-20": "2026-04-15", "11.222.333/0001-00": UNKNOWN_TAX_ID},
    )
    load_worked_example(connection, landing, AS_OF)
    steps = {}

    build_as_of(AS_OF)
    steps["first"] = snapshot(connection)
    steps["columns"] = connection.execute(
        "select table_name, column_name, data_type, numeric_precision, numeric_scale "
        "from information_schema.columns where table_schema = 'marts' order by table_name, ordinal_position"
    ).fetchall()

    build_as_of(AS_OF)
    steps["again"] = snapshot(connection)

    # The earlier date would publish other numbers, but the build fails on the last table.
    project = copy_warehouse(folder)
    (project / "tests" / "refused.sql").write_text(
        "select month_start from {{ ref('fct_month_close') }}\n", encoding="utf-8"
    )
    steps["refused"] = build("--project-dir", str(project), "--as-of", "2026-04-10"), status_of(project, "refused")
    steps["after refusal"] = snapshot(connection)

    # A cancellation of a March invoice, and one of an invoice that is not there.
    write_changed_copy(
        erp / "2026-03-30" / "cancellations_2026-W13_v1.csv",
        erp / "2026-04-27" / "cancellations_2026-W17_v2.csv",
        {"001003;2026-03-29": "001002;2026-04-22\n777777;2026-04-22"},
    )
    load_landing(connection, landing, AS_OF)
    build_as_of(AS_OF)
    steps["cancelled"] = snapshot(connection)

    connection.execute(
        "insert into raw.crm_account (account_id, name, tax_id, updated_at) values ('A003', 'Clinic Three', %s, %s)",
        [UNKNOWN_TAX_ID, "2026-04-27T12:00:00Z"],
    )
    build_as_of(AS_OF)
    steps["known"] = snapshot(connection)

    write_next_year_targets(landing)
    load_landing(connection, landing, date(2026, 12, 28))
    for day in ("2026-12-28", "2027-01-04"):
        build_as_of(day)
        steps[day] = snapshot(connection)
    return steps


def test_the_tables_have_the_documented_columns_and_types(history):
    found = {}
    for table, column, kind, precision, scale in history["columns"]:
        found.setdefault(table, {})[column] = f"numeric({precision},{scale})" if kind == "numeric" else kind

    assert found == COLUMNS
    assert {table: list(columns) for table, columns in found.items()} == {
        table: list(columns) for table, columns in COLUMNS.items()
    }


def test_a_second_build_gives_identical_tables(history):
    assert history["again"][0] == history["first"][0]
    assert history["again"][2] != history["first"][2]


def test_a_failed_build_leaves_the_published_tables(history):
    result, status = history["refused"]

    assert result.returncode == 1, result.stdout + result.stderr
    assert status == "fail"
    assert history["after refusal"] == history["again"]


def test_a_late_cancellation_moves_only_the_month_of_its_invoice(history):
    (before, months_before, _), (after, months_after, _) = history["first"], history["cancelled"]

    # Invoice 001002 was 410.00 of March. The value at close stays.
    assert months_before["2026-03"] == (True, Decimal("2673.20"), Decimal("2656.80"), Decimal("-16.40"))
    assert months_after["2026-03"] == (True, Decimal("2673.20"), Decimal("2246.80"), Decimal("-426.40"))
    assert {**months_after, "2026-03": None} == {**months_before, "2026-03": None}
    changed = {table for table in before if before[table] != after[table]}
    assert changed == {"fct_invoice_line", "fct_month_close", "fct_crm_erp_match"}
    # The comparison only loses the NO_DEAL row of that invoice.
    [removed] = [row for row in before["fct_crm_erp_match"] if row["invoice_number"] == "001002"]
    assert (removed["reason_code"], removed["month_start"]) == ("NO_DEAL", "2026-03-01")
    assert after["fct_crm_erp_match"] == [row for row in before["fct_crm_erp_match"] if row != removed]
    expected = [
        {**line, "status": "cancelled", "cancelled_on": "2026-04-22"} if line["invoice_number"] == "001002" else line
        for line in before["fct_invoice_line"]
    ]
    by_key = {(line["invoice_number"], line["line_number"]): line for line in expected}
    assert {(line["invoice_number"], line["line_number"]): line for line in after["fct_invoice_line"]} == by_key
    assert len(after["fct_invoice_line"]) == len(expected)


def test_a_cancelled_invoice_stays_with_its_date(history):
    lines = {line["invoice_number"]: line for line in history["first"][0]["fct_invoice_line"]}

    assert (lines["001003"]["status"], lines["001003"]["cancelled_on"]) == ("cancelled", "2026-03-29")
    assert {(line["status"], line["cancelled_on"]) for number, line in lines.items() if number != "001003"} == {
        ("valid", None)
    }


def test_an_unknown_customer_is_a_placeholder_until_the_crm_has_the_tax_id(history):
    def customer_of_the_sale(tables):
        [line] = [line for line in tables["fct_invoice_line"] if line["invoice_number"] == "001099"]
        customers = [customer for customer in tables["dim_customer"] if customer["tax_id"] == UNKNOWN_TAX_ID]
        assert [customer["customer_key"] for customer in customers] == [line["customer_key"]]
        assert line["customer_key"] == key_of(UNKNOWN_TAX_ID)
        return customers[0]["name"], customers[0]["is_inferred"], customers[0]["territory_code"]

    assert customer_of_the_sale(history["cancelled"][0]) == ("Not in CRM", True, None)
    assert customer_of_the_sale(history["known"][0]) == ("Clinic Three", False, None)
    assert history["known"][1] == history["cancelled"][1]


def test_a_return_takes_the_customer_of_its_invoice(history):
    returns = {line["return_number"]: line for line in history["first"][0]["fct_return_line"]}

    assert {number: (line["invoice_found"], line["customer_key"]) for number, line in returns.items()} == {
        "D0001": (True, key_of(KNOWN_TAX_ID)),
        "D0002": (False, None),
        "D0003": (True, key_of(KNOWN_TAX_ID)),
    }


def test_sales_reps_have_the_labels_of_their_codes(history):
    [rep] = [rep for rep in history["first"][0]["dim_sales_rep"] if rep["sales_rep_code"] == "R16"]

    assert rep == {
        "sales_rep_code": "R16",
        "name": "Marina Prado",
        "region_code": "SOUTHEAST",
        "region_en": "Southeast",
        "region_pt": "Sudeste",
        "channel_code": "HOSPITAL",
        "channel_en": "Hospital",
        "channel_pt": "Hospital",
    }


def test_the_calendar_follows_the_date_of_the_run(history):
    days = {day["date_day"]: day for day in history["first"][0]["dim_date"]}

    assert (min(days), max(days), len(days)) == ("2024-11-01", "2026-12-31", 791)
    assert days["2026-03-31"] == {
        "date_day": "2026-03-31",
        "month_start": "2026-03-01",
        "month_number": 3,
        "quarter": 1,
        "year": 2026,
        "month_is_closed": True,
        "closes_on": "2026-04-10",
    }
    assert {day["month_start"] for day in days.values() if day["month_is_closed"]} == {
        f"{year}-{month:02d}-01" for year, month in [(2024, 11), (2024, 12), *((2025, m) for m in range(1, 13))]
    } | {"2026-01-01", "2026-02-01", "2026-03-01"}
    assert days["2026-12-31"]["closes_on"] == "2027-01-10"


def test_targets_of_the_next_year_appear_when_it_starts(history):
    def months(day):
        return sorted(target["month_start"] for target in history[day][0]["fct_target_month"])

    # Only the cells with an amount: two in March of each year.
    assert months("2026-12-28") == ["2026-03-01"] * 2
    assert months("2027-01-04") == ["2026-03-01"] * 2 + ["2027-03-01"] * 2


def test_a_month_without_lines_has_zero(history):
    months = history["2027-01-04"][1]

    assert list(sorted(months)) == [f"2026-{month:02d}" for month in range(3, 13)] + ["2027-01"]
    assert months["2026-08"] == (True, Decimal("0.00"), Decimal("0.00"), Decimal("0.00"))
    assert months["2027-01"] == (False, None, Decimal("0.00"), None)
