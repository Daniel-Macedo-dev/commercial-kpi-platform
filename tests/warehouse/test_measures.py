"""The measures add up over every grouping, and are empty where they have nothing to say."""

import json
from contextlib import contextmanager
from datetime import date
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from pipeline import db
from pipeline.crm import load_crm
from pipeline.labels import TERMS
from pipeline.measures import last_closed_month, measures, published_as_of, round_half_up
from pipeline.schema import apply_ddl
from simulator.__main__ import main as simulate
from simulator.build import build_world
from simulator.crm_api import create_app
from tests.conftest import require_test_database
from tests.warehouse.helpers import build_as_of, load_landing

pytestmark = pytest.mark.db

JANUARY, FEBRUARY, MARCH, APRIL, MAY = (date(2026, month, 1) for month in range(1, 6))
SIMULATED_AS_OF = date(2025, 6, 16)
SIMULATED_MONTHS = [date(2025, month, 1) for month in range(1, 7)]
SEED = 42
SIMULATED_DATABASE = "kpi_simulated"

CRM_KEYS = (
    "deals_won",
    "deals_lost",
    "crm_won_amount",
    "crm_minus_erp",
    "explained_difference",
    "unexplained_difference",
)
TARGET_KEYS = ("target", "net_sales_with_target", "achievement", "gap_to_target", "net_sales_without_target")
ADDITIVE_KEYS = (
    "gross_sales",
    "discounts",
    "taxes",
    "returns",
    "net_sales",
    "invoiced_amount",
    "valid_invoices",
    "units",
    "target",
    "net_sales_with_target",
    "gap_to_target",
    "net_sales_without_target",
    "year_to_date",
    *CRM_KEYS,
)
GROUPINGS = (
    ("month",),
    ("region_code",),
    ("channel_code",),
    ("sales_rep_code",),
    ("product_line_code",),
    ("month", "region_code", "channel_code", "sales_rep_code"),
)


@pytest.fixture(scope="module")
def simulated(request, tmp_path_factory):
    """A database of its own with the simulated deliveries, built, and the truth about them."""
    require_test_database(request, "simulated")
    out = tmp_path_factory.mktemp("simulated") / "simulation"
    assert simulate(["--out", str(out), "--as-of", SIMULATED_AS_OF.isoformat(), "--seed", str(SEED)]) == 0
    drop = f"drop database if exists {SIMULATED_DATABASE} with (force)"
    with db.connect(autocommit=True) as server:
        server.execute(drop)
        server.execute(f"create database {SIMULATED_DATABASE}")
        try:
            with pytest.MonkeyPatch.context() as environment:
                environment.setenv("KPI_DB_NAME", SIMULATED_DATABASE)
                connection = db.connect(autocommit=True)
                apply_ddl(connection)
                run_id = load_landing(connection, out / "landing", SIMULATED_AS_OF)
                world = build_world(SEED, SIMULATED_AS_OF)
                with TestClient(create_app(world, SIMULATED_AS_OF)) as client:
                    load_crm(connection, client, run_id, SIMULATED_AS_OF)
                build_as_of(SIMULATED_AS_OF)
            with connection:
                yield connection, json.loads((out / "truth" / "truth.json").read_text(encoding="utf-8"))
        finally:
            server.execute(drop)


@contextmanager
def changed(connection, *statements):
    """The published tables with these changes, which are undone at the end."""
    with connection.transaction(force_rollback=True):
        for statement in statements:
            connection.execute(statement)
        yield connection


def one(connection, *months, **filters):
    [figures] = measures(connection, list(months), filters=filters)
    return figures


def values_of(figures, keys):
    return {key: figures[key] for key in keys}


def added_up(groups, key):
    values = [group[key] for group in groups if group[key] is not None]
    return sum(values) if values else None


