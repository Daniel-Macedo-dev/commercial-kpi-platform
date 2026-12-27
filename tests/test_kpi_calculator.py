import json
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

import pandas as pd
import pytest

from src.data_cleaning import clean
from src.data_loader import load_default
from src.kpi_calculator import (
    average_price_per_unit,
    best_channel,
    best_product_line,
    best_region,
    compute_all,
    conversion_rate,
    discount_rate,
    gap_to_target,
    sales_without_target,
    summarize_by,
    target_achievement,
    total_conversions,
    total_opportunities,
    total_revenue,
    total_target,
    total_units_sold,
)

EXAMPLE_DIR = Path(__file__).resolve().parent / "fixtures" / "worked_example"


@pytest.fixture
def sample_df() -> pd.DataFrame:
    return pd.DataFrame({
        "Month": ["2025-01", "2025-01", "2025-02"],
        "Sales Representative": ["Ana", "Bruno", "Ana"],
        "Product Line": ["Medical Devices", "Patient Care", "Medical Devices"],
        "Revenue": [100_000.0, 200_000.0, 150_000.0],
        "Target": [120_000.0, 180_000.0, 160_000.0],
        "Opportunities": [20, 30, 25],
        "Conversions": [10, 15, 20],
        "Units Sold": [50, 100, 75],
        "Region": ["North", "South", "North"],
    })


def _combinations(revenue: list[float], target: list[float], rep: list[str]) -> pd.DataFrame:
    return pd.DataFrame({
        "Month": ["2025-01"] * len(revenue),
        "Sales Representative": rep,
        "Product Line": ["Medical Devices"] * len(revenue),
        "Region": ["North"] * len(revenue),
        "Revenue": revenue,
        "Target": target,
    })


def test_total_revenue(sample_df: pd.DataFrame) -> None:
    assert total_revenue(sample_df) == 450_000.0


def test_total_target(sample_df: pd.DataFrame) -> None:
    assert total_target(sample_df) == 460_000.0


def test_target_achievement(sample_df: pd.DataFrame) -> None:
    assert target_achievement(sample_df) == pytest.approx(450_000 / 460_000)


def test_gap_to_target(sample_df: pd.DataFrame) -> None:
    assert gap_to_target(sample_df) == pytest.approx(-10_000.0)


def test_conversion_rate(sample_df: pd.DataFrame) -> None:
    # 45 conversions / 75 opportunities
    assert conversion_rate(sample_df) == pytest.approx(45 / 75)


def test_average_price_per_unit(sample_df: pd.DataFrame) -> None:
    # 450_000 revenue / 225 units
    assert average_price_per_unit(sample_df) == pytest.approx(450_000 / 225)


def test_best_region(sample_df: pd.DataFrame) -> None:
    # North: 100_000 + 150_000 = 250_000 > South: 200_000
    assert best_region(sample_df) == "North"


# ── Target rule ───────────────────────────────────────────────────────────────

def test_no_target_gives_none_never_zero() -> None:
    df = _combinations([100.0], [0.0], ["Ana"])
    assert total_target(df) is None
    assert target_achievement(df) is None
    assert gap_to_target(df) is None
    assert sales_without_target(df) == 100.0


def test_sales_without_target_stay_out_of_achievement() -> None:
    df = _combinations([80.0, 50.0], [100.0, 0.0], ["Ana", "Bruno"])
    assert total_revenue(df) == 130.0
    assert total_target(df) == 100.0
    assert target_achievement(df) == pytest.approx(0.8)
    assert gap_to_target(df) == pytest.approx(-20.0)
    assert sales_without_target(df) == 50.0


def test_every_row_of_a_combination_with_a_target_counts() -> None:
    df = _combinations([80.0, 40.0], [100.0, 0.0], ["Ana", "Ana"])
    assert target_achievement(df) == pytest.approx(1.2)
    assert sales_without_target(df) == 0.0


def test_group_without_target_has_no_achievement() -> None:
    df = _combinations([80.0, 50.0], [100.0, 0.0], ["Ana", "Bruno"])
    grouped = summarize_by(df, "Sales Representative").set_index("Sales Representative")
    assert grouped.loc["Ana", "Achievement %"] == pytest.approx(0.8)
    assert pd.isna(grouped.loc["Bruno", ["Target", "Achievement %", "Gap to Target"]]).all()
    assert grouped.loc["Bruno", "Sales without Target"] == 50.0


