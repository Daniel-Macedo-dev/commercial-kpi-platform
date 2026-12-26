"""A clean ``raw`` and ``ops`` for each test, removed after it."""

import pytest

from pipeline.schema import apply_ddl


def drop_schemas(connection):
    connection.execute("drop schema if exists raw, ops cascade")


@pytest.fixture
def warehouse(db_connection):
    drop_schemas(db_connection)
    apply_ddl(db_connection)
    yield db_connection
    drop_schemas(db_connection)
