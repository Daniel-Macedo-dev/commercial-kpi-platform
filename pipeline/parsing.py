"""Turn received values into typed ones, one function per type, and say why a value is refused.

A value that cannot be read is refused with a reason. It never becomes zero or empty.
"""

import re
from datetime import date, datetime
from decimal import Decimal

MISSING_VALUE = "MISSING_VALUE"
BAD_NUMBER = "BAD_NUMBER"
AMBIGUOUS_NUMBER = "AMBIGUOUS_NUMBER"
BAD_DATE = "BAD_DATE"
BAD_CODE = "BAD_CODE"
OUT_OF_RANGE = "OUT_OF_RANGE"
NOT_ALLOWED = "NOT_ALLOWED"
ROW_RULE = "ROW_RULE"

# The largest values of the database columns: integer and numeric(14,2).
MAX_INTEGER = 2_147_483_647
MAX_MONEY = Decimal("999999999999.99")

DIGITS = re.compile(r"[0-9]+")
DECIMAL_POINT = re.compile(r"[0-9]+(\.[0-9]{1,2})?")
DECIMAL_COMMA = re.compile(r"(?:R\$ *)?([0-9]+|[1-9][0-9]{0,2}(?:\.[0-9]{3})+),([0-9]{2})")
# One mark and three digits: thousands or decimals, nobody can tell.
AMBIGUOUS = re.compile(r"(?:R\$ *)?[0-9]+[.,][0-9]{3}")
ISO_DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
UTC_TIMESTAMP = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z")
TAX_ID = re.compile(r"[A-Za-z0-9]{14}")
# JSON can write these characters, but PostgreSQL has no place for them: NUL and halves of a surrogate pair.
UNSTORABLE = re.compile("[\0\ud800-\udfff]")

# The reason for a JSON value of the wrong type; the other column types give BAD_CODE.
WRONG_JSON_TYPE = {"integer": BAD_NUMBER, "money": BAD_NUMBER, "date": BAD_DATE, "timestamp": BAD_DATE}


class Refused(ValueError):
    """A value that breaks its contract; ``reason`` is the quarantine reason."""

    def __init__(self, reason):
        super().__init__(reason)
        self.reason = reason


def as_text(value):
    """The text of a received value; a number of a workbook gives its shortest decimal text."""
    if value is None or isinstance(value, str):
        return value
    if isinstance(value, bool):
        return str(value).upper()
    if isinstance(value, float):
        return format(Decimal(repr(value)), "f")
    return str(value)


def json_text(column, value):
    """The text of a JSON value whose own type fits the column; any other is refused, never converted."""
    if value is None:
        return None
    if column.type == "integer":
        if type(value) is int:  # A boolean is also an int for isinstance.
            return str(value)
    elif isinstance(value, str) and not UNSTORABLE.search(value):
        return value
    raise Refused(WRONG_JSON_TYPE.get(column.type, BAD_CODE))


def plain_spaces(text):
    return text.replace("\u00a0", " ")


def is_empty(text):
    return text is None or not plain_spaces(text).strip(" ")


def parse_text(text):
    return text


def parse_integer(text):
    if not DIGITS.fullmatch(text):
        raise Refused(BAD_NUMBER)
    digits = text.lstrip("0") or "0"
    # The length is compared first: Python does not convert very long texts to int.
    if len(digits) > len(str(MAX_INTEGER)) or int(digits) > MAX_INTEGER:
        raise Refused(OUT_OF_RANGE)
    return int(digits)


def parse_money(text):
    text = plain_spaces(text)
    if DECIMAL_POINT.fullmatch(text):
        amount = Decimal(text)
    elif match := DECIMAL_COMMA.fullmatch(text):
        amount = Decimal(f"{match[1].replace('.', '')}.{match[2]}")
    elif AMBIGUOUS.fullmatch(text):
        raise Refused(AMBIGUOUS_NUMBER)
    else:
        raise Refused(BAD_NUMBER)
    if amount > MAX_MONEY:
        raise Refused(OUT_OF_RANGE)
    return amount


def parse_date(text):
    if not ISO_DATE.fullmatch(text):
        raise Refused(BAD_DATE)
    try:
        return date.fromisoformat(text)
    except ValueError:
        raise Refused(BAD_DATE) from None


def parse_timestamp(text):
    if not UTC_TIMESTAMP.fullmatch(text):
        raise Refused(BAD_DATE)
    try:
        return datetime.fromisoformat(text)
    except ValueError:
        raise Refused(BAD_DATE) from None


def parse_tax_id(text):
    characters = re.sub(r"[./\- ]", "", plain_spaces(text))
    if not TAX_ID.fullmatch(characters):
        raise Refused(BAD_CODE)
    return characters.upper()


def parse_list(column, items, from_json=False):
    """The items of a deal as a list of dictionaries; the first bad item gives the reason."""
    if items is None or items == []:
        raise Refused(MISSING_VALUE)
    if not isinstance(items, list):
        raise Refused(ROW_RULE)
    parsed = []
    for item in items:
        if not isinstance(item, dict):
            raise Refused(ROW_RULE)
        parsed.append({part.name: parse_value(part, item.get(part.name), from_json) for part in column.items})
    if len(parsed) < column.min_items:
        raise Refused(MISSING_VALUE)
    keys = {tuple(item[name] for name in column.unique_by) for item in parsed}
    if column.unique_by and len(keys) < len(parsed):
        raise Refused(ROW_RULE)
    return parsed


PARSERS = {
    "text": parse_text,
    "integer": parse_integer,
    "money": parse_money,
    "date": parse_date,
    "timestamp": parse_timestamp,
    "tax_id": parse_tax_id,
}
TYPES = {*PARSERS, "list"}


def parse_value(column, received, from_json=False):
    """The typed value, ``None`` for an empty optional one; raises ``Refused``.

    A value ``from_json`` must also have the JSON type of its column: whole numbers for integers, text for the others.
    """
    if column.type == "list":
        return parse_list(column, received, from_json)
    text = json_text(column, received) if from_json else as_text(received)
    if is_empty(text):
        if column.nullable:
            return None
        raise Refused(MISSING_VALUE)
    value = PARSERS[column.type](text)
    if column.minimum is not None and value < column.minimum:
        raise Refused(OUT_OF_RANGE)
    if column.allowed is not None and value not in column.allowed:
        raise Refused(NOT_ALLOWED)
    if column.pattern is not None and not column.pattern.fullmatch(value):
        raise Refused(BAD_CODE)
    return value


def parse_row(columns, row_rules, received, from_json=False):
    """``(row, [])`` for a good row, ``(None, errors)`` for a bad one.

    Errors follow the order of the columns. The row rules need every value, so they run only when all are good.
    """
    row, errors = {}, []
    for column in columns:
        try:
            row[column.name] = parse_value(column, received.get(column.name), from_json)
        except Refused as refused:
            errors.append({"reason_code": refused.reason, "column_name": column.name})
    if not errors:
        errors = [
            {"reason_code": ROW_RULE, "column_name": None, "rule": rule.text}
            for rule in row_rules
            if not rule.holds(row)
        ]
    return (None, errors) if errors else (row, [])
