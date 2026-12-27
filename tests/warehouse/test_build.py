"""``python -m pipeline.build``: dbt builds and tests the tables, and only a green build is published."""

import json
import os
from datetime import date
from types import SimpleNamespace

import pytest

from pipeline import checks
from pipeline.__main__ import report
from pipeline.build import read_results
from pipeline.files import start_run
from pipeline.schema import apply_ddl
from tests.warehouse.helpers import (
    ROOT,
    WAREHOUSE,
    build,
    copy_warehouse,
    dbt_test_statuses,
    load_worked_example,
    read_target,
    status_of,
)
from tests.worked_example_files import write_landing

pytestmark = pytest.mark.db


def repeat_a_product_code(project):
    with (project / "seeds" / "products.csv").open("a", encoding="utf-8", newline="") as seed:
        seed.write("P01,Repeated Code,PATIENT_CARE\n")


def published(connection):
    lines = connection.execute(
        "select product_line_code, name_en, name_pt from marts.dim_product_line order by 1"
    ).fetchall()
    products = connection.execute(
        "select product_code, name, product_line_code from marts.dim_product order by 1"
    ).fetchall()
    return lines, products


def test_build_publishes_the_seed_products_and_lines(warehouse_db):
    result = build()

    assert result.returncode == 0, result.stdout + result.stderr
    lines, products = published(warehouse_db)
    assert len(lines) == 5
    assert len(products) == 20
    assert ("MEDICAL_DEVICES", "Medical Devices", "Dispositivos Médicos") in lines
    assert ("P01", "Suture Kit A", "MEDICAL_DEVICES") in products
    assert not (WAREHOUSE / ".user.yml").exists()


def test_build_uses_the_documented_schemas(warehouse_db):
    assert build().returncode == 0

    relations = warehouse_db.execute(
        "select table_schema, table_name, table_type from information_schema.tables "
        "where table_schema in ('reference', 'staging', 'marts', 'marts_build') order by 1, 2"
    ).fetchall()

    assert ("marts", "dim_product", "BASE TABLE") in relations
    assert ("marts", "dim_product_line", "BASE TABLE") in relations
    assert [name for schema, name, _ in relations if schema == "reference"] == [
        "channels",
        "product_lines",
        "products",
        "regions",
    ]
    assert not [name for schema, name, _ in relations if schema == "marts_build"]


def test_build_runs_the_key_and_relationship_tests(warehouse_db, tmp_path):
    project = copy_warehouse(tmp_path)

    result = build("--project-dir", str(project))

    assert result.returncode == 0, result.stdout + result.stderr
    statuses = dbt_test_statuses(project)
    assert set(statuses.values()) == {"pass"}
    assert {test: status for test, status in statuses.items() if test[1] in ("dim_product", "dim_product_line")} == {
        ("unique", "dim_product_line", "product_line_code"): "pass",
        ("not_null", "dim_product_line", "product_line_code"): "pass",
        ("not_null", "dim_product_line", "name_en"): "pass",
        ("not_null", "dim_product_line", "name_pt"): "pass",
        ("unique", "dim_product", "product_code"): "pass",
        ("not_null", "dim_product", "product_code"): "pass",
        ("not_null", "dim_product", "name"): "pass",
        ("not_null", "dim_product", "product_line_code"): "pass",
        ("relationships", "dim_product", "product_line_code"): "pass",
    }
    nodes = read_target(project, "manifest.json")["nodes"].values()
    assert columns_with_a_test(nodes, MART_KEYS, "unique", "unique_combination") == {
        (table, *columns) for table, columns in MART_KEYS.items()
    }
    assert columns_with_a_test(nodes, MART_KEYS, "relationships") == MART_RELATIONSHIPS
    for table, columns in MART_KEYS.items():
        for column in columns:
            assert statuses[("not_null", table, column)] == "pass"
    assert {name: status_of(project, name) for name in MART_TESTS} == dict.fromkeys(MART_TESTS, "pass")
    # Every table and column can be described to a reader, and PostgreSQL enforces the types.
    tables = {node["name"]: node for node in nodes if node["resource_type"] == "model" and "marts" in node["fqn"]}
    assert set(tables) == set(MART_KEYS)
    for name, table in tables.items():
        assert table["config"]["contract"]["enforced"], name
        assert table["description"], name
        assert [column for column, about in table["columns"].items() if not about["description"]] == [], name


