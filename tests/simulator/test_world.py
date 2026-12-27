"""The simulated world: fixed data, deals and invoices."""

from collections import Counter, defaultdict
from datetime import UTC, date, datetime, time, timedelta
from decimal import ROUND_HALF_UP, Decimal
from zoneinfo import ZoneInfo

import pytest

from simulator.build import build_world, parse_faults

SAO_PAULO = ZoneInfo("America/Sao_Paulo")
CENT = Decimal("0.01")
AS_OF = date(2026, 12, 21)


@pytest.fixture(scope="module")
def world():
    return build_world(42, AS_OF)


def local(moment):
    return moment.astimezone(SAO_PAULO)


def test_reps_follow_the_region_and_channel_order(world):
    reps = world.reps

    assert [rep.sales_rep_code for rep in reps] == [f"R{n:02d}" for n in range(1, 26)]
    assert (reps[0].region_code, reps[0].channel_code) == ("NORTH", "HOSPITAL")
    assert (reps[15].region_code, reps[15].channel_code) == ("SOUTHEAST", "HOSPITAL")
    assert (reps[24].region_code, reps[24].channel_code) == ("SOUTH", "CLINIC")
    assert reps[0].name == "Alice Santos"
    assert reps[9].name == "João Mendes"
    assert len({rep.name for rep in reps}) == 25


def test_accounts_and_assignments(world):
    accounts = world.accounts
    region = {rep.sales_rep_code: rep.region_code for rep in world.reps}
    loaded_at = datetime(2024, 11, 4, 12, tzinfo=UTC)

    assert [a.account_id for a in accounts] == [f"A{n:03d}" for n in range(1, 81)]
    assert [a.sales_rep_code for a in accounts] == [f"R{(n - 1) % 25 + 1:02d}" for n in range(1, 81)]
    assert len({a.name for a in accounts}) == 80
    assert {a.updated_at for a in accounts} == {loaded_at}
    assert {rep.updated_at for rep in world.reps} == {loaded_at}
    assert [
        (t.account_id, t.region_code, t.valid_from, t.updated_at) for t in world.territory_assignments
    ] == [(a.account_id, region[a.sales_rep_code], date(2024, 11, 4), loaded_at) for a in accounts]


def test_first_account_has_an_invented_name(world):
    assert world.accounts[0].name == "Drazumel Clinic"


def test_every_discount_rate_occurs(world):
    rates = {item.discount_amount * 100 / item.gross_amount for deal in world.deals for item in deal.items}

    assert rates == {0, 5, 10, 15}


def test_share_of_items_without_discount(world):
    discounts = [item.discount_amount for deal in world.deals for item in deal.items]

    # Two of the five equally likely draws give no discount; four equally likely rates would give 25%.
    assert sum(discount == 0 for discount in discounts) / len(discounts) == pytest.approx(0.4, abs=0.02)


def test_closing_delay_reaches_both_ends(world):
    delays = {(local(d.closed_at).date() - local(d.created_at).date()).days for d in world.deals if d.closed_at}

    assert (min(delays), max(delays)) == (5, 45)


def test_prices(world):
    assert sorted(world.prices) == [f"P{n:02d}" for n in range(1, 21)]
    for price in world.prices.values():
        assert isinstance(price, Decimal)
        assert 80 <= price <= 900 and price % 10 == 0


def test_deals(world):
    accounts = {a.account_id: a for a in world.accounts}

    assert [d.opportunity_id for d in world.deals] == [f"D{n:05d}" for n in range(1, len(world.deals) + 1)]
    assert [d.created_at for d in world.deals] == sorted(d.created_at for d in world.deals)
    for deal in world.deals:
        created = local(deal.created_at).date()
        assert created.weekday() < 5 and created <= AS_OF
        assert deal.sales_rep_code == accounts[deal.account_id].sales_rep_code
        assert (deal.stage == "open") == (deal.closed_at is None)
        assert deal.updated_at == (deal.closed_at or deal.created_at)
        if deal.closed_at:
            closed = local(deal.closed_at)
            assert date(2025, 1, 1) <= closed.date() <= AS_OF
            assert 5 <= (closed.date() - created).days <= 45
            assert time(9) <= closed.time() <= time(18)
        else:
            assert (AS_OF - created).days < 45
        assert 1 <= len(deal.items) <= 3
        assert len({item.product_code for item in deal.items}) == len(deal.items)
        for item in deal.items:
            assert 2 <= item.units <= 20
            assert item.unit_price == world.prices[item.product_code]
            gross = item.units * item.unit_price
            assert item.gross_amount == gross
            assert item.discount_amount in {
                (gross * rate / 100).quantize(CENT, ROUND_HALF_UP) for rate in (0, 5, 10, 15)
            }
            assert item.amount == item.gross_amount - item.discount_amount


