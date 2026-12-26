"""Build and test the warehouse with dbt, then publish it: ``python -m pipeline.build``.

A build or test that fails publishes nothing.
"""

import argparse
import subprocess
import sys
from pathlib import Path

from pipeline import publish

WAREHOUSE = Path(__file__).resolve().parents[1] / "warehouse"


def run_dbt_build(project_dir):
    """Run ``dbt build`` on the project, which holds its own ``profiles.yml``; return dbt's exit code."""
    command = [sys.executable, "-m", "dbt.cli.main", "build"]
    command += ["--project-dir", str(project_dir), "--profiles-dir", str(project_dir)]
    return subprocess.call(command)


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
