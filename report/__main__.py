"""Write the weekly Excel report from the published tables: ``python -m report --output <folder>``."""

import argparse
import sys
from pathlib import Path

from pipeline import db
from report.collect import read_report
from report.workbook import write_workbook


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m report", description=__doc__.splitlines()[0])
    parser.add_argument("--output", type=Path, required=True, help="folder for the file")
    arguments = parser.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")
    with db.connect() as connection:
        data = read_report(connection)
    print(write_workbook(data, arguments.output))


if __name__ == "__main__":
    main()
