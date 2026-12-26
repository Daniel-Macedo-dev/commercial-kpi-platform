"""The right answers, computed from the world in memory and never from the files."""

import json
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path

from simulator.erp_files import money, week_delivery
from simulator.targets_file import targets_delivery
from simulator.world import FIRST_SALES_DAY, World, local_date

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

    for invoice in world.invoices:
        if week_delivery(invoice.invoice_date) > world.as_of:
            continue
        month = _month(invoice.invoice_date)
        months[month].invoices += 1
        for line in invoice.lines:
            record = total(month, invoice.sales_rep_code, world.product_lines[line.product_code])
            record.gross += line.gross_amount
            record.discounts += line.discount_amount
            record.taxes += line.tax_amount
            record.units += line.units
            months[month].invoiced += line.gross_amount - line.discount_amount

    for year, targets in world.targets.items():
        if targets_delivery(year) > world.as_of:
            continue
        for month in (f"{year}-{number:02d}" for number in range(1, 13)):
            if month in months:
                for (rep, line), amount in targets.items():
                    total(month, rep, line).target = amount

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
        "quarantined": [],
        "planted": [],
    }


def write_truth(truth: dict, out: Path) -> None:
    folder = out / "truth"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "truth.json").write_bytes((json.dumps(truth, ensure_ascii=False, indent=1) + "\n").encode("utf-8"))
