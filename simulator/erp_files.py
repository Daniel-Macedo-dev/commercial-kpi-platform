"""The weekly ERP files: first a list of planned files, then the bytes."""

import csv
import io
from collections import defaultdict
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

from simulator.world import Invoice, InvoiceLine, World

# The Monday of ISO week 2025-W01.
FIRST_ERP_WEEK = date(2024, 12, 30)
LATE_BY = timedelta(days=7)
RESENT_AFTER = timedelta(days=28)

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


def _old_money(amount: Decimal) -> str:
    """`R$ 1.234,56`, with a non-breaking space."""
    return "R$\xa0" + f"{amount:,.2f}".translate(str.maketrans(",.", ".,"))


def monday_of(day: date) -> date:
    return day - timedelta(days=day.weekday())


def week_name(day: date) -> str:
    year, week, _ = day.isocalendar()
    return f"{year}-W{week:02d}"


def week_delivery(day: date) -> date:
    """The week of `day` is delivered on the next Monday."""
    return monday_of(day) + timedelta(days=7)


def invoice_file_delivery(world: World, day: date) -> date:
    late = monday_of(day) in world.changes.late_weeks
    return week_delivery(day) + (LATE_BY if late else timedelta(0))


def is_resent(world: World, day: date) -> bool:
    """Whether the second version of the week of `day` is delivered by `as_of`."""
    return monday_of(day) in world.changes.resent_weeks and week_delivery(day) + RESENT_AFTER <= world.as_of


def delivered_lines(world: World) -> Iterator[tuple[Invoice, InvoiceLine, bool]]:
    """Every invoice line delivered by `as_of`, as its latest version has it, and whether it can be read."""
    for invoice in world.invoices:
        if invoice_file_delivery(world, invoice.invoice_date) > world.as_of:
            continue
        resent = is_resent(world, invoice.invoice_date)
        for line in invoice.lines:
            key = (invoice.invoice_number, line.line_number)
            if resent:
                line = world.changes.corrections.get(key, line)
            yield invoice, line, key not in world.changes.unreadable


def _invoice_rows(world: World, invoices: list[Invoice], monday: date, version: int) -> list[tuple[str, ...]]:
    old_format = monday in world.changes.old_format_weeks
    amount = _old_money if old_format else money
    rows = []
    for invoice in invoices:
        for line in invoice.lines:
            key = (invoice.invoice_number, line.line_number)
            if version > 1:
                line = world.changes.corrections.get(key, line)
            row = (
                invoice.invoice_number,
                str(line.line_number),
                invoice.invoice_date.isoformat(),
                invoice.sales_rep_code,
                invoice.customer_tax_id,
                line.product_code,
                str(line.units),
                amount(line.unit_price),
                "#REF!" if key in world.changes.unreadable else amount(line.gross_amount),
                amount(line.discount_amount),
                amount(line.tax_amount),
                invoice.opportunity_id,
            )
            rows.extend([row] * (2 if key in world.changes.duplicates else 1))
    return rows


def _invoice_file(world: World, invoices: list[Invoice], monday: date, version: int) -> PlannedFile:
    header = HEADERS["erp_invoice_lines"]
    rows = _invoice_rows(world, invoices, monday, version)
    if monday in world.changes.renamed_weeks:
        header = tuple("tax_value" if name == "tax_amount" else name for name in header)
    if monday in world.changes.widened_weeks:
        header = (*header, "cost_center")
        rows = [(*row, "CC01") for row in rows]
    delivered_on = invoice_file_delivery(world, monday) if version == 1 else week_delivery(monday) + RESENT_AFTER
    encoding = "cp1252" if monday in world.changes.old_format_weeks else "utf-8"
    return PlannedFile("erp_invoice_lines", week_name(monday), version, delivered_on, encoding, header, rows)


def _event_rows(world: World) -> dict[tuple[str, date], list[tuple[str, ...]]]:
    """Rows of the cancellation and return files, by contract and week."""
    rows: dict[tuple[str, date], list[tuple[str, ...]]] = defaultdict(list)
    for cancellation in world.changes.cancellations:
        rows["erp_cancellations", monday_of(cancellation.cancelled_on)].append(
            (cancellation.invoice_number, cancellation.cancelled_on.isoformat())
        )
    for returned in world.changes.returns:
        rows["erp_returns", monday_of(returned.posted_on)].append(
            (
                returned.return_number,
                str(returned.line_number),
                returned.posted_on.isoformat(),
                returned.invoice_number,
                str(returned.invoice_line_number),
                returned.sales_rep_code,
                returned.product_code,
                str(returned.units),
                money(returned.gross_amount),
                money(returned.discount_amount),
                money(returned.tax_amount),
            )
        )
    return rows


def plan_erp_files(world: World) -> list[PlannedFile]:
    invoices: dict[date, list[Invoice]] = defaultdict(list)
    for invoice in world.invoices:
        invoices[monday_of(invoice.invoice_date)].append(invoice)
    events = _event_rows(world)

    planned = []
    monday = FIRST_ERP_WEEK
    while week_delivery(monday) <= world.as_of:
        if invoice_file_delivery(world, monday) <= world.as_of:
            planned.append(_invoice_file(world, invoices[monday], monday, 1))
        if is_resent(world, monday):
            planned.append(_invoice_file(world, invoices[monday], monday, 2))
        for contract in ("erp_cancellations", "erp_returns"):
            rows = events.get((contract, monday), [])
            planned.append(
                PlannedFile(contract, week_name(monday), 1, week_delivery(monday), "utf-8", HEADERS[contract], rows)
            )
        monday += timedelta(days=7)
    return planned


def render_erp_file(file: PlannedFile) -> tuple[str, bytes]:
    """The path of a file below `landing/`, and its bytes."""
    text = io.StringIO()
    writer = csv.writer(text, delimiter=";", lineterminator="\n")
    writer.writerow(file.header)
    writer.writerows(file.rows)
    name = f"{file.contract.removeprefix('erp_')}_{file.period}_v{file.version}.csv"
    return f"erp/{file.delivered_on.isoformat()}/{name}", text.getvalue().encode(file.encoding)


def write_erp_files(files: list[PlannedFile], landing: Path) -> None:
    for file in files:
        name, content = render_erp_file(file)
        (landing / name).parent.mkdir(parents=True, exist_ok=True)
        (landing / name).write_bytes(content)
