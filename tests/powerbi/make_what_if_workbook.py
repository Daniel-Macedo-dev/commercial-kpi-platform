"""Writes powerbi/what_if_targets.xlsx, the sample of the what-if targets. The same bytes on every run.

    python tests/powerbi/make_what_if_workbook.py

The amounts are official 2026 targets of the simulated data raised by round amounts; an empty cell is no target.
"""

import io
import zipfile
from datetime import datetime
from pathlib import Path

from openpyxl import Workbook

WORKBOOK = Path(__file__).resolve().parents[2] / "powerbi" / "what_if_targets.xlsx"
MONTHS = [f"2026-{month:02d}" for month in range(1, 13)]
FIXED_TIME = datetime(2026, 1, 1)

# rep, product line, {month number: amount}
ROWS = [
    ("R01", "MEDICAL_DEVICES", {1: 12130, 2: 12130, 3: 12130, 4: 12130, 5: 12130, 6: 12130, 7: 11573.5, 8: 11573.5}),
    ("R01", "HOSPITAL_SOLUTIONS", {3: 13205, 4: 13205, 9: 12569.75, 10: 12569.75}),
    ("R02", "MEDICAL_DEVICES", {1: 12025, 2: 12025, 3: 12025, 4: 12025, 11: 11473.75, 12: 11473.75}),
    ("R16", "MEDICAL_DEVICES", {3: 2500, 4: 2500, 5: 2500}),
    ("R16", "HOSPITAL_SOLUTIONS", {3: 1600, 4: 1600}),
]


def build() -> Workbook:
    book = Workbook()
    sheet = book.active
    sheet.title = "WhatIf"
    sheet.append(["sales_rep_code", "product_line_code", *MONTHS])
    for rep, line, amounts in ROWS:
        sheet.append([rep, line, *(amounts.get(month) for month in range(1, 13))])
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
