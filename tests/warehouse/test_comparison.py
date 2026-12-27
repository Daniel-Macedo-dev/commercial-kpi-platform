"""CRM against ERP: each difference has one row and one reason, and the rows add up to the total difference."""

import json
import random
from collections import Counter, defaultdict
from datetime import date, timedelta
from decimal import Decimal
from hashlib import md5

import pytest

from pipeline.files import start_run
from pipeline.schema import apply_ddl
from tests.warehouse.helpers import (
    build,
    build_as_of,
    copy_warehouse,
    load_landing,
    load_worked_example,
    status_of,
)
from tests.worked_example_files import INPUTS_PATH, write_landing

pytestmark = pytest.mark.db

EXPECTED = json.loads(INPUTS_PATH.with_name("expected.json").read_text(encoding="utf-8"))
AS_OF = date(2026, 4, 27)
ROWS = """
    select match_key, to_char(month_start, 'YYYY-MM'), opportunity_id, invoice_number, sales_rep_code, reason_code,
        difference_amount, is_explained
    from marts.fct_crm_erp_match
    order by 2, 3 nulls last, 4, 6
"""
COLUMNS = (
    "match_key",
    "month",
    "opportunity_id",
    "invoice_number",
    "sales_rep_code",
    "reason_code",
    "difference_amount",
    "is_explained",
)


def comparison(connection):
    return [dict(zip(COLUMNS, row, strict=True)) for row in connection.execute(ROWS)]


def of_deal(rows, opportunity_id):
    return [
        (row["month"], row["reason_code"], row["difference_amount"])
        for row in rows
        if row["opportunity_id"] == opportunity_id
    ]


@pytest.fixture(scope="module")
def worked_example(module_warehouse_db, tmp_path_factory):
    """The rows of two builds of the worked example, and the deals."""
    landing = write_landing(tmp_path_factory.mktemp("comparison") / "landing")
    load_worked_example(module_warehouse_db, landing, AS_OF)
    build_as_of(AS_OF)
    first = comparison(module_warehouse_db)
    deals = {
        opportunity_id: values
        for opportunity_id, *values in module_warehouse_db.execute(
            "select opportunity_id, stage, created_on, closed_on, amount from marts.fct_opportunity"
        )
    }
    build_as_of(AS_OF)
    return first, comparison(module_warehouse_db), deals


def test_the_worked_example_gives_the_rows_worked_out_by_hand(worked_example):
    rows, _, _ = worked_example
    names = ("month", "opportunity_id", "invoice_number", "reason_code")

    def key(row):
        return tuple(row[name] or "" for name in names)

    found = sorted((*key(row), row["difference_amount"]) for row in rows)
    expected = sorted((*key(row), Decimal(row["difference_amount"])) for row in EXPECTED["comparison_rows"])

    assert found == expected
    march = sum(row["difference_amount"] for row in rows if row["month"] == "2026-03")
    assert march == Decimal(EXPECTED["cases"]["march_total"]["crm_minus_erp"]) == Decimal("1045.00")


def test_rows_carry_the_rep_the_explanation_and_a_key_made_of_their_parts(worked_example):
    rows, _, _ = worked_example

    for row in rows:
        text = f"{row['opportunity_id'] or ''}|{row['invoice_number'] or ''}|{row['reason_code']}|{row['month']}-01"
        assert row["match_key"] == md5(text.encode()).hexdigest()
        assert row["is_explained"] == (row["reason_code"] != "AMOUNT_DIFFERS")
        assert row["sales_rep_code"] == ("R23" if row["opportunity_id"] == "D4" else "R16")


def test_deals_have_their_dates_in_sao_paulo_and_the_amount_of_their_items(worked_example):
    _, _, deals = worked_example

    assert len(deals) == 9
    assert deals["D1"] == ["won", date(2026, 2, 22), date(2026, 3, 4), Decimal("1750.00")]
    assert deals["D2"] == ["won", date(2026, 3, 21), date(2026, 3, 31), Decimal("600.00")]
    assert deals["D8"] == ["open", date(2026, 3, 20), None, Decimal("200.00")]


def test_a_second_build_gives_the_same_rows_and_keys(worked_example):
    first, second, _ = worked_example

    assert first
    assert first == second


def deliver(landing, received_on, name, rows):
    """Add an ERP file with these rows, given in the order of the columns of its contract."""
    header = next((landing / "erp").glob(f"*/{name.rsplit('_', 2)[0]}_*.csv")).read_text(encoding="utf-8")
    folder = landing / "erp" / received_on
    folder.mkdir(exist_ok=True)
    lines = [header.splitlines()[0], *(";".join(row) for row in rows)]
    (folder / name).write_bytes(("\n".join(lines) + "\n").encode("utf-8"))


