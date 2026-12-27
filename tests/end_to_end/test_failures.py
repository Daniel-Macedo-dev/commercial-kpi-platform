"""Each way to fail ends with code 1, says why and leaves the published tables as they were."""

import json
import os
import shutil
from pathlib import Path

import pytest

from pipeline import build
from pipeline.__main__ import main
from tests.end_to_end.helpers import free_port, pipeline
from tests.end_to_end.worked import AS_OF, RAW, crm_server, marts
from tests.warehouse.conftest import drop_schemas, module_warehouse_db  # noqa: F401
from tests.warehouse.helpers import build as build_command
from tests.warehouse.helpers import copy_warehouse
from tests.worked_example_files import write_landing

pytestmark = pytest.mark.db


@pytest.fixture(scope="module")
def published(module_warehouse_db, tmp_path_factory):  # noqa: F811
    """A first good run on the worked example: its database, landing folder, CRM and published rows."""
    landing = write_landing(tmp_path_factory.mktemp("worked") / "landing")
    with crm_server() as url:
        result = pipeline(landing, url, AS_OF)
        assert result.returncode == 0, result.stdout + result.stderr
        yield module_warehouse_db, landing, url, marts(module_warehouse_db)


@pytest.fixture
def case(published, tmp_path):
    """A private copy of the landing folder; afterwards the files that the test added are forgotten."""
    connection, landing, url, _ = published
    last_batch = connection.execute("select max(batch_id) from ops.load_batch").fetchone()[0]
    # Read for each case: a case that publishes again changes the file versions shown.
    yield connection, shutil.copytree(landing, tmp_path / "landing"), url, marts(connection)
    for table in [f"raw.{name}" for name in RAW if not name.startswith("crm_")] + ["ops.quarantine", "ops.load_batch"]:
        connection.execute(f"delete from {table} where batch_id > %s", [last_batch])


def first_invoice_file(landing):
    """The first invoice file that has lines, and its lines."""
    for path in sorted(landing.glob("erp/*/invoice_lines_*.csv")):
        lines = path.read_text(encoding="utf-8").splitlines()
        if len(lines) > 1:
            return path, lines
    raise AssertionError("no invoice file has lines")


def with_field(header, line, name, value):
    values = line.split(";")
    values[header.split(";").index(name)] = value
    return ";".join(values)


def write(path, lines):
    path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="")


def failed_run(connection, landing, url, tmp_path, before, step):
    """Run the command in this process, so that a test can give it a changed warehouse; return the failed codes."""
    summary = tmp_path / "summary.json"
    arguments = ["--landing", str(landing), "--crm-url", url, "--as-of", AS_OF.isoformat()]

    assert main([*arguments, "--summary-file", str(summary)]) == 1

    said = json.loads(summary.read_text(encoding="utf-8"))
    assert (said["status"], said["step"], said["as_of"]) == ("failed", step, AS_OF.isoformat())
    assert marts(connection) == before
    assert connection.execute("select count(*) from ops.run where status = 'running'").fetchone()[0] == 0
    assert connection.execute("select to_regclass('marts_build.dim_date')").fetchone()[0] is None
    codes = {check["check_code"] for check in said["failed_checks"]}
    shown = connection.execute(
        "select check_code from marts.fct_quality_check "
        "where is_latest_run and severity = 'block' and status = 'fail' and run_status = 'failed'"
    ).fetchall()
    assert {code for (code,) in shown} == codes - {""}
    passing_too = (
        "select check_code from marts.fct_quality_check "
        "where is_latest_run and subject = 'all' and check_code = any(%s)"
    )
    assert connection.execute(passing_too, [list(codes)]).fetchall() == []
    return codes


def test_a_renamed_column_blocks_and_a_higher_version_publishes_again(case, tmp_path):
    connection, landing, url, before = case
    path, lines = first_invoice_file(landing)
    renamed = path.with_name(path.name.replace("_v1", "_v8"))
    write(renamed, [lines[0].replace("tax_amount", "tax_value"), *lines[1:]])
    other = sorted(landing.glob("erp/*/invoice_lines_*.csv"))[-1]
    extra = other.read_text(encoding="utf-8").splitlines()
    write(other.with_name(other.name.replace("_v1", "_v7")), [f"{line};cost_center" for line in extra])

    assert failed_run(connection, landing, url, tmp_path, before, "load_files") == {"FILE_REJECTED"}
    warned = "select count(*) from marts.fct_quality_check where is_latest_run and check_code = 'EXTRA_COLUMN' "
    assert connection.execute(warned + "and status = 'fail'").fetchone()[0] == 1

    write(path.with_name(path.name.replace("_v1", "_v9")), lines)
    result = pipeline(landing, url, AS_OF)

    assert result.returncode == 0, result.stdout + result.stderr
    assert marts(connection)["fct_month_close"] == before["fct_month_close"]


