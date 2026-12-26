"""The right answers, computed from the world in memory and never from the files."""

import json
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path

from simulator.erp_files import delivered_lines, money, week_delivery, week_name
from simulator.targets_file import target_cells, target_versions
from simulator.world import FIRST_SALES_DAY, Planted, World, local_date

ZERO = Decimal("0.00")


@dataclass
class _Total:
    """One month, rep and product line."""

    gross: Decimal = ZERO
    discounts: Decimal = ZERO
    taxes: Decimal = ZERO
    returns: Decimal = ZERO
    units: int = 0
    target: Decimal | None = None


@dataclass
class _Month:
    invoiced: Decimal = ZERO
    invoices: int = 0
    crm_won: Decimal = ZERO
    won: int = 0
    lost: int = 0


def _month(day: date) -> str:
    return f"{day:%Y-%m}"


def _months_up_to(as_of: date) -> list[str]:
    first, last = FIRST_SALES_DAY.year * 12, as_of.year * 12 + as_of.month - 1
    return [f"{number // 12}-{number % 12 + 1:02d}" for number in range(first, last + 1)]


def build_truth(world: World, faults: tuple[str, ...] = ()) -> dict:
    months = {month: _Month() for month in _months_up_to(world.as_of)}
    totals: dict[tuple[str, str, str], _Total] = {}

    def total(month: str, rep: str, line: str) -> _Total:
        return totals.setdefault((month, rep, line), _Total())

    cancelled = {
        c.invoice_number for c in world.changes.cancellations if week_delivery(c.cancelled_on) <= world.as_of
    }
    valid_invoices: dict[str, str] = {}
    quarantined = []
    for invoice, line, readable in delivered_lines(world):
        month = _month(invoice.invoice_date)
        product_line = world.product_lines[line.product_code]
        if readable:
            # A cancelled invoice adds nothing, but its combination still has an invoice line.
            record = total(month, invoice.sales_rep_code, product_line)
        if invoice.invoice_number in cancelled:
            continue
        if not readable:
            quarantined.append(
                {
                    "contract": "erp_invoice_lines",
                    "period": week_name(invoice.invoice_date),
                    "month": month,
                    "invoice_number": invoice.invoice_number,
                    "line_number": line.line_number,
                    "sales_rep_code": invoice.sales_rep_code,
                    "product_line_code": product_line,
                    "gross_sales": money(line.gross_amount),
                    "discounts": money(line.discount_amount),
                    "taxes": money(line.tax_amount),
                    "units": line.units,
                }
            )
            continue
        valid_invoices[invoice.invoice_number] = month
        record.gross += line.gross_amount
        record.discounts += line.discount_amount
        record.taxes += line.tax_amount
        record.units += line.units
        months[month].invoiced += line.gross_amount - line.discount_amount
    for month in valid_invoices.values():
        months[month].invoices += 1

    for returned in world.changes.returns:
        if week_delivery(returned.posted_on) <= world.as_of:
            record = total(
                _month(returned.posted_on), returned.sales_rep_code, world.product_lines[returned.product_code]
            )
            record.returns += returned.gross_amount - returned.discount_amount - returned.tax_amount

    for year in world.targets:
        versions = target_versions(world, year)
        if not versions:
            continue
        for (rep, line), amounts in target_cells(world, year, versions[-1][0]).items():
            for number, amount in enumerate(amounts, start=1):
                if amount is not None and f"{year}-{number:02d}" in months:
                    total(f"{year}-{number:02d}", rep, line).target = amount

    for deal in world.deals:
        if deal.closed_at is None:
            continue
        figures = months[_month(local_date(deal.closed_at))]
        if deal.stage == "won":
            figures.won += 1
            figures.crm_won += sum((item.amount for item in deal.items), ZERO)
        else:
            figures.lost += 1

    return {
        "seed": world.seed,
        "as_of": world.as_of.isoformat(),
        "faults": list(faults),
        "totals": [
            {
                "month": month,
                "sales_rep_code": rep,
                "product_line_code": line,
                "gross_sales": money(t.gross),
                "discounts": money(t.discounts),
                "taxes": money(t.taxes),
                "returns": money(t.returns),
                "net_sales": money(t.gross - t.discounts - t.taxes - t.returns),
                "units": t.units,
                "target": None if t.target is None else money(t.target),
            }
            for (month, rep, line), t in sorted(totals.items())
        ],
        "months": [
            {
                "month": month,
                "invoiced_amount": money(figures.invoiced),
                "valid_invoices": figures.invoices,
                "crm_won_amount": money(figures.crm_won),
                "deals_won": figures.won,
                "deals_lost": figures.lost,
            }
            for month, figures in months.items()
        ],
        "quarantined": sorted(quarantined, key=lambda q: (q["period"], q["invoice_number"], q["line_number"])),
        "planted": _planted(world, faults),
    }


def _planted(world: World, faults: tuple[str, ...]) -> list[dict]:
    occurrences = list(world.changes.planted)
    if "F10" in faults:
        # A behaviour of the API: nothing is planted in the data and nothing is reported.
        occurrences.append(Planted("F10", {}))
    occurrences.sort(key=lambda o: (int(o.fault[1:]), [str(value) for value in o.keys.values()]))
    return [
        {
            "fault": o.fault,
            "keys": o.keys,
            "reports": sorted(o.reports, key=lambda report: [str(value) for value in report.values()]),
        }
        for o in occurrences
    ]


def write_truth(truth: dict, out: Path) -> None:
    folder = out / "truth"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "truth.json").write_bytes((json.dumps(truth, ensure_ascii=False, indent=1) + "\n").encode("utf-8"))
