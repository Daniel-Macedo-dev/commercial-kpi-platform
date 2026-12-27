"""Build and test the warehouse with dbt, then publish it: ``python -m pipeline.build``.

A build or test that fails publishes nothing.
"""

import argparse
import json
import os
import subprocess
import sys
from datetime import date
from pathlib import Path

import psycopg

from pipeline import db, publish
from pipeline.schema import apply_ddl

WAREHOUSE = Path(__file__).resolve().parents[1] / "warehouse"


def dbt_environment():
    """The environment of dbt: it names the database that publication uses."""
    return {**os.environ, **db.environment()}


def default_as_of(connection):
    """The date of the latest ERP delivery, or today in São Paulo when there is none."""
    return connection.execute(
        "select coalesce(max(received_on), (now() at time zone 'America/Sao_Paulo')::date) "
        "from ops.load_batch where starts_with(contract, 'erp_')"
    ).fetchone()[0]


def run_dbt_build(project_dir, as_of=None):
    """Run ``dbt build`` on the project, which holds its own ``profiles.yml``; return dbt's exit code.

    The project stops the build when it gets no ``as_of``.
    """
    command = [sys.executable, "-m", "dbt.cli.main", "build"]
    command += ["--project-dir", str(project_dir), "--profiles-dir", str(project_dir)]
    # The command line outranks the environment, the .env file and the user's dbt settings, any of which could
    # otherwise build empty tables or leave the tests out. An exclusion only counts as set when it has a value, and
    # "--resource-type all" alone still lets an excluded "test" type through; dbt build runs nothing for an exposure.
    command += ["--no-empty", "--resource-type", "all", "--exclude-resource-type", "exposure"]
    if as_of is not None:
        command += ["--vars", json.dumps({"as_of": as_of.isoformat()})]
    return subprocess.call(command, env=dbt_environment())


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m pipeline.build", description=__doc__.splitlines()[0])
    parser.add_argument("--project-dir", type=Path, default=WAREHOUSE, help="dbt project to build")
    parser.add_argument(
        "--as-of",
        type=date.fromisoformat,
        metavar="YYYY-MM-DD",
        help="use nothing received after this date; default: the latest ERP delivery, or today without any",
    )
    arguments = parser.parse_args(argv)

    try:
        with db.connect(autocommit=True) as connection:
            apply_ddl(connection)
            as_of = arguments.as_of or default_as_of(connection)
    except psycopg.Error as error:
        print(f"The database cannot be used: {error}\nNothing was built: nothing was published.", file=sys.stderr)
        return 1
    if run_dbt_build(arguments.project_dir, as_of) != 0:
        print("dbt build failed: nothing was published.", file=sys.stderr)
        return 1
    return publish.main()


if __name__ == "__main__":
    sys.exit(main())
