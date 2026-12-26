"""Build and test the warehouse with dbt, then publish it: ``python -m pipeline.build``.

A build or test that fails publishes nothing.
"""

import argparse
import os
import subprocess
import sys
from pathlib import Path

from pipeline import db, publish

WAREHOUSE = Path(__file__).resolve().parents[1] / "warehouse"

# Settings that would weaken the build: excluding or restricting resource types can leave every test out, and an empty
# run builds tables without rows. dbt treats an empty value as unset, and because the variable is present, the .env file
# that dbt loads by itself cannot fill it in.
NEUTRALISED_SETTINGS = (
    "DBT_EXCLUDE_RESOURCE_TYPES",
    "DBT_ENGINE_EXCLUDE_RESOURCE_TYPES",
    "DBT_RESOURCE_TYPES",
    "DBT_ENGINE_RESOURCE_TYPES",
    "DBT_EMPTY",
    "DBT_ENGINE_EMPTY",
)


def dbt_environment():
    """The environment of dbt: the database that publication uses, and none of the settings above."""
    return {**os.environ, **db.environment(), **dict.fromkeys(NEUTRALISED_SETTINGS, "")}


def run_dbt_build(project_dir):
    """Run ``dbt build`` on the project, which holds its own ``profiles.yml``; return dbt's exit code."""
    command = [sys.executable, "-m", "dbt.cli.main", "build"]
    command += ["--project-dir", str(project_dir), "--profiles-dir", str(project_dir)]
    return subprocess.call(command, env=dbt_environment())


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m pipeline.build", description=__doc__.splitlines()[0])
    parser.add_argument("--project-dir", type=Path, default=WAREHOUSE, help="dbt project to build")
    arguments = parser.parse_args(argv)

    if run_dbt_build(arguments.project_dir) != 0:
        print("dbt build failed: nothing was published.", file=sys.stderr)
        return 1
    return publish.main()


if __name__ == "__main__":
    sys.exit(main())
