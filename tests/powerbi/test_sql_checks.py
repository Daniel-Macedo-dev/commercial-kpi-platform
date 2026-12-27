"""The comparison of DAX with SQL, and the files behind it. No database."""

import re
from contextlib import nullcontext
from datetime import date
from decimal import Decimal
from types import SimpleNamespace

import pytest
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


def asked_by_checks_dax():
    """The (case, term) pairs of the named terms: each SELECTCOLUMNS gives a case to the terms of one variable."""
    query = (p.REPOSITORY / "powerbi" / "checks.dax").read_text(encoding="utf-8")
    variables = dict(re.findall(r"VAR (\w+) =(.*?)(?=\n    VAR |\n\n    //|\n\n    RETURN)", query, re.DOTALL))
    return {
        (case, term)
        for variable, case in re.findall(r'SELECTCOLUMNS\((\w+), "case", "(\w+)"', query)
        for term in re.findall(r'\("(\w+)",', variables.get(variable, ""))
    }


def test_every_term_of_expected_json_is_asked_by_checks_dax_in_its_case():
    assert not set(sql_checks.expected_values()) - asked_by_checks_dax()


class Figures(dict):
    """Stands for the result of ``measures``: every measure is 1."""

    def __missing__(self, name):
        return Decimal(1)


class Warehouse:
    """Stands for the connection: one run with one check, and March as the last closed month."""

    def __init__(self, published=True):
        self.published = published

    def execute(self, query, arguments=()):
        row = (1, 0, 0, 0, 0) if "count(*)" in query else (date(2026, 3, 1),)
        if "run_status = 'published'" in query:
            row = (self.published,)
        return SimpleNamespace(fetchone=lambda: row)


@pytest.fixture
def no_database(monkeypatch):
    monkeypatch.setattr(sql_checks, "measures", lambda *arguments, **options: [Figures()])
    monkeypatch.setattr(sql_checks.db, "connect", lambda: nullcontext(Warehouse()))


def test_every_term_of_expected_json_has_a_sql_term(no_database):
    assert not set(sql_checks.expected_values()) - set(sql_checks.sql_side(Warehouse()))


def test_the_april_time_measures_are_expected_in_the_time_case():
    expected = sql_checks.expected_values()
    moved = {term: expected["time_2026_04", term] for term in ("year_to_date", "same_month_last_year", "growth")}
    assert moved == {"year_to_date": "3070.90", "same_month_last_year": None, "growth": None}
    assert not [term for case, term in expected if case == "april_total" and term in moved]


def test_no_workbook_empties_the_what_if_terms_and_keeps_the_target(no_database):
    sql = sql_checks.sql_side(Warehouse(), None)
    for month in maker.MONTHS:
        assert sql["what_if", f"what_if_target {month}"] is None
        assert sql["what_if", f"what_if_achievement {month}"] is None
        assert sql["what_if", f"target {month}"] == 1
    assert sql_checks.sql_side(Warehouse())["what_if", "what_if_target 2026-03"] is not None


@pytest.mark.parametrize("published", [True, False])
def test_the_page_sentences_have_a_sql_side_only_without_a_published_run(no_database, published):
    sql = sql_checks.sql_side(Warehouse(published))

    sentences = {key: value for key, value in sql.items() if key[1].split(" ")[0] in sql_checks.SENTENCES}

    keys = [("pages", f"{name} 2026-{month}") for name in sql_checks.SENTENCES for month in ("03", "04")]
    assert sentences == ({} if published else dict.fromkeys(keys, "sem dados"))
    for key in sentences:
        assert sql_checks.compare({key: "sem dados"}, sentences)[0][-1] is True
        assert sql_checks.compare({key: "Março: não há meta."}, sentences)[0][-1] is False


