"""What happens in the fictitious company: people, prices, deals, invoices and targets.

This module knows nothing about files. All randomness comes from one named stream per subject, and only
`random()` is used, so the same seed gives the same history. Money is `Decimal`.
"""

import csv
import random
from calendar import monthrange
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time, timedelta
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from zoneinfo import ZoneInfo

from simulator.tax_id import draw_tax_id

SEEDS_DIR = Path(__file__).resolve().parents[1] / "warehouse" / "seeds"
SAO_PAULO = ZoneInfo("America/Sao_Paulo")
CENT = Decimal("0.01")

FIRST_DEAL_WEEK = date(2024, 11, 4)
FIRST_SALES_DAY = date(2025, 1, 1)
FIRST_TARGET_YEAR = 2025
MASTER_DATA_UPDATED_AT = datetime(2024, 11, 4, 12, tzinfo=UTC)

REGIONS = ("NORTH", "NORTHEAST", "MIDWEST", "SOUTHEAST", "SOUTH")
CHANNELS = ("HOSPITAL", "DISTRIBUTOR", "RETAIL", "ONLINE", "CLINIC")

REP_NAMES = (
    "Alice Santos", "Bruno Martins", "Carla Oliveira", "Diego Pereira", "Elena Costa",
    "Fabio Lima", "Gabriela Rocha", "Henrique Silva", "Isabela Ferreira", "João Mendes",
    "Karina Alves", "Lucas Nogueira", "Marina Teixeira", "Nelson Barbosa", "Olivia Cardoso",
    "Paulo Ramos", "Renata Moreira", "Sergio Farias", "Tatiana Campos", "Ulisses Moraes",
    "Vanessa Duarte", "Wagner Pinto", "Ximena Torres", "Yuri Azevedo", "Zelia Monteiro",
)

# Invented words. With 16 words and 5 kinds, the 80 account names are all different.
COMPANY_WORDS = (
    "Drazumel", "Quembrik", "Travunda", "Plimsora", "Voxandel", "Krethmoor", "Brumvaleo", "Ysolquin",
    "Drastelle", "Fennaquor", "Glimmorax", "Hovendrel", "Jaskorvi", "Myrtovane", "Obrelisk", "Snevatia",
)
COMPANY_KINDS = ("Clinic", "Hospital", "Pharmacy", "Medical Supplies", "Care Group")
ACCOUNT_COUNT = 80

BUSINESS_OPENING = time(9)
BUSINESS_MINUTES = 9 * 60
DISCOUNT_PERCENTS = (0, 0, 5, 10, 15)
WIN_PROBABILITY = 0.6
TAX_RATE = Decimal("0.18")


@dataclass(frozen=True)
class Account:
    account_id: str
    name: str
    tax_id: str | None
    sales_rep_code: str
    updated_at: datetime


@dataclass(frozen=True)
class SalesRep:
    sales_rep_code: str
    name: str
    region_code: str
    channel_code: str
    updated_at: datetime


@dataclass(frozen=True)
class TerritoryAssignment:
    account_id: str
    region_code: str
    valid_from: date
    updated_at: datetime


@dataclass(frozen=True)
class DealItem:
    product_code: str
    units: int
    unit_price: Decimal
    gross_amount: Decimal
    discount_amount: Decimal

    @property
    def amount(self) -> Decimal:
        return self.gross_amount - self.discount_amount


@dataclass(frozen=True)
class Deal:
    opportunity_id: str
    account_id: str
    sales_rep_code: str
    stage: str
    created_at: datetime
    closed_at: datetime | None
    updated_at: datetime
    items: tuple[DealItem, ...]


@dataclass(frozen=True)
class InvoiceLine:
    line_number: int
    product_code: str
    units: int
    unit_price: Decimal
    gross_amount: Decimal
    discount_amount: Decimal
    tax_amount: Decimal


@dataclass(frozen=True)
class Invoice:
    invoice_number: str
    invoice_date: date
    opportunity_id: str
    sales_rep_code: str
    customer_tax_id: str
    lines: tuple[InvoiceLine, ...]


@dataclass(frozen=True)
class Return:
    return_number: str
    line_number: int
    posted_on: date
    invoice_number: str
    invoice_line_number: int
    sales_rep_code: str
    product_code: str
    units: int
    gross_amount: Decimal
    discount_amount: Decimal
    tax_amount: Decimal


@dataclass(frozen=True)
class Cancellation:
    invoice_number: str
    cancelled_on: date


@dataclass(frozen=True)
class Planted:
    """One planted occurrence, with every report that it causes."""

    fault: str
    keys: dict
    reports: tuple[dict, ...] = ()


