"""Every generated file obeys its contract in contracts/."""

import json
import re
from datetime import date, timedelta
from decimal import Decimal

import openpyxl
import pytest

from simulator.build import build_world
from tests.simulator.helpers import ROOT, invoice_rows, read_csv

ROW_RULES = {
    "gross_amount = units * unit_price": lambda row: (
        Decimal(row["gross_amount"]) == int(row["units"]) * Decimal(row["unit_price"])
    ),
    "discount_amount <= gross_amount": lambda row: Decimal(row["discount_amount"]) <= Decimal(row["gross_amount"]),
    "tax_amount <= gross_amount - discount_amount": lambda row: (
        Decimal(row["tax_amount"]) <= Decimal(row["gross_amount"]) - Decimal(row["discount_amount"])
    ),
}
FORMS = {
    "integer": r"\d+",
    "money": r"\d+\.\d{2}",
    "date": r"\d{4}-\d{2}-\d{2}",
    "tax_id": r"[A-Z0-9]{14}",
    "text": r".+",
}


def contract(name):
    return json.loads((ROOT / "contracts" / f"{name}.json").read_text(encoding="utf-8"))


def assert_value(column, value):
    name = column["name"]
    if value == "":
        assert column["nullable"], f"{name} is empty"
        return
    assert re.fullmatch(FORMS[column["type"]], value), f"{name}={value}"
    if column["type"] == "date":
        date.fromisoformat(value)
    if "pattern" in column:
        assert re.fullmatch(column["pattern"], value), f"{name}={value}"
    if "allowed" in column:
        assert value in column["allowed"], f"{name}={value}"
    if "minimum" in column:
        assert Decimal(value) >= Decimal(column["minimum"]), f"{name}={value}"


@pytest.mark.parametrize("name", ["erp_invoice_lines", "erp_cancellations", "erp_returns"])
def test_csv_files(default_run, name):
    rules = contract(name)
    prefix = name.removeprefix("erp_")
    files = sorted((default_run.out / "landing" / "erp").glob(f"*/{prefix}_*"))
    header = ";".join(column["name"] for column in rules["columns"])

    assert files
    for path in files:
        match = re.fullmatch(rules["file_pattern"], path.name)
        assert match, path.name
        year, week = match.group(1).split("-W")
        monday = date.fromisocalendar(int(year), int(week), 1)
        assert path.parent.name == str(monday + timedelta(days=7))

        content = path.read_bytes()
        assert b"\r" not in content
        assert content.decode("utf-8").split("\n")[0] == header
        rows = read_csv(path)
        keys = [tuple(row[column] for column in rules["key"]) for row in rows]
        assert len(keys) == len(set(keys))
        for row in rows:
            for column in rules["columns"]:
                assert_value(column, row[column["name"]])
            for rule in rules["row_rules"]:
                assert ROW_RULES[rule](row), f"{rule} fails for {row}"
            if "invoice_date" in row:
                assert str(monday) <= row["invoice_date"] <= str(monday + timedelta(days=6))


def test_invoice_lines_name_their_deal_and_customer(default_run):
    as_of = date(2026, 12, 21)  # A Monday, so every earlier invoice is delivered.
    expected = {
        (invoice.invoice_number, str(line.line_number)): (invoice.opportunity_id, invoice.customer_tax_id)
        for invoice in build_world(42, as_of).invoices
        if invoice.invoice_date < as_of
        for line in invoice.lines
    }
    delivered = {
        (row["invoice_number"], row["line_number"]): (row["deal_ref"], row["customer_tax_id"])
        for row in invoice_rows(default_run.out / "landing")
    }

    assert delivered == expected


def test_invoice_numbers_are_in_delivery_order(default_run):
    files = sorted((default_run.out / "landing" / "erp").glob("*/invoice_lines_*"))
    numbers = list(dict.fromkeys(row["invoice_number"] for path in files for row in read_csv(path)))

    assert numbers == [f"{number:06d}" for number in range(1001, 1001 + len(numbers))]


def test_workbooks(default_run):
    rules = contract("targets")
    files = sorted((default_run.out / "landing" / "targets").glob("*/*"))

    assert len(files) == 2
    for path in files:
        match = re.fullmatch(rules["file_pattern"], path.name)
        assert match, path.name
        workbook = openpyxl.load_workbook(path)
        assert workbook.sheetnames == [rules["sheet"]]
        header, *rows = workbook[rules["sheet"]].iter_rows(values_only=True)
        codes = len(rules["columns"])
        assert list(header[:codes]) == [column["name"] for column in rules["columns"]]
        months = rules["month_columns"]
        pattern = months["pattern"].replace("{year}", match.group(1))
        assert len(set(header[codes:])) == months["count"] == len(header[codes:])
        assert all(re.fullmatch(pattern, month) for month in header[codes:])
        assert len({row[:codes] for row in rows}) == len(rows)
        for row in rows:
            for column, value in zip(rules["columns"], row[:codes], strict=True):
                assert_value(column, value)
            for value in row[codes:]:
                assert isinstance(value, int | float)
                assert Decimal(str(value)) >= Decimal(months["minimum"])
