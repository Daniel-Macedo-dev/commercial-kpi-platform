"""The tables of ``raw`` and ``ops``: they can be created again, and they refuse values that make no sense."""

from datetime import date

import psycopg
import pytest

from pipeline.contracts import load_contracts
from pipeline.files import finish_run, start_run
from pipeline.schema import apply_ddl

pytestmark = pytest.mark.db

RAW_TABLES = {
    "erp_invoice_lines": "erp_invoice_line",
    "erp_cancellations": "erp_cancellation",
    "erp_returns": "erp_return_line",
    "crm_accounts": "crm_account",
    "crm_sales_reps": "crm_sales_rep",
    "crm_opportunities": "crm_opportunity",
    "crm_territory_assignments": "crm_territory_assignment",
}
TABLES_OF_A_BATCH = (
    "raw.erp_invoice_line",
    "raw.erp_cancellation",
    "raw.erp_return_line",
    "raw.target_cell",
    "ops.quarantine",
)
DATABASE_TYPES = {
    "text": "text",
    "tax_id": "text",
    "integer": "integer",
    "money": "numeric",
    "date": "date",
    "timestamp": "timestamp with time zone",
    "list": "jsonb",
}


def table_columns(connection, schema, table):
    rows = connection.execute(
        "select column_name, data_type, is_nullable = 'YES' from information_schema.columns "
        "where table_schema = %s and table_name = %s",
        [schema, table],
    )
    return {name: (kind, nullable) for name, kind, nullable in rows}


def primary_key(connection, table):
    return {
        row[0]
        for row in connection.execute(
            "select a.attname from pg_index i "
            "join pg_attribute a on a.attrelid = i.indrelid and a.attnum = any(i.indkey) "
            "where i.indisprimary and i.indrelid = %s::regclass",
            [table],
        )
    }


@pytest.mark.parametrize(("contract", "table"), RAW_TABLES.items())
def test_raw_tables_have_the_columns_of_their_contract(warehouse, contract, table):
    rules = load_contracts()[contract]
    found = table_columns(warehouse, "raw", table)

    for column in rules.columns:
        assert found[column.name] == (DATABASE_TYPES[column.type], column.nullable), column.name
    extra = set(found) - {column.name for column in rules.columns}
    if rules.source == "erp":
        assert extra == {"batch_id", "source_row", "received_on", "file_week", "file_version"}
        assert primary_key(warehouse, f"raw.{table}") == {"batch_id", "source_row"}
    else:
        assert extra == set()
        assert primary_key(warehouse, f"raw.{table}") == {*rules.key, "updated_at"}


def test_the_other_tables_have_their_keys(warehouse):
    keys = {
        "raw.target_cell": {"batch_id", "source_row", "month_start"},
        "ops.run": {"run_id"},
        "ops.load_batch": {"batch_id"},
        "ops.quarantine": {"batch_id", "source_row"},
        "ops.quality_check": {"run_id", "check_code", "subject"},
    }

    assert {table: primary_key(warehouse, table) for table in keys} == keys


def test_money_columns_have_14_digits_and_2_decimals(warehouse):
    found = warehouse.execute(
        "select table_schema || '.' || table_name, column_name, numeric_precision, numeric_scale "
        "from information_schema.columns where table_schema in ('raw', 'ops') and data_type = 'numeric'"
    ).fetchall()

    money = {
        "raw.erp_invoice_line": ("unit_price", "gross_amount", "discount_amount", "tax_amount"),
        "raw.erp_return_line": ("gross_amount", "discount_amount", "tax_amount"),
        "raw.target_cell": ("target_amount",),
    }
    expected = {(table, column, 14, 2) for table, columns in money.items() for column in columns}
    # What a check expects and finds may be a count or a ratio: any number, not only money.
    expected |= {("ops.quality_check", column, None, None) for column in ("expected", "found")}
    assert set(found) == expected


def test_no_other_table_has_a_batch(warehouse):
    found = warehouse.execute(
        "select table_schema || '.' || table_name from information_schema.columns "
        "where table_schema in ('raw', 'ops') and column_name = 'batch_id'"
    ).fetchall()

    assert {table for (table,) in found} == {"ops.load_batch", *TABLES_OF_A_BATCH}


@pytest.mark.parametrize("table", TABLES_OF_A_BATCH)
def test_batch_id_refers_to_a_stored_batch(warehouse, table):
    foreign_keys = warehouse.execute(
        "select confrelid::regclass::text, pg_get_constraintdef(oid) from pg_constraint "
        "where contype = 'f' and conrelid = %s::regclass",
        [table],
    ).fetchall()

    assert foreign_keys == [("ops.load_batch", "FOREIGN KEY (batch_id) REFERENCES ops.load_batch(batch_id)")]


