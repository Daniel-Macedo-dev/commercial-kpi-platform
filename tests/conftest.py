"""Shared fixtures. Database tests only ever run against a throwaway PostgreSQL."""

import os

import pytest

DEVELOPMENT_PORT = 36432


@pytest.fixture
def db_connection(request):
    """An autocommit connection to the test database named by the ``KPI_DB_*`` variables."""
    # CI selects the database tests with -m db: without the marker a test would never run there.
    if request.node.get_closest_marker("db") is None:
        pytest.fail(f"{request.node.name} uses db_connection but has no db marker", pytrace=False)
    port = os.environ.get("KPI_DB_PORT")
    if not port:
        pytest.skip("KPI_DB_PORT is not set: database tests need a throwaway PostgreSQL")
    if int(port) == DEVELOPMENT_PORT:
        pytest.fail(f"KPI_DB_PORT is {DEVELOPMENT_PORT}, the development database: use a throwaway one", pytrace=False)

    from pipeline import db

    with db.connect(autocommit=True) as connection:
        yield connection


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
