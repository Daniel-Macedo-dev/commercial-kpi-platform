"""Compares the CSV that powerbi/checks.dax gives in Power BI Desktop with pipeline.measures on the warehouse.

    python -m tests.powerbi.sql_checks report --dax <csv> --dataset worked_example [--out powerbi/checks.md] [--append]
        [--label <text>] [--workbook <path or none>]
    python -m tests.powerbi.sql_checks sql --out <csv> --dataset simulated [--workbook <path or none>]

The database is that of the KPI_DB_* settings (pipeline/db.py). The exit code of ``report`` is 1 on any difference.
"""

import argparse
import csv
import json
import re
import sys
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path

from openpyxl import load_workbook

from pipeline import db
from pipeline.measures import measures, round_half_up

REPOSITORY = Path(__file__).resolve().parents[2]
EXPECTED = REPOSITORY / "tests" / "fixtures" / "worked_example" / "expected.json"
WORKBOOK = REPOSITORY / "powerbi" / "what_if_targets.xlsx"
HEADER = """# Power BI against SQL

Run `powerbi/checks.dax` in Power BI Desktop, save the result as CSV and run
`python -m tests.powerbi.sql_checks report --dax <csv> --dataset <worked_example or simulated>`.
See [docs/power-bi.md](../docs/power-bi.md).
"""

RATIOS = {"discount_rate", "achievement", "win_rate", "growth", "what_if_achievement"}
# The page sentences that say "sem dados" without a published run.
SENTENCES = ("result_message", "crm_message", "trust_message")
# What checks.dax takes from "As Of" through Selected Month: the model leaves it empty without a published run.
FROM_AS_OF = {
    "selected_month", "month_state", "year_to_date", "same_month_last_year", "growth",
    "chart_net_sales_with_target", "chart_net_sales_without_target", "chart_target",
}  # fmt: skip
# Terms that only Desktop gives: the texts of the pages.
DAX_ONLY = {
    "selected_month", "month_state", "rep_status", "closing_text", "result_message", "crm_message", "trust_message",
}  # fmt: skip
TIME = ("year_to_date", "same_month_last_year", "growth", "net_sales")
# expected.json has the time measures of April in its April case; checks.dax gives them in a case of their own.
MOVED = {("april_total", term): ("time_2026_04", term) for term in ("year_to_date", "same_month_last_year", "growth")}
TARGETS = ("target", "net_sales_with_target", "net_sales_without_target", "achievement", "gap_to_target")
CRM = (
    "deals_won", "deals_lost", "win_rate", "crm_won_amount", "crm_minus_erp", "explained_difference",
    "unexplained_difference",
)  # fmt: skip
MARCH_TOTAL = (
    "gross_sales", "discounts", "taxes", "returns", "net_sales", "invoiced_amount", "valid_invoices", "units",
    "average_order_value", "average_price_per_unit", "discount_rate", *TARGETS, "net_sales_at_close",
    "change_after_close", *CRM,
)  # fmt: skip
APRIL_TOTAL = (
    "gross_sales", "discounts", "taxes", "returns", "net_sales", "invoiced_amount", "crm_won_amount", "crm_minus_erp",
    "win_rate",
)  # fmt: skip


def read_workbook(path):
    """{month: {(rep, product line): amount}} of a well-formed what-if workbook; Power Query checks the form."""
    rows = load_workbook(path, data_only=True)["WhatIf"].iter_rows(values_only=True)
    header = next(rows)
    cells = {}
    for row in rows:
        named = dict(zip(header, row, strict=True))
        for name, value in named.items():
            if re.fullmatch(r"\d{4}-\d{2}", str(name)) and value not in (None, ""):
                month = date.fromisoformat(f"{name}-01")
                cells.setdefault(month, {})[named["sales_rep_code"], named["product_line_code"]] = Decimal(str(value))
    return cells


def has_published_run(connection):
    # The pipeline publishes no run without check rows, so no such row means no "as of" date in the model.
    query = "select exists (select from marts.fct_quality_check where run_status = 'published')"
    return connection.execute(query).fetchone()[0]


