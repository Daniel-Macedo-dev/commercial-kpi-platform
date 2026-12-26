"""The planted faults: where each one happens and what must be reported because of it.

Places are fixed by the calendar. Each fault draws from its own stream and only picks deals whose number,
modulo 14, is its own number, so it picks the same deals alone and with the others.
"""

import random
from calendar import monthrange
from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, date, datetime, time, timedelta
from decimal import ROUND_HALF_UP, Decimal

from simulator.erp_files import RESENT_AFTER, delivered_lines, monday_of, week_delivery, week_name
from simulator.targets_file import target_versions
from simulator.world import (
    CENT,
    FIRST_SALES_DAY,
    MASTER_DATA_UPDATED_AT,
    REGIONS,
    SAO_PAULO,
    TAX_RATE,
    Cancellation,
    Changes,
    Deal,
    Invoice,
    InvoiceLine,
    Planted,
    Return,
    TerritoryAssignment,
    World,
    local_date,
)

# Far enough past `as_of` to close the month of every deal seen at `as_of`, so its picks are final.
HORIZON = timedelta(days=100)
INVOICES = "erp_invoice_lines"
RETURNED_AFTER = timedelta(days=10)
CANCELLED_AFTER = timedelta(days=14)
TWIN_ACCOUNT = "A081"
TWIN_NAME = "Voxandel Health Centre"
UNTARGETED = ("R23", "CLINICAL_PRODUCTS")
MOVES = (("A040", date(2025, 9, 10)), ("A020", date(2026, 5, 15)))
LATE_EVENING = time(22, 30)
KINDS = ("not_invoiced", "no_deal", "partial", "next_month", "different_amount")
PRICE_CUT = Decimal("5.00")


def _last_day(day: date) -> date:
    return day.replace(day=monthrange(day.year, day.month)[1])


def _punctuated(tax_id: str) -> str:
    return f"{tax_id[:2]}.{tax_id[2:5]}.{tax_id[5:8]}/{tax_id[8:12]}-{tax_id[12:]}"


