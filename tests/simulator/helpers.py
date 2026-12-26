"""Run the simulator and read what it wrote, without using its code to read or add up."""

import csv
import hashlib
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def run_command(folder, *arguments, **environment):
    """Run `python -m simulator` in its own process, from `folder`."""
    subprocess.run(
        [sys.executable, "-m", "simulator", *arguments],
        cwd=folder,
        env={**os.environ, "PYTHONPATH": str(ROOT), **environment},
        check=True,
    )


def hashes(folder):
    return {
        path.relative_to(folder).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(folder.rglob("*"))
        if path.is_file()
    }


def read_csv(path):
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle, delimiter=";"))


def invoice_rows(landing):
    return [row for path in sorted(landing.glob("erp/*/invoice_lines_*.csv")) for row in read_csv(path)]


def product_lines():
    with (ROOT / "warehouse" / "seeds" / "products.csv").open(encoding="utf-8", newline="") as handle:
        return {row["product_code"]: row["product_line_code"] for row in csv.DictReader(handle)}
