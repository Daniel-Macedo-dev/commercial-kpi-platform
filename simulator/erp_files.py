"""The weekly ERP files: first a list of planned files, then the bytes."""

import csv
import io
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

from simulator.world import World

# The Monday of ISO week 2025-W01.
FIRST_ERP_WEEK = date(2024, 12, 30)

HEADERS = {
    "erp_invoice_lines": (
        "invoice_number",
        "line_number",
        "invoice_date",
        "sales_rep_code",
        "customer_tax_id",
        "product_code",
        "units",
        "unit_price",
        "gross_amount",
        "discount_amount",
        "tax_amount",
        "deal_ref",
    ),
    "erp_cancellations": ("invoice_number", "cancelled_on"),
    "erp_returns": (
        "return_number",
        "line_number",
        "posted_on",
        "invoice_number",
        "invoice_line_number",
        "sales_rep_code",
        "product_code",
        "units",
        "gross_amount",
        "discount_amount",
        "tax_amount",
    ),
}


@dataclass
class PlannedFile:
    """One file to deliver, with its rows as text."""

    contract: str
    period: str
    version: int
    delivered_on: date
    encoding: str
    header: tuple[str, ...]
    rows: list[tuple[str, ...]]


def money(amount: Decimal) -> str:
    return f"{amount:.2f}"


def monday_of(day: date) -> date:
    return day - timedelta(days=day.weekday())


def week_delivery(day: date) -> date:
    """The week of `day` is delivered on the next Monday."""
    return monday_of(day) + timedelta(days=7)


def plan_erp_files(world: World) -> list[PlannedFile]:
    lines: dict[date, list[tuple[str, ...]]] = defaultdict(list)
    for invoice in world.invoices:
        for line in invoice.lines:
            lines[monday_of(invoice.invoice_date)].append(
                (
                    invoice.invoice_number,
                    str(line.line_number),
                    invoice.invoice_date.isoformat(),
                    invoice.sales_rep_code,
                    invoice.customer_tax_id,
                    line.product_code,
                    str(line.units),
                    money(line.unit_price),
                    money(line.gross_amount),
                    money(line.discount_amount),
                    money(line.tax_amount),
                    invoice.opportunity_id,
                )
            )

    planned = []
    monday = FIRST_ERP_WEEK
    while week_delivery(monday) <= world.as_of:
        year, week, _ = monday.isocalendar()
        for contract, header in HEADERS.items():
            rows = lines[monday] if contract == "erp_invoice_lines" else []
            planned.append(
                PlannedFile(contract, f"{year}-W{week:02d}", 1, week_delivery(monday), "utf-8", header, rows)
            )
        monday += timedelta(days=7)
    return planned


def write_erp_files(files: list[PlannedFile], landing: Path) -> None:
    for file in files:
        folder = landing / "erp" / file.delivered_on.isoformat()
        folder.mkdir(parents=True, exist_ok=True)
        text = io.StringIO()
        writer = csv.writer(text, delimiter=";", lineterminator="\n")
        writer.writerow(file.header)
        writer.writerows(file.rows)
        name = f"{file.contract.removeprefix('erp_')}_{file.period}_v{file.version}.csv"
        (folder / name).write_bytes(text.getvalue().encode(file.encoding))
