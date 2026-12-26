"""The worked example must obey the contracts, add up, and match the definitions document."""

import json
import re
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
EXAMPLE = ROOT / "tests" / "fixtures" / "worked_example"
INPUTS = json.loads((EXAMPLE / "inputs.json").read_text(encoding="utf-8"))
EXPECTED = json.loads((EXAMPLE / "expected.json").read_text(encoding="utf-8"))

ERP_INPUTS = ("invoice_lines", "cancellations", "returns")
INPUT_CONTRACTS = {
    "invoice_lines": "erp_invoice_lines",
    "cancellations": "erp_cancellations",
    "returns": "erp_returns",
    "accounts": "crm_accounts",
    "territory_assignments": "crm_territory_assignments",
    "sales_reps": "crm_sales_reps",
    "deals": "crm_opportunities",
}
DELIVERY_METADATA = {"file_week", "version", "received_on"}
ROW_RULES = {
    "gross_amount = units * unit_price": lambda row: (
        Decimal(row["gross_amount"]) == row["units"] * Decimal(row["unit_price"])
    ),
    "discount_amount <= gross_amount": lambda row: Decimal(row["discount_amount"]) <= Decimal(row["gross_amount"]),
    "tax_amount <= gross_amount - discount_amount": lambda row: (
        Decimal(row["tax_amount"]) <= Decimal(row["gross_amount"]) - Decimal(row["discount_amount"])
    ),
    "closed_at is null exactly when stage = open": lambda row: (row["closed_at"] is None) == (row["stage"] == "open"),
}
NOT_IN_DEFINITIONS = {"closes_on", "units", "valid_invoices", "deals_won", "deals_lost"}


def read_definitions():
    return (ROOT / "docs" / "definitions.md").read_text(encoding="utf-8")


def normalise_tax_id(value):
    return re.sub(r"[./\- ]", "", value).upper()


def check_digit(characters):
    total = sum((ord(character) - 48) * (2 + place % 8) for place, character in enumerate(reversed(characters)))
    remainder = total % 11
    return "0" if remainder < 2 else str(11 - remainder)


def check_digits(base):
    first = check_digit(base)
    return first + check_digit(base + first)


def tax_ids_in(node):
    if isinstance(node, dict):
        for key, value in node.items():
            if "tax_id" in key and value is not None:
                yield value
            else:
                yield from tax_ids_in(value)
    elif isinstance(node, list):
        for item in node:
            yield from tax_ids_in(item)


def assert_type(column, value):
    kind = column["type"]
    if kind == "integer":
        assert type(value) is int
        return
    assert isinstance(value, str) and value, f"{column['name']} must be a non-empty string"
    if kind == "money":
        assert re.fullmatch(r"-?\d+\.\d{2}", value)
    elif kind == "date":
        assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", value)
        date.fromisoformat(value)
    elif kind == "tax_id":
        assert re.fullmatch(r"[A-Z0-9]{14}", normalise_tax_id(value))
    elif kind == "timestamp":
        assert re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", value)
        datetime.fromisoformat(value)
    else:
        assert kind == "text", f"unknown type {kind}"


def read_contract(name):
    return json.loads((ROOT / "contracts" / f"{name}.json").read_text(encoding="utf-8"))


def assert_value(column, value):
    name = column["name"]
    if value is None:
        assert column["nullable"], f"{name} is empty"
        return
    if column["type"] == "list":
        assert isinstance(value, list) and len(value) >= column["min_items"], f"{name}={value}"
        for item in value:
            assert_row(column["items"], item)
        keys = [tuple(item[part] for part in column["unique_by"]) for item in value]
        assert len(keys) == len(set(keys)), f"repeated {column['unique_by']} in {value}"
        return
    assert_type(column, value)
    if "pattern" in column:
        assert re.fullmatch(column["pattern"], value), f"{name}={value}"
    if "allowed" in column:
        assert value in column["allowed"], f"{name}={value}"
    if "minimum" in column:
        assert Decimal(str(value)) >= Decimal(column["minimum"]), f"{name}={value}"


def assert_row(columns, row, extra=frozenset()):
    """The row has exactly the columns of the contract and the extra fields, and every column value is good."""
    assert set(row) == {column["name"] for column in columns} | set(extra), f"wrong columns in {row}"
    for column in columns:
        assert_value(column, row[column["name"]])


def shown(value):
    """Write a value of expected.json the way the definitions document writes it, without sign."""
    number = Decimal(value)
    if number.as_tuple().exponent == -4:
        return f"{abs(number) * 100:.2f}%"
    return f"{abs(number):,.2f}"


def appears(value, text):
    """True when the value is in the text and is not only a part of a longer number."""
    return re.search(rf"(?<!\d)(?<!\d[.,]){re.escape(value)}(?!\d|[.,]\d|%)", text) is not None


@pytest.mark.parametrize(("input_name", "contract_name"), INPUT_CONTRACTS.items())
def test_input_rows_obey_their_contract(input_name, contract_name):
    contract = read_contract(contract_name)
    unknown_rules = set(contract["row_rules"]) - set(ROW_RULES)
    assert not unknown_rules, f"row rules this test does not know: {unknown_rules}"

    rows = INPUTS[input_name]
    assert rows
    for row in rows:
        assert_row(contract["columns"], row, DELIVERY_METADATA if input_name in ERP_INPUTS else frozenset())
        for rule in contract["row_rules"]:
            assert ROW_RULES[rule](row), f"{rule} fails for {row}"


