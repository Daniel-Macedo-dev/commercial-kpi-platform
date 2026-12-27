"""Writes powerbi/what_if_targets.xlsx, the sample of the what-if targets. The same bytes on every run.

    python tests/powerbi/make_what_if_workbook.py

The amounts are every official 2026 target of the simulated data raised by the same percentage. A rep and product line
without a target keeps its 12 cells empty, which shows that an empty cell is allowed.
"""

import io
import sys
import zipfile
from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

from openpyxl import Workbook

REPOSITORY = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPOSITORY))  # run as a script, only this folder is on the path

from simulator.build import build_world, parse_faults  # noqa: E402
from simulator.targets_file import target_cells, target_versions  # noqa: E402

WORKBOOK = REPOSITORY / "powerbi" / "what_if_targets.xlsx"
YEAR = 2026
MONTHS = [f"{YEAR}-{month:02d}" for month in range(1, 13)]
FIXED_TIME = datetime(2026, 1, 1)
# The simulated data of the README commands: the defaults of `python -m simulator`, with `--faults all`.
SEED = 42
AS_OF = date(2026, 12, 21)
FAULTS = "all"
RAISE = Decimal("1.10")  # every target 10% higher


def official_targets() -> dict[tuple[str, str], list[Decimal | None]]:
    """The 12 months of each rep and product line in the latest version of the year's target workbook."""
    world = build_world(SEED, AS_OF, parse_faults(FAULTS))
    latest = max(version for version, _ in target_versions(world, YEAR))
    return target_cells(world, YEAR, latest)


def raised(amount: Decimal | None) -> float | None:
    # A float, which is what a cell of the saved workbook gives back.
    return None if amount is None else float((amount * RAISE).quantize(Decimal("0.01"), ROUND_HALF_UP))


def build() -> Workbook:
    book = Workbook()
    sheet = book.active
    sheet.title = "WhatIf"
    sheet.append(["sales_rep_code", "product_line_code", *MONTHS])
    for (rep, line), months in official_targets().items():
        sheet.append([rep, line, *map(raised, months)])
    sheet.column_dimensions["A"].width = 16
    sheet.column_dimensions["B"].width = 22
    book.properties.creator = "commercial-kpi"
    book.properties.created = book.properties.modified = FIXED_TIME
    return book


def content() -> bytes:
    """The workbook with fixed dates: openpyxl stamps the time of saving on the parts and on the properties."""
    saved = io.BytesIO()
    build().save(saved)
    fixed = io.BytesIO()
    with zipfile.ZipFile(saved) as source, zipfile.ZipFile(fixed, "w") as target:
        for name in source.namelist():
            data = source.read(name)
            if name == "docProps/core.xml":
                before, rest = data.split(b"<dcterms:modified", 1)
                opening, rest = rest.split(b">", 1)
                _, after = rest.split(b"<", 1)
                stamp = FIXED_TIME.strftime("%Y-%m-%dT%H:%M:%SZ").encode()
                data = before + b"<dcterms:modified" + opening + b">" + stamp + b"<" + after
            entry = zipfile.ZipInfo(name, FIXED_TIME.timetuple()[:6])
            entry.compress_type = zipfile.ZIP_DEFLATED
            entry.create_system = 0
            target.writestr(entry, data)
    return fixed.getvalue()


if __name__ == "__main__":
    WORKBOOK.write_bytes(content())
    print(f"wrote {WORKBOOK.name}")
