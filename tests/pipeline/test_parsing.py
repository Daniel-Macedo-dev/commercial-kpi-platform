"""Every accepted form of a value, and every refused one with its reason."""

import json
import re
from datetime import UTC, date, datetime
from decimal import Decimal

import pytest

from pipeline.contracts import ContractError, load_contracts
from pipeline.parsing import Refused, parse_row, parse_value

NBSP = "\u00a0"
CONTRACTS = load_contracts()


def column(contract, name):
    return next(column for column in CONTRACTS[contract].columns if column.name == name)


UNIT_PRICE = column("erp_invoice_lines", "unit_price")  # money, at least 0.01
DISCOUNT = column("erp_invoice_lines", "discount_amount")  # money, at least 0.00
UNITS = column("erp_invoice_lines", "units")  # integer, at least 1
INVOICE_DATE = column("erp_invoice_lines", "invoice_date")
TAX_ID = column("erp_invoice_lines", "customer_tax_id")
REP = column("erp_invoice_lines", "sales_rep_code")
DEAL_REF = column("erp_invoice_lines", "deal_ref")  # optional text
INVOICE_NUMBER = column("erp_invoice_lines", "invoice_number")
UPDATED_AT = column("crm_accounts", "updated_at")
CLOSED_AT = column("crm_opportunities", "closed_at")  # optional timestamp
ACCOUNT_TAX_ID = column("crm_accounts", "tax_id")  # optional tax_id
REGION = column("crm_sales_reps", "region_code")
ITEMS = column("crm_opportunities", "items")
TARGET = CONTRACTS["targets"].columns_for("2026")[-1]  # optional money, at least 0.01


def reason(column, value):
    with pytest.raises(Refused) as refused:
        parse_value(column, value)
    return refused.value.reason


@pytest.mark.parametrize(
    ("text", "amount"),
    [
        ("1234.56", "1234.56"),
        ("1234.5", "1234.50"),
        ("1234", "1234.00"),
        ("1234,56", "1234.56"),
        ("1.234,56", "1234.56"),
        ("1.234.567,89", "1234567.89"),
        ("R$ 1234,56", "1234.56"),
        ("R$ 1.234,56", "1234.56"),
        ("R$  1.234,56", "1234.56"),
        ("R$1.234,56", "1234.56"),
        (f"R${NBSP}1.234,56", "1234.56"),
        ("0.01", "0.01"),
        ("999999999999.99", "999999999999.99"),
    ],
)
def test_money_accepted(text, amount):
    value = parse_value(UNIT_PRICE, text)

    assert isinstance(value, Decimal)
    assert value == Decimal(amount)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("abc", "BAD_NUMBER"),
        ("-5.00", "BAD_NUMBER"),
        ("+5.00", "BAD_NUMBER"),
        ("1234.5678", "BAD_NUMBER"),
        ("1234,5678", "BAD_NUMBER"),
        ("1.234,567", "BAD_NUMBER"),
        ("1,234.56", "BAD_NUMBER"),
        ("1.23,45", "BAD_NUMBER"),
        ("12 34", "BAD_NUMBER"),
        ("1234.", "BAD_NUMBER"),
        (".50", "BAD_NUMBER"),
        ("1e3", "BAD_NUMBER"),
        ("NaN", "BAD_NUMBER"),
        ("Infinity", "BAD_NUMBER"),
        ("R$", "BAD_NUMBER"),
        ("R$ 1234.56", "BAD_NUMBER"),
        ("US$ 1234,56", "BAD_NUMBER"),
        ("\u0661\u0662", "BAD_NUMBER"),  # digits of another alphabet
        ("1234,5", "BAD_NUMBER"),
        ("1.234,5", "BAD_NUMBER"),
        ("R$ 1234,5", "BAD_NUMBER"),
        ("1.234", "AMBIGUOUS_NUMBER"),
        ("1,234", "AMBIGUOUS_NUMBER"),
        ("R$ 1.234", "AMBIGUOUS_NUMBER"),
        ("R$ 1,234", "AMBIGUOUS_NUMBER"),
        ("R$1.234", "AMBIGUOUS_NUMBER"),
        (f"R${NBSP}1,234", "AMBIGUOUS_NUMBER"),
        ("1234.567", "AMBIGUOUS_NUMBER"),
        ("0.00", "OUT_OF_RANGE"),
        ("1000000000000.00", "OUT_OF_RANGE"),
        ("9" * 5000, "OUT_OF_RANGE"),
        ("", "MISSING_VALUE"),
        ("  ", "MISSING_VALUE"),
        (NBSP, "MISSING_VALUE"),
        (None, "MISSING_VALUE"),
    ],
)
def test_money_refused(text, expected):
    assert reason(UNIT_PRICE, text) == expected


