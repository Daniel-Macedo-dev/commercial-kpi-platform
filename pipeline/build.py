"""Build and test the warehouse with dbt, then publish it: ``python -m pipeline.build``.

A build or test that fails publishes nothing.
"""

import argparse
import json
import os
import subprocess
import sys
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import psycopg

from pipeline import db, publish
from pipeline.schema import apply_ddl

WAREHOUSE = Path(__file__).resolve().parents[1] / "warehouse"

# Starts dbt so that it ends with the process that started it: its input is a pipe that only that process can write to,
# so the end of the pipe means that the process is gone. A dbt left alone would write into marts_build during the next
# run. The pipe is moved away from input 0, where a waiting read would hold up others that look at the input.
WATCHED_DBT = """
import os, runpy, threading

pipe = os.dup(0)
nothing = os.open(os.devnull, os.O_RDONLY)
os.dup2(nothing, 0)
os.close(nothing)


def end_with_the_starter():
    os.read(pipe, 1)
    os._exit(1)


threading.Thread(target=end_with_the_starter, daemon=True).start()
runpy.run_module("dbt.cli.main", run_name="__main__", alter_sys=True)
"""


def dbt_environment():
    """The environment of dbt: it names the database that publication uses."""
    return {**os.environ, **db.environment()}


def default_as_of(connection):
    """The date of the latest ERP delivery, or today in São Paulo when there is none."""
    return connection.execute(
        "select coalesce(max(received_on), (now() at time zone 'America/Sao_Paulo')::date) "
        "from ops.load_batch where starts_with(contract, 'erp_')"
    ).fetchone()[0]


@dataclass(frozen=True)
class DbtTest:
    """A data test of the last build; ``check_code`` is the one in its ``meta``."""

    name: str
    check_code: str | None
    status: str
    failures: int | None
    message: str | None


@dataclass(frozen=True)
class BuildResult:
    succeeded: bool
    tests: list[DbtTest]
    problem: str | None = None


def drop_build(connection):
    """Remove ``marts_build``, so that there is nothing bad to publish by hand."""
    connection.execute("drop schema if exists marts_build cascade")


def run_build(project_dir, as_of=None, unit_tests=True):
    """``dbt build`` into an empty ``marts_build``, which stays only when every seed, model and test ran and passed."""
    target = Path(project_dir).resolve() / "target"
    with db.connect(autocommit=True) as connection:
        drop_build(connection)
        # Result files of an earlier build must not speak for this one.
        for name in ("manifest.json", "run_results.json"):
            (target / name).unlink(missing_ok=True)
        code = run_dbt_build(project_dir, as_of, target, unit_tests)
        tests, missing = read_results(target)
        problem = None
        if missing is None:
            problem = "dbt build failed and wrote no results."
        elif missing:
            problem = (
                f"The build is incomplete, dbt did not run: {', '.join(missing)}. "
                "Look for select or exclude in your dbt settings."
            )
        elif code != 0:
            failed = ", ".join(test.name for test in tests if test.status in ("fail", "error"))
            problem = f"dbt build failed. Failed tests: {failed or 'none; see the output of dbt'}."
        if problem:
            drop_build(connection)
    return BuildResult(problem is None, tests, problem)


def read_results(target):
    """The data tests of the build and the seeds, models and tests without a result (``None``: no result files)."""
    try:
        nodes = json.loads((target / "manifest.json").read_text(encoding="utf-8"))["nodes"]
        results = json.loads((target / "run_results.json").read_text(encoding="utf-8"))["results"]
    except (OSError, ValueError):
        return [], None
    by_id = {result["unique_id"]: result for result in results}
    expected = {
        unique_id: node for unique_id, node in nodes.items() if node["resource_type"] in ("seed", "model", "test")
    }
    # A test without a result is listed too, so that its check cannot pass without it.
    tests = [
        DbtTest(
            node["name"],
            node["config"].get("meta", {}).get("check_code"),
            by_id.get(unique_id, {}).get("status", "missing"),
            by_id.get(unique_id, {}).get("failures"),
            by_id.get(unique_id, {}).get("message"),
        )
        for unique_id, node in expected.items()
        if node["resource_type"] == "test"
    ]
    return tests, sorted(node["name"] for unique_id, node in expected.items() if unique_id not in by_id)


def run_dbt_build(project_dir, as_of=None, target=None, unit_tests=True):
    """Run ``dbt build`` on the project, which holds its own ``profiles.yml``; return dbt's exit code.

    The project stops the build when it gets no ``as_of``.
    """
    command = [sys.executable, "-c", WATCHED_DBT, "build"]
    command += ["--project-dir", str(project_dir), "--profiles-dir", str(project_dir)]
    if target is not None:
        command += ["--target-path", str(target)]
    # The command line outranks the environment, the .env file and the user's dbt settings, any of which could
    # otherwise build empty tables or leave the tests out. An exclusion only counts as set when it has a value, and
    # "--resource-type all" alone still lets an excluded "test" type through; dbt build runs nothing for an exposure.
    command += ["--no-empty", "--resource-type", "all", "--exclude-resource-type", "exposure"]
    if not unit_tests:
        command += ["--exclude-resource-type", "unit_test"]
    if as_of is not None:
        command += ["--vars", json.dumps({"as_of": as_of.isoformat()})]
    read_end, write_end = os.pipe()  # Neither is inherited, except the one given as input.
    try:
        return subprocess.call(command, env=dbt_environment(), stdin=read_end)
    finally:
        os.close(read_end)
        os.close(write_end)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m pipeline.build", description=__doc__.splitlines()[0])
    parser.add_argument("--project-dir", type=Path, default=WAREHOUSE, help="dbt project to build")
    parser.add_argument(
        "--as-of",
        type=date.fromisoformat,
        metavar="YYYY-MM-DD",
        help="use nothing received after this date; default: the latest ERP delivery, or today without any",
    )
    arguments = parser.parse_args(argv)

    try:
        with db.connect(autocommit=True) as connection:
            apply_ddl(connection)
            as_of = arguments.as_of or default_as_of(connection)
    except psycopg.Error as error:
        print(f"The database cannot be used: {error}\nNothing was built: nothing was published.", file=sys.stderr)
        return 1
    sys.stdout.flush()
    result = run_build(arguments.project_dir, as_of)
    if not result.succeeded:
        print(f"{result.problem}\nNothing was published.", file=sys.stderr)
        return 1
    return publish.main()


if __name__ == "__main__":
    sys.exit(main())
