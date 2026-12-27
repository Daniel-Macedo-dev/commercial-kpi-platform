"""Each planted fault, found again in the delivered files and the CRM records, without the simulator's own sums."""

import csv
import hashlib
import io
import json
import re
from calendar import monthrange
from collections import Counter, defaultdict
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from functools import cache
from zoneinfo import ZoneInfo

import openpyxl
import pytest

from simulator.__main__ import main
from simulator.build import build_world, parse_faults
from simulator.erp_files import plan_erp_files, render_erp_file
from simulator.faults import plant
from simulator.targets_file import plan_target_files, render_target_file
from simulator.truth import build_truth
from simulator.world import Invoice, InvoiceLine
from tests.simulator.helpers import hashes

AS_OF = date(2026, 12, 21)
SAO_PAULO = ZoneInfo("America/Sao_Paulo")
CENT = Decimal("0.01")
ZERO = Decimal("0.00")
INVOICES = "erp_invoice_lines"
MONEY_COLUMNS = ("unit_price", "gross_amount", "discount_amount", "tax_amount")
ALL_MONTHS = [date(year, month, 1) for year in (2025, 2026) for month in range(1, 13)]
BASE_DIGEST = "bf253e4566ed89da9e815d05811404bd4224c70d353f815e5b1949e31fe5d8cc"


@dataclass(frozen=True)
class Simulation:
    world: object
    files: dict
    truth: dict


@cache
def simulate(faults="", as_of=AS_OF, deals_per_week=(50, 70), seed=42):
    names = parse_faults(faults)
    world = build_world(seed, as_of, names, deals_per_week)
    files = dict(render_erp_file(file) for file in plan_erp_files(world))
    files.update(render_target_file(file) for file in plan_target_files(world))
    return Simulation(world, files, json.loads(json.dumps(build_truth(world, names))))


def digest(out):
    """One hash over the path and the bytes of every delivered file and of the truth file."""
    result = hashlib.sha256()
    for name, content_digest in hashes(out).items():
        result.update(f"{name}:{content_digest}\n".encode())
    return result.hexdigest()


# Reading the files.


def week_of(day):
    year, week, _ = day.isocalendar()
    return f"{year}-W{week:02d}"


def monday(day):
    return day - timedelta(days=day.weekday())


def delivery(day):
    return monday(day) + timedelta(days=7)


def erp_name(kind, day, version=1, delivered=None):
    return f"erp/{delivered or delivery(day)}/{kind}_{week_of(day)}_v{version}.csv"


def text_of(content):
    try:
        return content.decode("utf-8")
    except UnicodeDecodeError:
        return content.decode("cp1252")


def table(content):
    header, *rows = csv.reader(io.StringIO(text_of(content)), delimiter=";")
    return header, rows


def records(content):
    header, rows = table(content)
    return [dict(zip(header, row, strict=True)) for row in rows]


def amount(text):
    if "," in text:
        text = text.removeprefix("R$").strip("\xa0 ").replace(".", "").replace(",", ".")
    return Decimal(text)


def cells(content):
    workbook = openpyxl.load_workbook(io.BytesIO(content), read_only=True)
    header, *rows = workbook["Targets"].iter_rows(values_only=True)
    workbook.close()
    return {
        (month, row[0], row[1]): None if value is None else Decimal(str(value)).quantize(CENT)
        for row in rows
        for month, value in zip(header[2:], row[2:], strict=True)
    }


def difference(base, faulted):
    """(files only in the base, files only with the fault, files in both with other bytes)."""
    return (
        set(base.files) - set(faulted.files),
        set(faulted.files) - set(base.files),
        {name for name in set(base.files) & set(faulted.files) if base.files[name] != faulted.files[name]},
    )


def planted(simulation, fault):
    return [entry for entry in simulation.truth["planted"] if entry["fault"] == fault]


def codes(entry):
    return Counter(report["code"] for report in entry["reports"])


def lines_of(simulation):
    """(invoice number, line number) to the row of the first version."""
    return {
        (row["invoice_number"], int(row["line_number"])): row
        for name, content in sorted(simulation.files.items())
        if "/invoice_lines_" in name and name.endswith("_v1.csv")
        for row in records(content)
    }


def cents(value):
    return value.quantize(CENT, ROUND_HALF_UP)


def taxed(gross, discount):
    return cents((gross - discount) * Decimal("0.18"))


def test_without_faults_every_file_is_that_of_the_base_commit(default_run):
    assert digest(default_run.out) == BASE_DIGEST


# F1 to F5: faults of the weekly files.


def test_f1_the_file_of_the_first_of_october_arrives_a_week_late():
    base, faulted = simulate(), simulate("F1")
    days = [date(2025, 10, 1), date(2026, 10, 1)]
    on_time = {erp_name("invoice_lines", day) for day in days}
    late = {erp_name("invoice_lines", day, delivered=delivery(day) + timedelta(days=7)) for day in days}

    assert difference(base, faulted) == (on_time, late, set())
    for day in days:
        original = erp_name("invoice_lines", day)
        moved = erp_name("invoice_lines", day, delivered=delivery(day) + timedelta(days=7))
        assert faulted.files[moved] == base.files[original]
    assert [entry["keys"] for entry in planted(faulted, "F1")] == [
        {"contract": INVOICES, "period": week_of(day)} for day in days
    ]
    assert [entry["reports"] for entry in planted(faulted, "F1")] == [[], []]