def _months(last: date) -> list[date]:
    """The first day of each month from the first sales to `last`."""
    first, final = FIRST_SALES_DAY.year * 12, last.year * 12 + last.month - 1
    return [date(number // 12, number % 12 + 1, 1) for number in range(first, final + 1)]


def _below(rng: random.Random, limit: int) -> int:
    return int(rng.random() * limit)


def late_week(year: int) -> date:
    """The week of 1 October, whose invoice file F1 delays."""
    return monday_of(date(year, 10, 1))


def _in_late_week(day: date) -> bool:
    return monday_of(day) == late_week((monday_of(day) + timedelta(days=6)).year)


def _weeks(last: date, months: tuple[int, ...], day: int) -> list[date]:
    """The Mondays of the weeks that contain `day` of each of `months`, from 2025 to the year of `last`."""
    return [
        monday_of(date(year, month, day)) for year in range(FIRST_SALES_DAY.year, last.year + 1) for month in months
    ]


def _report(code: str, **keys: object) -> dict:
    return {"code": code, **keys}


def _month(day: date) -> str:
    return f"{day:%Y-%m}"


def _recalculated(line: InvoiceLine, *, units: int | None = None, unit_price: Decimal | None = None,
                  extra_discount: Decimal = Decimal("0.00")) -> InvoiceLine:
    """The line with other units, price or discount: the same discount rate, then tax on what is left."""
    units = line.units if units is None else units
    unit_price = line.unit_price if unit_price is None else unit_price
    gross = (units * unit_price).quantize(CENT, ROUND_HALF_UP)
    discount = (gross * line.discount_amount / line.gross_amount).quantize(CENT, ROUND_HALF_UP) + extra_discount
    tax = ((gross - discount) * TAX_RATE).quantize(CENT, ROUND_HALF_UP)
    return InvoiceLine(line.line_number, line.product_code, units, unit_price, gross, discount, tax)


def _in_week(monday: date, at_least_lines: int = 1) -> Callable[[Invoice], bool]:
    return lambda invoice: monday_of(invoice.invoice_date) == monday and len(invoice.lines) >= at_least_lines


def _in_month(day: date) -> Callable[[Invoice], bool]:
    return lambda invoice: _month(invoice.invoice_date) == _month(day)


def _returned_in_month(day: date) -> Callable[[Invoice], bool]:
    """Invoiced in the month of `day` and early enough for the return to be posted in it too."""
    return lambda invoice: (
        _month(invoice.invoice_date) == _month(day) == _month(invoice.invoice_date + RETURNED_AFTER)
    )


class _Picker:
    """The invoices one fault may pick: those of its own deals, outside the late weeks."""

    def __init__(self, seed: int, fault: str, invoices: tuple[Invoice, ...]):
        self.rng = random.Random(f"{seed}:fault:{fault}")
        share = int(fault[1:]) % 14
        self.free = [
            invoice
            for invoice in invoices
            if int(invoice.opportunity_id[1:]) % 14 == share and not _in_late_week(invoice.invoice_date)
        ]

    def take(self, suits: Callable[[Invoice], bool]) -> Invoice | None:
        """One suitable invoice, never the same one twice, or None."""
        candidates = [invoice for invoice in self.free if suits(invoice)]
        if not candidates:
            return None
        chosen = candidates[_below(self.rng, len(candidates))]
        self.free.remove(chosen)
        return chosen

    def line(self, invoice: Invoice) -> InvoiceLine:
        return invoice.lines[_below(self.rng, len(invoice.lines))]


class _Planter:
    def __init__(self, world: World, full_deals: tuple[Deal, ...], full_invoices: tuple[Invoice, ...]):
        self.world = world
        self.full_deals = {deal.opportunity_id: deal for deal in full_deals}
        self.full_invoices = full_invoices
        self.last = world.as_of + HORIZON
        # What the world has at `as_of`: invoice numbers in keys come from here.
        self.invoices = {invoice.opportunity_id: invoice for invoice in world.invoices}
        self.changes: dict = {}
        self.planted: list[Planted] = []

    def picker(self, fault: str) -> _Picker:
        return _Picker(self.world.seed, fault, self.full_invoices)

    def delivered(self, day: date) -> bool:
        return week_delivery(day) <= self.world.as_of

    def add(self, fault: str, keys: dict, *reports: dict) -> None:
        self.planted.append(Planted(fault, keys, reports))

    def f1(self) -> None:
        weeks = [late_week(year) for year in range(FIRST_SALES_DAY.year, self.last.year + 1)]
        self.changes["late_weeks"] = frozenset(weeks)
        for monday in weeks:
            if not self.delivered(monday):
                continue
            keys = {"contract": INVOICES, "period": week_name(monday)}
            reports = []
            if week_delivery(monday) + timedelta(days=7) > self.world.as_of:
                reports = [_report("MISSING_FILE", **keys)] + [
                    _report("NOT_INVOICED", month=_month(i.invoice_date), opportunity_id=i.opportunity_id)
                    for i in self.world.invoices
                    if monday_of(i.invoice_date) == monday
                ]
            self.add("F1", keys, *reports)

    def f2(self) -> None:
        picker = self.picker("F2")
        weeks = _weeks(self.last, (2, 5, 8, 11), 15)
        corrections = {}
        for monday in weeks:
            picks = [picker.take(_in_week(monday)) for _ in range(2)]
            lines = []
            for invoice in filter(None, picks):
                line = picker.line(invoice)
                extra = (line.gross_amount * Decimal("0.05")).quantize(CENT, ROUND_HALF_UP)
                lines.append((invoice.opportunity_id, line, _recalculated(line, extra_discount=extra)))
            sent = week_delivery(monday) + RESENT_AFTER <= self.world.as_of
            keys_lines, reports, months = [], [], set()
            for opportunity_id, line, corrected in lines:
                if opportunity_id not in self.invoices:
                    continue
                invoice = self.invoices[opportunity_id]
                corrections[invoice.invoice_number, line.line_number] = corrected
                keys_lines.append(
                    {
                        "opportunity_id": opportunity_id,
                        "invoice_number": invoice.invoice_number,
                        "line_number": line.line_number,
                    }
                )
                month = _month(invoice.invoice_date)
                months.add(month)
                reports.append(_report("AMOUNT_DIFFERS", month=month, opportunity_id=opportunity_id))
            if sent:
                keys = {"contract": INVOICES, "period": week_name(monday)}
                reports.append(_report("FILE_REPLACED", **keys))
                reports.extend(_report("UNEXPLAINED_DIFFERENCE", month=month) for month in sorted(months))
                self.add("F2", keys | {"lines": keys_lines}, *reports)
        self.changes["resent_weeks"] = frozenset(weeks)
        self.changes["corrections"] = corrections

    def f3(self) -> None:
        picker = self.picker("F3")
        duplicates = set()
        for monday in _weeks(self.last, (1, 5, 9), 8):
            pick = picker.take(_in_week(monday))
            if pick is None:
                continue
            number = picker.line(pick).line_number
            invoice = self.invoices.get(pick.opportunity_id)
            if invoice is None:
                continue
            duplicates.add((invoice.invoice_number, number))
            if self.delivered(monday):
                keys = {"contract": INVOICES, "period": week_name(monday)}
                line = {"invoice_number": invoice.invoice_number, "line_number": number}
                self.add(
                    "F3",
                    keys | {"opportunity_id": pick.opportunity_id} | line,
                    _report("DUPLICATE_LINES", **keys, **line),
                )
        self.changes["duplicates"] = frozenset(duplicates)

    def f4(self) -> None:
        renamed, widened = date(2026, 3, 2), date(2026, 3, 16)
        self.changes["renamed_weeks"] = frozenset({renamed})
        self.changes["widened_weeks"] = frozenset({widened})
        if self.delivered(renamed):
            keys = {"contract": INVOICES, "period": week_name(renamed)}
            self.add(
                "F4", keys | {"column": "tax_amount", "renamed_to": "tax_value"}, _report("FILE_REJECTED", **keys)
            )
        if self.delivered(widened):
            keys = {"contract": INVOICES, "period": week_name(widened), "column": "cost_center"}
            self.add("F4", keys, _report("EXTRA_COLUMN", **keys))

    def f5(self) -> None:
        picker = self.picker("F5")
        weeks = _weeks(self.last, (3, 7, 11), 22)
        unreadable = set()
        for monday in weeks:
            pick = picker.take(_in_week(monday, at_least_lines=2))
            keys = {"contract": INVOICES, "period": week_name(monday)}
            reports = [_report("OLD_ENCODING", **keys)]
            line_keys = {}
            if pick is not None:
                number = picker.line(pick).line_number
                invoice = self.invoices.get(pick.opportunity_id)
                if invoice is not None:
                    unreadable.add((invoice.invoice_number, number))
                    line_keys = {
                        "opportunity_id": pick.opportunity_id,
                        "invoice_number": invoice.invoice_number,
                        "line_number": number,
                    }
                    reports.append(_report("QUARANTINED_ROWS", **keys))
                    reports.append(
                        _report(
                            "PARTIAL_INVOICE",
                            month=_month(invoice.invoice_date),
                            opportunity_id=pick.opportunity_id,
                        )
                    )
            if self.delivered(monday):
                self.add("F5", keys | line_keys, *reports)
        self.changes["old_format_weeks"] = frozenset(weeks)
        self.changes["unreadable"] = frozenset(unreadable)

    def f6(self) -> None:
        picker = self.picker("F6")
        returns: list[Return] = []
        picked = unknown = 0
        for month in _months(self.last):
            wanted = [(_in_month(month), False)]
            if month.month in (2, 6, 10):
                # First: the ordinary return could take the only invoice that is early enough for this one.
                wanted.insert(0, (_returned_in_month(month), True))
            for suits, without_invoice in wanted:
                pick = picker.take(suits)
                if pick is None:
                    continue
                line = picker.line(pick)
                units = 1 + _below(picker.rng, line.units - 1)
                picked += 1
                unknown += without_invoice
                invoice = self.invoices.get(pick.opportunity_id)
                if invoice is None:
                    continue
                part = _recalculated(line, units=units)
                returned = Return(
                    return_number=f"D{picked:04d}",
                    line_number=1,
                    posted_on=pick.invoice_date + RETURNED_AFTER,
                    # A number that no invoice has.
                    invoice_number=str(900000 + unknown) if without_invoice else invoice.invoice_number,
                    invoice_line_number=line.line_number,
                    sales_rep_code=invoice.sales_rep_code,
                    product_code=line.product_code,
                    units=units,
                    gross_amount=part.gross_amount,
                    discount_amount=part.discount_amount,
                    tax_amount=part.tax_amount,
                )
                returns.append(returned)
                if self.delivered(returned.posted_on):
                    key = {"return_number": returned.return_number, "line_number": returned.line_number}
                    reports = [_report("RETURN_WITHOUT_INVOICE", **key)] if without_invoice else []
                    keys = {"opportunity_id": pick.opportunity_id} | key
                    self.add("F6", keys | {"invoice_number": returned.invoice_number}, *reports)
        self.changes["returns"] = tuple(returns)

    def f7(self) -> None:
        picker = self.picker("F7")
        cancellations = []
        for month in _months(self.last):
            pick = picker.take(_in_month(month))
            if pick is None or pick.opportunity_id not in self.invoices:
                continue
            invoice = self.invoices[pick.opportunity_id]
            cancellation = Cancellation(invoice.invoice_number, invoice.invoice_date + CANCELLED_AFTER)
            cancellations.append(cancellation)
            if self.delivered(cancellation.cancelled_on):
                self.add(
                    "F7",
                    {"opportunity_id": pick.opportunity_id, "invoice_number": invoice.invoice_number},
                    _report(
                        "INVOICE_CANCELLED",
                        month=_month(invoice.invoice_date),
                        opportunity_id=pick.opportunity_id,
                    ),
                )
        self.changes["cancellations"] = tuple(cancellations)

    def f9(self) -> None:
        accounts = {account.account_id: account for account in self.world.accounts}
        five, seven, twelve = accounts["A005"], accounts["A007"], accounts["A012"]
        twin = replace(
            five, account_id=TWIN_ACCOUNT, name=TWIN_NAME, tax_id=_punctuated(five.tax_id)
        )
        of_five = [deal.opportunity_id for deal in self.world.deals if deal.account_id == five.account_id]
        moved = set(of_five[1::2])
        region = {a.account_id: a for a in self.world.territory_assignments}[five.account_id]
        self.world = replace(
            self.world,
            accounts=(
                *(replace(a, tax_id=None) if a == twelve else a for a in self.world.accounts),
                twin,
            ),
            territory_assignments=(
                *self.world.territory_assignments,
                replace(region, account_id=TWIN_ACCOUNT),
            ),
            deals=tuple(
                replace(d, account_id=TWIN_ACCOUNT) if d.opportunity_id in moved else d for d in self.world.deals
            ),
            invoices=tuple(
                replace(i, customer_tax_id=_punctuated(seven.tax_id)) if i.customer_tax_id == seven.tax_id else i
                for i in self.world.invoices
            ),
        )
        self.untaxed = twelve

    def f11(self) -> None:
        picker = self.picker("F11")
        closings: dict[str, datetime] = {}
        for month in _months(self.last):
            end = _last_day(month)
            if _in_late_week(end):
                continue

            def suits(invoice: Invoice, end: date = end) -> bool:
                closed = local_date(self.full_deals[invoice.opportunity_id].closed_at)
                return _month(closed) == _month(end) and (end - closed).days < 5

            pick = picker.take(suits)
            if pick is None:
                continue
            closings[pick.opportunity_id] = datetime.combine(end, LATE_EVENING, tzinfo=SAO_PAULO).astimezone(UTC)
            if pick.opportunity_id in self.invoices and self.delivered(end):
                number = self.invoices[pick.opportunity_id].invoice_number
                keys = {"month": _month(end), "opportunity_id": pick.opportunity_id, "invoice_number": number}
                self.add("F11", keys)

        deals, still_open = [], set()
        for deal in self.world.deals:
            moment = closings.get(deal.opportunity_id)
            if moment is not None and deal.closed_at is not None:
                if local_date(moment) <= self.world.as_of:
                    deal = replace(deal, closed_at=moment, updated_at=moment)
                else:
                    deal = replace(deal, stage="open", closed_at=None, updated_at=deal.created_at)
                    still_open.add(deal.opportunity_id)
            deals.append(deal)
        invoices = tuple(
            replace(i, invoice_date=local_date(closings[i.opportunity_id])) if i.opportunity_id in closings else i
            for i in self.world.invoices
            if i.opportunity_id not in still_open
        )
        self.world = replace(self.world, deals=tuple(deals), invoices=invoices)

    def f12(self) -> None:
        picker = self.picker("F12")
        not_invoiced, no_deal = set(), set()
        dates: dict[str, date] = {}
        lines: dict[tuple[str, int], InvoiceLine] = {}
        for month in _months(self.last):
            third = _last_day(month) + timedelta(days=3)
            for kind in KINDS:
                if kind == "next_month" and _in_late_week(third):
                    continue
                pick = picker.take(_in_month(month))
                if pick is None:
                    continue
                opportunity_id, when = pick.opportunity_id, pick.invoice_date
                invoice = self.invoices.get(opportunity_id)
                number = invoice.invoice_number if invoice else None
                keys = {"kind": kind, "month": _month(month), "opportunity_id": opportunity_id}
                of_deal = {"month": _month(month), "opportunity_id": opportunity_id}
                if kind == "not_invoiced":
                    not_invoiced.add(opportunity_id)
                    reports = [_report("NOT_INVOICED", **of_deal)]
                elif kind == "no_deal":
                    no_deal.add(opportunity_id)
                    keys |= {"invoice_number": number}
                    reports = [_report("NO_DEAL", month=_month(month), invoice_number=number)]
                elif kind == "next_month":
                    dates[opportunity_id] = when = third
                    keys |= {"invoice_number": number}
                    reports = [
                        _report("TIMING", month=m, opportunity_id=opportunity_id, invoice_number=number)
                        for m in (_month(month), _month(third))
                    ]
                else:
                    line = picker.line(pick)
                    keys |= {"invoice_number": number, "line_number": line.line_number}
                    if kind == "partial":
                        lines[opportunity_id, line.line_number] = _recalculated(line, units=line.units - 1)
                        reports = [_report("PARTIAL_INVOICE", **of_deal)]
                    else:
                        cheaper = line.unit_price - PRICE_CUT
                        lines[opportunity_id, line.line_number] = _recalculated(line, unit_price=cheaper)
                        reports = [
                            _report("AMOUNT_DIFFERS", **of_deal),
                            _report("UNEXPLAINED_DIFFERENCE", month=_month(month)),
                        ]
                if invoice is not None and self.delivered(when):
                    self.add("F12", keys, *reports)

        invoices = []
        for invoice in self.world.invoices:
            opportunity_id = invoice.opportunity_id
            if opportunity_id in not_invoiced:
                continue
            invoices.append(
                replace(
                    invoice,
                    opportunity_id="" if opportunity_id in no_deal else opportunity_id,
                    invoice_date=dates.get(opportunity_id, invoice.invoice_date),
                    lines=tuple(lines.get((opportunity_id, line.line_number), line) for line in invoice.lines),
                )
            )
        # A sale without a deal: the CRM never had it, so it is gone even before its invoice.
        deals = tuple(deal for deal in self.world.deals if deal.opportunity_id not in no_deal)
        self.world = replace(self.world, deals=deals, invoices=tuple(invoices))

    def f13(self) -> None:
        self.changes["untargeted"] = UNTARGETED
        self.changes["revised_targets"] = True

    def f14(self) -> None:
        current = {a.account_id: a.region_code for a in self.world.territory_assignments}
        assignments = list(self.world.territory_assignments)
        for account_id, valid_from in MOVES:
            if valid_from > self.world.as_of:
                continue
            region = REGIONS[(REGIONS.index(current[account_id]) + 1) % len(REGIONS)]
            moment = datetime.combine(valid_from, time(12), tzinfo=UTC)
            assignments.append(TerritoryAssignment(account_id, region, valid_from, moment))
            self.add("F14", {"account_id": account_id, "valid_from": valid_from.isoformat(), "region_code": region})
        assignments.sort(key=lambda a: (a.account_id, a.valid_from))
        self.world = replace(self.world, territory_assignments=tuple(assignments))

    def shared_tax_ids(self) -> None:
        """What F9 reports: it depends on which invoices are delivered."""
        if local_date(MASTER_DATA_UPDATED_AT) > self.world.as_of:
            return
        accounts = {account.account_id: account for account in self.world.accounts}
        delivered = {invoice.customer_tax_id for invoice, _, readable in delivered_lines(self.world) if readable}
        shared = accounts["A005"].tax_id
        self.add("F9", {"account_id": TWIN_ACCOUNT, "tax_id": shared}, _report("SHARED_TAX_ID", tax_id=shared))
        reports = [_report("NO_TAX_ID", account_id=self.untaxed.account_id)]
        if self.untaxed.tax_id in delivered:
            reports.append(_report("INFERRED_CUSTOMER", tax_id=self.untaxed.tax_id))
        self.add("F9", {"account_id": self.untaxed.account_id}, *reports)
        written = _punctuated(accounts["A007"].tax_id)
        if written in delivered:
            self.add("F9", {"account_id": "A007", "tax_id": written})

    def targets(self) -> None:
        """What F13 reports: it depends on which lines are delivered."""
        rep, product_line = UNTARGETED
        sold = [
            invoice.invoice_date
            for invoice, line, readable in delivered_lines(self.world)
            if readable and (invoice.sales_rep_code, self.world.product_lines[line.product_code]) == UNTARGETED
        ]
        sold += [
            r.posted_on
            for r in self.world.changes.returns
            if self.delivered(r.posted_on)
            and (r.sales_rep_code, self.world.product_lines[r.product_code]) == UNTARGETED
        ]
        months = sorted({_month(day) for day in sold})
        for year in sorted(self.world.targets):
            versions = [version for version, _ in target_versions(self.world, year)]
            if 1 in versions:
                self.add(
                    "F13",
                    {"period": str(year), "sales_rep_code": rep, "product_line_code": product_line},
                    *(
                        _report("NO_TARGET", month=month, sales_rep_code=rep, product_line_code=product_line)
                        for month in months
                        if month.startswith(str(year))
                    ),
                )
            if 2 in versions:
                keys = {"contract": "targets", "period": str(year)}
                self.add("F13", keys, _report("FILE_REPLACED", **keys))


# F9 counts the deals of an account, so it runs before F12 takes deals out of the CRM.
STEPS = ("F1", "F2", "F3", "F4", "F5", "F6", "F7", "F9", "F11", "F12", "F13", "F14")


def plant(
    world: World, full_deals: tuple[Deal, ...], full_invoices: tuple[Invoice, ...], faults: tuple[str, ...]
) -> World:
    """The world at `as_of` with the faults planted. `full_deals` and `full_invoices` reach past the horizon."""
    planter = _Planter(world, full_deals, full_invoices)
    for name in STEPS:
        if name in faults:
            getattr(planter, name.lower())()
    changes = Changes(**planter.changes)
    planter.world = replace(planter.world, changes=changes)
    # Some reports depend on the whole delivery, so they come after every change.
    if "F9" in faults:
        planter.shared_tax_ids()
    if "F13" in faults:
        planter.targets()
    return replace(planter.world, changes=replace(changes, planted=tuple(planter.planted)))
