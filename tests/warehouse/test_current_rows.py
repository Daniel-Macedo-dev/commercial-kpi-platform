"""The rows that count on a date, from the worked example as the project's own loaders store it."""

import json
import re
from datetime import date
from decimal import Decimal

import httpx2
import pytest

from pipeline.crm import load_crm
from pipeline.files import load_files, start_run
from pipeline.schema import apply_ddl
from tests.warehouse.helpers import build, copy_warehouse, dbt_test_statuses, status_of
from tests.worked_example_files import INPUTS_PATH, crm_transport, write_landing

pytestmark = pytest.mark.db

AS_OF = date(2026, 4, 27)
INPUTS = json.loads(INPUTS_PATH.read_text(encoding="utf-8"))


def load_landing(connection, landing):
    run_id = start_run(connection, AS_OF)
    assert not load_files(connection, landing, AS_OF, run_id).blocked
    return run_id


@pytest.fixture
def landing(tmp_path):
    return write_landing(tmp_path / "landing")


@pytest.fixture
def loaded(warehouse_db, landing):
    """The database with every delivery of the worked example."""
    apply_ddl(warehouse_db)
    run_id = load_landing(warehouse_db, landing)
    with httpx2.Client(base_url="http://crm.test", transport=crm_transport()) as client:
        load_crm(warehouse_db, client, run_id, AS_OF)
    return warehouse_db


def build_as_of(day, *arguments):
    result = build("--as-of", day, *arguments)
    assert result.returncode == 0, result.stdout + result.stderr


def views(connection):
    """The rows of every view of the schema ``staging``, sorted, by the name of the view."""
    names = connection.execute(
        "select table_name from information_schema.views where table_schema = 'staging' order by 1"
    ).fetchall()
    return {
        name: connection.execute(f"select v::text from staging.{name} as v order by 1").fetchall() for (name,) in names
    }


def discounts(connection, invoice_number):
    rows = connection.execute(
        "select discount_amount, file_version from staging.int_invoice_line where invoice_number = %s",
        [invoice_number],
    )
    return rows.fetchall()


def test_each_date_sees_the_file_versions_received_until_then(loaded):
    build_as_of("2026-04-27")
    later = views(loaded)
    assert discounts(loaded, "001006") == [(Decimal("20.00"), 2)]

    build_as_of("2026-04-10")
    assert discounts(loaded, "001006") == [(Decimal("0.00"), 1)]
    assert loaded.execute("select max(received_on) from staging.int_current_file").fetchone()[0] == date(2026, 4, 6)

    build_as_of("2026-04-27")
    assert views(loaded) == later


def test_a_second_build_gives_the_same_rows_and_each_record_appears_once(loaded):
    build_as_of("2026-04-27")
    first = views(loaded)

    build_as_of("2026-04-27")

    assert views(loaded) == first
    assert len(first) == 21
    for name, columns, records in [
        ("int_crm_opportunity", ("opportunity_id",), "deals"),
        ("int_crm_account", ("account_id",), "accounts"),
        ("int_crm_sales_rep", ("sales_rep_code",), "sales_reps"),
        ("int_crm_territory_assignment", ("account_id", "valid_from"), "territory_assignments"),
        ("int_cancellation", ("invoice_number",), "cancellations"),
        ("int_return_line", ("return_number", "line_number"), "returns"),
    ]:
        found = loaded.execute(f"select {', '.join(columns)} from staging.{name}").fetchall()
        expected = [tuple(str(record[column]) for column in columns) for record in INPUTS[records]]
        assert sorted(tuple(map(str, row)) for row in found) == sorted(expected), name
    invoice_lines = {(line["invoice_number"], line["line_number"]) for line in INPUTS["invoice_lines"]}
    assert len(first["int_invoice_line"]) == len(invoice_lines)
    # Every month of a workbook line has a cell, also without a target.
    cells = loaded.execute("select count(*), count(target_amount) from staging.int_target_cell").fetchone()
    assert cells == (24, 2)
    assert first["int_duplicate_line"] == []


