"""The page data of the worked example. ``python -m tests.public_page.sample <dir>`` renders it."""

import struct
import sys
import zlib
from datetime import date
from decimal import Decimal
from pathlib import Path

from public_page.data import FaultRow, PageData, ReasonRow
from public_page.render import render


def sample_data() -> PageData:
    figures = {
        "net_sales": Decimal("2656.80"),
        "target": Decimal("2100.00"),
        "achievement": Decimal("1918.80") / Decimal("2100.00"),
        "net_sales_without_target": Decimal("738.00"),
        "crm_won_amount": Decimal("4575.00"),
        "invoiced_amount": Decimal("3530.00"),
        "crm_minus_erp": Decimal("1045.00"),
        "explained_difference": Decimal("1025.00"),
        "unexplained_difference": Decimal("20.00"),
    }
    reasons = [
        ReasonRow("TIMING", Decimal("600.00")),
        ReasonRow("INVOICE_CANCELLED", Decimal("300.00")),
        ReasonRow("PARTIAL_INVOICE", Decimal("225.00")),
        ReasonRow("NOT_INVOICED", Decimal("400.00")),
        ReasonRow("NO_DEAL", Decimal("-500.00")),
        ReasonRow("AMOUNT_DIFFERS", Decimal("20.00")),
    ]
    # Made up to show every result the page can have.
    faults = [
        FaultRow("F1", 1, 1, 1, "found"),
        FaultRow("F2", 1, 2, 2, "found"),
        FaultRow("F3", 1, 1, 1, "found"),
        FaultRow("F4", 0, 0, 0, "not_planted"),
        FaultRow("F5", 4, 3, 3, "found"),
        FaultRow("F6", 2, 1, 1, "found"),
        FaultRow("F7", 1, 1, 1, "found"),
        FaultRow("F9", 3, 2, 2, "found"),
        FaultRow("F10", 3, 0, 0, "same_numbers"),
        FaultRow("F11", 1, 0, 0, "same_numbers"),
        FaultRow("F12", 5, 6, 5, "not_found"),
        FaultRow("F13", 2, 1, 1, "found"),
        FaultRow("F14", 1, 0, 0, "different_numbers"),
    ]
    return PageData(date(2026, 4, 27), date(2026, 3, 1), figures, reasons, faults)


def _png(width: int, height: int) -> bytes:
    """A grey picture of this size."""

    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    header = struct.pack(">IIBBBBB", width, height, 8, 0, 0, 0, 0)
    pixels = zlib.compress((b"\x00" + b"\xc0" * width) * height)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", pixels) + chunk(b"IEND", b"")


def download_files(folder: Path) -> tuple[Path, Path, Path]:
    """Small stand-ins for the report, the Power BI folder and the catalogue; the pictures are wider than a phone."""
    report = folder / "commercial-kpi-report_2026-04-27.xlsx"
    report.write_bytes(b"x" * 2048)
    power_bi = folder / "power-bi"
    power_bi.mkdir()
    (power_bi / "commercial-kpi.pbix").write_bytes(b"x" * (3 * 512 * 1024))
    (power_bi / "as_of.txt").write_text("2026-03-30\n", encoding="utf-8")
    for number in (1, 2, 3):
        (power_bi / f"page-{number}.png").write_bytes(_png(1280, 720))
    catalogue = folder / "static_index.html"
    catalogue.write_text("<!doctype html><title>Catalogue</title>", encoding="utf-8")
    return report, power_bi, catalogue


if __name__ == "__main__":
    render(sample_data(), Path(sys.argv[1]))