def test_the_same_key_with_other_values_blocks(case, tmp_path):
    connection, landing, url, before = case
    path, lines = first_invoice_file(landing)
    write(path.with_name(path.name.replace("_v1", "_v9")), [*lines, with_field(lines[0], lines[1], "tax_amount", "1")])

    assert failed_run(connection, landing, url, tmp_path, before, "build") == {"KEY_CONFLICT"}


def test_a_rep_that_the_crm_does_not_have_blocks(case, tmp_path):
    connection, landing, url, before = case
    path, lines = first_invoice_file(landing)
    changed = [with_field(lines[0], lines[1], "sales_rep_code", "R01"), *lines[2:]]
    write(path.with_name(path.name.replace("_v1", "_v9")), [lines[0], *changed])

    assert "ORPHAN_KEY" in failed_run(connection, landing, url, tmp_path, before, "build")


def test_lines_that_are_not_in_the_model_block(case, tmp_path):
    connection, landing, url, before = case
    lose_a_line = (
        "update ops.load_batch set rows_read = rows_read + %s, rows_loaded = rows_loaded + %s "
        "where batch_id = (select min(batch_id) from ops.load_batch where rows_loaded > 0 "
        "and contract = 'erp_invoice_lines')"
    )
    connection.execute(lose_a_line, [1, 1])
    try:
        assert failed_run(connection, landing, url, tmp_path, before, "build") == {"ROW_BALANCE"}
    finally:
        connection.execute(lose_a_line, [-1, -1])


def repeat_a_product_code(project):
    with (project / "seeds" / "products.csv").open("a", encoding="utf-8", newline="") as seed:
        seed.write("P01,Repeated Code,PATIENT_CARE\n")


def filtered(model, condition):
    """A change to the project: the model publishes only the rows that meet the condition."""

    def change(project):
        path = project / "models" / "marts" / f"{model}.sql"
        original = path.read_text(encoding="utf-8")
        path.write_text(f"select * from (\n{original}\n) as original where {condition}\n", encoding="utf-8")

    return change


def repeat_a_target_row(project):
    path = project / "models" / "marts" / "fct_target_month.sql"
    original = path.read_text(encoding="utf-8")
    repeated = "select * from original union all (select * from original limit 1)"
    path.write_text(f"with original as (\n{original}\n)\n{repeated}\n", encoding="utf-8")


@pytest.mark.parametrize(
    "code, change",
    [
        ("UNIQUE_KEY", repeat_a_target_row),
        ("UNIQUE_KEY", repeat_a_product_code),
        ("NET_SALES_BALANCE", filtered("fct_invoice_line", "invoice_number <> '001002'")),
        ("COMPARISON_RESIDUAL", filtered("fct_crm_erp_match", "reason_code <> 'NO_DEAL'")),
    ],
)
def test_a_wrong_table_blocks(case, tmp_path, monkeypatch, code, change):
    connection, landing, url, before = case
    project = copy_warehouse(tmp_path)
    change(project)
    monkeypatch.setattr(build, "WAREHOUSE", project)

    assert code in failed_run(connection, landing, url, tmp_path, before, "build")


def test_a_crm_that_does_not_answer_fails_the_run(case, tmp_path):
    connection, landing, _, before = case

    codes = failed_run(connection, landing, f"http://127.0.0.1:{free_port()}", tmp_path, before, "load_crm")

    assert codes == set()


@pytest.mark.parametrize("folder", ["missing", "empty"])
def test_a_landing_folder_without_files_is_named(case, tmp_path, folder):
    connection, _, url, before = case
    landing = tmp_path / folder
    if folder == "empty":
        landing.mkdir()

    result = pipeline(landing, url, AS_OF)

    assert result.returncode == 1
    assert str(landing) in result.stderr
    assert "Traceback" not in result.stderr
    assert result.stdout.splitlines()[-1] == "Run failed at step load_files. Failed blocking checks: none"
    assert marts(connection) == before


@pytest.mark.parametrize(
    "flags",
    ["{exclude: ['resource_type:test']}", "{select: ['resource_type:model'], indirect_selection: empty}"],
    ids=["exclude", "select"],
)
def test_dbt_settings_that_leave_tests_out_publish_nothing(case, tmp_path, flags):
    connection, landing, url, before = case
    settings = tmp_path / "home" / ".dbt" / "user_settings.yml"
    settings.parent.mkdir(parents=True)
    settings.write_text(f"flags: {flags}\n", encoding="utf-8")
    env = dict(os.environ, HOME=str(tmp_path / "home"), USERPROFILE=str(tmp_path / "home"))
    project = copy_warehouse(tmp_path)
    repeat_a_product_code(project)

    built = build_command("--project-dir", str(project), "--as-of", AS_OF.isoformat(), env=env)
    result = pipeline(landing, url, AS_OF, env=env)

    assert built.returncode == 1, built.stdout + built.stderr
    assert result.returncode == 1, result.stdout + result.stderr
    assert "incomplete" in result.stderr
    assert marts(connection) == before


