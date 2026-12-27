"""A database without any delivery or published table for each test, emptied again after it."""

import pytest


def drop_schemas(connection):
    for schema in ("marts", "marts_old", "marts_build", "raw", "ops"):
        connection.execute(f"drop schema if exists {schema} cascade")


@pytest.fixture
def warehouse_db(db_connection):
    drop_schemas(db_connection)
    yield db_connection
    drop_schemas(db_connection)