def sql_side(connection, workbook=WORKBOOK):
    """{(case, term): value} for every term of checks.dax that SQL can answer; None is empty.

    ``workbook`` is the what-if workbook that Desktop read, or None when it read none.
    """
    values = {}

    def one(months, **filters):
        return measures(connection, months, filters=filters)[0]

    def take(case, figures, names, suffix=""):
        values.update({(case, f"{name}{suffix}"): figures[name] for name in names})

    def scalar(query, *arguments):
        return connection.execute(query, arguments).fetchone()[0]

    march, april, september = date(2026, 3, 1), date(2026, 4, 1), date(2026, 9, 1)
    two_months = one([march, april])
    take("probe_target_rule", two_months, TARGETS)

    last_closed = scalar("select max(month_start) from marts.dim_date where month_is_closed")
    figures = one([last_closed] if last_closed else [])
    values["probe_month_label", "selected_month"] = last_closed
    take("probe_month_label", figures, TIME)

    chart = [date(2025, number, 1) for number in range(4, 13)] + [date(2026, number, 1) for number in range(1, 4)]
    for month in chart:
        figures = one([month])
        for name in ("net_sales_with_target", "net_sales_without_target", "target"):
            values["probe_chart", f"chart_{name} {month:%Y-%m}"] = figures[name]
    values["probe_chart", "chart_months_outside_window"] = 0
    values["probe_blank_months", "blank_crm_months"] = 0
    values["probe_blank_months", "blank_month_labels"] = 0

    march_total = one([march])
    values["probe_close", "net_sales_at_close"] = march_total["net_sales_at_close"]
    values["probe_close", "net_sales_at_close_rep_filter"] = one([march], sales_rep_code="R16")["net_sales_at_close"]
    values["probe_close", "net_sales_at_close_two_months"] = two_months["net_sales_at_close"]

    take("march_total", march_total, MARCH_TOTAL)
    values["march_total", "closes_on"] = scalar("select closes_on from marts.dim_date where date_day = %s", march)
    southeast = one([march], region_code="SOUTHEAST")
    take(
        "march_southeast",
        southeast,
        ("net_sales", "target", "achievement", "crm_won_amount", "invoiced_amount", "crm_minus_erp"),
    )
    devices = one([march], product_line_code="MEDICAL_DEVICES")
    take("march_medical_devices", devices, ("net_sales", "target", "achievement"))
    values["march_rep_without_target", "sales_rep_code"] = "R23"
    take("march_rep_without_target", one([march], sales_rep_code="R23"), ("net_sales", "target", "achievement"))
    take("april_total", one([april]), APRIL_TOTAL)

    take("time_2026_04", one([april]), TIME)
    take("time_2026_09", one([september]), TIME)

    of_product = one([march], product_code="P01")
    take("product_filter", of_product, (*TARGETS, *CRM))
    values["product_filter", "what_if_target"] = None
    values["product_filter", "what_if_achievement"] = None

    cells = read_workbook(workbook) if workbook else {}
    for number in range(1, 13):
        month = date(2026, number, 1)
        amounts = cells.get(month, {})
        target = sum(amounts.values()) if amounts else None
        achievement = None
        if target:
            groups = measures(connection, [month], group_by=("sales_rep_code", "product_line_code"))
            sold = sum(
                group["net_sales"] or 0
                for group in groups
                if (group["sales_rep_code"], group["product_line_code"]) in amounts
            )
            achievement = Decimal(sold) / target
        values["what_if", f"what_if_target {month:%Y-%m}"] = target
        values["what_if", f"target {month:%Y-%m}"] = one([month])["target"]
        values["what_if", f"what_if_achievement {month:%Y-%m}"] = achievement

    counts = connection.execute(
        """
        select
            count(*),
            count(*) filter (where status = 'fail'),
            coalesce(sum(found) filter (where status = 'fail' and check_code = 'QUARANTINED_ROWS'), 0),
            count(*) filter (where status = 'fail' and check_code = 'MISSING_FILE'),
            count(*) filter (where status = 'fail' and check_code = 'FILE_REPLACED')
        from marts.fct_quality_check
        where is_latest_run
        """
    ).fetchone()
    names = ("all_checks", "failed_checks", "quarantined_rows", "missing_files", "replaced_files")
    for name, count in zip(names, counts, strict=True):
        for month in (march, april):
            values["pages", f"{name} {month:%Y-%m}"] = count if counts[0] else None

    if not has_published_run(connection):
        derived = [key for key in values if key[1].split(" ")[0] in FROM_AS_OF]
        texts = ("selected_month", "month_state")
        derived += [("pages", f"{name} {month:%Y-%m}") for name in texts for month in (march, april)]
        values.update(dict.fromkeys(derived))
        keys = [("pages", f"{name} {month:%Y-%m}") for name in SENTENCES for month in (march, april)]
        values.update(dict.fromkeys(keys, "sem dados"))
    return values


def expected_values(path=EXPECTED):
    cases = json.loads(Path(path).read_text(encoding="utf-8"))["cases"]
    pairs = {(case, term): value for case, terms in cases.items() for term, value in terms.items()}
    return {MOVED.get(key, key): value for key, value in pairs.items()}


