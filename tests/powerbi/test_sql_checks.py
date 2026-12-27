"""The comparison of DAX with SQL, and the files behind it. No database."""

import re
from datetime import date
from decimal import Decimal

from openpyxl import load_workbook

from tests.powerbi import make_what_if_workbook as maker
from tests.powerbi import project as p
from tests.powerbi import sql_checks


def judged(dax, sql, expected=None, term="net_sales"):
    key = ("march_total", term)
    ((*_, ok),) = sql_checks.compare({key: dax}, {key: sql}, {} if expected is None else {key: expected})
    return ok


def test_a_matching_row():
    assert judged("2656.800000", Decimal("2656.80"), "2656.80") is True
    assert judged("0.913714", Decimal("1918.80") / Decimal("2100"), "0.9137", term="achievement") is True
    assert judged("2026-04-10", date(2026, 4, 10), "2026-04-10", term="closes_on") is True


def test_one_cent_of_difference():
    assert judged("2656.810000", Decimal("2656.80")) is False
    assert judged("2656.800000", Decimal("2656.80"), "2656.81") is False


def test_empty_is_not_zero():
    assert judged("", None) is True
    assert judged("0.000000", None) is False
    assert judged("", Decimal(0)) is False


def test_missing_and_unknown_terms():
    key = ("march_total", "net_sales")
    assert sql_checks.compare({}, {key: None})[0][-1] is False
    assert sql_checks.compare({("march_total", "net_sale"): ""}, {})[0][-1] is False
    assert sql_checks.compare({("pages", "trust_message 2026-03"): "sem dados"}, {})[0][-1] is None


def test_the_csv_of_desktop_is_read_with_either_delimiter(tmp_path):
    path = tmp_path / "dax.csv"
    for text in ('[case],[term],[value]\n"pages","crm_message 2026-03","R$ 1,00; a mais"\n',
                 'case;term;value\npages;crm_message 2026-03;"R$ 1,00; a mais"\n'):
        path.write_text(text, encoding="utf-8-sig")
        assert sql_checks.read_dax(path) == {("pages", "crm_message 2026-03"): "R$ 1,00; a mais"}


def test_every_term_of_expected_json_is_in_checks_dax():
    query = (p.REPOSITORY / "powerbi" / "checks.dax").read_text(encoding="utf-8")
    for case, term in sql_checks.expected_values():
        assert f'"case", "{case}"' in query, case
        assert f'("{term}",' in query, (case, term)


def test_a_product_filter_is_asked_for_every_measure_it_empties():
    query = (p.REPOSITORY / "powerbi" / "checks.dax").read_text(encoding="utf-8")
    block = re.search(r"VAR ProductFilter =(.*?)OneProduct\s*\)", query, re.DOTALL).group(1)
    asked = set(re.findall(r'\("(\w+)",', block))
    assert asked == {*sql_checks.TARGETS, *sql_checks.CRM, "what_if_target", "what_if_achievement"}


def cells(book):
    return [list(row) for row in book["WhatIf"].iter_rows(values_only=True)]


def test_the_what_if_workbook_is_the_one_its_generator_writes():
    book = load_workbook(sql_checks.WORKBOOK)
    assert cells(book) == cells(maker.build())
    assert maker.content() == maker.content()
    assert book.properties.creator == "commercial-kpi"
    assert book.properties.created == book.properties.modified == maker.FIXED_TIME


def test_the_what_if_workbook_has_the_layout():
    header, *rows = cells(load_workbook(sql_checks.WORKBOOK))
    assert header == ["sales_rep_code", "product_line_code", *maker.MONTHS]
    amounts = [value for row in rows for value in row[2:]]
    assert None in amounts
    assert all(value >= 0.01 for value in amounts if value is not None)
    march_april = {(row[0], row[1]) for row in rows if row[4] and row[5]}
    assert {("R16", "MEDICAL_DEVICES"), ("R16", "HOSPITAL_SOLUTIONS")} <= march_april
    assert "R01" in {row[0] for row in rows}
    assert sql_checks.read_workbook(sql_checks.WORKBOOK)[date(2026, 3, 1)][("R16", "MEDICAL_DEVICES")] == 2500
