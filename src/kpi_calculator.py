"""KPI calculations.

The target rule lives here and only here. A combination is (month, sales representative,
product line) within the current selection, and it has a target when its summed target is
above zero. Achievement and gap compare the revenue of the combinations that have a target
with the targets of those combinations. The other revenue is "sales without target".
In a grouped table or chart the grouping column joins the combination, so that a row shows the
same figures as a selection filtered to its value.

A measure that cannot be computed is ``None``, never zero.
"""
import pandas as pd

TARGET_COMBINATION = ["Month", "Sales Representative", "Product Line"]


def has_target(df: pd.DataFrame) -> pd.Series:
    """Return, for each row, whether its combination has a target."""
    return df.groupby(TARGET_COMBINATION, dropna=False)["Target"].transform("sum") > 0


def summarize_by(df: pd.DataFrame, column: str) -> pd.DataFrame:
    """Apply the target rule to each value of *column*.

    Target, Achievement % (a ratio) and Gap to Target are NaN for a group without a target.
    """
    keys = TARGET_COMBINATION if column in TARGET_COMBINATION else [*TARGET_COMBINATION, column]
    flag = df.groupby(keys, dropna=False)["Target"].transform("sum") > 0
    parts = df.assign(**{
        "Revenue with Target": df["Revenue"].where(flag, 0.0),
        "Sales without Target": df["Revenue"].where(~flag, 0.0),
        "Target": df["Target"].where(flag, 0.0),
    })
    measures = ["Revenue", "Revenue with Target", "Sales without Target", "Target"]
    grouped = parts.groupby(column)[measures].sum().reset_index()
    grouped["Target"] = grouped["Target"].where(grouped["Target"] > 0)
    grouped["Achievement %"] = grouped["Revenue with Target"] / grouped["Target"]
    grouped["Gap to Target"] = grouped["Revenue with Target"] - grouped["Target"]
    return grouped


def total_revenue(df: pd.DataFrame) -> float:
    return float(df["Revenue"].sum())


def revenue_with_target(df: pd.DataFrame) -> float:
    return float(df.loc[has_target(df), "Revenue"].sum())


def sales_without_target(df: pd.DataFrame) -> float:
    return float(df.loc[~has_target(df), "Revenue"].sum())


def total_target(df: pd.DataFrame) -> float | None:
    flag = has_target(df)
    return float(df.loc[flag, "Target"].sum()) if flag.any() else None


def target_achievement(df: pd.DataFrame) -> float | None:
    target = total_target(df)
    return None if target is None else revenue_with_target(df) / target


def gap_to_target(df: pd.DataFrame) -> float | None:
    target = total_target(df)
    return None if target is None else revenue_with_target(df) - target


def total_opportunities(df: pd.DataFrame) -> int:
    return int(df["Opportunities"].sum())


def total_conversions(df: pd.DataFrame) -> int:
    return int(df["Conversions"].sum())


def conversion_rate(df: pd.DataFrame) -> float | None:
    opps = total_opportunities(df)
    return float(total_conversions(df) / opps) if opps != 0 else None


def total_units_sold(df: pd.DataFrame) -> int:
    return int(df["Units Sold"].sum())


def average_price_per_unit(df: pd.DataFrame) -> float | None:
    units = total_units_sold(df)
    return float(total_revenue(df) / units) if units != 0 else None


def discount_rate(df: pd.DataFrame) -> float | None:
    """Discounts divided by sales before discount, over sales with revenue above zero."""
    if df.empty:
        return None
    rows = df[(df["Revenue"] > 0) & (df["Discount"] < 1)]
    if rows.empty:
        return None
    gross = rows["Revenue"] / (1 - rows["Discount"])
    return float((gross * rows["Discount"]).sum() / gross.sum())


def best_by_revenue(df: pd.DataFrame, column: str) -> str:
    if df.empty or column not in df.columns:
        return "N/A"
    return str(df.groupby(column)["Revenue"].sum().idxmax())


def best_region(df: pd.DataFrame) -> str:
    return best_by_revenue(df, "Region")


def best_product_line(df: pd.DataFrame) -> str:
    return best_by_revenue(df, "Product Line")


def best_channel(df: pd.DataFrame) -> str:
    return best_by_revenue(df, "Channel")


def compute_all(df: pd.DataFrame) -> dict:
    return {
        "total_revenue": total_revenue(df),
        "total_target": total_target(df),
        "target_achievement": target_achievement(df),
        "gap_to_target": gap_to_target(df),
        "sales_without_target": sales_without_target(df),
        "total_opportunities": total_opportunities(df),
        "total_conversions": total_conversions(df),
        "conversion_rate": conversion_rate(df),
        "total_units_sold": total_units_sold(df),
        "average_price_per_unit": average_price_per_unit(df),
        "discount_rate": discount_rate(df),
        "best_region": best_region(df),
        "best_product_line": best_product_line(df),
        "best_channel": best_channel(df),
    }
