"""Shared fixtures. Database tests only ever run against a throwaway PostgreSQL."""

import os
from datetime import date

import pytest

DEVELOPMENT_PORT = 36432
WORKED_EXAMPLE_AS_OF = date(2026, 4, 27)


def require_test_database(request, fixture):
    """Skip without a test database; fail for a test without the db marker or on the development database."""
    # CI selects the database tests with -m db: without the marker a test would never run there.
    if request.node.get_closest_marker("db") is None:
        pytest.fail(f"{request.node.name} uses {fixture} but has no db marker", pytrace=False)
    port = os.environ.get("KPI_DB_PORT")
    if not port:
        pytest.skip("KPI_DB_PORT is not set: database tests need a throwaway PostgreSQL")
    if int(port) == DEVELOPMENT_PORT:
        pytest.fail(f"KPI_DB_PORT is {DEVELOPMENT_PORT}, the development database: use a throwaway one", pytrace=False)


@pytest.fixture
def db_connection(request):
    """An autocommit connection to the test database named by the ``KPI_DB_*`` variables."""
    require_test_database(request, "db_connection")

    from pipeline import db

    with db.connect(autocommit=True) as connection:
        yield connection


@pytest.fixture(scope="module")
def worked_example_marts(request, tmp_path_factory):
    """The worked example, built and published with ``as_of`` 2026-04-27, for all tests of a module.

    Yields an autocommit connection. A test that builds again has to leave the build of that date behind.
    """
    require_test_database(request, "worked_example_marts")

    # Imported here: these modules import this one.
    from pipeline import db
    from pipeline.files import finish_run
    from tests.warehouse.conftest import drop_schemas
    from tests.warehouse.helpers import build_as_of, load_worked_example
    from tests.worked_example_files import write_landing

    landing = write_landing(tmp_path_factory.mktemp("example") / "landing")
    with db.connect(autocommit=True) as connection:
        drop_schemas(connection)
        load_worked_example(connection, landing, WORKED_EXAMPLE_AS_OF)
        build_as_of(WORKED_EXAMPLE_AS_OF)
        [run_id] = connection.execute("select run_id from ops.run where status = 'running'").fetchone()
        finish_run(connection, run_id, "published")
        yield connection
        drop_schemas(connection)


@pytest.hookimpl(trylast=True)
def pytest_sessionfinish(session):
    """With ``KPI_FAIL_ON_SKIP=1`` (set in CI) a skipped test makes the run fail."""
    reporter = session.config.pluginmanager.get_plugin("terminalreporter")
    if os.environ.get("KPI_FAIL_ON_SKIP") != "1" or reporter is None:
        return
    skipped = len(reporter.stats.get("skipped", []))
    if skipped and session.exitstatus == pytest.ExitCode.OK:
        reporter.write_line(f"KPI_FAIL_ON_SKIP: {skipped} skipped, failing the run", red=True)
        session.exitstatus = pytest.ExitCode.TESTS_FAILED
