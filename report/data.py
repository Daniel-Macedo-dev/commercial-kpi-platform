"""What the weekly report shows. Names, reasons and other labels arrive as the Portuguese text to print."""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal


@dataclass(frozen=True)
class SummaryLine:
    name: str
    value: Decimal | int | None
    kind: str  # "money", "percent" (the value is the ratio) or "count"
    empty_text: str  # why there is no value: "sem meta" or "sem dado"


@dataclass(frozen=True)
class RepLine:
    code: str
    name: str
    region: str
    channel: str
    net_sales_with_target: Decimal
    net_sales_without_target: Decimal
    target: Decimal | None  # None, with the two below, for a rep with no target at all
    achievement: Decimal | None  # a ratio
    gap_to_target: Decimal | None


@dataclass(frozen=True)
class DifferenceLine:
    deal: str | None
    invoice: str | None
    rep: str
    reason: str
    amount: Decimal


@dataclass(frozen=True)
class CheckLine:
    name: str
    subject: str
    severity: str
    expected: Decimal | int | None
    found: Decimal | int | None
    status: str
    detail: str
    failed: bool


@dataclass(frozen=True)
class ReportData:
    as_of: date
    month: date | None  # first day of the last closed month
    summary: list[SummaryLine]
    reps: list[RepLine]
    differences: list[DifferenceLine]
    checks: list[CheckLine]