def test_a_written_zero_is_a_value_where_the_contract_allows_it():
    assert parse_value(DISCOUNT, "0.00") == 0
    assert reason(DISCOUNT, "") == "MISSING_VALUE"


@pytest.mark.parametrize(
    ("number", "amount"),
    [(1500, "1500"), (1500.0, "1500"), (1234.56, "1234.56"), (4.35, "4.35"), (0.07, "0.07"), (1.005e3, "1005")],
)
def test_workbook_number_is_read_by_its_decimal_text(number, amount):
    assert parse_value(TARGET, number) == Decimal(amount)


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (0.1 + 0.2, "BAD_NUMBER"),
        (-5, "BAD_NUMBER"),
        (True, "BAD_NUMBER"),
        (float("inf"), "BAD_NUMBER"),
        (datetime(2026, 1, 1), "BAD_NUMBER"),
        ("#N/A", "BAD_NUMBER"),
        (0, "OUT_OF_RANGE"),
        (1e16, "OUT_OF_RANGE"),
    ],
)
def test_workbook_value_refused(value, expected):
    assert reason(TARGET, value) == expected


@pytest.mark.parametrize(("text", "number"), [("1", 1), ("10", 10), ("2147483647", 2147483647)])
def test_integer_accepted(text, number):
    assert parse_value(UNITS, text) == number


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("abc", "BAD_NUMBER"),
        ("-1", "BAD_NUMBER"),
        ("+1", "BAD_NUMBER"),
        ("1.0", "BAD_NUMBER"),
        ("1,0", "BAD_NUMBER"),
        ("1 0", "BAD_NUMBER"),
        ("1_0", "BAD_NUMBER"),
        ("\u0661", "BAD_NUMBER"),
        ("0", "OUT_OF_RANGE"),
        ("2147483648", "OUT_OF_RANGE"),
        ("9" * 5000, "OUT_OF_RANGE"),
        ("", "MISSING_VALUE"),
    ],
)
def test_integer_refused(text, expected):
    assert reason(UNITS, text) == expected


def test_date_accepted():
    assert parse_value(INVOICE_DATE, "2026-03-05") == date(2026, 3, 5)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("05/03/2026", "BAD_DATE"),
        ("20260305", "BAD_DATE"),
        ("2026-W10-4", "BAD_DATE"),
        ("2026-3-5", "BAD_DATE"),
        ("2026-02-30", "BAD_DATE"),
        ("2026-03-05T00:00:00Z", "BAD_DATE"),
        ("", "MISSING_VALUE"),
    ],
)
def test_date_refused(text, expected):
    assert reason(INVOICE_DATE, text) == expected


def test_timestamp_accepted():
    assert parse_value(UPDATED_AT, "2026-03-04T15:00:00Z") == datetime(2026, 3, 4, 15, tzinfo=UTC)
    assert parse_value(CLOSED_AT, None) is None


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("2026-03-04T15:00:00", "BAD_DATE"),
        ("2026-03-04T15:00:00-03:00", "BAD_DATE"),
        ("2026-03-04 15:00:00Z", "BAD_DATE"),
        ("2026-03-04T25:00:00Z", "BAD_DATE"),
        ("2026-03-04", "BAD_DATE"),
        ("", "MISSING_VALUE"),
    ],
)
def test_timestamp_refused(text, expected):
    assert reason(UPDATED_AT, text) == expected


@pytest.mark.parametrize(
    ("text", "tax_id"),
    [
        ("11.222.333/0001-00", "11222333000100"),
        ("11222333000100", "11222333000100"),
        ("12.abc.345/01de-00", "12ABC34501DE00"),
        (f" 11 222{NBSP}333 0001 00 ", "11222333000100"),
    ],
)
def test_tax_id_accepted(text, tax_id):
    assert parse_value(TAX_ID, text) == tax_id


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("1122233300010", "BAD_CODE"),
        ("112223330001000", "BAD_CODE"),
        ("11222333_00100", "BAD_CODE"),
        ("1122233300010\u0131", "BAD_CODE"),  # a letter whose upper case is a plain I
        ("./-", "BAD_CODE"),
        ("", "MISSING_VALUE"),
    ],
)
def test_tax_id_refused(text, expected):
    assert reason(TAX_ID, text) == expected


def test_optional_values_may_be_empty_and_stay_empty():
    assert parse_value(ACCOUNT_TAX_ID, None) is None
    assert parse_value(DEAL_REF, "") is None
    assert parse_value(TARGET, None) is None
    assert parse_value(TARGET, " ") is None