def columns_with_a_test(nodes, models, *kinds):
    """Each (model, column, …) of ``models`` that has a dbt test of one of these kinds."""
    return {
        (model, *(node["test_metadata"]["kwargs"].get("columns") or [node["column_name"]]))
        for node in nodes
        if node["resource_type"] == "test" and node.get("test_metadata", {}).get("name") in kinds
        if (model := node["attached_node"].split(".")[-1]) in models
    }


MART_KEYS = {
    "dim_date": ["date_day"],
    "dim_customer": ["customer_key"],
    "dim_product_line": ["product_line_code"],
    "dim_product": ["product_code"],
    "dim_sales_rep": ["sales_rep_code"],
    "fct_invoice_line": ["invoice_number", "line_number"],
    "fct_return_line": ["return_number", "line_number"],
    "fct_target_month": ["month_start", "sales_rep_code", "product_line_code"],
    "fct_month_close": ["month_start"],
    "fct_opportunity": ["opportunity_id"],
    "fct_crm_erp_match": ["match_key"],
    "fct_quality_check": ["run_id", "check_code", "subject"],
}
MART_RELATIONSHIPS = {
    ("fct_opportunity", "customer_key"),
    ("fct_opportunity", "sales_rep_code"),
    ("fct_opportunity", "closed_on"),
    ("fct_crm_erp_match", "month_start"),
    ("fct_crm_erp_match", "opportunity_id"),
    ("fct_crm_erp_match", "sales_rep_code"),
    ("dim_date", "month_start"),
    ("dim_customer", "territory_code"),
    ("dim_product", "product_line_code"),
    ("dim_sales_rep", "region_code"),
    ("dim_sales_rep", "channel_code"),
    ("fct_invoice_line", "invoice_date"),
    ("fct_invoice_line", "customer_key"),
    ("fct_invoice_line", "product_code"),
    ("fct_invoice_line", "product_line_code"),
    ("fct_invoice_line", "sales_rep_code"),
    ("fct_return_line", "posted_on"),
    ("fct_return_line", "customer_key"),
    ("fct_return_line", "product_code"),
    ("fct_return_line", "product_line_code"),
    ("fct_return_line", "sales_rep_code"),
    ("fct_target_month", "month_start"),
    ("fct_target_month", "sales_rep_code"),
    ("fct_target_month", "product_line_code"),
    ("fct_month_close", "month_start"),
}
MART_TESTS = [
    "customer_version_on_sale_date",
    "customer_version_on_posting_date",
    "customer_versions",
    "customer_not_in_crm",
    "month_close_equals_facts",
    "closing_month_uses_sao_paulo_time",
    "customer_version_on_closing_date",
    "comparison_residual",
    "not_invoiced",
    "invoice_cancelled",
    "one_cancelled_and_one_valid_invoice",
    "timing",
    "invoiced_in_two_parts_one_next_month",
    "partial_invoice",
    "partial_invoice_with_a_different_price",
    "partial_invoice_with_rounding_of_one_cent_per_item",
    "amount_differs",
    "product_not_in_the_deal",
    "more_units_invoiced_than_sold",
    "no_deal",
    "invoice_names_a_lost_deal",
    "matched",
]
KEYS = {
    "int_current_file": ["contract", "period"],
    "int_invoice_line": ["invoice_number", "line_number"],
    "int_cancellation": ["invoice_number"],
    "int_return_line": ["return_number", "line_number"],
    "int_target_cell": ["sales_rep_code", "product_line_code", "month_start"],
    "int_duplicate_line": ["batch_id", "source_row"],
    "int_month": ["month_start"],
    "int_month_net_sales": ["cutoff", "month_start"],
    "int_crm_account": ["account_id"],
    "int_crm_sales_rep": ["sales_rep_code"],
    "int_crm_opportunity": ["opportunity_id"],
    "int_crm_territory_assignment": ["account_id", "valid_from"],
    "int_customer_account": ["account_id"],
    "int_customer": ["customer_id"],
    "int_customer_review": ["check_code", "subject"],
    "int_deal_item": ["opportunity_id", "product_code"],
    "int_deal_invoice": ["deal_ref", "invoice_number", "month_start", "product_code"],
    "int_match_uninvoiced": ["opportunity_id"],
    "int_match_timing": ["opportunity_id", "invoice_number", "month_start"],
    "int_match_difference": ["opportunity_id", "reason_code"],
    "int_match_no_deal": ["invoice_number", "month_start"],
}
UNIT_TESTS = [
    "current_file_version",
    "current_file_version_rejected",
    "equal_invoice_lines_count_once",
    "equal_cancellations_count_once",
    "equal_return_lines_count_once",
    "equal_workbook_lines_count_once",
    "removed_copies_are_listed",
    "latest_crm_version",
    "latest_crm_version_of_each_start_date",
    "customers_by_tax_id",
    "customers_by_tax_id_accounts",
    "customers_by_tax_id_review",
]