def assert_adds_up(connection, months, group_by):
    total = one(connection, *months)
    groups = measures(connection, months, group_by=group_by)
    keys = ADDITIVE_KEYS
    if "month" in group_by:
        keys = [key for key in keys if key != "year_to_date"]  # Each month already holds the earlier ones.
    if "product_line_code" in group_by:
        # Deals are compared as a whole, and one invoice can have lines of two product lines.
        assert all(group[key] is None for group in groups for key in CRM_KEYS)
        keys = [key for key in keys if key not in (*CRM_KEYS, "valid_invoices")]
    assert len(groups) > 1
    assert {key: added_up(groups, key) for key in keys} == values_of(total, keys), group_by


def insert_sale(day, gross="0.00", discount="0.00", rep=None):
    """An invoice line of its own, copied from an existing one, for ``rep`` when given."""
    sales_rep_code = f"'{rep}'" if rep else "sales_rep_code"
    return f"""
        insert into marts.fct_invoice_line (
            invoice_number, line_number, invoice_date, customer_key, product_code, product_line_code, sales_rep_code,
            units, unit_price, gross_amount, discount_amount, tax_amount, status, received_on, file_version
        )
        select 'T1', 1, date '{day}', customer_key, product_code, product_line_code, {sales_rep_code},
            units, unit_price, {gross}, {discount}, 0, 'valid', received_on, file_version
        from marts.fct_invoice_line
        limit 1
    """


@pytest.mark.parametrize("group_by", GROUPINGS)
def test_worked_example_adds_up(worked_example_marts, group_by):
    assert_adds_up(worked_example_marts, [MARCH, APRIL], group_by)


@pytest.mark.parametrize("group_by", GROUPINGS)
def test_simulated_data_adds_up(simulated, group_by):
    connection, _ = simulated

    assert_adds_up(connection, SIMULATED_MONTHS, group_by)


def test_invoice_with_two_product_lines_counts_in_both(worked_example_marts):
    groups = measures(worked_example_marts, [MARCH], group_by=["product_line_code"])

    assert one(worked_example_marts, MARCH)["valid_invoices"] == 4
    assert added_up(groups, "valid_invoices") == 5


def test_simulated_net_sales_equal_the_truth(simulated):
    connection, truth = simulated
    expected = {
        (date.fromisoformat(f"{row['month']}-01"), row["sales_rep_code"], row["product_line_code"]): Decimal(
            row["net_sales"]
        )
        for row in truth["totals"]
    }

    groups = measures(connection, SIMULATED_MONTHS, group_by=["month", "sales_rep_code", "product_line_code"])

    found = {
        (group["month"], group["sales_rep_code"], group["product_line_code"]): group["net_sales"] or 0
        for group in groups
    }
    assert found == expected
    assert one(connection, *SIMULATED_MONTHS)["net_sales"] == sum(expected.values()) > 0


def test_every_term_is_a_key(worked_example_marts):
    [group, *_] = measures(worked_example_marts, [MARCH], group_by=["month", "region_code"])

    assert set(group) == {*TERMS, "month", "region_code"} - {"closes_on"}
    assert group["month"] == MARCH
    assert {type(group[key]) for key in ("units", "valid_invoices", "deals_won", "deals_lost")} == {int}
    assert isinstance(group["net_sales"], Decimal)


def test_no_target_in_the_selection(worked_example_marts):
    figures = one(worked_example_marts, APRIL)

    assert values_of(figures, TARGET_KEYS) == {
        **dict.fromkeys(TARGET_KEYS),
        "net_sales_without_target": Decimal("414.10"),
    }


def test_target_without_sales_is_achieved_at_zero(worked_example_marts):
    with changed(worked_example_marts, "delete from marts.fct_invoice_line", "delete from marts.fct_return_line"):
        figures = one(worked_example_marts, MARCH)

    assert values_of(figures, ("net_sales", *TARGET_KEYS)) == {
        "net_sales": None,
        "target": Decimal("2100.00"),
        "net_sales_with_target": 0,
        "achievement": 0,
        "gap_to_target": Decimal("-2100.00"),
        "net_sales_without_target": None,
    }


