"""The yearly target workbooks: first a list of planned files, then the bytes."""

import io
import re
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from zipfile import ZIP_STORED, ZipFile, ZipInfo

from openpyxl import Workbook

from simulator.erp_files import PlannedFile, money
from simulator.world import World

SHEET = "Targets"
# openpyxl writes the current time into a workbook. These replace it.
ENTRY_DATE = (2000, 1, 1, 0, 0, 0)
PROPERTY_DATE = b"2000-01-01T00:00:00Z"


def targets_delivery(year: int) -> date:
    """The last Monday of December of the year before."""
    last_day = date(year - 1, 12, 31)
    return last_day - timedelta(days=last_day.weekday())


def plan_target_files(world: World) -> list[PlannedFile]:
    planned = []
    for year, targets in sorted(world.targets.items()):
        if targets_delivery(year) > world.as_of:
            continue
        header = ("sales_rep_code", "product_line_code", *(f"{year}-{month:02d}" for month in range(1, 13)))
        rows = [(rep, line, *([money(amount)] * 12)) for (rep, line), amount in targets.items()]
        planned.append(PlannedFile("targets", str(year), 1, targets_delivery(year), "utf-8", header, rows))
    return planned


def _without_clock(content: bytes) -> bytes:
    """Rewrite the zip of a workbook so that equal cells give equal bytes on every platform."""
    result = io.BytesIO()
    # Entries are stored uncompressed: compressed bytes depend on the zlib build.
    with ZipFile(io.BytesIO(content)) as source, ZipFile(result, "w", ZIP_STORED) as target:
        for name in sorted(source.namelist()):
            data = source.read(name)
            if name == "docProps/core.xml":
                data, found = re.subn(
                    rb"(<dcterms:(?:created|modified)\b[^>]*>)[^<]*", rb"\g<1>" + PROPERTY_DATE, data
                )
                if found != 2:
                    raise RuntimeError("the workbook properties do not have both dates")
            entry = ZipInfo(name, date_time=ENTRY_DATE)
            entry.create_system = 0
            entry.external_attr = 0o600 << 16
            target.writestr(entry, data)
    return result.getvalue()


def _workbook_bytes(file: PlannedFile) -> bytes:
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = SHEET
    sheet.append(file.header)
    for rep, line, *amounts in file.rows:
        sheet.append([rep, line, *(Decimal(amount) if amount else None for amount in amounts)])
    buffer = io.BytesIO()
    workbook.save(buffer)
    return _without_clock(buffer.getvalue())


def write_target_files(files: list[PlannedFile], landing: Path) -> None:
    for file in files:
        folder = landing / "targets" / file.delivered_on.isoformat()
        folder.mkdir(parents=True, exist_ok=True)
        (folder / f"targets_{file.period}_v{file.version}.xlsx").write_bytes(_workbook_bytes(file))