def test_every_intermediate_view_has_its_key_tested(warehouse_db, tmp_path):
    project = copy_warehouse(tmp_path)

    result = build("--project-dir", str(project))

    assert result.returncode == 0, result.stdout + result.stderr
    nodes = read_target(project, "manifest.json")["nodes"].values()
    views = {node["name"] for node in nodes if node["resource_type"] == "model" and node["name"].startswith("int_")}
    assert views == set(KEYS)
    unique_keys = {
        node["attached_node"].split(".")[-1]: node["test_metadata"]["kwargs"].get("columns") or [node["column_name"]]
        for node in nodes
        if node["resource_type"] == "test"
        and node.get("test_metadata", {}).get("name") in ("unique", "unique_combination")
        and node["attached_node"].split(".")[-1] in views
    }
    assert unique_keys == KEYS
    statuses = dbt_test_statuses(project)
    for view, columns in KEYS.items():
        for column in columns:
            assert statuses[("not_null", view, column)] == "pass"
    assert {name: status_of(project, name) for name in UNIT_TESTS} == dict.fromkeys(UNIT_TESTS, "pass")


def today_in_sao_paulo(connection):
    return connection.execute("select (now() at time zone 'America/Sao_Paulo')::date::text").fetchone()[0]


def date_given_to_dbt(project):
    return read_target(project, "run_results.json")["args"]["vars"]["as_of"]


def test_an_empty_database_is_built_as_of_today_in_sao_paulo(warehouse_db, tmp_path):
    project = copy_warehouse(tmp_path)
    before = today_in_sao_paulo(warehouse_db)

    result = build("--project-dir", str(project))

    assert result.returncode == 0, result.stdout + result.stderr
    assert len(published(warehouse_db)[1]) == 20
    assert date_given_to_dbt(project) in (before, today_in_sao_paulo(warehouse_db))


def test_the_default_date_is_that_of_the_latest_erp_delivery(warehouse_db, tmp_path):
    apply_ddl(warehouse_db)
    run_id = start_run(warehouse_db, "2026-04-27")
    for contract, received_on in [
        ("erp_returns", "2026-03-16"),
        ("erp_invoice_lines", "2026-03-09"),
        ("targets", "2026-05-01"),
        ("crm_accounts", "2026-05-02"),
    ]:
        warehouse_db.execute(
            "insert into ops.load_batch (run_id, contract, period, file_version, sha256, file_name, received_on, "
            "status, rows_read, rows_loaded, rows_quarantined) "
            "values (%s, %s, '1', 1, 'x', 'x', %s, 'loaded', 0, 0, 0)",
            [run_id, contract, received_on],
        )
    project = copy_warehouse(tmp_path)

    result = build("--project-dir", str(project))

    assert result.returncode == 0, result.stdout + result.stderr
    assert date_given_to_dbt(project) == "2026-03-16"


