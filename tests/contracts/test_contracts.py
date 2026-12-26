"""The data contracts, the seed codes and the documentation must agree with each other."""

import csv
import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
CONTRACTS = {
    path.stem: json.loads(path.read_text(encoding="utf-8"))
    for path in sorted((ROOT / "contracts").glob("*.json"))
}
TYPES = ("text", "integer", "money", "date", "timestamp", "tax_id", "list")
SEED_SIZES = {"product_lines": 5, "products": 20, "regions": 5, "channels": 5}
SEED_KEYS = {
    "product_lines": "product_line_code",
    "products": "product_code",
    "regions": "region_code",
    "channels": "channel_code",
}


def read_seed(name):
    with (ROOT / "warehouse" / "seeds" / f"{name}.csv").open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def seed_codes(name):
    return {row[SEED_KEYS[name]] for row in read_seed(name)}


def walk_columns(columns):
    for column in columns:
        yield column
        yield from walk_columns(column.get("items", []))


def all_columns():
    for contract in CONTRACTS.values():
        yield from walk_columns(contract["columns"])


def test_the_expected_contracts_are_present():
    assert set(CONTRACTS) == {
        "crm_accounts",
        "crm_opportunities",
        "crm_sales_reps",
        "crm_territory_assignments",
        "erp_cancellations",
        "erp_invoice_lines",
        "erp_returns",
        "targets",
    }


@pytest.mark.parametrize("stem", CONTRACTS)
def test_contract_has_the_required_fields(stem):
    contract = CONTRACTS[stem]
    for field in ("name", "source", "format", "key", "columns"):
        assert contract.get(field), f"{stem}: {field} is missing or empty"
    assert contract["name"] == stem


@pytest.mark.parametrize("stem", CONTRACTS)
def test_key_columns_are_columns(stem):
    contract = CONTRACTS[stem]
    names = [column["name"] for column in contract["columns"]]
    assert len(names) == len(set(names))
    assert set(contract["key"]) <= set(names)


def test_every_type_is_a_known_type():
    used = [column["type"] for column in all_columns()]
    used += [contract["month_columns"]["type"] for contract in CONTRACTS.values() if "month_columns" in contract]
    assert used
    assert set(used) <= set(TYPES)


@pytest.mark.parametrize("type_name", TYPES)
def test_sources_document_explains_the_type(type_name):
    text = (ROOT / "docs" / "sources.md").read_text(encoding="utf-8")
    section = re.search(r"^## Column types$(.*?)(?=^## |\Z)", text, re.MULTILINE | re.DOTALL)
    assert section, "docs/sources.md has no 'Column types' section"
    row = re.search(rf"^\| `{type_name}` \|([^|\n]+)\|", section.group(1), re.MULTILINE)
    assert row, f"no row for `{type_name}` in the type table"
    assert len(row.group(1).split()) >= 3, f"`{type_name}` is listed but not explained"


@pytest.mark.parametrize(
    ("column_name", "seed"),
    [("product_line_code", "product_lines"), ("region_code", "regions"), ("channel_code", "channels")],
)
def test_allowed_codes_equal_the_seed_codes(column_name, seed):
    allowed = [column["allowed"] for column in all_columns() if column["name"] == column_name and "allowed" in column]
    assert allowed, f"no contract restricts {column_name}"
    for values in allowed:
        assert len(values) == len(set(values))
        assert set(values) == seed_codes(seed)


@pytest.mark.parametrize(("seed", "size"), SEED_SIZES.items())
def test_seed_has_the_expected_number_of_codes(seed, size):
    assert len(read_seed(seed)) == size
    assert len(seed_codes(seed)) == size


def test_seed_product_codes_match_the_contract_pattern():
    columns = [column for column in all_columns() if column["name"] == "product_code"]
    assert columns
    for column in columns:
        for code in seed_codes("products"):
            assert re.fullmatch(column["pattern"], code), f"{code} does not match {column['pattern']}"


def test_every_seed_product_belongs_to_a_seed_product_line():
    lines = seed_codes("product_lines")
    for product in read_seed("products"):
        assert product["product_line_code"] in lines, product["product_code"]
