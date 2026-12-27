"""Simulated deliveries without faults: the published tables add up to the truth file of the simulator."""

import json
from datetime import date
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from pipeline.crm import load_crm
from pipeline.schema import apply_ddl
from simulator.__main__ import main as simulate
from simulator.build import build_world
from simulator.crm_api import create_app
from tests.warehouse.helpers import build_as_of, load_landing, month_closes

pytestmark = pytest.mark.db

AS_OF = date(2025, 6, 16)
SEED = 42
CLOSING_DAYS = {f"2025-{month:02d}": f"2025-{month + 1:02d}-10" for month in range(1, 6)}
FIGURES = ("gross_sales", "discounts", "taxes", "returns", "net_sales", "units", "target")
TOTALS = """
    with lines as (
        select invoice_date as day, sales_rep_code, product_line_code, gross_amount as gross,
            discount_amount as discount, tax_amount as tax, 0 as returned, units, null::numeric as target
        from marts.fct_invoice_line
        where status = 'valid'
        union all
        select posted_on, sales_rep_code, product_line_code, 0, 0, 0, net_amount, 0, null from marts.fct_return_line
        union all
        select month_start, sales_rep_code, product_line_code, 0, 0, 0, 0, 0, target_amount
        from marts.fct_target_month
        where month_start <= %s
    )
    select to_char(day, 'YYYY-MM'), sales_rep_code, product_line_code, sum(gross), sum(discount), sum(tax),
        sum(returned), sum(gross - discount - tax - returned), sum(units), sum(target)
    from lines
    group by 1, 2, 3
"""


@pytest.fixture(scope="module")
def simulated(module_warehouse_db, tmp_path_factory):
    """The database with the simulated deliveries, and the truth about them."""
    out = tmp_path_factory.mktemp("simulated") / "simulation"
    assert simulate(["--out", str(out), "--as-of", AS_OF.isoformat(), "--seed", str(SEED)]) == 0
    apply_ddl(module_warehouse_db)
    run_id = load_landing(module_warehouse_db, out / "landing", AS_OF)
    with TestClient(create_app(build_world(SEED, AS_OF), AS_OF)) as client:
        load_crm(module_warehouse_db, client, run_id, AS_OF)
    return module_warehouse_db, json.loads((out / "truth" / "truth.json").read_text(encoding="utf-8"))


def exact(value):
    return None if value is None else Decimal(value)


def test_without_faults_every_comparison_row_of_a_closed_month_is_matched(simulated):
    connection, _ = simulated

    build_as_of(AS_OF)

    found = connection.execute(
        "select reason_code, count(*), sum(difference_amount) from marts.fct_crm_erp_match "
        "where to_char(month_start, 'YYYY-MM') = any(%s) group by 1",
        [list(CLOSING_DAYS)],
    ).fetchall()
    [(reason_code, rows, amount)] = found
    assert (reason_code, amount) == ("MATCHED", Decimal("0.00"))
    assert rows > 100


def test_net_sales_equal_the_truth_and_the_value_at_close_that_of_its_day(simulated):
    connection, truth = simulated

    build_as_of(AS_OF)

    found = {tuple(row[:3]): tuple(row[3:]) for row in connection.execute(TOTALS, [AS_OF])}
    expected = {
        (row["month"], row["sales_rep_code"], row["product_line_code"]): tuple(exact(row[name]) for name in FIGURES)
        for row in truth["totals"]
    }
    assert found == expected
    assert sum(1 for figures in expected.values() if figures[4]) > 100

    months = month_closes(connection)
    assert {month for month, (is_closed, *_) in months.items() if is_closed} == set(CLOSING_DAYS)
    assert set(months) == {*CLOSING_DAYS, "2025-06"}
    for month, closing_day in CLOSING_DAYS.items():
        build_as_of(closing_day)
        is_closed, _, on_the_closing_day, _ = month_closes(connection)[month]
        assert not is_closed
        assert months[month][1] == on_the_closing_day > 0, month