def test_only_open_deals(worked_example_marts):
    open_deals = "update marts.fct_opportunity set stage = 'open', closed_on = null"
    no_rows = "delete from marts.fct_crm_erp_match"

    with changed(worked_example_marts, open_deals, no_rows):
        with_sales = one(worked_example_marts, MARCH)
        with changed(worked_example_marts, "delete from marts.fct_invoice_line"):
            without_sales = one(worked_example_marts, MARCH)

    assert values_of(with_sales, ("deals_won", "deals_lost", "win_rate", "crm_won_amount")) == {
        "deals_won": 0,
        "deals_lost": 0,
        "win_rate": None,
        "crm_won_amount": 0,
    }
    assert values_of(without_sales, (*CRM_KEYS, "win_rate")) == dict.fromkeys((*CRM_KEYS, "win_rate"))


def test_month_without_invoices(worked_example_marts):
    figures = one(worked_example_marts, FEBRUARY)

    empty = set(TERMS) - {"closes_on", "net_sales_at_close", "change_after_close"}
    assert values_of(figures, empty) == dict.fromkeys(empty)
    assert measures(worked_example_marts, [FEBRUARY], group_by=["region_code"]) == []


def test_sale_in_a_product_line_without_target_counts_only_as_without_target(worked_example_marts):
    # R16 has targets in two product lines. The March sale of 738.00 in a third line becomes a sale of R16.
    moved = "update marts.fct_invoice_line set sales_rep_code = 'R16' where invoice_number = '001004'"

    with changed(worked_example_marts, moved):
        total = one(worked_example_marts, MARCH)
        groups = measures(worked_example_marts, [MARCH], group_by=["sales_rep_code"])

    [of_rep] = [group for group in groups if group["sales_rep_code"] == "R16"]
    for figures in (total, of_rep):
        rounded = {**figures, "achievement": round_half_up(figures["achievement"], 4)}
        assert values_of(rounded, ("net_sales", *TARGET_KEYS)) == {
            "net_sales": Decimal("2656.80"),
            "target": Decimal("2100.00"),
            "net_sales_with_target": Decimal("1918.80"),
            "net_sales_without_target": Decimal("738.00"),
            "achievement": Decimal("0.9137"),
            "gap_to_target": Decimal("-181.20"),
        }


def test_month_with_returns_and_no_sales(worked_example_marts):
    with changed(worked_example_marts, "delete from marts.fct_invoice_line"):
        figures = one(worked_example_marts, MARCH)

    assert values_of(figures, ("gross_sales", "returns", "net_sales", "units", "valid_invoices")) == {
        "gross_sales": 0,
        "returns": Decimal("237.80"),
        "net_sales": Decimal("-237.80"),
        "units": 0,
        "valid_invoices": 0,
    }
    ratios = ("discount_rate", "average_order_value", "average_price_per_unit")
    assert values_of(figures, ratios) == dict.fromkeys(ratios)


@pytest.mark.parametrize(
    ("last_year", "same_month", "growth"),
    [
        ([], None, None),
        ([insert_sale("2025-03-05")], Decimal("0.00"), None),
        ([insert_sale("2025-03-05", discount="10.00")], Decimal("-10.00"), None),
        ([insert_sale("2025-03-05", gross="2500.00")], Decimal("2500.00"), Decimal("0.0627")),
    ],
    ids=["empty", "zero", "negative", "positive"],
)
def test_growth(worked_example_marts, last_year, same_month, growth):
    with changed(worked_example_marts, *last_year):
        figures = one(worked_example_marts, MARCH)

    assert (figures["same_month_last_year"], round_half_up(figures["growth"], 4)) == (same_month, growth)


def test_month_without_data_after_a_year_with_sales_has_shrunk_to_nothing(worked_example_marts):
    with changed(worked_example_marts, insert_sale("2025-02-05", gross="100.00")):
        figures = one(worked_example_marts, FEBRUARY)

    assert (figures["net_sales"], figures["growth"]) == (None, -1)


