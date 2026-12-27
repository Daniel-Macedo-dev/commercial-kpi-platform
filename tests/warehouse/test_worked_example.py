"""The published tables hold the numbers that were worked out by hand."""

import json
from datetime import date
from decimal import Decimal

import pytest

from pipeline.measures import measures, round_half_up
from tests.warehouse.helpers import build_as_of, month_closes
from tests.worked_example_files import INPUTS_PATH

pytestmark = pytest.mark.db

EXPECTED = json.loads(INPUTS_PATH.with_name("expected.json").read_text(encoding="utf-8"))["cases"]
MARCH, APRIL = EXPECTED["march_total"], EXPECTED["april_total"]
RATIOS = {"discount_rate", "achievement", "win_rate", "growth"}
# The month and the filters that select each case of expected.json.
CASES = {
    "march_total": (date(2026, 3, 1), {}),
    "march_southeast": (date(2026, 3, 1), {"region_code": "SOUTHEAST"}),
    "march_medical_devices": (date(2026, 3, 1), {"product_line_code": "MEDICAL_DEVICES"}),
    "march_rep_without_target": (date(2026, 3, 1), {"sales_rep_code": "R23"}),
    "april_total": (date(2026, 4, 1), {}),
}


def march_of_the_facts(connection):
    """What the lines of March add up to: gross, discount, tax, units; then returns, computed and as ``net_amount``."""
    sales = connection.execute(
        "select sum(gross_amount), sum(discount_amount), sum(tax_amount), sum(units) from marts.fct_invoice_line "
        "where status = 'valid' and invoice_date between '2026-03-01' and '2026-03-31'"
    ).fetchone()
    returns = connection.execute(
        "select sum(gross_amount - discount_amount - tax_amount), sum(net_amount) from marts.fct_return_line "
        "where posted_on between '2026-03-01' and '2026-03-31'"
    ).fetchone()
    return sales, returns


@pytest.fixture(scope="module")
def builds(worked_example_marts):
    """Builds of one database, in this order of dates: for each, its date, the month closes and the lines of March.

    The first one is the build that ``worked_example_marts`` made, and the last one leaves the same date behind.
    """

    def result(day):
        return day, month_closes(worked_example_marts), march_of_the_facts(worked_example_marts)

    results = [result("2026-04-27")]
    for day in ("2026-04-10", "2026-04-11", "2026-04-27"):
        build_as_of(day)
        results.append(result(day))
    return results


@pytest.mark.parametrize("case", CASES)
def test_measures_give_the_case_worked_out_by_hand(worked_example_marts, case):
    month, filters = CASES[case]
    # closes_on is not a measure, and sales_rep_code is the filter of its case.
    expected = {name: value for name, value in EXPECTED[case].items() if name not in ("closes_on", "sales_rep_code")}

    [figures] = measures(worked_example_marts, [month], filters=filters)

    found = {}
    for name, value in expected.items():
        if isinstance(value, str):
            found[name] = round_half_up(figures[name], 4 if name in RATIOS else 2)
            expected[name] = Decimal(value)
        else:
            found[name] = figures[name]
    assert found == expected


def test_march_closes_on_the_day_worked_out_by_hand(worked_example_marts):
    [closes_on] = worked_example_marts.execute(
        "select closes_on from marts.fct_month_close where month_start = '2026-03-01'"
    ).fetchone()

    assert closes_on == date.fromisoformat(MARCH["closes_on"])


def test_rep_without_target(worked_example_marts):
    [figures] = measures(worked_example_marts, [date(2026, 3, 1)], filters={"sales_rep_code": "R23"})

    assert (figures["net_sales"], figures["target"], figures["achievement"]) == (Decimal("738.00"), None, None)


def test_net_sales_at_close(builds):
    at_close, now = Decimal(MARCH["net_sales_at_close"]), Decimal(MARCH["net_sales"])
    change = Decimal(MARCH["change_after_close"])
    (_, latest, (sales, returns)), (_, closing_day, _), (_, day_after, _), _ = builds

    assert latest == {
        "2026-03": (True, at_close, now, change),
        "2026-04": (False, None, Decimal(APRIL["net_sales"]), None),
    }
    assert closing_day["2026-03"] == (False, None, at_close, None)
    assert day_after["2026-03"] == (True, at_close, at_close, Decimal("0.00"))
    assert sales == (*(Decimal(MARCH[name]) for name in ("gross_sales", "discounts", "taxes")), MARCH["units"])
    assert returns == (Decimal(MARCH["returns"]), Decimal(MARCH["returns"])) == (Decimal("237.80"),) * 2


def test_as_of_ignores_later_deliveries(builds):
    """The later date first and then the earlier one, and the other way round, on one database."""
    march = [
        (day, months["2026-03"][2], gross - discount - tax - returned)
        for day, months, ((gross, discount, tax, _), (returned, _)) in builds
    ]

    corrected, before = Decimal("2656.80"), Decimal("2673.20")
    assert march == [
        ("2026-04-27", corrected, corrected),
        ("2026-04-10", before, before),
        ("2026-04-11", before, before),
        ("2026-04-27", corrected, corrected),
    ]
