"""The yearly target workbooks: first a list of planned files, then the bytes."""

import io
import re
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from zipfile import ZIP_STORED, ZipFile, ZipInfo

from openpyxl import Workbook

from simulator.erp_files import PlannedFile, money
from simulator.world import CENT, World

SHEET = "Targets"
# A revised workbook keeps this share of the targets of July to December.
REVISED_SHARE = Decimal("0.95")
# openpyxl writes the current time into a workbook. These replace it.
ENTRY_DATE = (2000, 1, 1, 0, 0, 0)
PROPERTY_DATE = b"2000-01-01T00:00:00Z"


def targets_delivery(year: int) -> date:
    """The last Monday of December of the year before."""
    last_day = date(year - 1, 12, 31)
    return last_day - timedelta(days=last_day.weekday())


def revision_delivery(year: int) -> date:
    """The first Monday of July of the year itself."""
    first_day = date(year, 7, 1)
    return first_day + timedelta(days=-first_day.weekday() % 7)


def target_versions(world: World, year: int) -> list[tuple[int, date]]:
    """The versions of one workbook that are delivered by `as_of`, with their dates."""
    versions = [(1, targets_delivery(year))]
    if world.changes.revised_targets:
        versions.append((2, revision_delivery(year)))
    return [(version, delivered_on) for version, delivered_on in versions if delivered_on <= world.as_of]


def target_cells(world: World, year: int, version: int) -> dict[tuple[str, str], list[Decimal | None]]:
    """The 12 months of each rep and product line, as one version of the workbook has them."""
    cells = {}
    for key, amount in world.targets[year].items():
        months = [None if key == world.changes.untargeted else amount] * 12
        if version > 1 and key != world.changes.untargeted:
            months[6:] = [(amount * REVISED_SHARE).quantize(CENT, ROUND_HALF_UP)] * 6
        cells[key] = months
    return cells


def plan_target_files(world: World) -> list[PlannedFile]:
    planned = []
    for year in sorted(world.targets):
        header = ("sales_rep_code", "product_line_code", *(f"{year}-{month:02d}" for month in range(1, 13)))
        for version, delivered_on in target_versions(world, year):
            rows = [
                (rep, line, *("" if amount is None else money(amount) for amount in months))
                for (rep, line), months in target_cells(world, year, version).items()
            ]
            planned.append(PlannedFile("targets", str(year), version, delivered_on, "utf-8", header, rows))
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


def render_target_file(file: PlannedFile) -> tuple[str, bytes]:
    """The path of a workbook below `landing/`, and its bytes."""
    name = f"targets_{file.period}_v{file.version}.xlsx"
    return f"targets/{file.delivered_on.isoformat()}/{name}", _workbook_bytes(file)


def write_target_files(files: list[PlannedFile], landing: Path) -> None:
    for file in files:
        name, content = render_target_file(file)
        (landing / name).parent.mkdir(parents=True, exist_ok=True)
        (landing / name).write_bytes(content)
