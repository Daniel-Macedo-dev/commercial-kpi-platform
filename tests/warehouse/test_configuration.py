"""The compose file, the dbt profile and the CI job agree, and none needs a database to be checked."""

import re
from pathlib import Path

import pytest
import yaml

from pipeline import build, db
from tests.warehouse.helpers import copy_warehouse

ROOT = Path(__file__).resolve().parents[2]


def read_yaml(path):
    return yaml.safe_load((ROOT / path).read_text(encoding="utf-8"))


def test_compose_publishes_the_database_on_this_machine_only():
    service = read_yaml("compose.yaml")["services"]["db"]

    assert service["image"] == "postgres:18.7-alpine3.24"
    assert service["ports"] == ["127.0.0.1:36432:5432"]
    assert [volume.split(":")[1] for volume in service["volumes"]] == ["/var/lib/postgresql"]
    assert service["healthcheck"]["test"]


def test_the_only_password_is_the_throwaway_one():
    compose = read_yaml("compose.yaml")["services"]["db"]["environment"]
    ci = read_yaml(".github/workflows/ci.yml")["jobs"]["warehouse"]["services"]["db"]["env"]

    assert compose["POSTGRES_PASSWORD"] == ci["POSTGRES_PASSWORD"] == db.DEFAULTS["KPI_DB_PASSWORD"] == "kpi_local"


def test_dbt_profile_reads_the_same_variables_with_the_same_defaults():
    profile = (ROOT / "warehouse" / "profiles.yml").read_text(encoding="utf-8")

    assert dict(re.findall(r"env_var\('(\w+)', '([^']*)'\)", profile)) == db.DEFAULTS


def test_connection_parameters_come_from_the_environment(monkeypatch):
    for name in db.DEFAULTS:
        monkeypatch.delenv(name, raising=False)
    assert db.parameters() == {
        "host": "127.0.0.1",
        "port": "36432",
        "user": "kpi",
        "password": "kpi_local",
        "dbname": "kpi",
    }

    for name in db.DEFAULTS:
        monkeypatch.setenv(name, f"other {name}")
    assert db.parameters() == {
        "host": "other KPI_DB_HOST",
        "port": "other KPI_DB_PORT",
        "user": "other KPI_DB_USER",
        "password": "other KPI_DB_PASSWORD",
        "dbname": "other KPI_DB_NAME",
    }


@pytest.mark.parametrize("configured", [False, True], ids=["defaults", "configured"])
def test_dbt_gets_the_connection_publish_uses_and_options_that_keep_the_build_whole(monkeypatch, tmp_path, configured):
    for name in db.DEFAULTS:
        monkeypatch.delenv(name, raising=False)
    expected = dict(db.DEFAULTS)
    if configured:
        expected = {name: f"other {name}" for name in db.DEFAULTS}
        for name, value in expected.items():
            monkeypatch.setenv(name, value)
    monkeypatch.setenv("UNRELATED_SETTING", "kept")
    calls = []

    def record(command, **options):
        calls.append((command, options.get("env")))
        return 0

    monkeypatch.setattr(build.subprocess, "call", record)

    build.run_dbt_build(tmp_path)

    [(command, environment)] = calls
    assert "--no-empty" in command
    assert command[command.index("--resource-type") + 1] == "all"
    assert command[command.index("--exclude-resource-type") + 1] == "exposure"
    assert environment is not None, "dbt must be given its environment explicitly"
    assert {name: environment[name] for name in db.DEFAULTS} == expected
    assert environment["UNRELATED_SETTING"] == "kept"


def test_a_database_that_cannot_be_reached_ends_the_build_with_a_message(monkeypatch, capsys):
    monkeypatch.setenv("KPI_DB_HOST", "127.0.0.1")
    monkeypatch.setenv("KPI_DB_PORT", "1")
    monkeypatch.setattr(build, "run_dbt_build", lambda *_: pytest.fail("dbt must not run"))

    assert build.main([]) == 1

    message = capsys.readouterr().err
    assert message.startswith("The database cannot be used: ")
    assert "nothing was published" in message
    assert "kpi_local" not in message


@pytest.mark.parametrize("value", ["2026-02-30", "27/04/2026", ""])
def test_an_invalid_date_is_refused_before_anything_runs(monkeypatch, capsys, value):
    monkeypatch.setattr(build.db, "connect", lambda **_: pytest.fail("nothing may run"))

    with pytest.raises(SystemExit) as stopped:
        build.main(["--as-of", value])

    assert stopped.value.code == 2
    assert "argument --as-of: invalid" in capsys.readouterr().err


def test_dbt_stops_with_a_clear_message_without_the_date_of_the_run(tmp_path, capfd):
    project = copy_warehouse(tmp_path)

    assert build.run_dbt_build(project) != 0

    assert "The variable as_of is missing" in capfd.readouterr().out


def test_ci_runs_the_database_tests_of_every_folder_and_fails_on_a_skip():
    job = read_yaml(".github/workflows/ci.yml")["jobs"]["warehouse"]

    assert job["name"] == "Warehouse (${{ matrix.group }})"
    assert job["services"]["db"]["image"] == "postgres:18.7-alpine3.24"
    assert job["services"]["db"]["ports"] == ["36435:5432"]
    assert job["env"] == {"KPI_DB_PORT": "36435", "KPI_FAIL_ON_SKIP": "1"}
    assert job["steps"][-1]["run"] == "pytest -q -rs -m db --durations=10 ${{ matrix.arguments }}"

    assert job["strategy"]["fail-fast"] is False
    # Another matrix key would multiply the jobs and run the same tests more than once.
    assert list(job["strategy"]["matrix"]) == ["include"]
    entries = job["strategy"]["matrix"]["include"]
    assert sorted(entry["group"] for entry in entries) == ["build", "others", "rows"]
    groups = {entry["group"]: entry["arguments"].split() for entry in entries}
    others = groups.pop("others")
    named = [argument for arguments in groups.values() for argument in arguments]
    assert [path for path in named if not (ROOT / path).is_file()] == [], "a group names a file that does not exist"
    assert sorted(set(named)) == sorted(named), "a file is named twice"
    assert others[0] == "tests", "the last group must start from the whole test folder"
    assert sorted(others[1:]) == sorted(f"--ignore={path}" for path in named)