def test_f1_reports_the_missing_file_until_it_arrives():
    missing, arrived = simulate("F1", date(2026, 10, 5)), simulate("F1", date(2026, 10, 12))
    day = date(2026, 10, 1)
    on_time = simulate("", date(2026, 10, 5)).files[erp_name("invoice_lines", day)]
    deals = {(row["invoice_date"][:7], row["deal_ref"]) for row in records(on_time)}

    assert not any(f"invoice_lines_{week_of(day)}" in name for name in missing.files)
    assert erp_name("cancellations", day) in missing.files and erp_name("returns", day) in missing.files
    entry = planted(missing, "F1")[-1]
    assert entry["keys"]["period"] == week_of(day)
    assert [r for r in entry["reports"] if r["code"] == "MISSING_FILE"] == [
        {"code": "MISSING_FILE", "contract": INVOICES, "period": week_of(day)}
    ]
    assert {(r["month"], r["opportunity_id"]) for r in entry["reports"] if r["code"] == "NOT_INVOICED"} == deals
    assert len(entry["reports"]) == len(deals) + 1
    assert erp_name("invoice_lines", day, delivered=date(2026, 10, 12)) in arrived.files
    assert planted(arrived, "F1")[-1]["reports"] == []


def test_f2_a_corrected_week_is_sent_again():
    base, faulted = simulate(), simulate("F2")
    days = [date(year, month, 15) for year in (2025, 2026) for month in (2, 5, 8, 11)]
    again = {erp_name("invoice_lines", day, 2, delivery(day) + timedelta(days=28)) for day in days}

    assert difference(base, faulted) == (set(), again, set())
    assert [entry["keys"]["period"] for entry in planted(faulted, "F2")] == [week_of(day) for day in days]
    for day, entry in zip(days, planted(faulted, "F2"), strict=True):
        first = records(faulted.files[erp_name("invoice_lines", day)])
        second = records(faulted.files[erp_name("invoice_lines", day, 2, delivery(day) + timedelta(days=28))])
        keys = {(line["invoice_number"], line["line_number"]) for line in entry["keys"]["lines"]}
        # A week may hold fewer than two invoices of the deals that this fault may pick.
        assert len(keys) <= 2 and len({number for number, _ in keys}) == len(keys)
        eligible = {
            number
            for (number, _), row in lines_of(base).items()
            if monday(date.fromisoformat(row["invoice_date"])) == monday(day) and int(row["deal_ref"][1:]) % 14 == 2
        }
        assert len(keys) == min(2, len(eligible))
        changed = set()
        for old, new in zip(first, second, strict=True):
            if old != new:
                gross = Decimal(old["gross_amount"])
                discount = Decimal(old["discount_amount"]) + cents(gross * Decimal("0.05"))
                assert new == old | {"discount_amount": str(discount), "tax_amount": str(taxed(gross, discount))}
                changed.add((old["invoice_number"], int(old["line_number"])))
        assert changed == keys
        assert codes(entry) == Counter(
            FILE_REPLACED=1, AMOUNT_DIFFERS=len(keys), UNEXPLAINED_DIFFERENCE=min(len(keys), 1)
        )
        assert not keys or {"code": "UNEXPLAINED_DIFFERENCE", "month": f"{day:%Y-%m}"} in entry["reports"]
    assert any(len(entry["keys"]["lines"]) == 2 for entry in planted(faulted, "F2"))


def test_f2_is_not_listed_before_the_second_version_arrives():
    def listed(as_of):
        entries = planted(simulate("F2", as_of), "F2")
        return [entry["keys"]["lines"] for entry in entries if entry["keys"]["period"] == "2026-W07"]

    assert listed(date(2026, 3, 15)) == []
    (lines,) = listed(date(2026, 3, 16))
    assert lines


def test_f2_corrects_the_only_invoice_that_fits():
    # With this seed, one invoice of the week is of a deal that this fault may pick.
    simulation = simulate("F2", date(2025, 3, 17), seed=2)
    eligible = {
        number
        for (number, _), row in lines_of(simulation).items()
        if week_of(date.fromisoformat(row["invoice_date"])) == "2025-W07" and int(row["deal_ref"][1:]) % 14 == 2
    }
    (entry,) = planted(simulation, "F2")

    assert eligible == {"001216"} and entry["keys"]["period"] == "2025-W07"
    assert [line["invoice_number"] for line in entry["keys"]["lines"]] == ["001216"]


def test_f3_one_line_appears_twice():
    base, faulted = simulate(), simulate("F3")
    days = [date(year, month, 8) for year in (2025, 2026) for month in (1, 5, 9)]
    names = {erp_name("invoice_lines", day) for day in days}

    assert difference(base, faulted) == (set(), set(), names)
    assert [entry["keys"]["period"] for entry in planted(faulted, "F3")] == [week_of(day) for day in days]
    for day, entry in zip(days, planted(faulted, "F3"), strict=True):
        name = erp_name("invoice_lines", day)
        before, after = table(base.files[name])[1], table(faulted.files[name])[1]
        extra = Counter(map(tuple, after)) - Counter(map(tuple, before))
        (row,) = extra.elements()
        key = entry["keys"]["invoice_number"], entry["keys"]["line_number"]
        assert (row[0], int(row[1])) == key and len(after) == len(before) + 1
        assert entry["reports"] == [
            {
                "code": "DUPLICATE_LINES",
                "contract": INVOICES,
                "period": week_of(day),
                "invoice_number": key[0],
                "line_number": key[1],
            }
        ]


def test_f4_a_renamed_column_and_an_extra_column():
    base, faulted = simulate(), simulate("F4")
    renamed, extra = erp_name("invoice_lines", date(2026, 3, 2)), erp_name("invoice_lines", date(2026, 3, 16))

    assert (week_of(date(2026, 3, 2)), week_of(date(2026, 3, 16))) == ("2026-W10", "2026-W12")
    assert difference(base, faulted) == (set(), set(), {renamed, extra})
    header, rows = table(base.files[renamed])
    assert table(faulted.files[renamed]) == ([h.replace("tax_amount", "tax_value") for h in header], rows)
    header, rows = table(base.files[extra])
    assert table(faulted.files[extra]) == ([*header, "cost_center"], [[*row, "CC01"] for row in rows])
    assert [entry["reports"] for entry in planted(faulted, "F4")] == [
        [{"code": "FILE_REJECTED", "contract": INVOICES, "period": "2026-W10"}],
        [{"code": "EXTRA_COLUMN", "contract": INVOICES, "period": "2026-W12", "column": "cost_center"}],
    ]