@dataclass(frozen=True)
class Changes:
    """What the faults change in the deliveries. A week is named by its Monday, a line by invoice and line number."""

    late_weeks: frozenset[date] = frozenset()
    resent_weeks: frozenset[date] = frozenset()
    corrections: dict[tuple[str, int], InvoiceLine] = field(default_factory=dict)
    duplicates: frozenset[tuple[str, int]] = frozenset()
    renamed_weeks: frozenset[date] = frozenset()
    widened_weeks: frozenset[date] = frozenset()
    old_format_weeks: frozenset[date] = frozenset()
    unreadable: frozenset[tuple[str, int]] = frozenset()
    returns: tuple[Return, ...] = ()
    cancellations: tuple[Cancellation, ...] = ()
    untargeted: tuple[str, str] | None = None
    revised_targets: bool = False
    planted: tuple[Planted, ...] = ()


@dataclass(frozen=True)
class World:
    seed: int
    as_of: date
    accounts: tuple[Account, ...]
    reps: tuple[SalesRep, ...]
    territory_assignments: tuple[TerritoryAssignment, ...]
    prices: dict[str, Decimal]
    product_lines: dict[str, str]
    deals: tuple[Deal, ...]
    invoices: tuple[Invoice, ...]
    targets: dict[int, dict[tuple[str, str], Decimal]]
    changes: Changes = field(default_factory=Changes)


@dataclass(frozen=True)
class _DrawnDeal:
    """A deal as drawn, before `as_of` decides what is already visible."""

    account: Account
    created_at: datetime
    closed_at: datetime
    won: bool
    items: tuple[DealItem, ...]
    invoice_delay: int


def _stream(seed: int, name: str) -> random.Random:
    return random.Random(f"{seed}:{name}")


def _below(rng: random.Random, limit: int) -> int:
    return int(rng.random() * limit)


def local_date(moment: datetime) -> date:
    return moment.astimezone(SAO_PAULO).date()


def _seed_rows(name: str) -> list[dict[str, str]]:
    with (SEEDS_DIR / f"{name}.csv").open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def load_product_lines() -> dict[str, str]:
    """Product code to product line code."""
    return {row["product_code"]: row["product_line_code"] for row in _seed_rows("products")}


def make_reps() -> tuple[SalesRep, ...]:
    places = [(region, channel) for region in REGIONS for channel in CHANNELS]
    return tuple(
        SalesRep(f"R{number:02d}", name, region, channel, MASTER_DATA_UPDATED_AT)
        for number, (name, (region, channel)) in enumerate(zip(REP_NAMES, places, strict=True), start=1)
    )


def make_accounts(seed: int, reps: tuple[SalesRep, ...]) -> tuple[Account, ...]:
    rng = _stream(seed, "accounts")
    used: set[str] = set()
    accounts = []
    for number in range(1, ACCOUNT_COUNT + 1):
        tax_id = draw_tax_id(rng, with_letters=number % 10 == 0)
        while tax_id in used:
            tax_id = draw_tax_id(rng, with_letters=number % 10 == 0)
        used.add(tax_id)
        word = COMPANY_WORDS[(number - 1) % len(COMPANY_WORDS)]
        kind = COMPANY_KINDS[(number - 1) % len(COMPANY_KINDS)]
        rep = reps[(number - 1) % len(reps)]
        accounts.append(
            Account(f"A{number:03d}", f"{word} {kind}", tax_id, rep.sales_rep_code, MASTER_DATA_UPDATED_AT)
        )
    return tuple(accounts)


def make_territory_assignments(
    accounts: tuple[Account, ...], reps: tuple[SalesRep, ...]
) -> tuple[TerritoryAssignment, ...]:
    region = {rep.sales_rep_code: rep.region_code for rep in reps}
    return tuple(
        TerritoryAssignment(
            account.account_id, region[account.sales_rep_code], FIRST_DEAL_WEEK, MASTER_DATA_UPDATED_AT
        )
        for account in accounts
    )


def make_prices(seed: int, product_codes: list[str]) -> dict[str, Decimal]:
    rng = _stream(seed, "prices")
    return {code: Decimal(80 + 10 * _below(rng, 83)) for code in product_codes}


def yearly_targets(seed: int, year: int) -> dict[tuple[str, str], Decimal]:
    """Monthly target of each rep and product line in one year. It never looks at sales."""
    rng = _stream(seed, "targets")
    growth = Decimal("1.05") ** (year - FIRST_TARGET_YEAR)
    lines = [row["product_line_code"] for row in _seed_rows("product_lines")]
    return {
        (rep.sales_rep_code, line): (Decimal(7000 + 100 * _below(rng, 61)) * growth).quantize(CENT, ROUND_HALF_UP)
        for rep in make_reps()
        for line in lines
    }