@pytest.mark.parametrize("input_name", ERP_INPUTS)
def test_erp_delivery_fields(input_name):
    for row in INPUTS[input_name]:
        assert_type({"name": "received_on", "type": "date"}, row.get("received_on"))
        assert type(row.get("version")) is int and row["version"] >= 1, row
        assert re.fullmatch(r"\d{4}-W\d{2}", row.get("file_week", "")), row
        if row["version"] == 1:
            week = (date.fromisoformat(row["received_on"]) - timedelta(weeks=1)).isocalendar()
            assert row["file_week"] == f"{week.year}-W{week.week:02d}", row


def test_target_rows_obey_their_contract():
    contract = read_contract("targets")
    month_columns = contract["month_columns"]
    amount = {"name": "target_amount", **{key: month_columns[key] for key in ("type", "nullable", "minimum")}}

    assert INPUTS["targets"]
    for row in INPUTS["targets"]:
        names = {column["name"] for column in contract["columns"]}
        assert set(row) == names | {"month", "target_amount", "version", "received_on"}, f"wrong columns in {row}"
        for column in contract["columns"]:
            assert_value(column, row[column["name"]])
        assert re.fullmatch(month_columns["pattern"].format(year=row["month"][:4]), row["month"]), row
        assert_value(amount, row["target_amount"])
        assert_type({"name": "received_on", "type": "date"}, row["received_on"])
        assert type(row["version"]) is int and row["version"] >= 1, row


def test_crm_references_exist():
    accounts = {row["account_id"] for row in INPUTS.get("accounts", [])}
    reps = {row["sales_rep_code"] for row in INPUTS["sales_reps"] if isinstance(row, dict)}
    for deal in INPUTS["deals"]:
        assert deal.get("account_id") in accounts, deal["opportunity_id"]
        assert deal["sales_rep_code"] in reps, deal["opportunity_id"]
    assert INPUTS.get("territory_assignments")
    for assignment in INPUTS["territory_assignments"]:
        assert assignment["account_id"] in accounts, assignment


def test_april_time_measures():
    april = EXPECTED["cases"]["april_total"]
    total = Decimal(EXPECTED["cases"]["march_total"]["net_sales"]) + Decimal(april["net_sales"])
    assert Decimal(april["year_to_date"]) == total
    # The example has no 2025 data, so there is nothing to compare with.
    assert april["same_month_last_year"] is None
    assert april["growth"] is None


def test_net_sales_adds_up_in_every_case_that_has_the_parts():
    parts = {"gross_sales", "discounts", "taxes", "returns", "net_sales"}
    checked = 0
    for name, case in EXPECTED["cases"].items():
        if not parts <= set(case):
            continue
        net = Decimal(case["gross_sales"]) - Decimal(case["discounts"])
        net -= Decimal(case["taxes"]) + Decimal(case["returns"])
        assert net == Decimal(case["net_sales"]), name
        checked += 1
    assert checked >= 2


@pytest.mark.parametrize(("month", "total"), [("2026-03", "1045.00"), ("2026-04", "-600.00")])
def test_comparison_rows_add_up(month, total):
    amounts = [Decimal(row["difference_amount"]) for row in EXPECTED["comparison_rows"] if row["month"] == month]
    assert sum(amounts) == Decimal(total)


@pytest.mark.parametrize(("base", "digits"), [("12ABC34501DE", "35"), ("112223330001", "81")])
def test_check_digit_calculation(base, digits):
    assert check_digits(base) == digits


def test_every_tax_id_in_the_inputs_has_wrong_check_digits():
    tax_ids = [normalise_tax_id(value) for value in tax_ids_in(INPUTS)]
    assert tax_ids
    for tax_id in tax_ids:
        assert len(tax_id) == 14, tax_id
        assert tax_id[12:] != check_digits(tax_id[:12]), f"{tax_id} could belong to a real company"


@pytest.mark.parametrize(
    ("value", "text", "found"),
    [
        ("20.00", "a rest of 20.00.", True),
        ("20.00", "| −20.00 |", True),
        ("20.00", "1,020.00", False),
        ("20.00", "120.00", False),
        ("20.00", "20.001", False),
        ("20.00", "20.00%", False),
        ("4.59%", "14.59%", False),
    ],
)
def test_value_match_is_bounded(value, text, found):
    assert appears(value, text) is found


@pytest.mark.parametrize("name", [key for key in EXPECTED["cases"]["march_total"] if key not in NOT_IN_DEFINITIONS])
def test_march_value_is_in_the_definitions(name):
    value = shown(EXPECTED["cases"]["march_total"][name])
    assert appears(value, read_definitions()), f"{name} ({value}) is not in docs/definitions.md"


def test_net_column_of_march_by_hand_adds_up():
    section = re.search(r"^## March by hand$(.*?)(?=^## |\Z)", read_definitions(), re.MULTILINE | re.DOTALL)
    assert section, "docs/definitions.md has no 'March by hand' section"
    table = [
        [cell.strip() for cell in line.strip().strip("|").split("|")]
        for line in section.group(1).splitlines()
        if line.startswith("|")
    ]
    header, _separator, *rows = table
    net = header.index("Net")

    def amount(row):
        return Decimal(row[net].strip("*").replace("−", "-").replace(",", ""))

    lines = [amount(row) for row in rows if not row[0].startswith("**")]
    totals = [amount(row) for row in rows if row[0].startswith("**")]
    assert sum(lines) == Decimal("2656.80")
    assert totals == [Decimal("2656.80")]