def old_money(value):
    return "R$\xa0" + f"{Decimal(value):,.2f}".translate(str.maketrans(",.", ".,"))


def test_f5_an_old_encoding_and_one_unreadable_amount():
    base, faulted = simulate(), simulate("F5")
    days = [date(year, month, 22) for year in (2025, 2026) for month in (3, 7, 11)]
    names = {erp_name("invoice_lines", day) for day in days}
    base_lines = lines_of(base)

    assert difference(base, faulted) == (set(), set(), names)
    entries = planted(faulted, "F5")
    assert [entry["keys"]["period"] for entry in entries] == [week_of(day) for day in days]
    quarantined = []
    for day, entry in zip(days, entries, strict=True):
        content = faulted.files[erp_name("invoice_lines", day)]
        with pytest.raises(UnicodeDecodeError):
            content.decode("utf-8")
        assert b"R$\xa0" in content
        key = entry["keys"]["invoice_number"], entry["keys"]["line_number"]
        expected = []
        for row in records(base.files[erp_name("invoice_lines", day)]):
            row = row | {column: old_money(row[column]) for column in MONEY_COLUMNS}
            if (row["invoice_number"], int(row["line_number"])) == key:
                row["gross_amount"] = "#REF!"
            expected.append(row)
        assert records(content) == expected
        assert sum(number == key[0] for number, _ in base_lines) >= 2
        assert codes(entry) == {"OLD_ENCODING": 1, "QUARANTINED_ROWS": 1, "PARTIAL_INVOICE": 1}
        deal = base_lines[key]["deal_ref"]
        assert {"code": "PARTIAL_INVOICE", "month": f"{day:%Y-%m}", "opportunity_id": deal} in entry["reports"]
        quarantined.append((week_of(day), key))

    found = faulted.truth["quarantined"]
    assert [(q["period"], (q["invoice_number"], q["line_number"])) for q in found] == quarantined
    for record in found:
        row = base_lines[record["invoice_number"], record["line_number"]]
        assert (record["contract"], record["month"]) == (INVOICES, row["invoice_date"][:7])
        assert (record["gross_sales"], record["discounts"], record["taxes"], record["units"]) == (
            row["gross_amount"],
            row["discount_amount"],
            row["tax_amount"],
            int(row["units"]),
        )
        assert record["sales_rep_code"] == row["sales_rep_code"] and record["product_line_code"]


# F6, F7, F9, F10, F13 and F14: returns, cancellations, customers, targets and territories.


def test_f6_partial_returns_and_returns_without_invoice():
    base, faulted = simulate(), simulate("F6")
    only_base, only_faulted, changed = difference(base, faulted)
    assert not only_base and not only_faulted and all("/returns_" in name for name in changed)

    lines = lines_of(faulted)
    rows = {row["return_number"]: row for name in changed for row in records(faulted.files[name])}
    entries = planted(faulted, "F6")
    assert sorted(rows) == sorted(entry["keys"]["return_number"] for entry in entries)
    partial, unknown = Counter(), []
    for entry in entries:
        keys = entry["keys"]
        row = rows[keys["return_number"]]
        assert (row["invoice_number"], int(row["line_number"])) == (keys["invoice_number"], keys["line_number"])
        source = [
            line
            for key, line in lines.items()
            if line["deal_ref"] == keys["opportunity_id"] and line["product_code"] == row["product_code"]
        ]
        (line,) = source
        posted = date.fromisoformat(row["posted_on"])
        assert posted == date.fromisoformat(line["invoice_date"]) + timedelta(days=10)
        units = int(row["units"])
        assert 1 <= units < int(line["units"]) and row["sales_rep_code"] == line["sales_rep_code"]
        gross = units * Decimal(line["unit_price"])
        discount = cents(gross * Decimal(line["discount_amount"]) / Decimal(line["gross_amount"]))
        assert [row["gross_amount"], row["discount_amount"], row["tax_amount"]] == [
            f"{gross:.2f}",
            f"{discount:.2f}",
            f"{taxed(gross, discount):.2f}",
        ]
        if (row["invoice_number"], int(row["invoice_line_number"])) in lines:
            assert row["invoice_number"] == line["invoice_number"] and entry["reports"] == []
            partial[line["invoice_date"][:7]] += 1
        else:
            unknown.append((line["invoice_date"][:7], row["invoice_number"]))
            assert row["posted_on"][:7] == line["invoice_date"][:7]
            assert entry["reports"] == [
                {"code": "RETURN_WITHOUT_INVOICE", "return_number": row["return_number"], "line_number": 1}
            ]
    # The last invoices of December 2026 have their return after `as_of`.
    assert all(partial[f"{month:%Y-%m}"] == 1 for month in ALL_MONTHS[:-1])
    assert [month for month, _ in unknown] == [f"{year}-{m:02d}" for year in (2025, 2026) for m in (2, 6, 10)]
    assert [number for _, number in unknown] == [str(number) for number in range(900001, 900007)]


def test_f7_one_invoice_of_each_month_is_cancelled():
    base, faulted = simulate(), simulate("F7")
    only_base, only_faulted, changed = difference(base, faulted)
    assert not only_base and not only_faulted and all("/cancellations_" in name for name in changed)

    lines = lines_of(faulted)
    dates = {number: date.fromisoformat(row["invoice_date"]) for (number, _), row in lines.items()}
    rows = [row for name in changed for row in records(faulted.files[name])]
    entries = planted(faulted, "F7")
    assert sorted(row["invoice_number"] for row in rows) == sorted(e["keys"]["invoice_number"] for e in entries)
    for row in rows:
        assert date.fromisoformat(row["cancelled_on"]) == dates[row["invoice_number"]] + timedelta(days=14)
    months = [f"{dates[entry['keys']['invoice_number']]:%Y-%m}" for entry in entries]
    assert sorted(months)[:23] == [f"{month:%Y-%m}" for month in ALL_MONTHS[:-1]]
    for entry, month in zip(entries, months, strict=True):
        deal = entry["keys"]["opportunity_id"]
        assert lines[entry["keys"]["invoice_number"], 1]["deal_ref"] == deal
        assert entry["reports"] == [{"code": "INVOICE_CANCELLED", "month": month, "opportunity_id": deal}]