@pytest.mark.parametrize("column", ["Region", "Channel", "Product Line", "Sales Representative", "Month"])
def test_grouped_row_matches_the_headline_figures_of_that_value(column: str) -> None:
    raw = load_default()
    # Every sample row has a target, so only the edit below takes targets away.
    assert (raw["Target"] > 0).all()
    raw.loc[raw["Region"] == "North", "Target"] = 0
    frame = clean(raw)
    headline = {
        "Revenue": total_revenue,
        "Target": total_target,
        "Achievement %": target_achievement,
        "Gap to Target": gap_to_target,
        "Sales without Target": sales_without_target,
    }

    grouped = summarize_by(frame, column).set_index(column)

    assert set(grouped.index) == set(frame[column])
    for value, row in grouped.iterrows():
        selection = frame[frame[column] == value]
        for name, measure in headline.items():
            expected = measure(selection)
            if expected is None:
                assert pd.isna(row[name]), (value, name)
            else:
                assert row[name] == pytest.approx(expected), (value, name)


def test_conversion_rate_zero_opportunities() -> None:
    df = pd.DataFrame({"Opportunities": [0], "Conversions": [0], "Revenue": [0.0]})
    assert conversion_rate(df) is None


def test_average_price_per_unit_zero_units() -> None:
    df = pd.DataFrame({"Revenue": [1000.0], "Units Sold": [0]})
    assert average_price_per_unit(df) is None


# ── total_opportunities ───────────────────────────────────────────────────────

def test_total_opportunities(sample_df: pd.DataFrame) -> None:
    # 20 + 30 + 25
    assert total_opportunities(sample_df) == 75


# ── total_conversions ─────────────────────────────────────────────────────────

def test_total_conversions(sample_df: pd.DataFrame) -> None:
    # 10 + 15 + 20
    assert total_conversions(sample_df) == 45


# ── total_units_sold ──────────────────────────────────────────────────────────

def test_total_units_sold(sample_df: pd.DataFrame) -> None:
    # 50 + 100 + 75
    assert total_units_sold(sample_df) == 225


# ── discount_rate ─────────────────────────────────────────────────────────────

def test_discount_rate_weighs_big_sales_more() -> None:
    # Gross 1000 and 100, discounts 100 and 50: 150 / 1100
    df = pd.DataFrame({"Revenue": [900.0, 50.0], "Discount": [0.10, 0.50]})
    assert discount_rate(df) == pytest.approx(150 / 1100)


def test_discount_rate_ignores_rows_without_a_sale() -> None:
    df = pd.DataFrame({"Revenue": [900.0, 0.0, -100.0, 10.0], "Discount": [0.10, 0.9, 0.9, 1.0]})
    assert discount_rate(df) == pytest.approx(0.10)


def test_discount_rate_without_a_qualifying_row() -> None:
    assert discount_rate(pd.DataFrame()) is None
    assert discount_rate(pd.DataFrame({"Revenue": [0.0], "Discount": [0.1]})) is None


# ── best_product_line ─────────────────────────────────────────────────────────

def test_best_product_line() -> None:
    df = pd.DataFrame({
        "Product Line": ["Medical Devices", "Patient Care", "Medical Devices"],
        "Revenue": [80_000.0, 200_000.0, 50_000.0],
    })
    # Patient Care: 200_000; Medical Devices: 130_000
    assert best_product_line(df) == "Patient Care"


# ── best_channel ──────────────────────────────────────────────────────────────

def test_best_channel() -> None:
    df = pd.DataFrame({
        "Channel": ["Hospital", "Retail", "Hospital"],
        "Revenue": [100_000.0, 150_000.0, 80_000.0],
    })
    # Hospital: 180_000; Retail: 150_000
    assert best_channel(df) == "Hospital"


# ── compute_all ───────────────────────────────────────────────────────────────

_COMPUTE_ALL_DF = pd.DataFrame({
    "Month": ["2025-01"],
    "Sales Representative": ["Ana"],
    "Revenue": [100_000.0],
    "Target": [90_000.0],
    "Opportunities": [20],
    "Conversions": [10],
    "Units Sold": [50],
    "Discount": [0.10],
    "Region": ["North"],
    "Product Line": ["Medical Devices"],
    "Channel": ["Hospital"],
})

_EXPECTED_KEYS = {
    "total_revenue", "total_target", "target_achievement", "gap_to_target", "sales_without_target",
    "total_opportunities", "total_conversions", "conversion_rate",
    "total_units_sold", "average_price_per_unit", "discount_rate",
    "best_region", "best_product_line", "best_channel",
}


def test_compute_all_returns_expected_keys() -> None:
    assert set(compute_all(_COMPUTE_ALL_DF).keys()) == _EXPECTED_KEYS


def test_compute_all_values_correct() -> None:
    result = compute_all(_COMPUTE_ALL_DF)
    assert result["total_revenue"] == pytest.approx(100_000.0)
    assert result["total_target"] == pytest.approx(90_000.0)
    assert result["target_achievement"] == pytest.approx(100_000 / 90_000)
    assert result["gap_to_target"] == pytest.approx(10_000.0)
    assert result["sales_without_target"] == 0.0
    assert result["total_opportunities"] == 20
    assert result["total_conversions"] == 10
    assert result["conversion_rate"] == pytest.approx(0.5)
    assert result["total_units_sold"] == 50
    assert result["average_price_per_unit"] == pytest.approx(2_000.0)
    assert result["discount_rate"] == pytest.approx(0.10)
    assert result["best_region"] == "North"
    assert result["best_product_line"] == "Medical Devices"
    assert result["best_channel"] == "Hospital"