def test_without_a_published_run_what_comes_from_as_of_is_empty_in_sql(no_database):
    published, without = sql_checks.sql_side(Warehouse()), sql_checks.sql_side(Warehouse(False))

    emptied = {key for key, value in without.items() if value is None and published.get(key, "shown") is not None}

    times = ("year_to_date", "same_month_last_year", "growth")
    cases = ("probe_month_label", "time_2026_04", "time_2026_09")
    chart = ("chart_net_sales_with_target", "chart_net_sales_without_target", "chart_target")
    months = [f"2025-{number:02d}" for number in range(4, 13)] + [f"2026-{number:02d}" for number in range(1, 4)]
    assert emptied == {
        *((case, term) for case in cases for term in times),
        ("probe_month_label", "selected_month"),
        *(("probe_chart", f"{name} {month}") for name in chart for month in months),
        *(("pages", f"{name} 2026-{month}") for name in ("selected_month", "month_state") for month in ("03", "04")),
    }
    assert without["time_2026_04", "net_sales"] == 1
    for key in emptied:
        assert sql_checks.compare({key: ""}, {key: without[key]})[0][-1] is True


@pytest.mark.parametrize("published", [True, False])
def test_expected_json_asks_for_the_as_of_terms_only_with_a_published_run(monkeypatch, tmp_path, published):
    monkeypatch.setattr(sql_checks, "measures", lambda *arguments, **options: [Figures(year_to_date=None)])
    monkeypatch.setattr(sql_checks.db, "connect", lambda: nullcontext(Warehouse(published)))
    csv_file, out = tmp_path / "dax.csv", tmp_path / "checks.md"
    csv_file.write_text("case,term,value\ntime_2026_04,year_to_date,\n", encoding="utf-8")

    sql_checks.main(["report", "--dax", str(csv_file), "--dataset", "worked_example", "--out", str(out)])

    text = out.read_text(encoding="utf-8")
    wanted, ok = ("3070.90", "**NO**") if published else ("", "yes")
    assert f"| time_2026_04 | year_to_date |  |  | {wanted} | {ok} |" in text
    # A term that does not come from "As Of" is still compared with expected.json.
    net_sales = sql_checks.shown("net_sales", sql_checks.expected_values()["march_total", "net_sales"])
    assert f"| march_total | net_sales |  | 1.00 | {net_sales} | **NO** |" in text


def test_workbook_none_and_label_on_the_command_line(no_database, tmp_path):
    csv_file, out = tmp_path / "dax.csv", tmp_path / "checks.md"
    csv_file.write_text("case,term,value\nwhat_if,what_if_target 2026-03,\n", encoding="utf-8")
    command = ["report", "--dax", str(csv_file), "--dataset", "simulated", "--out", str(out), "--workbook", "none"]

    sql_checks.main([*command, "--label", "no workbook"])
    sql_checks.main([*command, "--append"])

    text = out.read_text(encoding="utf-8")
    first, second = re.findall(r"^## .*$", text, re.MULTILINE)
    assert first.endswith(" difference(s) (no workbook)")
    assert second.endswith(" difference(s)")
    assert "| what_if | what_if_target 2026-03 |  |  |  | yes |" in text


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


def test_the_what_if_workbook_holds_every_official_target_raised_by_the_same_percentage():
    official = maker.official_targets()
    header, *rows = cells(load_workbook(sql_checks.WORKBOOK))
    assert [(row[0], row[1]) for row in rows] == list(official)
    for row in rows:
        expected = [None if amount is None else amount * Decimal("1.10") for amount in official[(row[0], row[1])]]
        for value, amount in zip(row[2:], expected, strict=True):
            if amount is None:
                assert value is None, row[:2]
            else:
                assert abs(Decimal(str(value)) - amount) <= Decimal("0.005"), row[:2]
    # The official totals of the simulated data, as in powerbi/checks.md: January, and July after the revision.
    read = sql_checks.read_workbook(sql_checks.WORKBOOK)
    for month, total in ((1, Decimal("1289715.00")), (7, Decimal("1225229.25"))):
        amounts = read[date(2026, month, 1)]
        assert abs(sum(amounts.values()) - total * Decimal("1.10")) <= len(amounts) * Decimal("0.005"), month