def test_f9_shared_and_missing_tax_ids():
    base, faulted = simulate(), simulate("F9")
    before = {account.account_id: account for account in base.world.accounts}
    after = {account.account_id: account for account in faulted.world.accounts}

    def plain(tax_id):
        return re.sub(r"[./ -]", "", tax_id)

    assert after["A081"].tax_id != before["A005"].tax_id
    assert plain(after["A081"].tax_id) == before["A005"].tax_id
    assert after["A081"].name not in {account.name for account in before.values()}
    assert after["A012"].tax_id is None
    assert {key for key in before if after[key] != before[key]} == {"A012"}
    assert set(after) - set(before) == {"A081"}
    assert "A081" in {assignment.account_id for assignment in faulted.world.territory_assignments}

    of_five = [deal.opportunity_id for deal in base.world.deals if deal.account_id == "A005"]
    moved = {d.opportunity_id for d, old in zip(faulted.world.deals, base.world.deals, strict=True) if d != old}
    assert moved == set(of_five[1::2])
    assert {d.account_id for d in faulted.world.deals if d.opportunity_id in moved} == {"A081"}

    seven = before["A007"].tax_id
    written = f"{seven[:2]}.{seven[2:5]}.{seven[5:8]}/{seven[8:12]}-{seven[12:]}"
    old_rows, new_rows = lines_of(base), lines_of(faulted)
    assert new_rows == {
        key: row | ({"customer_tax_id": written} if row["customer_tax_id"] == seven else {})
        for key, row in old_rows.items()
    }
    assert new_rows != old_rows

    reports = [report for entry in planted(faulted, "F9") for report in entry["reports"]]
    assert sorted(reports, key=lambda report: report["code"]) == [
        {"code": "INFERRED_CUSTOMER", "tax_id": before["A012"].tax_id},
        {"code": "NO_TAX_ID", "account_id": "A012"},
        {"code": "SHARED_TAX_ID", "tax_id": before["A005"].tax_id},
    ]
    assert [entry["keys"]["account_id"] for entry in planted(faulted, "F9")] == ["A007", "A012", "A081"]


def test_f10_changes_no_file_and_is_listed_once():
    base, faulted = simulate(), simulate("F10")

    assert faulted.files == base.files
    assert faulted.truth["planted"] == [{"fault": "F10", "keys": {}, "reports": []}]


def test_f13_revised_targets_and_a_line_without_target():
    base, faulted = simulate(), simulate("F13")
    revised = {2025: "targets/2025-07-07/targets_2025_v2.xlsx", 2026: "targets/2026-07-06/targets_2026_v2.xlsx"}
    first = {2025: "targets/2024-12-30/targets_2025_v1.xlsx", 2026: "targets/2025-12-29/targets_2026_v1.xlsx"}
    untargeted = ("R23", "CLINICAL_PRODUCTS")

    assert difference(base, faulted) == (set(), set(revised.values()), set(first.values()))
    for year in (2025, 2026):
        old = cells(base.files[first[year]])
        new = {key: None if key[1:] == untargeted else value for key, value in old.items()}
        assert cells(faulted.files[first[year]]) == new
        assert cells(faulted.files[revised[year]]) == {
            key: value if value is None or key[0] < f"{year}-07" else cents(value * Decimal("0.95"))
            for key, value in new.items()
        }
    sold = sorted(
        {
            row["invoice_date"][:7]
            for row in lines_of(faulted).values()
            if (row["sales_rep_code"], faulted.world.product_lines[row["product_code"]]) == untargeted
        }
    )
    reports = [report for entry in planted(faulted, "F13") for report in entry["reports"]]
    assert [r["month"] for r in reports if r["code"] == "NO_TARGET"] == sold
    assert sold and all((r["sales_rep_code"], r["product_line_code"]) == untargeted for r in reports if "month" in r)
    assert [r for r in reports if r["code"] != "NO_TARGET"] == [
        {"code": "FILE_REPLACED", "contract": "targets", "period": str(year)} for year in (2025, 2026)
    ]


def test_f13_targets_ignore_the_sales_volume():
    def targets(simulation):
        return {name: cells(content) for name, content in simulation.files.items() if name.endswith(".xlsx")}

    usual, doubled = simulate("F13"), simulate("F13", deals_per_week=(100, 140))

    assert len(doubled.world.invoices) > 1.8 * len(usual.world.invoices)
    assert targets(doubled) == targets(usual)


def test_f14_two_customers_change_territory():
    base, faulted = simulate(), simulate("F14")
    following = {
        "NORTH": "NORTHEAST",
        "NORTHEAST": "MIDWEST",
        "MIDWEST": "SOUTHEAST",
        "SOUTHEAST": "SOUTH",
        "SOUTH": "NORTH",
    }
    old = {a.account_id: a.region_code for a in base.world.territory_assignments}
    added = set(faulted.world.territory_assignments) - set(base.world.territory_assignments)

    assert faulted.files == base.files
    assert set(base.world.territory_assignments) <= set(faulted.world.territory_assignments)
    assert sorted((a.account_id, a.valid_from, a.region_code) for a in added) == [
        ("A020", date(2026, 5, 15), following[old["A020"]]),
        ("A040", date(2025, 9, 10), following[old["A040"]]),
    ]
    assert [(e["keys"]["account_id"], e["keys"]["valid_from"], e["reports"]) for e in planted(faulted, "F14")] == [
        ("A020", "2026-05-15", []),
        ("A040", "2025-09-10", []),
    ]
    earlier = simulate("F14", date(2026, 5, 14))
    assert [e["keys"]["account_id"] for e in planted(earlier, "F14")] == ["A040"]
    assert len(earlier.world.territory_assignments) == len(base.world.territory_assignments) + 1


