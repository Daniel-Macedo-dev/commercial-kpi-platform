"""Running ``python -m pipeline.build`` from a test, and reading what dbt did."""

import json
import shutil
import subprocess
import sys
from pathlib import Path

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