def test_deals_per_week_and_outcomes(world):
    weeks = Counter(local(d.created_at).isocalendar()[:2] for d in world.deals)
    # Weeks whose deals all close in 2025 or later, and that are complete at as_of.
    first, last = date.fromisocalendar(2025, 2, 1), date.fromisocalendar(2026, 51, 1)
    mondays = [first + timedelta(weeks=number) for number in range((last - first).days // 7 + 1)]
    # From the calendar, so that a week without any deal counts as zero.
    full = [weeks[monday.isocalendar()[:2]] for monday in mondays]
    closed = [d for d in world.deals if d.stage != "open"]

    assert all(50 <= count <= 70 for count in full)
    assert 0.55 < sum(d.stage == "won" for d in closed) / len(closed) < 0.65


def test_earlier_as_of_sees_the_same_deals(world):
    earlier = build_world(42, date(2026, 6, 1))

    assert 0 < len(earlier.deals) < len(world.deals)
    for old, new in zip(earlier.deals, world.deals, strict=False):
        assert (old.opportunity_id, old.account_id, old.created_at, old.items) == (
            new.opportunity_id,
            new.account_id,
            new.created_at,
            new.items,
        )
        if old.closed_at:
            assert (old.stage, old.closed_at) == (new.stage, new.closed_at)


def test_every_won_deal_has_one_invoice(world):
    deals = {d.opportunity_id: d for d in world.deals}
    accounts = {a.account_id: a for a in world.accounts}
    delays = set()

    assert Counter(i.opportunity_id for i in world.invoices) == Counter(
        d.opportunity_id for d in world.deals if d.stage == "won"
    )
    assert [i.invoice_number for i in world.invoices] == [f"{n:06d}" for n in range(1001, 1001 + len(world.invoices))]
    assert [(i.invoice_date, i.opportunity_id) for i in world.invoices] == sorted(
        (i.invoice_date, i.opportunity_id) for i in world.invoices
    )
    for invoice in world.invoices:
        deal = deals[invoice.opportunity_id]
        closed = local(deal.closed_at).date()
        delays.add((invoice.invoice_date - closed).days)
        assert (invoice.invoice_date.year, invoice.invoice_date.month) == (closed.year, closed.month)
        assert invoice.sales_rep_code == deal.sales_rep_code
        assert invoice.customer_tax_id == accounts[deal.account_id].tax_id
        assert [line.line_number for line in invoice.lines] == list(range(1, len(deal.items) + 1))
        for line, item in zip(invoice.lines, deal.items, strict=True):
            assert (line.product_code, line.units, line.unit_price) == (
                item.product_code,
                item.units,
                item.unit_price,
            )
            assert (line.gross_amount, line.discount_amount) == (item.gross_amount, item.discount_amount)
            net = item.gross_amount - item.discount_amount
            assert line.tax_amount == (net * Decimal("0.18")).quantize(CENT, ROUND_HALF_UP)
    assert delays == {0, 1, 2, 3}


def test_deals_per_week_can_be_changed():
    small = build_world(42, date(2025, 3, 1), deals_per_week=(2, 2))
    per_week = defaultdict(int)
    for deal in small.deals:
        per_week[local(deal.created_at).isocalendar()[:2]] += 1

    assert all(per_week[(2025, week)] == 2 for week in range(2, 9))


def test_global_random_generator_is_not_used():
    import random

    random.seed(1)
    first = build_world(42, date(2025, 3, 1))
    state = random.getstate()
    random.seed(2)
    second = build_world(42, date(2025, 3, 1))

    assert first.deals == second.deals and first.accounts == second.accounts
    random.seed(1)
    assert random.getstate() == state


@pytest.mark.parametrize(
    ("text", "faults"),
    [
        ("", ()),
        ("F1,F5", ("F1", "F5")),
        ("F14,F2,F10", ("F2", "F10", "F14")),
        ("all", ("F1", "F2", "F3", "F5", "F6", "F7", "F9", "F10", "F11", "F12", "F13", "F14")),
    ],
)
def test_parse_faults(text, faults):
    assert parse_faults(text) == faults


@pytest.mark.parametrize("text", ["F8", "F0", "F15", "f1", "F1,", "F1;F2", "all,F4", "none", "1"])
def test_parse_faults_refuses_anything_else(text):
    with pytest.raises(ValueError):
        parse_faults(text)


def test_the_api_fault_changes_nothing_in_the_world():
    assert build_world(42, date(2025, 3, 1), faults=("F10",)) == build_world(42, date(2025, 3, 1))


@pytest.mark.parametrize("fault", ["F8", "F0", "all"])
def test_a_world_is_not_built_with_a_name_that_is_no_fault(fault):
    with pytest.raises(ValueError, match="unknown faults"):
        build_world(42, date(2025, 3, 1), faults=("F10", fault))


def test_deals_start_in_november_2024_and_sales_in_2025():
    start = build_world(42, date(2025, 2, 1))

    assert min(local(d.created_at).date() for d in start.deals) >= date(2024, 11, 4)
    assert min(i.invoice_date for i in start.invoices) >= date(2025, 1, 1)