# F11 and F12: deals and their invoices.


def last_day(day):
    return day.replace(day=monthrange(day.year, day.month)[1])


def local(moment):
    return moment.astimezone(SAO_PAULO)


def by_invoice(simulation):
    rows = defaultdict(list)
    for (number, _), row in lines_of(simulation).items():
        rows[number].append(row)
    return rows


def test_f11_a_deal_closes_late_on_the_last_day_of_the_month():
    base, faulted = simulate(), simulate("F11")
    before = {deal.opportunity_id: deal for deal in base.world.deals}
    after = {deal.opportunity_id: deal for deal in faulted.world.deals}
    old_rows, new_rows = by_invoice(base), by_invoice(faulted)
    entries = planted(faulted, "F11")

    moved = {entry["keys"]["opportunity_id"] for entry in entries}
    assert {key for key in before if before[key] != after[key]} == moved and before.keys() == after.keys()
    months = [entry["keys"]["month"] for entry in entries]
    # The last day of September is in the week that F1 delays.
    suitable = {
        f"{local(deal.closed_at):%Y-%m}"
        for key, deal in before.items()
        if int(key[1:]) % 14 == 11
        and deal.stage == "won"
        and (last_day(local(deal.closed_at).date()) - local(deal.closed_at).date()).days < 5
    }
    expected = [f"{month:%Y-%m}" for month in ALL_MONTHS if month.month != 9 and f"{month:%Y-%m}" in suitable]
    assert months == expected and len(months) > 12
    for entry in entries:
        keys = entry["keys"]
        old, new = before[keys["opportunity_id"]], after[keys["opportunity_id"]]
        end = last_day(date.fromisoformat(f"{keys['month']}-01"))
        assert (end - local(old.closed_at).date()).days < 5
        assert local(new.closed_at) == datetime(end.year, end.month, end.day, 22, 30, tzinfo=SAO_PAULO)
        assert new.updated_at == new.closed_at and new.items == old.items
        number = keys["invoice_number"]
        assert new_rows[number] == [row | {"invoice_date": end.isoformat()} for row in old_rows[number]]
        assert entry["reports"] == []
    numbers = {entry["keys"]["invoice_number"] for entry in entries}
    assert {n: r for n, r in new_rows.items() if n not in numbers} == {
        n: r for n, r in old_rows.items() if n not in numbers
    }


def test_f11_is_listed_by_the_date_after_the_fault():
    def listed(as_of):
        return [entry["keys"]["invoice_number"] for entry in planted(simulate("F11", as_of), "F11")]

    # Without the fault the invoice is delivered a week earlier.
    old = date.fromisoformat(lines_of(simulate())["001462", 1]["invoice_date"])
    assert delivery(old) <= date(2025, 4, 6)

    assert "001462" not in listed(date(2025, 4, 6))
    assert "001462" in listed(date(2025, 4, 7))


def test_f12_five_kinds_of_difference_each_month():
    base, faulted = simulate(), simulate("F12")
    deals = {deal.opportunity_id: deal for deal in faulted.world.deals}
    old_rows, new_rows = by_invoice(base), by_invoice(faulted)
    entries = planted(faulted, "F12")
    number_of = {rows[0]["deal_ref"]: number for number, rows in old_rows.items()}
    kinds = defaultdict(set)
    touched, removed = set(), set()
    for entry in entries:
        keys = entry["keys"]
        kind, month, deal = keys["kind"], keys["month"], keys["opportunity_id"]
        kinds[month].add(kind)
        number = number_of[deal]
        touched.add(number)
        old = old_rows[number]
        assert old[0]["invoice_date"][:7] == month
        comparison = {"month": month, "opportunity_id": deal}
        if kind == "not_invoiced":
            assert number not in new_rows and deal in deals
            assert entry["reports"] == [{"code": "NOT_INVOICED"} | comparison]
        elif kind == "no_deal":
            removed.add(deal)
            assert new_rows[number] == [row | {"deal_ref": ""} for row in old]
            assert entry["reports"] == [{"code": "NO_DEAL", "month": month, "invoice_number": number}]
        elif kind == "next_month":
            third = last_day(date.fromisoformat(f"{month}-01")) + timedelta(days=3)
            assert new_rows[number] == [row | {"invoice_date": third.isoformat()} for row in old]
            timing = {"code": "TIMING", "opportunity_id": deal, "invoice_number": number}
            assert entry["reports"] == [timing | {"month": month}, timing | {"month": f"{third:%Y-%m}"}]
        else:
            (change,) = [(was, now) for was, now in zip(old, new_rows[number], strict=True) if was != now]
            was, now = change
            units, price = int(was["units"]), Decimal(was["unit_price"])
            if kind == "partial":
                units -= 1
            else:
                price -= 5
            gross = units * price
            discount = cents(gross * Decimal(was["discount_amount"]) / Decimal(was["gross_amount"]))
            assert now == was | {
                "units": str(units),
                "unit_price": f"{price:.2f}",
                "gross_amount": f"{gross:.2f}",
                "discount_amount": f"{discount:.2f}",
                "tax_amount": f"{taxed(gross, discount):.2f}",
            }
            assert int(now["line_number"]) == keys["line_number"]
            if kind == "partial":
                assert entry["reports"] == [{"code": "PARTIAL_INVOICE"} | comparison]
            else:
                assert entry["reports"] == [
                    {"code": "AMOUNT_DIFFERS"} | comparison,
                    {"code": "UNEXPLAINED_DIFFERENCE", "month": month},
                ]

    gone = {d.opportunity_id for d in base.world.deals} - set(deals)
    # A deal that the CRM never had is missing even before its invoice is delivered and it is listed.
    assert removed <= gone and not (gone - removed) & {rows[0]["deal_ref"] for rows in new_rows.values()}
    assert not (gone - removed) & set(number_of)
    # The last "next month" invoice moves past `as_of`: it is not delivered, so it is not listed yet.
    undelivered = set(old_rows) - set(new_rows) - touched
    assert len(undelivered) <= 1 and all(old_rows[n][0]["invoice_date"].startswith("2026-12") for n in undelivered)
    assert {n: r for n, r in new_rows.items() if n not in touched} == {
        n: r for n, r in old_rows.items() if n not in touched | undelivered
    }
    every_kind = {"not_invoiced", "no_deal", "partial", "next_month", "different_amount"}
    for month in ALL_MONTHS[:-1]:
        # The 3rd of October is in the week that F1 delays.
        assert kinds[f"{month:%Y-%m}"] == every_kind - ({"next_month"} if month.month == 9 else set())


