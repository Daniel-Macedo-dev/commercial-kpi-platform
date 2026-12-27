"""Read the data contracts of ``contracts/*.json``, the authority on what each source delivers."""

import json
import re
from collections.abc import Callable
from dataclasses import dataclass, replace
from decimal import Decimal
from pathlib import Path

from pipeline.parsing import TYPES

CONTRACTS = Path(__file__).resolve().parents[1] / "contracts"

# Each text a contract may write in "row_rules", with the function that checks a row whose values are all good.
ROW_RULES = {
    "gross_amount = units * unit_price": lambda row: row["gross_amount"] == row["units"] * row["unit_price"],
    "discount_amount <= gross_amount": lambda row: row["discount_amount"] <= row["gross_amount"],
    "tax_amount <= gross_amount - discount_amount": lambda row: (
        row["tax_amount"] <= row["gross_amount"] - row["discount_amount"]
    ),
    "closed_at is null exactly when stage = open": lambda row: (row["closed_at"] is None) == (row["stage"] == "open"),
}


class ContractError(ValueError):
    """A contract that this program does not understand."""


@dataclass(frozen=True)
class Column:
    name: str
    type: str
    nullable: bool
    minimum: Decimal | None = None
    allowed: tuple[str, ...] | None = None
    pattern: re.Pattern | None = None
    # Only for the type "list":
    items: tuple["Column", ...] = ()
    min_items: int = 0
    unique_by: tuple[str, ...] = ()


@dataclass(frozen=True)
class RowRule:
    text: str
    holds: Callable[[dict], bool]


@dataclass(frozen=True)
class MonthColumns:
    """Columns named after the months of the year of the file."""

    pattern: str
    count: int
    column: Column

    def of_year(self, year):
        pattern = re.compile(self.pattern.replace("{year}", year))
        names = [name for name in (f"{year}-{month:02d}" for month in range(1, 13)) if pattern.fullmatch(name)]
        if len(names) != self.count:
            raise ContractError(f"month_columns: the pattern gives {len(names)} months of {year}, not {self.count}")
        return tuple(replace(self.column, name=name) for name in names)


@dataclass(frozen=True)
class Contract:
    name: str
    source: str
    format: str
    key: tuple[str, ...]
    columns: tuple[Column, ...]
    row_rules: tuple[RowRule, ...]
    # Only for files:
    file_pattern: re.Pattern | None = None
    delimiter: str | None = None
    sheet: str | None = None
    month_columns: MonthColumns | None = None
    # Only for an API:
    endpoint: str | None = None

    def columns_for(self, period):
        """Every column of a file of this period, in the order of the contract."""
        return self.columns + (self.month_columns.of_year(period) if self.month_columns else ())


def read_column(data, name=None):
    if data["type"] not in TYPES:
        raise ContractError(f"unknown type: {data['type']}")
    return Column(
        name=name or data["name"],
        type=data["type"],
        nullable=data["nullable"],
        minimum=Decimal(data["minimum"]) if "minimum" in data else None,
        allowed=tuple(data["allowed"]) if "allowed" in data else None,
        pattern=re.compile(data["pattern"], re.ASCII) if "pattern" in data else None,
        items=tuple(read_column(item) for item in data.get("items", [])),
        min_items=data.get("min_items", 0),
        unique_by=tuple(data.get("unique_by", [])),
    )


def read_row_rule(text):
    if text not in ROW_RULES:
        raise ContractError(f"unknown row rule: {text}")
    return RowRule(text, ROW_RULES[text])


def read_month_columns(data):
    # The pattern names the columns, so it is not a rule for their values.
    values = {key: value for key, value in data.items() if key != "pattern"}
    return MonthColumns(data["pattern"], data["count"], read_column(values, name="month"))


def read_contract(path):
    data = json.loads(path.read_text(encoding="utf-8"))
    try:
        return Contract(
            name=data["name"],
            source=data["source"],
            format=data["format"],
            key=tuple(data["key"]),
            columns=tuple(read_column(column) for column in data["columns"]),
            row_rules=tuple(read_row_rule(text) for text in data["row_rules"]),
            file_pattern=re.compile(data["file_pattern"], re.ASCII) if "file_pattern" in data else None,
            delimiter=data.get("delimiter"),
            sheet=data.get("sheet"),
            month_columns=read_month_columns(data["month_columns"]) if "month_columns" in data else None,
            endpoint=data.get("endpoint"),
        )
    except ContractError as error:
        raise ContractError(f"contract {path.stem}: {error}") from None


def load_contracts(folder=CONTRACTS):
    """Every contract by name. One that is not understood stops the program: a rule is never left out in silence."""
    contracts = [read_contract(path) for path in sorted(folder.glob("*.json"))]
    return {contract.name: contract for contract in contracts}