def test_several_months_with_the_last_one_after_as_of(worked_example_marts):
    several = one(worked_example_marts, MARCH, APRIL, MAY)
    later = one(worked_example_marts, MAY)

    assert several["year_to_date"] == Decimal("3070.90")
    assert several["net_sales_at_close"] is several["change_after_close"] is None
    assert (later["year_to_date"], later["same_month_last_year"], later["growth"]) == (None, None, None)


def test_time_measures_follow_the_month_and_the_other_groups(worked_example_marts):
    groups = measures(worked_example_marts, [MARCH, APRIL], group_by=["month", "sales_rep_code"])

    assert {(group["month"], group["sales_rep_code"]): group["year_to_date"] for group in groups} == {
        (MARCH, "R16"): Decimal("1918.80"),
        (MARCH, "R23"): Decimal("738.00"),
        (APRIL, "R16"): Decimal("2332.90"),
    }


@pytest.mark.parametrize(
    ("filters", "year_to_date", "same_month", "growth"),
    [
        ({"sales_rep_code": "R16"}, Decimal("2332.90"), Decimal("500.00"), Decimal("-0.1718")),
        ({"region_code": "SOUTH"}, Decimal("738.00"), Decimal("200.00"), Decimal("-1.0000")),
    ],
    ids=["rep", "region"],
)
def test_time_measures_keep_the_filters(worked_example_marts, filters, year_to_date, same_month, growth):
    last_year = [
        insert_sale("2025-04-06", gross="500.00", rep="R16"),
        insert_sale("2025-04-07", gross="200.00", rep="R23"),
    ]

    with changed(worked_example_marts, *last_year):
        figures = one(worked_example_marts, APRIL, **filters)

    found = (figures["year_to_date"], figures["same_month_last_year"], round_half_up(figures["growth"], 4))
    assert found == (year_to_date, same_month, growth)


def test_filter_on_product(worked_example_marts):
    figures = one(worked_example_marts, MARCH, product_code="P01")

    empty = (*TARGET_KEYS, *CRM_KEYS, "win_rate", "net_sales_at_close", "change_after_close")
    assert figures["net_sales"] == Decimal("951.20")
    assert values_of(figures, empty) == dict.fromkeys(empty)


def test_filters_take_several_values_and_months(worked_example_marts):
    figures = one(worked_example_marts, MARCH, APRIL, sales_rep_code={"R16", "R23"}, month=(MARCH,))

    assert figures["net_sales"] == Decimal("2656.80")


@pytest.mark.parametrize(
    "arguments",
    [
        {"group_by": ["customer_key"]},
        {"group_by": ["product_code"]},
        {"filters": {"status": "valid"}},
    ],
    ids=["group", "product group", "filter"],
)
def test_unknown_name(worked_example_marts, arguments):
    with pytest.raises(ValueError, match="customer_key|product_code|status"):
        measures(worked_example_marts, [MARCH], **arguments)


def test_filter_value_with_a_quote(worked_example_marts):
    figures = one(worked_example_marts, MARCH, sales_rep_code="R16' or '1' = '1")

    assert figures["net_sales"] is None


def test_published_as_of_and_last_closed_month(worked_example_marts):
    assert published_as_of(worked_example_marts) == date(2026, 4, 27)
    assert last_closed_month(worked_example_marts) == MARCH


def test_nothing_published_and_no_month_closed(worked_example_marts):
    no_run = "update ops.run set status = 'failed'"
    all_open = "update marts.fct_month_close set is_closed = false"

    with changed(worked_example_marts, no_run, all_open):
        assert published_as_of(worked_example_marts) is None
        assert last_closed_month(worked_example_marts) is None
        figures = one(worked_example_marts, MARCH)

    assert (figures["year_to_date"], figures["same_month_last_year"], figures["growth"]) == (None, None, None)


def test_round_half_up():
    assert round_half_up(Decimal("0.125"), 2) == Decimal("0.13")
    assert round_half_up(Decimal("-0.125"), 2) == Decimal("-0.13")
    assert round_half_up(None, 2) is None
