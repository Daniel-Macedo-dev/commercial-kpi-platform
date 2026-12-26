"""The truth file must agree with the delivered files, read and added up here independently."""

import json
from collections import defaultdict
from dataclasses import replace
from datetime import UTC, date, datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

import openpyxl
import pytest

from simulator.__main__ import main
from simulator.build import build_world
from simulator.truth import build_truth
from tests.simulator.helpers import invoice_rows, product_lines

ZERO = Decimal("0.00")
ALL_MONTHS = [f"{year}-{month:02d}" for year in (2025, 2026) for month in range(1, 13)]
CLOSED_MONTHS = ALL_MONTHS[:-1]


def read_truth(out):
    return json.loads((out / "truth" / "truth.json").read_text(encoding="utf-8"))


def money(value):
    return f"{value:.2f}"


def totals_from_files(landing, last_month):
    lines = product_lines()
    totals = defaultdict(lambda: {"gross": ZERO, "discount": ZERO, "tax": ZERO, "units": 0, "target": None})
    for row in invoice_rows(landing):
        key = (row["invoice_date"][:7], row["sales_rep_code"], lines[row["product_code"]])
        totals[key]["gross"] += Decimal(row["gross_amount"])
        totals[key]["discount"] += Decimal(row["discount_amount"])
        totals[key]["tax"] += Decimal(row["tax_amount"])
        totals[key]["units"] += int(row["units"])
    for path in sorted(landing.glob("targets/*/*.xlsx")):
        workbook = openpyxl.load_workbook(path, read_only=True)
        header, *rows = workbook["Targets"].iter_rows(values_only=True)
        workbook.close()
        for row in rows:
            for month, value in zip(header[2:], row[2:], strict=True):
                if value is not None and month <= last_month:
                    totals[(month, row[0], row[1])]["target"] = Decimal(str(value))
    return [
        {
            "month": month,
            "sales_rep_code": rep,
            "product_line_code": line,
            "gross_sales": money(t["gross"]),
            "discounts": money(t["discount"]),
            "taxes": money(t["tax"]),
            "returns": "0.00",
            "net_sales": money(t["gross"] - t["discount"] - t["tax"]),
            "units": t["units"],
            "target": None if t["target"] is None else money(t["target"]),
        }
        for (month, rep, line), t in sorted(totals.items())
    ]


def invoiced_from_files(landing):
    amounts, invoices = defaultdict(lambda: ZERO), defaultdict(set)
    for row in invoice_rows(landing):
        month = row["invoice_date"][:7]
        amounts[month] += Decimal(row["gross_amount"]) - Decimal(row["discount_amount"])
        invoices[month].add(row["invoice_number"])
    return amounts, invoices


def test_totals_match_the_files(default_run):
    truth = read_truth(default_run.out)

    assert truth["totals"] == totals_from_files(default_run.out / "landing", "2026-12")


def test_months_match_the_files(default_run):
    months = read_truth(default_run.out)["months"]
    amounts, invoices = invoiced_from_files(default_run.out / "landing")

    assert [m["month"] for m in months] == ALL_MONTHS
    for m in months:
        assert m["invoiced_amount"] == money(amounts[m["month"]])
        assert m["valid_invoices"] == len(invoices[m["month"]])


def test_won_deals_equal_invoices_in_closed_months(default_run):
    months = {m["month"]: m for m in read_truth(default_run.out)["months"]}

    for month in CLOSED_MONTHS:
        assert Decimal(months[month]["crm_won_amount"]) > 0
        assert months[month]["crm_won_amount"] == months[month]["invoiced_amount"], month