def test_ddl_runs_again_on_a_database_with_data(warehouse):
    run_id = start_run(warehouse, date(2026, 4, 27))
    batch_id = insert_batch(warehouse, run_id)
    warehouse.execute(
        "insert into raw.erp_cancellation values (%s, 2, '001003', '2026-03-29', '2026-03-30', '2026-W13', 1)",
        [batch_id],
    )
    tables = ("ops.run", "ops.load_batch", "raw.erp_cancellation")
    before = [warehouse.execute(f"select * from {table}").fetchall() for table in tables]

    apply_ddl(warehouse)

    assert all(before)
    assert [warehouse.execute(f"select * from {table}").fetchall() for table in tables] == before
    assert start_run(warehouse, date(2026, 4, 27)) > run_id


def insert_batch(connection, run_id, **changes):
    values = {
        "run_id": run_id,
        "contract": "erp_cancellations",
        "period": "2026-W13",
        "file_version": 1,
        "sha256": "0" * 64,
        "file_name": "cancellations_2026-W13_v1.csv",
        "received_on": "2026-03-30",
        "status": "loaded",
        "rows_read": 1,
        "rows_loaded": 1,
        "rows_quarantined": 0,
        "error_code": None,
    } | changes
    names = ", ".join(values)
    marks = ", ".join(["%s"] * len(values))
    return connection.execute(
        f"insert into ops.load_batch ({names}) values ({marks}) returning batch_id", list(values.values())
    ).fetchone()[0]


@pytest.mark.parametrize(
    "changes",
    [
        {"status": "done"},
        {"status": "rejected", "error_code": "OTHER"},
        {"status": "rejected"},
        {"error_code": "MISSING_COLUMN"},
        {"run_id": 0},
        {"rows_read": -1},
    ],
)
def test_load_batch_refuses_impossible_rows(warehouse, changes):
    run_id = start_run(warehouse, date(2026, 4, 27))

    with pytest.raises(psycopg.errors.IntegrityError):
        insert_batch(warehouse, **({"run_id": run_id} | changes))


def test_load_batch_is_unique_by_contract_period_version_and_content(warehouse):
    run_id = start_run(warehouse, date(2026, 4, 27))
    insert_batch(warehouse, run_id)
    insert_batch(warehouse, run_id, period="2026-W14")

    with pytest.raises(psycopg.errors.UniqueViolation):
        insert_batch(warehouse, run_id)


def test_quarantine_and_quality_check_accept_only_known_codes(warehouse):
    run_id = start_run(warehouse, date(2026, 4, 27))
    batch_id = insert_batch(warehouse, run_id)
    quarantine = "insert into ops.quarantine values (%s, 2, %s, null, '[]', '{}')"
    check = (
        "insert into ops.quality_check (run_id, check_code, subject, severity, status) "
        "values (%s, 'X', 'all', %s, %s)"
    )

    with pytest.raises(psycopg.errors.CheckViolation):
        warehouse.execute(quarantine, [batch_id, "OTHER"])
    with pytest.raises(psycopg.errors.CheckViolation):
        warehouse.execute(check, [run_id, "info", "pass"])
    with pytest.raises(psycopg.errors.CheckViolation):
        warehouse.execute(check, [run_id, "warn", "maybe"])
    warehouse.execute(quarantine, [batch_id, "ROW_RULE"])
    warehouse.execute(check, [run_id, "warn", "pass"])


def run_row(connection, run_id):
    return connection.execute(
        "select as_of, status, started_at is not null, finished_at is not null from ops.run where run_id = %s", [run_id]
    ).fetchone()


def test_a_run_starts_and_finishes(warehouse):
    first = start_run(warehouse, date(2026, 4, 10))
    second = start_run(warehouse, date(2026, 4, 27))

    assert second > first
    assert run_row(warehouse, first) == (date(2026, 4, 10), "running", True, False)

    finish_run(warehouse, first, "published")
    finish_run(warehouse, second, "failed")

    assert run_row(warehouse, first) == (date(2026, 4, 10), "published", True, True)
    assert run_row(warehouse, second) == (date(2026, 4, 27), "failed", True, True)


def test_a_run_finishes_once_and_with_a_final_status(warehouse):
    run_id = start_run(warehouse, date(2026, 4, 27))

    with pytest.raises(psycopg.errors.CheckViolation):
        finish_run(warehouse, run_id, "running")
    finish_run(warehouse, run_id, "failed")
    with pytest.raises(ValueError, match="not running"):
        finish_run(warehouse, run_id, "published")
    assert run_row(warehouse, run_id)[1] == "failed"