# Every fault alone and all of them: the rules of the comparison and the totals, worked out again here.

ALONE = [f"F{n}" for n in (1, 2, 3, 4, 5, 6, 7, 9, 10, 11, 12, 13, 14)]
COMPARISON_CODES = ("INVOICE_CANCELLED", "NOT_INVOICED", "PARTIAL_INVOICE", "AMOUNT_DIFFERS", "TIMING", "NO_DEAL")


def current_records(simulation, kind):
    """Rows of the highest version received of each period."""
    latest = {}
    for name, content in simulation.files.items():
        found = re.fullmatch(rf"erp/[^/]+/{kind}_(.+)_v(\d+)\.csv", name)
        if found and int(found[2]) >= latest.get(found[1], (0, b""))[0]:
            latest[found[1]] = int(found[2]), content
    return [record for _, content in latest.values() for record in records(content)]


def read_lines(simulation):
    """Lines that can be read, copies counted once. A renamed column is read as the column it was."""
    lines = {}
    for row in current_records(simulation, "invoice_lines"):
        if "tax_value" in row:
            row["tax_amount"] = row.pop("tax_value")
        if row["gross_amount"] != "#REF!":
            lines[row["invoice_number"], row["line_number"]] = row | {c: amount(row[c]) for c in MONEY_COLUMNS}
    return list(lines.values())


def cancelled_numbers(simulation):
    return {row["invoice_number"] for row in current_records(simulation, "cancellations")}


def comparison_rows(simulation):
    """The five rules of the comparison: (code, month, deal, invoice) to the amount of the row."""
    cancelled = cancelled_numbers(simulation)
    valid, gone = defaultdict(list), set()
    for row in read_lines(simulation):
        if row["invoice_number"] in cancelled:
            gone.add(row["deal_ref"])
        else:
            valid[row["deal_ref"], row["invoice_number"]].append(row)
    of_deal = defaultdict(dict)
    for (deal, number), rows in valid.items():
        of_deal[deal][number] = rows

    result = {}
    won = [deal for deal in simulation.world.deals if deal.stage == "won"]
    for deal in won:
        key = deal.opportunity_id
        month = f"{local(deal.closed_at):%Y-%m}"
        total = sum(item.gross_amount - item.discount_amount for item in deal.items)
        invoices = of_deal.pop(key, {})
        if not invoices:
            code = "INVOICE_CANCELLED" if key in gone else "NOT_INVOICED"
            result[code, month, key, ""] = total
            continue
        rows_before = len(result)
        invoiced, units = ZERO, Counter()
        for number, rows in invoices.items():
            value = sum(row["gross_amount"] - row["discount_amount"] for row in rows)
            invoiced += value
            units.update({row["product_code"]: int(row["units"]) for row in rows})
            invoice_month = rows[0]["invoice_date"][:7]
            if invoice_month != month:
                result["TIMING", month, key, number] = value
                result["TIMING", invoice_month, key, number] = -value
        if total != invoiced:
            partial = sum(
                cents((i.gross_amount - i.discount_amount) * max(0, i.units - units[i.product_code]) / i.units)
                for i in deal.items
            )
            rest = total - invoiced - partial
            if partial and abs(rest) <= CENT * len(deal.items):
                partial, rest = partial + rest, ZERO
            if partial:
                result["PARTIAL_INVOICE", month, key, ""] = partial
            if rest:
                result["AMOUNT_DIFFERS", month, key, ""] = rest
        if len(result) == rows_before:
            result["MATCHED", month, key, ""] = ZERO
    for invoices in of_deal.values():
        for number, rows in invoices.items():
            value = sum(row["gross_amount"] - row["discount_amount"] for row in rows)
            result["NO_DEAL", rows[0]["invoice_date"][:7], "", number] = -value
    return result


CASES = [
    *((faults, AS_OF) for faults in [*ALONE, "all"]),
    # The Monday on which the delayed file of F1 is still missing.
    ("F1", date(2026, 10, 5)),
]


@pytest.mark.parametrize(("faults", "as_of"), CASES)
def test_the_comparison_of_closed_months_is_what_the_truth_lists(faults, as_of):
    simulation = simulate(faults, as_of)
    rows = comparison_rows(simulation)
    reports = [report for entry in simulation.truth["planted"] for report in entry["reports"]]
    closed = [f"{month:%Y-%m}" for month in ALL_MONTHS if as_of > last_day(month) + timedelta(days=10)]
    assert len(closed) == (23 if as_of == AS_OF else 20)

    listed = {
        (r["code"], r["month"], r.get("opportunity_id", ""), r.get("invoice_number", ""))
        for r in reports
        if r["code"] in COMPARISON_CODES and r["month"] in closed
    }
    assert {key for key in rows if key[0] != "MATCHED" and key[1] in closed} == listed
    assert {r["month"] for r in reports if r["code"] == "UNEXPLAINED_DIFFERENCE" and r["month"] in closed} == {
        month for code, month, _, _ in rows if code == "AMOUNT_DIFFERS" and month in closed
    }
    months = {m["month"]: m for m in simulation.truth["months"]}
    for month in closed:
        difference_of_month = Decimal(months[month]["crm_won_amount"]) - Decimal(months[month]["invoiced_amount"])
        assert sum((value for key, value in rows.items() if key[1] == month), ZERO) == difference_of_month, month