def test_text_is_kept_as_received():
    assert parse_value(INVOICE_NUMBER, "001001") == "001001"
    assert parse_value(INVOICE_NUMBER, " José ") == " José "
    assert reason(INVOICE_NUMBER, "") == "MISSING_VALUE"


@pytest.mark.parametrize(
    ("column", "text", "expected"),
    [
        (REP, "R26", "BAD_CODE"),
        (REP, "R16\n", "BAD_CODE"),
        (REP, "xR16", "BAD_CODE"),
        (REGION, "southeast", "NOT_ALLOWED"),
        (REGION, "WEST", "NOT_ALLOWED"),
    ],
)
def test_codes_refused(column, text, expected):
    assert reason(column, text) == expected


def test_codes_accepted():
    assert parse_value(REP, "R25") == "R25"
    assert parse_value(REGION, "SOUTH") == "SOUTH"


def item(product_code="P01", units=1, amount="10.00"):
    return {"product_code": product_code, "units": units, "amount": amount}


def test_list_accepted():
    assert parse_value(ITEMS, [item(), item("P07", 2, "800.00")]) == [
        {"product_code": "P01", "units": 1, "amount": Decimal("10.00")},
        {"product_code": "P07", "units": 2, "amount": Decimal("800.00")},
    ]


@pytest.mark.parametrize(
    ("items", "expected"),
    [
        ([], "MISSING_VALUE"),
        (None, "MISSING_VALUE"),
        ([item(), item("P02", units=0), item("P99")], "OUT_OF_RANGE"),
        ([item("P99"), item(units=0)], "BAD_CODE"),
        ([item(amount="abc")], "BAD_NUMBER"),
        ([{"product_code": "P01", "units": 1}], "MISSING_VALUE"),
        ([item(), item()], "ROW_RULE"),
        ("P01", "ROW_RULE"),
        (["P01"], "ROW_RULE"),
    ],
)
def test_list_refused(items, expected):
    assert reason(ITEMS, items) == expected


# Values that come as JSON have a type of their own, which must fit too


def json_reason(column, value):
    with pytest.raises(Refused) as refused:
        parse_value(column, value, from_json=True)
    return refused.value.reason


ITEM_UNITS, ITEM_AMOUNT = ITEMS.items[1:]
ACCOUNT_NAME = column("crm_accounts", "name")
VALID_FROM = column("crm_territory_assignments", "valid_from")


def test_json_values_accepted():
    assert parse_value(ITEM_UNITS, 3, from_json=True) == 3
    assert parse_value(ITEM_AMOUNT, "10.50", from_json=True) == Decimal("10.50")
    assert parse_value(VALID_FROM, "2026-01-05", from_json=True) == date(2026, 1, 5)
    assert parse_value(ACCOUNT_NAME, "Clinic One", from_json=True) == "Clinic One"
    assert parse_value(ACCOUNT_TAX_ID, None, from_json=True) is None
    assert parse_value(ITEMS, [item()], from_json=True) == [
        {"product_code": "P01", "units": 1, "amount": Decimal("10.00")}
    ]


@pytest.mark.parametrize(
    ("column", "values", "expected"),
    [
        (ITEM_UNITS, ["3", "", 3.0, True, [3], {}, -1], "BAD_NUMBER"),
        (ITEM_UNITS, [0, 2**31, 10**400], "OUT_OF_RANGE"),
        (ITEM_AMOUNT, [10, 10.5, 0, True, False, ["10.00"], {}], "BAD_NUMBER"),
        (VALID_FROM, [20260105, 1.5, True, ["2026-01-05"], {}], "BAD_DATE"),
        (UPDATED_AT, [0, False, []], "BAD_DATE"),
        (CLOSED_AT, [0, False, []], "BAD_DATE"),
        (ACCOUNT_NAME, [1, 1.5, True, ["Clinic"], {"name": "Clinic"}, [], {}], "BAD_CODE"),
        (ACCOUNT_TAX_ID, [11222333000100, False, []], "BAD_CODE"),
        (REGION, [["SOUTH"], 1], "BAD_CODE"),
        # Characters that PostgreSQL cannot store.
        (ACCOUNT_NAME, ["Clinic\0One", "Clinic \ud800"], "BAD_CODE"),
        (ACCOUNT_NAME, [None, "", " "], "MISSING_VALUE"),
        (ITEM_UNITS, [None], "MISSING_VALUE"),
        (ITEM_AMOUNT, [None, ""], "MISSING_VALUE"),
        (ITEMS, [[item(units="1")], [item(amount=10.5)]], "BAD_NUMBER"),
        (ITEMS, [[item(product_code=["P01"])]], "BAD_CODE"),
        (ITEMS, ["P01", {"product_code": "P01"}, ["P01"], [None], [item(), item()]], "ROW_RULE"),
    ],
)
def test_json_values_refused(column, values, expected):
    assert [json_reason(column, value) for value in values] == [expected] * len(values)


