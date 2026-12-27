"""The published tables hold the numbers that were worked out by hand."""

import json
from datetime import date
from decimal import Decimal

import pytest

from tests.warehouse.helpers import build_as_of, load_worked_example, month_closes
from tests.worked_example_files import INPUTS_PATH, write_landing

pytestmark = pytest.mark.db

EXPECTED = json.loads(INPUTS_PATH.with_name("expected.json").read_text(encoding="utf-8"))["cases"]
MARCH, APRIL = EXPECTED["march_total"], EXPECTED["april_total"]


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
def builds(module_warehouse_db, tmp_path_factory):
    """Builds of one database, in this order of dates: for each, its date, the month closes and the lines of March."""
    landing = write_landing(tmp_path_factory.mktemp("example") / "landing")
    load_worked_example(module_warehouse_db, landing, date(2026, 4, 27))
    results = []
    for day in ("2026-04-27", "2026-04-10", "2026-04-11", "2026-04-27"):
        build_as_of(day)
        results.append((day, month_closes(module_warehouse_db), march_of_the_facts(module_warehouse_db)))
    return results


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