def test_row_balance_names_the_files_whose_lines_do_not_add_up(loaded, tmp_path):
    project = copy_warehouse(tmp_path)
    build_as_of("2026-04-27", "--project-dir", str(project))
    assert status_of(project, "row_balance") == "pass"
    published = loaded.execute("select 'marts.dim_product'::regclass::oid").fetchone()

    loaded.execute("delete from raw.erp_invoice_line where invoice_number = '001002'")
    loaded.execute("delete from raw.target_cell where source_row = 2")
    loaded.execute("update ops.load_batch set rows_read = 2 where file_name = 'cancellations_2026-W13_v1.csv'")
    result = build("--as-of", "2026-04-27", "--project-dir", str(project))

    assert result.returncode == 1
    assert status_of(project, "row_balance") == "fail"
    assert set(re.findall(r"\w+_\d{4}(?:-W\d\d)?_v\d\.\w+", result.stdout)) == {
        "invoice_lines_2026-W12_v1.csv",
        "targets_2026_v1.xlsx",
        "cancellations_2026-W13_v1.csv",
    }
    assert loaded.execute("select 'marts.dim_product'::regclass::oid").fetchone() == published


def test_one_key_with_two_amounts_in_current_files_publishes_nothing(loaded, landing, tmp_path):
    build_as_of("2026-04-27")
    published = loaded.execute("select *, 'marts.dim_product'::regclass::oid from marts.dim_product").fetchall()
    text = (landing / "erp" / "2026-03-23" / "invoice_lines_2026-W12_v1.csv").read_text(encoding="utf-8")
    assert ";0.00;90.00;" in text
    other = landing / "erp" / "2026-04-27" / "invoice_lines_2026-W17_v2.csv"
    other.write_text(text.replace(";0.00;90.00;", ";0.00;80.00;"), encoding="utf-8", newline="")
    load_landing(loaded, landing)
    project = copy_warehouse(tmp_path)

    result = build("--as-of", "2026-04-27", "--project-dir", str(project))

    assert result.returncode == 1, result.stdout + result.stderr
    assert dbt_test_statuses(project)[("unique_combination", "int_invoice_line", None)] == "fail"
    assert len(discounts(loaded, "001002")) == 2
    after = loaded.execute("select *, 'marts.dim_product'::regclass::oid from marts.dim_product").fetchall()
    assert after == published
    assert len(after) == 20


def test_an_equal_line_in_another_week_is_a_copy(loaded, landing):
    content = (landing / "erp" / "2026-03-23" / "invoice_lines_2026-W12_v1.csv").read_bytes()
    (landing / "erp" / "2026-04-27" / "invoice_lines_2026-W17_v2.csv").write_bytes(content)
    load_landing(loaded, landing)

    build_as_of("2026-04-27")

    kept = loaded.execute("select period from staging.int_invoice_line where invoice_number = '001002'").fetchall()
    assert kept == [("2026-W12",)]
    copies = loaded.execute(
        "select contract, period, source_row, invoice_number, line_number from staging.int_duplicate_line"
    ).fetchall()
    assert copies == [("erp_invoice_lines", "2026-W17", 2, "001002", 1)]


def test_an_edited_crm_record_counts_from_the_day_of_the_edit_in_sao_paulo(loaded):
    # 23:30 of 20 April in São Paulo, and the first instant of the 21st.
    for name, updated_at in [("Clinic Edited", "2026-04-21T02:30:00Z"), ("Clinic Next Day", "2026-04-21T03:00:00Z")]:
        loaded.execute(
            "insert into raw.crm_account (account_id, name, tax_id, updated_at) values ('A001', %s, %s, %s)",
            [name, "11222333000100", updated_at],
        )

    names = {}
    for day in ("2026-04-19", "2026-04-20", "2026-04-21"):
        build_as_of(day)
        names[day] = loaded.execute(
            "select a.name, c.name from staging.int_crm_account as a "
            "join staging.int_customer as c on c.lead_account_id = a.account_id where a.account_id = 'A001'"
        ).fetchall()

    assert names == {
        "2026-04-19": [("Clinic One", "Clinic One")],
        "2026-04-20": [("Clinic Edited", "Clinic Edited")],
        "2026-04-21": [("Clinic Next Day", "Clinic Next Day")],
    }