def _business_moment(rng: random.Random, day: date) -> datetime:
    opening = datetime.combine(day, BUSINESS_OPENING, tzinfo=SAO_PAULO)
    return (opening + timedelta(minutes=_below(rng, BUSINESS_MINUTES + 1))).astimezone(UTC)


def _draw_items(rng: random.Random, prices: dict[str, Decimal]) -> tuple[DealItem, ...]:
    remaining = list(prices)
    items = []
    for _ in range(1 + _below(rng, 3)):
        product = remaining.pop(_below(rng, len(remaining)))
        units = 2 + _below(rng, 19)
        gross = (units * prices[product]).quantize(CENT)
        percent = DISCOUNT_PERCENTS[_below(rng, len(DISCOUNT_PERCENTS))]
        discount = (gross * percent / 100).quantize(CENT, ROUND_HALF_UP)
        items.append(DealItem(product, units, prices[product].quantize(CENT), gross, discount))
    return tuple(items)


def _draw_week(
    seed: int,
    monday: date,
    accounts: tuple[Account, ...],
    prices: dict[str, Decimal],
    deals_per_week: tuple[int, int],
) -> list[_DrawnDeal]:
    """Draw a whole week, whatever `as_of` is."""
    year, week, _ = monday.isocalendar()
    rng = _stream(seed, f"deals:{year}-W{week:02d}")
    low, high = deals_per_week
    drawn = []
    for _ in range(low + _below(rng, high - low + 1)):
        account = accounts[_below(rng, len(accounts))]
        created_day = monday + timedelta(days=_below(rng, 5))
        created_at = _business_moment(rng, created_day)
        closed_at = _business_moment(rng, created_day + timedelta(days=5 + _below(rng, 41)))
        won = rng.random() < WIN_PROBABILITY
        items = _draw_items(rng, prices)
        drawn.append(_DrawnDeal(account, created_at, closed_at, won, items, invoice_delay=_below(rng, 4)))
    return drawn


def make_deals_and_invoices(
    seed: int,
    as_of: date,
    accounts: tuple[Account, ...],
    prices: dict[str, Decimal],
    deals_per_week: tuple[int, int],
) -> tuple[tuple[Deal, ...], tuple[Invoice, ...]]:
    drawn: list[_DrawnDeal] = []
    monday = FIRST_DEAL_WEEK
    while monday <= as_of:
        drawn.extend(_draw_week(seed, monday, accounts, prices, deals_per_week))
        monday += timedelta(days=7)
    visible = sorted(
        (d for d in drawn if local_date(d.created_at) <= as_of and local_date(d.closed_at) >= FIRST_SALES_DAY),
        key=lambda d: d.created_at,
    )

    deals, to_invoice = [], []
    for number, draft in enumerate(visible, start=1):
        closing_day = local_date(draft.closed_at)
        closed_at = draft.closed_at if closing_day <= as_of else None
        stage = "open" if closed_at is None else "won" if draft.won else "lost"
        deal = Deal(
            opportunity_id=f"D{number:05d}",
            account_id=draft.account.account_id,
            sales_rep_code=draft.account.sales_rep_code,
            stage=stage,
            created_at=draft.created_at,
            closed_at=closed_at,
            updated_at=closed_at or draft.created_at,
            items=draft.items,
        )
        deals.append(deal)
        if stage == "won":
            month_end = closing_day.replace(day=monthrange(closing_day.year, closing_day.month)[1])
            invoice_date = min(closing_day + timedelta(days=draft.invoice_delay), month_end)
            to_invoice.append((invoice_date, deal, draft.account))

    to_invoice.sort(key=lambda entry: (entry[0], entry[1].opportunity_id))
    invoices = tuple(
        Invoice(
            invoice_number=f"{number:06d}",
            invoice_date=invoice_date,
            opportunity_id=deal.opportunity_id,
            sales_rep_code=deal.sales_rep_code,
            customer_tax_id=account.tax_id,
            lines=tuple(
                InvoiceLine(
                    line_number,
                    item.product_code,
                    item.units,
                    item.unit_price,
                    item.gross_amount,
                    item.discount_amount,
                    (item.amount * TAX_RATE).quantize(CENT, ROUND_HALF_UP),
                )
                for line_number, item in enumerate(deal.items, start=1)
            ),
        )
        for number, (invoice_date, deal, account) in enumerate(to_invoice, start=1001)
    )
    return tuple(deals), invoices