def test_publishing_twice_gives_the_same_rows(warehouse_db):
    assert build().returncode == 0
    first = published(warehouse_db)

    result = build()

    assert result.returncode == 0, result.stdout + result.stderr
    assert published(warehouse_db) == first
    assert warehouse_db.execute("select count(*) from marts_old.dim_product").fetchone()[0] == 20


def test_repeated_product_code_fails_the_build_and_keeps_the_published_rows(warehouse_db, tmp_path):
    assert build().returncode == 0
    before = published(warehouse_db)
    project = copy_warehouse(tmp_path)
    repeat_a_product_code(project)

    result = build("--project-dir", str(project))

    assert result.returncode == 1, result.stdout + result.stderr
    assert dbt_test_statuses(project)[("unique", "dim_product", "product_code")] == "fail"
    assert published(warehouse_db) == before
    assert warehouse_db.execute("select to_regclass('marts_old.dim_product')").fetchone()[0] is None


def test_neither_the_shell_nor_a_dot_env_file_can_leave_the_tests_out(warehouse_db, tmp_path):
    project = copy_warehouse(tmp_path)
    repeat_a_product_code(project)
    # dbt reads .env from the working directory, so the build runs from the temporary folder.
    (tmp_path / ".env").write_text("DBT_EXCLUDE_RESOURCE_TYPES=test\n", encoding="utf-8")
    env = dict(os.environ, PYTHONPATH=str(ROOT), DBT_ENGINE_EXCLUDE_RESOURCE_TYPES="test")

    result = build("--project-dir", str(project), cwd=tmp_path, env=env)

    assert result.returncode == 1, result.stdout + result.stderr
    assert dbt_test_statuses(project)[("unique", "dim_product", "product_code")] == "fail"
    assert warehouse_db.execute("select to_regclass('marts.dim_product')").fetchone()[0] is None


@pytest.mark.parametrize(
    "name, value",
    [
        ("DBT_EXCLUDE_RESOURCE_TYPES", "test"),
        ("DBT_RESOURCE_TYPES", "model seed"),
        ("DBT_ENGINE_RESOURCE_TYPES", "model seed"),
        ("DBT_EMPTY", "true"),
        ("DBT_ENGINE_EMPTY", "true"),
    ],
)
def test_a_shell_setting_cannot_weaken_the_build(warehouse_db, tmp_path, name, value):
    project = copy_warehouse(tmp_path)
    repeat_a_product_code(project)

    result = build("--project-dir", str(project), env=dict(os.environ, **{name: value}))

    assert result.returncode == 1, result.stdout + result.stderr
    assert dbt_test_statuses(project)[("unique", "dim_product", "product_code")] == "fail"
    assert warehouse_db.execute("select to_regclass('marts.dim_product')").fetchone()[0] is None


def test_month_close_without_the_row_of_a_month_with_lines_fails(warehouse_db, tmp_path):
    load_worked_example(warehouse_db, write_landing(tmp_path / "landing"), date(2026, 4, 27))
    # A sale dated after the date of the run has a month that the table of months does not reach.
    batch_id = warehouse_db.execute(
        "insert into raw.erp_invoice_line (batch_id, source_row, received_on, file_week, file_version, "
        "invoice_number, line_number, invoice_date, sales_rep_code, customer_tax_id, product_code, units, "
        "unit_price, gross_amount, discount_amount, tax_amount) "
        "select batch_id, 9999, received_on, file_week, file_version, '999999', 1, date '2026-06-15', "
        "sales_rep_code, customer_tax_id, product_code, units, unit_price, gross_amount, discount_amount, tax_amount "
        "from raw.erp_invoice_line where invoice_number = '001002' limit 1 returning batch_id"
    ).fetchone()[0]
    warehouse_db.execute(
        "update ops.load_batch set rows_read = rows_read + 1, rows_loaded = rows_loaded + 1 where batch_id = %s",
        [batch_id],
    )
    project = copy_warehouse(tmp_path)

    result = build("--project-dir", str(project), "--as-of", "2026-04-27")

    assert result.returncode == 1, result.stdout + result.stderr
    assert status_of(project, "month_close_equals_facts") == "fail"


