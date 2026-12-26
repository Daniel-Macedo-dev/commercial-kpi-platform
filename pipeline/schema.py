"""Create the ``raw`` and ``ops`` schemas from the SQL files of ``warehouse/ddl``."""

from pathlib import Path

DDL = Path(__file__).resolve().parents[1] / "warehouse" / "ddl"


def apply_ddl(connection):
    """Run the files in name order, all or none. On a database that has the tables, nothing changes."""
    with connection.transaction():
        # Two runs that start together would both try to create the same schema.
        connection.execute("select pg_advisory_xact_lock(hashtextextended('warehouse/ddl', 0))")
        for path in sorted(DDL.glob("*.sql")):
            connection.execute(path.read_text(encoding="utf-8"))