def test_crm_figures_match_the_deals(default_run):
    amounts, won, lost = defaultdict(lambda: ZERO), defaultdict(int), defaultdict(int)
    for deal in build_world(42, date(2026, 12, 21)).deals:
        if deal.closed_at is None:
            continue
        month = f"{deal.closed_at.astimezone(ZoneInfo('America/Sao_Paulo')):%Y-%m}"
        if deal.stage == "won":
            amounts[month] += sum(item.gross_amount - item.discount_amount for item in deal.items)
            won[month] += 1
        else:
            lost[month] += 1

    for m in read_truth(default_run.out)["months"]:
        month = m["month"]
        expected = (money(amounts[month]), won[month], lost[month])
        assert (m["crm_won_amount"], m["deals_won"], m["deals_lost"]) == expected


def test_a_deal_belongs_to_its_month_in_sao_paulo():
    world = build_world(42, date(2026, 4, 30))
    closed = datetime(2026, 4, 1, 1, 30, tzinfo=UTC)  # 31 March, 22:30, in Sao Paulo.
    deal = replace(next(d for d in world.deals if d.stage == "won"), closed_at=closed, updated_at=closed)

    truth = build_truth(replace(world, deals=(deal,), invoices=()))

    months = {m["month"]: (m["deals_won"], m["crm_won_amount"]) for m in truth["months"]}
    assert months["2026-03"] == (1, money(sum(item.amount for item in deal.items)))
    assert months["2026-04"] == (0, "0.00")


def test_only_delivered_files_count(tmp_path):
    # A Wednesday: the invoices of its week are delivered only on the next Monday.
    assert main(["--out", str(tmp_path), "--as-of", "2025-03-12"]) == 0
    truth = read_truth(tmp_path)

    assert truth["totals"] == totals_from_files(tmp_path / "landing", "2025-03")
    assert [m["month"] for m in truth["months"]] == ["2025-01", "2025-02", "2025-03"]
    march = truth["months"][-1]
    assert Decimal(march["crm_won_amount"]) > Decimal(march["invoiced_amount"])
    assert max(row["invoice_date"] for row in invoice_rows(tmp_path / "landing")) <= "2025-03-09"


def test_format_of_the_truth_file(default_run):
    content = (default_run.out / "truth" / "truth.json").read_bytes()
    truth = read_truth(default_run.out)

    assert b"\r" not in content and content.endswith(b"\n")
    assert list(truth) == ["seed", "as_of", "faults", "totals", "months", "quarantined", "planted"]
    assert (truth["seed"], truth["as_of"]) == (42, "2026-12-21")
    assert truth["faults"] == truth["quarantined"] == truth["planted"] == []
    assert list(truth["months"][0]) == [
        "month",
        "invoiced_amount",
        "valid_invoices",
        "crm_won_amount",
        "deals_won",
        "deals_lost",
    ]


def test_company_achievement_is_believable(default_run):
    sales, targets = defaultdict(lambda: ZERO), defaultdict(lambda: ZERO)
    for record in read_truth(default_run.out)["totals"]:
        if record["target"] is not None:
            sales[record["month"]] += Decimal(record["net_sales"])
            targets[record["month"]] += Decimal(record["target"])
    achievement = [sales[month] / targets[month] for month in CLOSED_MONTHS]

    assert all(Decimal("0.60") <= value <= Decimal("1.40") for value in achievement), achievement
    assert min(achievement) < 1 < max(achievement), achievement


@pytest.mark.parametrize("folder", ["cancellations", "returns"])
def test_no_cancellations_or_returns_yet(default_run, folder):
    files = sorted((default_run.out / "landing").glob(f"erp/*/{folder}_*.csv"))

    assert len(files) == 103
    assert all(path.read_bytes().count(b"\n") == 1 for path in files)


def test_default_run_is_fast_and_has_103_weekly_deliveries(default_run):
    deliveries = sorted(path.name for path in (default_run.out / "landing" / "erp").iterdir())

    assert default_run.seconds < 30
    assert len(deliveries) == 103
    assert (deliveries[0], deliveries[-1]) == ("2025-01-06", "2026-12-21")
    assert all(date.fromisoformat(name).weekday() == 0 for name in deliveries)
