"""Running again, after a good run or after one that was stopped, gives the same published tables."""

import contextlib
import os
import signal
import subprocess
import threading
import time

import pytest

from pipeline import db
from tests.end_to_end.helpers import ROOT, command, pipeline
from tests.end_to_end.worked import AS_OF, RAW, crm_server, marts, rows_of
from tests.warehouse.conftest import module_warehouse_db  # noqa: F401
from tests.worked_example_files import write_landing

pytestmark = pytest.mark.db


@pytest.fixture(scope="module")
def published(module_warehouse_db, tmp_path_factory):  # noqa: F811
    landing = write_landing(tmp_path_factory.mktemp("rerun") / "landing")
    with crm_server() as url:
        result = pipeline(landing, url, AS_OF)
        assert result.returncode == 0, result.stdout + result.stderr
        yield module_warehouse_db, landing, url


def test_a_second_run_changes_nothing(published):
    connection, landing, url = published
    before = rows_of(connection, "raw", RAW), marts(connection)

    result = pipeline(landing, url, AS_OF)

    assert result.returncode == 0, result.stdout + result.stderr
    assert (rows_of(connection, "raw", RAW), marts(connection)) == before


def kill_tree(process):
    """Stop the run and the dbt process that it may have started."""
    if os.name == "nt":
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(process.pid)], capture_output=True)
    else:
        os.killpg(process.pid, signal.SIGKILL)
    process.wait()


@contextlib.contextmanager
def stopped_at(connection, table, landing, url, output=subprocess.DEVNULL):
    """A run that waits for ``table``, which the test holds: the load for a raw table, the build for a seed."""
    with db.connect() as holder:
        holder.execute(f"lock table {table} in access exclusive mode")
        process = subprocess.Popen(
            command(landing, url, AS_OF),
            cwd=ROOT,
            stdout=output,
            stderr=subprocess.DEVNULL,
            start_new_session=os.name != "nt",
        )
        try:
            deadline = time.monotonic() + 90
            waiting = "select count(*) from pg_stat_activity where datname = current_database() "
            waiting += "and wait_event_type = 'Lock' and wait_event = 'relation'"
            while not connection.execute(waiting).fetchone()[0]:
                assert process.poll() is None and time.monotonic() < deadline
                time.sleep(0.2)
            yield process
        finally:
            with contextlib.suppress(ProcessLookupError):  # Nothing of it is left.
                kill_tree(process)
            holder.rollback()


def forget_an_invoice_file(connection):
    """Undo the load of one file, so that the next run loads it."""
    batch_id = connection.execute(
        "select min(batch_id) from ops.load_batch where contract = 'erp_invoice_lines' and rows_loaded > 0"
    ).fetchone()[0]
    for table in ("raw.erp_invoice_line", "ops.quarantine", "ops.load_batch"):
        connection.execute(f"delete from {table} where batch_id = %s", [batch_id])


@pytest.mark.parametrize("table", ["raw.erp_invoice_line", "reference.products"], ids=["load", "build"])
def test_after_a_killed_run_the_next_one_publishes_the_right_numbers(published, table):
    connection, landing, url = published
    before = marts(connection)
    if table.startswith("raw."):
        forget_an_invoice_file(connection)  # A file that is loaded already is not written again.

    with stopped_at(connection, table, landing, url):
        if table.startswith("raw."):
            query = "select query from pg_stat_activity where datname = current_database() and wait_event = 'relation'"
            assert connection.execute(query).fetchone()[0].startswith('insert into "raw"'), "not stopped in the load"
        second = pipeline(landing, url, AS_OF)
        assert second.returncode == 1, second.stdout + second.stderr
        assert "Another run is working" in second.stderr

    assert_next_run_publishes(connection, landing, url, before)


def test_dbt_ends_when_only_the_run_that_started_it_is_killed(published):
    connection, landing, url = published
    before = marts(connection)

    with stopped_at(connection, "reference.products", landing, url, output=subprocess.PIPE) as process:
        # dbt writes to the same pipe, so the pipe ends only when dbt is gone too.
        reader = threading.Thread(target=process.stdout.read, daemon=True)
        reader.start()
        process.kill()
        reader.join(timeout=20)
        assert not reader.is_alive(), "dbt is still running"

    assert_next_run_publishes(connection, landing, url, before)


def assert_next_run_publishes(connection, landing, url, before):
    # The server drops the lock of the killed process when it sees that the connection is gone.
    deadline = time.monotonic() + 60
    while connection.execute("select count(*) from pg_locks where locktype = 'advisory'").fetchone()[0]:
        assert time.monotonic() < deadline
        time.sleep(0.2)
    result = pipeline(landing, url, AS_OF)

    assert result.returncode == 0, result.stdout + result.stderr
    assert marts(connection) == before
    assert connection.execute("select count(*) from ops.run where status = 'running'").fetchone()[0] == 0