# ── Worked example ────────────────────────────────────────────────────────────

# Term of expected.json -> KPI that must equal it.
_TERMS = {
    "net_sales": "total_revenue",
    "target": "total_target",
    "achievement": "target_achievement",
    "gap_to_target": "gap_to_target",
    "net_sales_without_target": "sales_without_target",
    "units": "total_units_sold",
    "win_rate": "conversion_rate",
    "discount_rate": "discount_rate",
}


def _current(records: list[dict]) -> list[dict]:
    """Keep the highest version received of each weekly file."""
    latest: dict[str, int] = {}
    for record in records:
        latest[record["file_week"]] = max(record["version"], latest.get(record["file_week"], 0))
    return [record for record in records if record["version"] == latest[record["file_week"]]]


def _example_frame() -> pd.DataFrame:
    """The worked example as the 12 columns of the dashboard."""
    data = json.loads((EXAMPLE_DIR / "inputs.json").read_text(encoding="utf-8"))
    reps = {rep["sales_rep_code"]: rep for rep in data["sales_reps"]}
    cancelled = {item["invoice_number"] for item in _current(data["cancellations"])}
    lines = _current(data["invoice_lines"])

    def row(date: str, rep: str, region: str, line: str, product: str, **values: float) -> dict:
        return {
            "Date": date, "Region": region, "Channel": reps[rep]["channel_code"], "Product Line": line,
            "Product": product, "Sales Representative": rep,
            "Revenue": 0.0, "Target": 0.0, "Opportunities": 0, "Conversions": 0, "Units Sold": 0, "Discount": 0.0,
        } | values

    def amounts(record: dict) -> tuple[Decimal, Decimal]:
        gross, discount = Decimal(record["gross_amount"]), Decimal(record["discount_amount"])
        return gross - discount - Decimal(record["tax_amount"]), discount / gross

    rows = []
    for record in lines:
        if record["invoice_number"] in cancelled:
            continue
        rep = record["sales_rep_code"]
        revenue, discount = amounts(record)
        rows.append(row(
            record["invoice_date"], rep, reps[rep]["region_code"],
            data["product_lines"][record["product_code"]], record["product_code"],
            **{"Revenue": float(revenue), "Discount": float(discount), "Units Sold": record["units"]},
        ))

    for record in _current(data["returns"]):
        rep = record["sales_rep_code"]
        revenue, discount = amounts(record)
        rows.append(row(
            record["posted_on"], rep, reps[rep]["region_code"],
            data["product_lines"][record["product_code"]], record["product_code"],
            Revenue=-float(revenue), Discount=float(discount),
        ))

    for target in data["targets"]:
        rep = target["sales_rep_code"]
        rows.append(row(
            f"{target['month']}-01", rep, reps[rep]["region_code"], target["product_line_code"], "-",
            Target=float(target["target_amount"]),
        ))

    for deal in data["deals"]:
        if deal["closed_at"] is None:
            continue
        closed = pd.Timestamp(deal["closed_at"]).tz_convert("America/Sao_Paulo")
        product = deal["items"][0]["product_code"]
        rep = deal["sales_rep_code"]
        rows.append(row(
            closed.strftime("%Y-%m-%d"), rep, reps[rep]["region_code"],
            data["product_lines"][product], product,
            Opportunities=1, Conversions=int(deal["stage"] == "won"),
        ))

    return pd.DataFrame(rows)


_CASE_FILTERS = {
    "march_total": {"Month": "2026-03"},
    "march_southeast": {"Month": "2026-03", "Region": "SOUTHEAST"},
    "march_medical_devices": {"Month": "2026-03", "Product Line": "MEDICAL_DEVICES"},
    "march_rep_without_target": {"Month": "2026-03", "Sales Representative": None},
    "april_total": {"Month": "2026-04"},
}


@pytest.mark.parametrize("case", list(_CASE_FILTERS))
def test_worked_example(case: str) -> None:
    expected = json.loads((EXAMPLE_DIR / "expected.json").read_text(encoding="utf-8"))["cases"][case]
    frame = clean(_example_frame())
    for column, value in _CASE_FILTERS[case].items():
        frame = frame[frame[column] == (expected["sales_rep_code"] if value is None else value)]

    kpis = compute_all(frame)

    compared = [term for term in _TERMS if term in expected]
    assert compared
    for term in compared:
        actual = kpis[_TERMS[term]]
        if expected[term] is None:
            assert actual is None, term
        elif isinstance(expected[term], str):
            wanted = Decimal(expected[term])
            assert Decimal(str(actual)).quantize(wanted, rounding=ROUND_HALF_UP) == wanted, term
        else:
            assert actual == expected[term], term
