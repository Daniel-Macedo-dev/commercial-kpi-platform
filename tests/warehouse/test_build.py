"""``python -m pipeline.build``: dbt builds and tests the tables, and only a green build is published."""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.db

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


def repeat_a_product_code(project):
    with (project / "seeds" / "products.csv").open("a", encoding="utf-8", newline="") as seed:
        seed.write("P01,Repeated Code,PATIENT_CARE\n")


def dbt_test_statuses(project):
    """Status of every dbt test in the last run, by (test kind, model, column)."""
    manifest = json.loads((project / "target" / "manifest.json").read_text(encoding="utf-8"))
    results = json.loads((project / "target" / "run_results.json").read_text(encoding="utf-8"))
    statuses = {}
    for result in results["results"]:
        node = manifest["nodes"].get(result["unique_id"])
        if node and node["resource_type"] == "test":
            model = node["attached_node"].split(".")[-1]
            statuses[(node["test_metadata"]["name"], model, node["column_name"])] = result["status"]
    return statuses


def published(connection):
    lines = connection.execute(
        "select product_line_code, name_en, name_pt from marts.dim_product_line order by 1"
    ).fetchall()
    products = connection.execute(
        "select product_code, name, product_line_code from marts.dim_product order by 1"
    ).fetchall()
    return lines, products


@pytest.fixture
def warehouse_db(db_connection):
    for schema in ("marts", "marts_old", "marts_build"):
        db_connection.execute(f"drop schema if exists {schema} cascade")
    return db_connection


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
    assert dbt_test_statuses(project) == {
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
