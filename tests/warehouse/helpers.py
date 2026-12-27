"""Running ``python -m pipeline.build`` from a test, and reading what dbt did."""

import json
import shutil
import subprocess
import sys
from pathlib import Path

import httpx2

from pipeline.crm import load_crm
from pipeline.files import load_files, start_run
from pipeline.schema import apply_ddl
from tests.worked_example_files import crm_transport

ROOT = Path(__file__).resolve().parents[2]
WAREHOUSE = ROOT / "warehouse"


def build(*arguments, cwd=ROOT, env=None):
    return subprocess.run(
        [sys.executable, "-m", "pipeline.build", *arguments],
        cwd=cwd,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )


def build_as_of(day, *arguments):
    result = build("--as-of", str(day), *arguments)
    assert result.returncode == 0, result.stdout + result.stderr


def load_landing(connection, landing, as_of):
    """Load the files received up to ``as_of`` that are not loaded yet, and return the run."""
    run_id = start_run(connection, as_of)
    assert not load_files(connection, landing, as_of, run_id).blocked
    return run_id


def load_worked_example(connection, landing, as_of):
    """Load the files in ``landing`` and the CRM of the worked example into an empty database."""
    apply_ddl(connection)
    run_id = load_landing(connection, landing, as_of)
    with httpx2.Client(base_url="http://crm.test", transport=crm_transport()) as client:
        load_crm(connection, client, run_id, as_of)


def month_closes(connection):
    """The rows of ``fct_month_close`` by month, as (is closed, at close, now, change)."""
    rows = connection.execute(
        "select to_char(month_start, 'YYYY-MM'), is_closed, net_sales_at_close, net_sales_now, change_after_close "
        "from marts.fct_month_close"
    )
    return {month: tuple(values) for month, *values in rows}


def copy_warehouse(destination):
    """A private copy of the dbt project, so a test can change its seeds and read its run results."""
    ignored = shutil.ignore_patterns("target", "logs", "dbt_packages", ".user.yml")
    return Path(shutil.copytree(WAREHOUSE, destination / "warehouse", ignore=ignored))


def read_target(project, name):
    return json.loads((project / "target" / name).read_text(encoding="utf-8"))


def dbt_test_statuses(project):
    """Status of every generic dbt test in the last run, by (test kind, model, column)."""
    nodes = read_target(project, "manifest.json")["nodes"]
    statuses = {}
    for result in read_target(project, "run_results.json")["results"]:
        node = nodes.get(result["unique_id"])
        if node and node["resource_type"] == "test" and "test_metadata" in node:
            model = node["attached_node"].split(".")[-1]
            statuses[(node["test_metadata"]["name"], model, node["column_name"])] = result["status"]
    return statuses


def status_of(project, name):
    """Status, in the last run, of the singular or unit test with this name."""
    [status] = [
        result["status"]
        for result in read_target(project, "run_results.json")["results"]
        if result["unique_id"].startswith(("test.", "unit_test.")) and name in result["unique_id"].split(".")
    ]
    return status
