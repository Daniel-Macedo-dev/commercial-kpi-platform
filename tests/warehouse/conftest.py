"""A database without any delivery or published table for each test or module, emptied again after it."""

import os

import pytest

from pipeline import db
from tests.conftest import DEVELOPMENT_PORT


def drop_schemas(connection):
    for schema in ("marts", "marts_old", "marts_build", "raw", "ops"):
        connection.execute(f"drop schema if exists {schema} cascade")


@pytest.fixture
def warehouse_db(db_connection):
    drop_schemas(db_connection)
    yield db_connection
    drop_schemas(db_connection)


@pytest.fixture(scope="module")
def module_warehouse_db(request):
    """The same for all tests of a module that has the db marker. The module uses no other database fixture."""
    if request.node.get_closest_marker("db") is None:
        pytest.fail(f"{request.node.name} uses module_warehouse_db but has no db marker", pytrace=False)
    port = os.environ.get("KPI_DB_PORT")
    if not port:
        pytest.skip("KPI_DB_PORT is not set: database tests need a throwaway PostgreSQL")
    if int(port) == DEVELOPMENT_PORT:
        pytest.fail(f"KPI_DB_PORT is {DEVELOPMENT_PORT}, the development database: use a throwaway one", pytrace=False)
    with db.connect(autocommit=True) as connection:
        drop_schemas(connection)
        yield connection
        drop_schemas(connection)
