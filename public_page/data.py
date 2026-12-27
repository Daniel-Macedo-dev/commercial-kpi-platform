"""What the public page shows. Amounts and ratios are unrounded: the page rounds them."""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal


@dataclass(frozen=True)
class ReasonRow:
    """The CRM and ERP difference of the month with one reason code, never MATCHED."""

    code: str
    amount: Decimal


@dataclass(frozen=True)
class FaultRow:
    """One planted fault (F1...) and what became of it."""

    fault: str
    planted: int  # entries in the truth file
    reports_expected: int
    reports_found: int
    result: str  # found, not_found, not_planted, same_numbers or different_numbers


@dataclass(frozen=True)
class PageData:
    as_of: date
    month: date | None  # first day of the last closed month
    figures: dict[str, Decimal | None]  # by term code; empty when month is None
    reasons: list[ReasonRow]
    faults: list[FaultRow]  # always 13, F1 to F14 without F8