@pytest.mark.parametrize(("faults", "as_of"), CASES)
def test_the_files_give_the_totals_of_the_truth(faults, as_of):
    simulation = simulate(faults, as_of)
    product_line = simulation.world.product_lines
    totals = defaultdict(lambda: [ZERO, ZERO, ZERO, ZERO, 0, None])
    cancelled = cancelled_numbers(simulation)
    invoiced, numbers = defaultdict(lambda: ZERO), defaultdict(set)
    for row in read_lines(simulation):
        month = row["invoice_date"][:7]
        # A cancelled invoice adds nothing, but its combination still has an invoice line.
        record = totals[month, row["sales_rep_code"], product_line[row["product_code"]]]
        if row["invoice_number"] in cancelled:
            continue
        record[0] += row["gross_amount"]
        record[1] += row["discount_amount"]
        record[2] += row["tax_amount"]
        record[4] += int(row["units"])
        invoiced[month] += row["gross_amount"] - row["discount_amount"]
        numbers[month].add(row["invoice_number"])
    for row in current_records(simulation, "returns"):
        record = totals[row["posted_on"][:7], row["sales_rep_code"], product_line[row["product_code"]]]
        record[3] += Decimal(row["gross_amount"]) - Decimal(row["discount_amount"]) - Decimal(row["tax_amount"])
    # Folder names sort by delivery date, so version 2 of a year comes after version 1.
    workbooks = {}
    for name in sorted(simulation.files):
        if name.endswith(".xlsx"):
            workbooks[name.split("/")[-1].split("_")[1]] = simulation.files[name]
    for content in workbooks.values():
        for key, value in cells(content).items():
            if value is not None and key[0] <= f"{as_of:%Y-%m}":
                totals[key][5] = value

    assert [
        {
            "month": month,
            "sales_rep_code": rep,
            "product_line_code": line,
            "gross_sales": f"{gross:.2f}",
            "discounts": f"{discount:.2f}",
            "taxes": f"{tax:.2f}",
            "returns": f"{returns:.2f}",
            "net_sales": f"{gross - discount - tax - returns:.2f}",
            "units": units,
            "target": None if target is None else f"{target:.2f}",
        }
        for (month, rep, line), (gross, discount, tax, returns, units, target) in sorted(totals.items())
    ] == simulation.truth["totals"]
    for month in simulation.truth["months"]:
        assert month["invoiced_amount"] == f"{invoiced[month['month']]:.2f}"
        assert month["valid_invoices"] == len(numbers[month["month"]])


def test_every_deal_picked_alone_is_picked_with_all_and_by_one_fault_only():
    everything = simulate("all")
    picked_by = defaultdict(set)
    for fault in ALONE:
        if fault == "F4":
            continue
        alone = [entry["keys"] for entry in planted(simulate(fault), fault)]
        assert alone == [entry["keys"] for entry in planted(everything, fault)], fault
        assert alone, fault
        for keys in alone:
            for line in keys.get("lines", [keys]):
                if deal := line.get("opportunity_id"):
                    picked_by[deal].add(fault)
                    assert int(deal[1:]) % 14 == int(fault[1:]), (fault, deal)

    assert {fault for faults in picked_by.values() for fault in faults} == {"F2", "F3", "F5", "F6", "F7", "F11", "F12"}
    assert all(len(faults) == 1 for faults in picked_by.values())


def test_only_f1_touches_an_invoice_of_a_week_that_it_delays():
    base, everything = simulate(), simulate("all")
    delayed = {monday(date(year, 10, 1)) for year in (2025, 2026)}
    picked = {
        line["opportunity_id"]
        for entry in everything.truth["planted"]
        if entry["fault"] != "F1"
        for line in entry["keys"].get("lines", [entry["keys"]])
        if "opportunity_id" in line
    }
    was = {row["deal_ref"]: row for row in lines_of(base).values()}
    now = {number: row["invoice_date"] for (number, _), row in lines_of(everything).items()}
    touched = set()
    for deal in picked & set(was):
        row = was[deal]
        # Neither where the invoice was nor where the fault moved it.
        for day in (row["invoice_date"], now.get(row["invoice_number"], row["invoice_date"])):
            if monday(date.fromisoformat(day)) in delayed:
                touched.add(deal)

    assert picked and not touched


@pytest.mark.parametrize(
    ("fault", "key", "value", "delivered"),
    [
        # The second version of the week of 15 May, four weeks after the first.
        ("F2", "period", "2026-W20", date(2026, 6, 15)),
        ("F3", "period", "2026-W19", date(2026, 5, 11)),
        # The week of 31 May, the date of the invoice.
        ("F11", "month", "2026-05", date(2026, 6, 1)),
    ],
)
def test_an_occurrence_is_not_listed_before_it_is_delivered(fault, key, value, delivered):
    def listed(as_of):
        return value in [entry["keys"][key] for entry in planted(simulate(fault, as_of), fault)]

    assert not listed(delivered - timedelta(days=1))
    assert listed(delivered)


