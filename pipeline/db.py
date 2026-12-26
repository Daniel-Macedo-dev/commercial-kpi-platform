"""Connection to the warehouse database.

The defaults match ``compose.yaml`` and ``warehouse/profiles.yml``.
"""

import os

import psycopg

DEFAULTS = {
    "KPI_DB_HOST": "127.0.0.1",
    "KPI_DB_PORT": "36432",
    "KPI_DB_USER": "kpi",
    "KPI_DB_PASSWORD": "kpi_local",  # local throwaway password, see compose.yaml
    "KPI_DB_NAME": "kpi",
}


def environment():
    """The ``KPI_DB_*`` values in use: from the process environment, else the defaults. No ``.env`` file is read."""
    return {name: os.environ.get(name, default) for name, default in DEFAULTS.items()}


def parameters():
    values = environment()
    return {
        "host": values["KPI_DB_HOST"],
        "port": values["KPI_DB_PORT"],
        "user": values["KPI_DB_USER"],
        "password": values["KPI_DB_PASSWORD"],
        "dbname": values["KPI_DB_NAME"],
    }


def connect(**options):
    """A new psycopg connection; ``options`` go to ``psycopg.connect``."""
    return psycopg.connect(**parameters(), **options)