def test_a_build_left_by_a_killed_run_is_dropped_by_the_next_one(case, tmp_path):
    connection, _, url, _ = case
    connection.execute("create schema marts_build")

    result = pipeline(tmp_path / "missing", url, AS_OF)

    assert result.returncode == 1
    assert connection.execute("select to_regnamespace('marts_build')").fetchone()[0] is None


def test_a_summary_file_in_a_missing_folder_is_refused_before_the_run(case, tmp_path):
    connection, landing, url, before = case
    runs = "select count(*) from ops.run"
    runs_before = connection.execute(runs).fetchone()[0]

    result = pipeline(landing, url, AS_OF, summary=tmp_path / "no" / "summary.json")

    assert result.returncode == 1
    assert "summary.json" in result.stderr
    assert "Traceback" not in result.stderr
    assert connection.execute(runs).fetchone()[0] == runs_before
    assert marts(connection) == before


def test_a_file_held_by_another_program_is_named(case, tmp_path, monkeypatch, capsys):
    connection, landing, url, before = case
    held, _ = first_invoice_file(landing)
    read_bytes = Path.read_bytes

    # Only Windows locks an open file, so the error that it raises is made here.
    def refuse_the_held_file(path):
        if path == held:
            raise PermissionError(13, "Permission denied", str(path))
        return read_bytes(path)

    monkeypatch.setattr(Path, "read_bytes", refuse_the_held_file)

    assert failed_run(connection, landing, url, tmp_path, before, "load_files") == set()
    said = capsys.readouterr().err
    assert held.name in said
    assert "Traceback" not in said


def one_run_on_an_empty_database(connection, landing, change, summary=None):
    drop_schemas(connection)
    with crm_server(change) as url:
        return pipeline(landing, url, AS_OF, summary=summary)


def findings(connection, *codes):
    query = "select check_code, subject, status from ops.quality_check where check_code = any(%s) order by 1, 2"
    return connection.execute(query, [list(codes)]).fetchall()


def refuse_a_deal_and_add_a_field(path, records):
    if path.startswith("/v1/opportunities"):
        records[0]["items"][0]["amount"] = "abc"
        records[1]["cost_center"] = "x"


def refuse_an_account(path, records):
    if path.startswith("/v1/accounts"):
        records[0]["name"] = ""


def test_a_record_refused_by_this_run_is_among_its_checks(published):
    # From here on each test empties the database of the module.
    connection, landing, _, _ = published

    result = one_run_on_an_empty_database(connection, landing, refuse_a_deal_and_add_a_field)

    assert result.returncode == 0, result.stdout + result.stderr
    assert findings(connection, "QUARANTINED_ROWS", "EXTRA_COLUMN") == [
        ("EXTRA_COLUMN", "crm_opportunities|run-1|cost_center", "fail"),
        ("QUARANTINED_ROWS", "crm_opportunities|run-1", "fail"),
    ]


def test_a_crm_load_that_stops_half_way_still_lists_what_it_refused(published):
    connection, landing, _, _ = published

    def stop_at_the_deals(path, records):
        refuse_an_account(path, records)
        return 404 if path.startswith("/v1/opportunities") else None

    result = one_run_on_an_empty_database(connection, landing, stop_at_the_deals)

    assert result.returncode == 1
    assert findings(connection, "QUARANTINED_ROWS") == [("QUARANTINED_ROWS", "crm_accounts|run-1", "fail")]


def test_a_deal_without_its_customer_is_an_orphan(published, tmp_path):
    connection, landing, _, _ = published
    summary = tmp_path / "summary.json"

    result = one_run_on_an_empty_database(connection, landing, refuse_an_account, summary)

    assert result.returncode == 1, result.stdout + result.stderr
    orphan = {"check_code": "ORPHAN_KEY", "subject": "not_null_fct_opportunity_customer_key"}
    assert orphan in json.loads(summary.read_text(encoding="utf-8"))["failed_checks"]
    assert "ORPHAN_KEY not_null_fct_opportunity_customer_key" in result.stdout.splitlines()[-1]


def test_a_failed_first_run_leaves_no_marts_and_says_so(published, tmp_path):
    # Last: it empties the database of the module.
    connection, landing, _, _ = published
    drop_schemas(connection)

    result = pipeline(landing, f"http://127.0.0.1:{free_port()}", AS_OF)

    assert result.returncode == 1
    assert "there is no marts schema" in result.stderr
    assert connection.execute("select to_regnamespace('marts')").fetchone()[0] is None