def read_dax(path):
    """{(case, term): text} of the CSV saved from Desktop: comma or semicolon, with or without BOM and brackets."""
    text = Path(path).read_text(encoding="utf-8-sig")
    first = text.split("\n", 1)[0]
    delimiter = ";" if first.count(";") > first.count(",") else ","
    rows = csv.reader(text.splitlines(keepends=True), delimiter=delimiter)
    header = [re.sub(r"^.*\[(.*)\]$", r"\1", name.strip()).lower() for name in next(rows)]
    values = {}
    for row in rows:
        if row:
            named = dict(zip(header, row, strict=True))
            key = named["case"], named["term"]
            if key in values:
                raise ValueError(f"the CSV repeats {key}")
            values[key] = named["value"]
    return values


def shown(term, value):
    """A value of SQL or expected.json as text: cents for amounts, 4 places for ratios, "" for empty."""
    if value is None:
        return ""
    if isinstance(value, date):
        return value.isoformat()
    try:
        number = Decimal(str(value))
    except InvalidOperation:
        return str(value)
    return str(round_half_up(number, 4 if term.split(" ")[0] in RATIOS else 2))


def compare(dax, sql, expected=None):
    """Rows (case, term, dax, sql, expected, ok) of every term; ok is None for a term with nothing to compare with."""
    expected = expected or {}
    rows = []
    for key in dict.fromkeys([*dax, *sql, *expected]):
        case, term = key
        text = dax.get(key)
        found = None if text is None else shown(term, text or None)
        in_sql = shown(term, sql[key]) if key in sql else None
        wanted = shown(term, expected[key]) if key in expected else None
        others = [value for value in (in_sql, wanted) if value is not None]
        if found is None:
            ok = False  # the CSV lacks a term
        elif others:
            ok = all(found == value for value in others)
        else:
            ok = None if term.split(" ")[0] in DAX_ONLY else False  # a term nobody knows is a difference
        rows.append((case, term, found, in_sql, wanted, ok))
    return rows


def markdown(dataset, rows, label=None):
    def cell(value):
        return "" if value is None else value.replace("|", "\\|").replace("\n", " ")

    marks = {True: "yes", False: "**NO**", None: ""}
    differences = sum(row[5] is False for row in rows)
    lines = [
        "",
        f"## Dataset `{dataset}`: {differences} difference(s)" + (f" ({label})" if label else ""),
        "",
        "| case | term | DAX | SQL | expected | ok |",
        "|---|---|---|---|---|---|",
    ]
    for *texts, ok in rows:
        lines.append(f"| {' | '.join(map(cell, texts))} | {marks[ok]} |")
    return "\n".join(lines) + "\n"


def workbook_path(text):
    return None if text.lower() == "none" else Path(text)


def main(arguments=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    report = commands.add_parser("report", help="compare the CSV of Desktop and write markdown")
    report.add_argument("--dax", type=Path, required=True)
    report.add_argument("--out", type=Path, default=REPOSITORY / "powerbi" / "checks.md")
    report.add_argument("--append", action="store_true", help="add a section instead of writing the file anew")
    report.add_argument("--label", help="text added to the heading of the section")
    alone = commands.add_parser("sql", help="write the SQL side alone, as CSV")
    alone.add_argument("--out", type=Path, required=True)
    for command in (report, alone):
        command.add_argument("--dataset", choices=("worked_example", "simulated"), required=True)
        command.add_argument(
            "--workbook", type=workbook_path, default=WORKBOOK, help="the what-if workbook Desktop read, or none"
        )
    options = parser.parse_args(arguments)

    with db.connect() as connection:
        sql = sql_side(connection, options.workbook)
        published = has_published_run(connection)

    if options.command == "sql":
        with options.out.open("w", encoding="utf-8", newline="") as file:
            writer = csv.writer(file)
            writer.writerow(("case", "term", "value"))
            writer.writerows((case, term, shown(term, value)) for (case, term), value in sql.items())
        return 0

    expected = expected_values() if options.dataset == "worked_example" else {}
    if not published:  # the model cannot give these terms, so expected.json is not asked for them
        expected = {key: value for key, value in expected.items() if key[1].split(" ")[0] not in FROM_AS_OF}
    rows = compare(read_dax(options.dax), sql, expected)
    present = options.append and options.out.exists()
    before = options.out.read_text(encoding="utf-8") if present else HEADER
    options.out.write_text(before + markdown(options.dataset, rows, options.label), encoding="utf-8", newline="\r\n")
    differences = sum(row[5] is False for row in rows)
    print(f"{len(rows)} terms, {differences} difference(s)")
    return 1 if differences else 0


if __name__ == "__main__":
    sys.exit(main())