def test_a_return_alone_gives_its_month_a_no_target_report():
    world = build_world(42, date(2025, 5, 1))
    product = next(code for code, line in world.product_lines.items() if line == "CLINICAL_PRODUCTS")
    line = InvoiceLine(1, product, 5, Decimal("100.00"), Decimal("500.00"), ZERO, Decimal("90.00"))
    # Deal 6 is one that F6 may pick. Its invoice is in March and its return, ten days later, in April.
    deal = replace(next(d for d in world.deals if d.stage == "won"), opportunity_id="D00006", sales_rep_code="R23")
    invoice = Invoice("001001", date(2025, 3, 25), deal.opportunity_id, "R23", "11222333000199", (line,))
    small = replace(world, deals=(deal,), invoices=(invoice,))

    faulted = plant(small, small.deals, small.invoices, ("F6", "F13"))

    assert [returned.posted_on for returned in faulted.changes.returns] == [date(2025, 4, 4)]
    reports = [report for entry in faulted.changes.planted for report in entry.reports]
    assert [report["month"] for report in reports if report["code"] == "NO_TARGET"] == ["2025-03", "2025-04"]


def test_unreadable_line_alone_makes_no_totals_row():
    world = build_world(42, date(2025, 5, 1))
    product_of = {line: product for product, line in world.product_lines.items()}
    lines = tuple(
        InvoiceLine(number, product_of[name], 5, Decimal("100.00"), Decimal("500.00"), ZERO, Decimal("90.00"))
        for number, name in enumerate(sorted(product_of)[:2], start=1)
    )
    # Deal 5 is one that F5 may pick, and the invoice is in a week that F5 writes in the old format.
    deal = replace(next(d for d in world.deals if d.stage == "won"), opportunity_id="D00005", sales_rep_code="R01")
    invoice = Invoice("001001", date(2025, 3, 18), deal.opportunity_id, "R01", "11222333000199", lines)
    # Without targets, only invoice and return lines make rows.
    small = replace(world, deals=(deal,), invoices=(invoice,), targets={})

    truth = build_truth(plant(small, small.deals, small.invoices, ("F5",)), ("F5",))

    (unreadable,) = truth["quarantined"]
    (readable,) = [line for line in lines if line.line_number != unreadable["line_number"]]
    assert [(row["month"], row["sales_rep_code"], row["product_line_code"]) for row in truth["totals"]] == [
        ("2025-03", "R01", world.product_lines[readable.product_code])
    ]


def test_a_month_whose_only_invoice_is_cancelled_keeps_its_totals_row():
    truth = simulate("all", date(2026, 6, 15), seed=3).truth
    rows = {(t["month"], t["sales_rep_code"], t["product_line_code"]): t for t in truth["totals"]}
    named = {
        (report["month"], report["sales_rep_code"], report["product_line_code"])
        for entry in truth["planted"]
        for report in entry["reports"]
        if report["code"] == "NO_TARGET"
    }

    assert not named - set(rows)
    row = rows["2026-05", "R23", "CLINICAL_PRODUCTS"]
    amounts = (row["gross_sales"], row["discounts"], row["taxes"], row["returns"], row["net_sales"])
    assert amounts == ("0.00",) * 5 and (row["units"], row["target"]) == (0, None)


def test_no_target_lists_a_combination_with_only_a_cancelled_invoice():
    simulation = simulate("all", date(2026, 6, 15), seed=3)
    month, rep, product_line = combination = ("2026-05", "R23", "CLINICAL_PRODUCTS")

    def matches(row, day):
        of_line = simulation.world.product_lines[row["product_code"]]
        return (row[day][:7], row["sales_rep_code"], of_line) == combination

    numbers = {row["invoice_number"] for row in read_lines(simulation) if matches(row, "invoice_date")}
    assert len(numbers) == 1 and numbers <= cancelled_numbers(simulation)
    assert not [row for row in current_records(simulation, "returns") if matches(row, "posted_on")]
    reports = [report for entry in planted(simulation, "F13") for report in entry["reports"]]
    assert {"code": "NO_TARGET", "month": month, "sales_rep_code": rep, "product_line_code": product_line} in reports


def test_february_june_and_october_each_have_a_return_without_invoice():
    # With this seed, June 2025 has a single invoice early enough for such a return.
    simulation = simulate("all", seed=77)
    posted = sorted(
        row["posted_on"][:7]
        for row in current_records(simulation, "returns")
        if int(row["invoice_number"]) >= 900001
    )

    assert posted == [f"{year}-{month:02d}" for year in (2025, 2026) for month in (2, 6, 10)]


def test_the_truth_file_is_sorted_and_lists_the_faults():
    truth = simulate("all").truth

    assert truth["faults"] == list(parse_faults("all"))
    assert [int(e["fault"][1:]) for e in truth["planted"]] == sorted(int(e["fault"][1:]) for e in truth["planted"])
    assert {e["fault"] for e in truth["planted"]} == set(truth["faults"])


def run(out, faults, as_of="2026-12-21"):
    return main(["--out", str(out), "--as-of", as_of, "--seed", "42", "--faults", faults])


def test_all_faults_give_the_same_bytes_and_a_later_date_only_adds_files(tmp_path):
    assert run(tmp_path / "one", "all") == 0
    assert run(tmp_path / "two", "all") == 0
    assert run(tmp_path / "early", "all", "2026-06-01") == 0

    assert hashes(tmp_path / "one") == hashes(tmp_path / "two")
    early, late = hashes(tmp_path / "early" / "landing"), hashes(tmp_path / "one" / "landing")
    assert early.items() <= late.items() and len(early) < len(late)
    # In the middle of a month, its deals are not all closed yet: the picks must not depend on that.
    mid_month = simulate("all", date(2026, 6, 15)).files
    assert mid_month.items() <= simulate("all").files.items()
    # The command writes the files that the other tests read.
    assert late == {name: hashlib.sha256(content).hexdigest() for name, content in simulate("all").files.items()}


@pytest.mark.parametrize("faults", ["F8", "F2,F99", "everything"])
def test_an_unknown_fault_is_refused_and_nothing_is_written(tmp_path, capsys, faults):
    assert run(tmp_path / "out", faults) == 1
    assert "unknown faults" in capsys.readouterr().err
    assert not (tmp_path / "out").exists()
