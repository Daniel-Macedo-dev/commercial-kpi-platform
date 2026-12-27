"""Publication: ``marts_build`` replaces ``marts`` in one transaction."""

import subprocess
import sys
from pathlib import Path

import psycopg
import pytest

from pipeline import publish as publish_module
from pipeline.schema import apply_ddl

pytestmark = pytest.mark.db

ROOT = Path(__file__).resolve().parents[2]
SCHEMAS = ("marts", "marts_old", "marts_build")


def publish():
    return subprocess.run([sys.executable, "-m", "pipeline.publish"], cwd=ROOT, capture_output=True, text=True)


def drop_schemas(connection):
    for schema in SCHEMAS:
        connection.execute(f"drop schema if exists {schema} cascade")


def make_schema(connection, schema, marker):
    """A schema holding one table and one view on it, so dropping it needs more than the schema."""
    connection.execute(f"create schema {schema}")
    connection.execute(f"create table {schema}.marker (value text)")
    connection.execute(f"insert into {schema}.marker values (%s)", [marker])
    connection.execute(f"create view {schema}.marker_view as select value from {schema}.marker")


def markers(connection):
    """What each of the three schemas holds, ``None`` for a schema that does not exist."""
    found = {}
    for schema in SCHEMAS:
        exists = connection.execute("select to_regclass(%s)", [f"{schema}.marker"]).fetchone()[0]
        found[schema] = connection.execute(f"select value from {schema}.marker").fetchone()[0] if exists else None
    return found


@pytest.fixture
def clean(db_connection):
    drop_schemas(db_connection)
    yield db_connection
    drop_schemas(db_connection)


def test_publish_swaps_the_build_in_and_keeps_one_previous_version(clean):
    make_schema(clean, "marts_old", "two builds ago")
    make_schema(clean, "marts", "published")
    make_schema(clean, "marts_build", "new build")

    result = publish()

    assert result.returncode == 0, result.stderr
    assert markers(clean) == {"marts": "new build", "marts_old": "published", "marts_build": None}


def test_first_publish_needs_no_published_schema(clean):
    make_schema(clean, "marts_build", "new build")

    result = publish()

    assert result.returncode == 0, result.stderr
    assert markers(clean) == {"marts": "new build", "marts_old": None, "marts_build": None}


def test_publish_without_a_build_changes_nothing(clean):
    make_schema(clean, "marts_old", "two builds ago")
    make_schema(clean, "marts", "published")

    result = publish()

    assert result.returncode == 1
    assert "marts_build" in result.stderr
    assert markers(clean) == {"marts": "published", "marts_old": "two builds ago", "marts_build": None}


def test_a_run_that_cannot_be_marked_published_keeps_the_old_tables(clean):
    make_schema(clean, "marts", "published")
    make_schema(clean, "marts_build", "new build")
    apply_ddl(clean)

    # No such run: the swap and the status are one transaction, so both are undone.
    try:
        with pytest.raises(ValueError, match="is not running"):
            publish_module.main(run_id=-1)
    finally:
        clean.execute("drop schema if exists raw cascade")
        clean.execute("drop schema if exists ops cascade")

    assert markers(clean) == {"marts": "published", "marts_old": None, "marts_build": "new build"}


def test_publish_that_fails_half_way_changes_nothing(clean):
    make_schema(clean, "marts_old", "two builds ago")
    make_schema(clean, "marts", "published")
    make_schema(clean, "marts_build", "new build")
    clean.execute(
        """
        create or replace function public.refuse_publish() returns event_trigger language plpgsql as $$
        begin
            if current_query() like '%marts_build%' then
                raise exception 'publication refused by the test';
            end if;
        end $$
        """
    )
    clean.execute("drop event trigger if exists refuse_publish")
    clean.execute(
        "create event trigger refuse_publish on ddl_command_start when tag in ('ALTER SCHEMA') "
        "execute function public.refuse_publish()"
    )
    try:
        result = publish()
    finally:
        clean.execute("drop event trigger refuse_publish")
        clean.execute("drop function public.refuse_publish()")

    assert result.returncode != 0
    assert psycopg.errors.RaiseException.__name__ in result.stderr
    assert markers(clean) == {"marts": "published", "marts_old": "two builds ago", "marts_build": "new build"}