GOOD_LINE = {
    "invoice_number": "001001",
    "line_number": "1",
    "invoice_date": "2026-03-05",
    "sales_rep_code": "R16",
    "customer_tax_id": "11.222.333/0001-00",
    "product_code": "P01",
    "units": "10",
    "unit_price": "100.00",
    "gross_amount": "1000.00",
    "discount_amount": "50.00",
    "tax_amount": "171.00",
    "deal_ref": "",
}


def parse_line(**changes):
    contract = CONTRACTS["erp_invoice_lines"]
    return parse_row(contract.columns, contract.row_rules, GOOD_LINE | changes)


def test_a_good_row_has_no_errors():
    row, errors = parse_line()

    assert errors == []
    assert row["gross_amount"] == Decimal("1000.00")
    assert row["deal_ref"] is None


def test_every_bad_column_is_listed_in_the_order_of_the_contract():
    row, errors = parse_line(tax_amount="abc", units="", invoice_date="05/03/2026", gross_amount="1.00")

    assert row is None
    assert errors == [
        {"reason_code": "BAD_DATE", "column_name": "invoice_date"},
        {"reason_code": "MISSING_VALUE", "column_name": "units"},
        {"reason_code": "BAD_NUMBER", "column_name": "tax_amount"},
    ]


@pytest.mark.parametrize(
    ("changes", "rule"),
    [
        ({"gross_amount": "1000.01"}, "gross_amount = units * unit_price"),
        ({"gross_amount": "999.99"}, "gross_amount = units * unit_price"),
        ({"discount_amount": "1000.01", "tax_amount": "0.00"}, "discount_amount <= gross_amount"),
        ({"tax_amount": "950.01"}, "tax_amount <= gross_amount - discount_amount"),
    ],
)
def test_row_rules_name_the_broken_rule(changes, rule):
    row, errors = parse_line(**changes)

    assert row is None
    assert {"reason_code": "ROW_RULE", "column_name": None, "rule": rule} in errors


def test_row_rules_accept_their_limits():
    assert parse_line(discount_amount="1000.00", tax_amount="0.00")[1] == []
    assert parse_line(tax_amount="950.00")[1] == []


@pytest.mark.parametrize(
    ("stage", "closed_at", "good"),
    [("open", None, True), ("won", "2026-03-04T15:00:00Z", True), ("open", "2026-03-04T15:00:00Z", False),
     ("lost", None, False)],
)  # fmt: skip
def test_a_deal_has_a_closing_time_exactly_when_it_is_not_open(stage, closed_at, good):
    contract = CONTRACTS["crm_opportunities"]
    deal = {
        "opportunity_id": "D1",
        "account_id": "A001",
        "sales_rep_code": "R16",
        "stage": stage,
        "created_at": "2026-02-22T15:00:00Z",
        "closed_at": closed_at,
        "updated_at": "2026-03-04T15:00:00Z",
        "items": [item()],
    }

    _, errors = parse_row(contract.columns, contract.row_rules, deal)

    assert (errors == []) is good


def write_contract(folder, **changes):
    contract = {
        "name": "example",
        "source": "erp",
        "format": "csv",
        "key": ["code"],
        "columns": [{"name": "code", "type": "text", "nullable": False}],
        "row_rules": [],
    }
    (folder / "example.json").write_text(json.dumps(contract | changes), encoding="utf-8")


def test_an_unknown_row_rule_stops_with_a_message(tmp_path):
    write_contract(tmp_path, row_rules=["code is nice"])

    with pytest.raises(ContractError, match="example.*code is nice"):
        load_contracts(tmp_path)


def test_an_unknown_type_stops_with_a_message(tmp_path):
    write_contract(tmp_path, columns=[{"name": "code", "type": "colour", "nullable": False}])

    with pytest.raises(ContractError, match="example.*colour"):
        load_contracts(tmp_path)


def test_target_months_follow_the_year_of_the_file():
    names = [column.name for column in CONTRACTS["targets"].columns_for("2027")]

    assert names[:2] == ["sales_rep_code", "product_line_code"]
    assert names[2:] == [f"2027-{month:02d}" for month in range(1, 13)]


def test_file_patterns_only_fit_the_whole_name():
    pattern = CONTRACTS["targets"].file_pattern

    assert re.fullmatch(pattern, "targets_2026_v1.xlsx")
    assert not re.fullmatch(pattern, "~$targets_2026_v1.xlsx")