def built_worked_example(connection, tmp_path):
    landing = write_landing(tmp_path / "landing")
    load_worked_example(connection, landing, AS_OF)
    build_as_of(AS_OF)
    return landing


def build_after_delivery(connection, landing):
    load_landing(connection, landing, date(2026, 5, 4))
    build_as_of("2026-05-04")
    return comparison(connection)


def test_a_cancellation_that_arrives_later_turns_matched_into_invoice_cancelled(warehouse_db, tmp_path):
    landing = built_worked_example(warehouse_db, tmp_path)
    assert of_deal(comparison(warehouse_db), "D1") == [("2026-03", "MATCHED", Decimal("0.00"))]

    deliver(landing, "2026-05-04", "cancellations_2026-W18_v1.csv", [["001001", "2026-04-28"]])
    rows = build_after_delivery(warehouse_db, landing)

    assert of_deal(rows, "D1") == [("2026-03", "INVOICE_CANCELLED", Decimal("1750.00"))]


def invoice_line(number, day, units, price, gross, tax, deal):
    return [number, "1", day, "R16", "11.222.333/0001-00", "P07" if deal == "D5" else "P01", units, price, gross,
            "0.00", tax, deal]


FOR_D5 = ("1", "400.00", "400.00", "72.00", "D5")


@pytest.mark.parametrize(
    "name, rows, expected",
    [
        (
            # A corrected file of the week of 30 March, with the invoice that was missing.
            "invoice_lines_2026-W14_v2.csv",
            [
                ["001004", "1", "2026-03-30", "R23", "12.ABC.345/01DE-00", "P13", "4", "250.00", "1000.00", "100.00",
                 "162.00", "D4"],
                invoice_line("001005", "2026-04-02", "6", "100.00", "600.00", "108.00", "D2"),
                invoice_line("001007", "2026-03-31", *FOR_D5),
            ],
            [("2026-03", "MATCHED", Decimal("0.00"))],
        ),
        (
            "invoice_lines_2026-W18_v1.csv",
            [invoice_line("001007", "2026-04-28", *FOR_D5)],
            [("2026-03", "TIMING", Decimal("400.00")), ("2026-04", "TIMING", Decimal("-400.00"))],
        ),
    ],
    ids=["same-month", "next-month"],
)
def test_an_invoice_that_arrives_later_replaces_not_invoiced(warehouse_db, tmp_path, name, rows, expected):
    landing = built_worked_example(warehouse_db, tmp_path)
    assert of_deal(comparison(warehouse_db), "D5") == [("2026-03", "NOT_INVOICED", Decimal("400.00"))]

    deliver(landing, "2026-05-04", name, rows)

    assert of_deal(build_after_delivery(warehouse_db, landing), "D5") == expected


DEALS = 300
RANDOM_AS_OF = date(2025, 6, 16)
CENT = Decimal("0.01")


def random_day(rng, month):
    return date(2025, month, 1) + timedelta(days=rng.randrange(28))


def random_sales(seed):
    """Deals, invoice lines and cancelled invoices with every kind of difference between them."""
    rng = random.Random(seed)
    products = [f"P{number:02d}" for number in range(1, 21)]
    deals, lines, cancelled = [], [], []

    def price():
        return Decimal(rng.randrange(100, 100_000)) * CENT

    def invoice(day, rep, deal_ref, sold):
        number = f"{len({line[0] for line in lines}) + 1:06d}"
        for line_number, (product, units, unit_price) in enumerate(sold, start=1):
            gross = units * unit_price
            discount = (gross * rng.choice([0, 0, 5, 10]) / 100).quantize(CENT)
            lines.append((number, line_number, day, rep, product, units, unit_price, gross, discount, deal_ref))
        return number

    for number in range(1, DEALS + 1):
        opportunity_id, rep = f"D{number:04d}", rng.choice(["R01", "R02", "R03"])
        stage = rng.choices(["won", "lost", "open"], [8, 1, 1])[0]
        month = rng.randrange(1, 6)
        items = []
        for product in rng.sample(products, rng.randrange(1, 4)):
            units = rng.randrange(1, 9)
            items.append((product, units, (units * price() + rng.randrange(3) * CENT).quantize(CENT)))
        deals.append((opportunity_id, rep, stage, random_day(rng, month), items))

        kind = rng.choice(["full", "cut", "price", "later", "cancelled", "missing", "parts", "extra", "replaced"])
        if kind == "missing":
            continue
        sold = [(product, units, (amount / units).quantize(CENT)) for product, units, amount in items]
        invoice_month = month + 1 if kind == "later" else month
        if kind == "cut":
            sold = [(product, max(units - rng.randrange(1, 3), 1), unit) for product, units, unit in sold]
        if kind == "price":
            sold = [(product, units, unit + rng.choice([-50, 50]) * CENT) for product, units, unit in sold]
        if kind == "extra":
            sold.append((rng.choice(products), 2, price()))
        if kind in ("cancelled", "replaced"):
            cancelled.append(invoice(random_day(rng, invoice_month), rep, opportunity_id, sold))
        if kind == "cancelled":
            continue
        invoice(random_day(rng, invoice_month), rep, opportunity_id, sold)
        if kind == "parts":
            invoice(random_day(rng, min(month + 1, 5)), rep, opportunity_id, sold[:1])

    for deal_ref in [None, "UNKNOWN"] * 10:
        invoice(random_day(rng, rng.randrange(1, 6)), "R02", deal_ref, [(rng.choice(products), 1, price())])
    return deals, lines, cancelled


