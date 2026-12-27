"""Publish the last build: ``python -m pipeline.publish``.

``marts_build`` becomes ``marts`` and the schema published before is kept as ``marts_old``, all in one transaction,
so readers see either the previous tables or the new ones.
"""

import sys

from pipeline import db
from pipeline.files import finish_run


def schema_exists(connection, name):
    return connection.execute("select 1 from pg_namespace where nspname = %s", [name]).fetchone() is not None


def main(run_id=None):
    """Publish; with a ``run_id``, that run becomes ``published`` in the same transaction."""
    # The connection block commits when it ends normally and rolls everything back on an error.
    with db.connect() as connection:
        if not schema_exists(connection, "marts_build"):
            print("Nothing to publish: there is no marts_build schema.", file=sys.stderr)
            return 1
        connection.execute("drop schema if exists marts_old cascade")
        if schema_exists(connection, "marts"):
            connection.execute("alter schema marts rename to marts_old")
        connection.execute("alter schema marts_build rename to marts")
        if run_id is not None:
            finish_run(connection, run_id, "published")
    print("Published marts.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