@pytest.mark.parametrize(
    "flags",
    [
        "{exclude: ['resource_type:test']}",
        "{select: ['resource_type:model'], indirect_selection: empty}",
    ],
    ids=["exclude", "select"],
)
def test_a_dbt_result_missing_for_a_test_publishes_nothing(warehouse_db, tmp_path, flags):
    assert build().returncode == 0
    before = published(warehouse_db)
    project = copy_warehouse(tmp_path)
    repeat_a_product_code(project)

    result = build("--project-dir", str(project), env=environment_with_user_settings(tmp_path / "home", flags))

    assert result.returncode == 1, result.stdout + result.stderr
    assert "unique_dim_product_product_code" in result.stderr
    assert published(warehouse_db) == before
    assert warehouse_db.execute("select to_regclass('marts_build.dim_product')").fetchone()[0] is None


def test_a_dbt_result_that_failed_or_is_missing_is_never_reported_as_fine(warehouse_db, tmp_path, capsys):
    def node(name, code):
        return {"resource_type": "test", "name": name, "config": {"meta": {"check_code": code} if code else {}}}

    nodes = {
        "test.ran": node("unique_ran", "UNIQUE_KEY"),
        "test.left_out": node("unique_left_out", "UNIQUE_KEY"),
        "test.plain": node("not_null_plain", None),
    }
    results = [{"unique_id": "test.ran", "status": "pass"}, {"unique_id": "test.plain", "status": "fail"}]
    (tmp_path / "manifest.json").write_text(json.dumps({"nodes": nodes}), encoding="utf-8")
    (tmp_path / "run_results.json").write_text(json.dumps({"results": results}), encoding="utf-8")
    apply_ddl(warehouse_db)
    run_id = start_run(warehouse_db, "2026-04-27")

    tests, missing = read_results(tmp_path)
    checks.from_dbt(warehouse_db, run_id, tests)
    uncoded = checks.uncoded_failures(tests)
    report(SimpleNamespace(summary_file=None), None, False, "build", uncoded)

    assert missing == ["unique_left_out"]
    # One test of the code did not run, so the code does not pass.
    assert warehouse_db.execute("select count(*) from ops.quality_check").fetchone()[0] == 0
    assert uncoded == [{"check_code": "", "subject": "not_null_plain"}]
    assert capsys.readouterr().out == "Run failed at step build. Failed blocking checks: not_null_plain\n"


def environment_with_user_settings(home, flags):
    """An environment whose home folder, ``home``, holds a dbt user settings file with these flags."""
    settings = home / ".dbt" / "user_settings.yml"
    settings.parent.mkdir(parents=True)
    settings.write_text(f"flags: {flags}\n", encoding="utf-8")
    return dict(os.environ, HOME=str(home), USERPROFILE=str(home))


@pytest.mark.parametrize(
    "flags",
    ["{empty: true}", "{exclude_resource_types: [test]}", "{resource_types: [model, seed]}"],
    ids=["empty", "exclude-tests", "only-models-and-seeds"],
)
def test_the_user_settings_file_cannot_let_a_bad_seed_through(warehouse_db, tmp_path, flags):
    project = copy_warehouse(tmp_path)
    repeat_a_product_code(project)
    env = environment_with_user_settings(tmp_path / "home", flags)

    result = build("--project-dir", str(project), env=env)

    assert result.returncode == 1, result.stdout + result.stderr
    assert dbt_test_statuses(project)[("unique", "dim_product", "product_code")] == "fail"
    assert warehouse_db.execute("select to_regclass('marts.dim_product')").fetchone()[0] is None


def test_the_user_settings_file_cannot_publish_empty_tables(warehouse_db, tmp_path):
    project = copy_warehouse(tmp_path)
    env = environment_with_user_settings(tmp_path / "home", "{empty: true}")

    result = build("--project-dir", str(project), env=env)

    assert result.returncode == 0, result.stdout + result.stderr
    lines, products = published(warehouse_db)
    assert len(lines) == 5
    assert len(products) == 20