def store(connection, deals, lines, cancelled):
    """Put the sales in ``raw``, as one load of two ERP files and of the CRM would."""
    apply_ddl(connection)
    run_id = start_run(connection, RANDOM_AS_OF)
    received_on, updated_at = date(2025, 6, 9), "2025-06-09T12:00:00Z"

    def batch(contract, count):
        return connection.execute(
            "insert into ops.load_batch (run_id, contract, period, file_version, sha256, file_name, received_on, "
            "status, rows_read, rows_loaded, rows_quarantined) "
            "values (%s, %s, '2025-W23', 1, 'x', 'x', %s, 'loaded', %s, %s, 0) returning batch_id",
            [run_id, contract, received_on, count, count],
        ).fetchone()[0]

    with connection.cursor() as cursor:
        batch_id = batch("erp_invoice_lines", len(lines))
        cursor.executemany(
            "insert into raw.erp_invoice_line values "
            "(%s, %s, %s, %s, %s, %s, '11222333000100', %s, %s, %s, %s, %s, 0, %s, %s, '2025-W23', 1)",
            [(batch_id, row, *line[:9], line[9], received_on) for row, line in enumerate(lines, start=2)],
        )
        batch_id = batch("erp_cancellations", len(cancelled))
        cursor.executemany(
            "insert into raw.erp_cancellation values (%s, %s, %s, %s, %s, '2025-W23', 1)",
            [(batch_id, row, number, received_on, received_on) for row, number in enumerate(cancelled, start=2)],
        )
        cursor.execute("insert into raw.crm_account values ('A001', 'Clinic', '11222333000100', %s)", [updated_at])
        cursor.executemany(
            "insert into raw.crm_sales_rep values (%s, 'Rep', 'SOUTHEAST', 'HOSPITAL', %s)",
            [(rep, updated_at) for rep in ("R01", "R02", "R03")],
        )
        cursor.executemany(
            "insert into raw.crm_opportunity values (%s, 'A001', %s, %s, %s, %s, %s, %s)",
            [
                (
                    opportunity_id,
                    rep,
                    stage,
                    f"{closed}T12:00:00Z",
                    None if stage == "open" else f"{closed}T15:00:00Z",
                    updated_at,
                    json.dumps([{"product_code": p, "units": u, "amount": str(a)} for p, u, a in items]),
                )
                for opportunity_id, rep, stage, closed, items in deals
            ],
        )


def test_random_deals_and_invoices_leave_no_residual_in_any_month(warehouse_db, tmp_path):
    deals, lines, cancelled = random_sales(seed=7)
    store(warehouse_db, deals, lines, cancelled)
    project = copy_warehouse(tmp_path)

    result = build("--as-of", str(RANDOM_AS_OF), "--project-dir", str(project))

    assert result.returncode == 0, result.stdout + result.stderr
    assert status_of(project, "comparison_residual") == "pass"

    difference = defaultdict(Decimal)
    for _, _, stage, closed, items in deals:
        if stage == "won":
            difference[f"{closed:%Y-%m}"] += sum(amount for _, _, amount in items)
    for number, _, day, _, _, _, _, gross, discount, _ in lines:
        if number not in cancelled:
            difference[f"{day:%Y-%m}"] -= gross - discount
    rows = comparison(warehouse_db)
    found = defaultdict(Decimal)
    for row in rows:
        found[row["month"]] += row["difference_amount"]
    assert found == difference
    reasons = Counter(row["reason_code"] for row in rows)
    assert set(reasons) == {
        "MATCHED",
        "NOT_INVOICED",
        "INVOICE_CANCELLED",
        "TIMING",
        "PARTIAL_INVOICE",
        "AMOUNT_DIFFERS",
        "NO_DEAL",
    }
    assert min(reasons.values()) >= 5
