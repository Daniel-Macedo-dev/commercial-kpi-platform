"""The compose file, the dbt profile and the CI job agree, and none needs a database to be checked."""

import re
from pathlib import Path

import pytest
import yaml

from pipeline import build, db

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
def test_dbt_gets_the_connection_publish_uses_and_no_setting_that_weakens_the_build(monkeypatch, tmp_path, configured):
    weakening = (
        "DBT_EXCLUDE_RESOURCE_TYPES",
        "DBT_ENGINE_EXCLUDE_RESOURCE_TYPES",
        "DBT_RESOURCE_TYPES",
        "DBT_ENGINE_RESOURCE_TYPES",
        "DBT_EMPTY",
        "DBT_ENGINE_EMPTY",
    )
    for name in (*db.DEFAULTS, *weakening):
        monkeypatch.delenv(name, raising=False)
    expected = dict(db.DEFAULTS)
    if configured:
        expected = {name: f"other {name}" for name in db.DEFAULTS}
        for name, value in expected.items():
            monkeypatch.setenv(name, value)
        for name in weakening:
            monkeypatch.setenv(name, "set in the shell")
    monkeypatch.setenv("UNRELATED_SETTING", "kept")
    environments = []

    def record(command, **options):
        environments.append(options.get("env"))
        return 0

    monkeypatch.setattr(build.subprocess, "call", record)

    build.run_dbt_build(tmp_path)

    [environment] = environments
    assert environment is not None, "dbt must be given its environment explicitly"
    assert {name: environment[name] for name in db.DEFAULTS} == expected
    # Present and empty: dbt reads it as unset, and its own .env loading cannot fill it in.
    assert {name: environment.get(name) for name in weakening} == dict.fromkeys(weakening, "")
    assert environment["UNRELATED_SETTING"] == "kept"


def test_ci_runs_the_database_tests_of_every_folder_and_fails_on_a_skip():
    job = read_yaml(".github/workflows/ci.yml")["jobs"]["warehouse"]

    assert job["name"] == "Warehouse"
    assert job["services"]["db"]["image"] == "postgres:18.7-alpine3.24"
    assert job["services"]["db"]["ports"] == ["36435:5432"]
    assert job["env"] == {"KPI_DB_PORT": "36435", "KPI_FAIL_ON_SKIP": "1"}
    assert job["steps"][-1]["run"] == "pytest -q -rs -m db"
