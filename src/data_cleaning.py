import numpy as np
import pandas as pd

NUMERIC_COLUMNS = ["Revenue", "Target", "Opportunities", "Conversions", "Units Sold", "Discount"]
REQUIRED_COLUMNS = [
    "Date", "Region", "Channel", "Product Line", "Product",
    "Sales Representative", *NUMERIC_COLUMNS,
]


def clean(df: pd.DataFrame) -> pd.DataFrame:
    return clean_with_report(df)[0]


def clean_with_report(df: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, int]]:
    """Clean *df* and count what could not be read.

    The report maps a column name to a count, with only non-zero entries: for ``Date``,
    the rows left out; for a numeric column, the cells of the kept rows counted as 0.
    """
    df = df.copy()
    _check_required_columns(df)
    report: dict[str, int] = {}

    df["Date"] = pd.to_datetime(df["Date"], errors="coerce")
    null_dates = int(df["Date"].isna().sum())
    if null_dates:
        report["Date"] = null_dates
    df = df.dropna(subset=["Date"])

    for col in NUMERIC_COLUMNS:
        values = pd.to_numeric(df[col], errors="coerce")
        unreadable = ~np.isfinite(values.astype("float64"))
        if unreadable.any():
            report[col] = int(unreadable.sum())
            values = values.mask(unreadable, 0)
        df[col] = values

    df = _add_derived_columns(df)
    return df, report


def _check_required_columns(df: pd.DataFrame) -> None:
    missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
    if missing:
        raise ValueError(f"DataFrame is missing required columns: {missing}")


def _add_derived_columns(df: pd.DataFrame) -> pd.DataFrame:
    """Add the calendar and per-row ratio columns. A ratio that cannot be computed is NaN."""
    df["Month"] = df["Date"].dt.to_period("M").astype(str)
    df["Quarter"] = df["Date"].dt.to_period("Q").astype(str)
    df["Year"] = df["Date"].dt.year

    target = df["Target"].where(df["Target"] > 0)
    df["Target Achievement"] = df["Revenue"] / target
    df["Gap to Target"] = df["Revenue"] - target

    df["Conversion Rate"] = df["Conversions"] / df["Opportunities"].where(df["Opportunities"] != 0)
    df["Average Price per Unit"] = df["Revenue"] / df["Units Sold"].where(df["Units Sold"] != 0)

    return df
