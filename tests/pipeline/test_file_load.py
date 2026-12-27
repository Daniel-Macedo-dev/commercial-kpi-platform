"""Loading delivery files: what is stored, what is refused, and what happens when it is done again."""

import io
import logging
import threading
import time
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from zipfile import ZipFile

import psycopg
import pytest
from openpyxl import Workbook, load_workbook

from pipeline import db
from pipeline.files import load_files, start_run
from tests.worked_example_files import write_landing

pytestmark = pytest.mark.db

RAW_TABLES = (
    "erp_invoice_line",
    "erp_cancellation",
    "erp_return_line",
    "target_cell",
    "crm_account",
    "crm_sales_rep",
    "crm_opportunity",
    "crm_territory_assignment",
)
LATE = date(2026, 12, 31)

INVOICE_HEADER = (
    "invoice_number;line_number;invoice_date;sales_rep_code;customer_tax_id;product_code;units;unit_price;"
    "gross_amount;discount_amount;tax_amount;deal_ref"
)
LINE_1 = "001001;1;2026-03-05;R16;11.222.333/0001-00;P01;10;100.00;1000.00;50.00;171.00;D1"
LINE_2 = "001001;2;2026-03-05;R16;11.222.333/0001-00;P07;2;400.00;800.00;0.00;144.00;"
RETURN_HEADER = (
    "return_number;line_number;posted_on;invoice_number;invoice_line_number;sales_rep_code;product_code;units;"
    "gross_amount;discount_amount;tax_amount"
)
CANCELLATION_HEADER = "invoice_number;cancelled_on"
MONTHS = [f"2026-{month:02d}" for month in range(1, 13)]
TARGET_HEADER = ["sales_rep_code", "product_line_code", *MONTHS]


def text_of(*lines):
    return "".join(f"{line}\n" for line in lines)


def deliver(landing, received_on, name, content):
    folder = landing / ("targets" if name.endswith(".xlsx") else "erp") / received_on
    folder.mkdir(parents=True, exist_ok=True)
    (folder / name).write_bytes(content if isinstance(content, bytes) else content.encode("utf-8"))


def workbook(*rows, sheet="Targets"):
    book = Workbook()
    book.active.title = sheet
    for row in rows:
        book.active.append(row)
    buffer = io.BytesIO()
    book.save(buffer)
    return buffer.getvalue()


def load(connection, landing, as_of=LATE):
    return load_files(connection, landing, as_of, start_run(connection, as_of))


def count(connection, table):
    return connection.execute(f"select count(*) from {table}").fetchone()[0]


def stored(connection):
    """Every row of ``raw``, ``ops.quarantine`` and ``ops.load_batch``."""
    tables = [f"raw.{table}" for table in RAW_TABLES] + ["ops.quarantine", "ops.load_batch"]
    return {table: connection.execute(f"select * from {table} order by 1, 2").fetchall() for table in tables}


def batches(connection):
    return connection.execute(
        "select period, file_version, status, error_code, rows_read, rows_loaded, rows_quarantined "
        "from ops.load_batch order by contract, period, file_version, batch_id"
    ).fetchall()


def quarantined(connection):
    return connection.execute(
        "select source_row, reason_code, column_name, errors, raw_row from ops.quarantine order by batch_id, source_row"
    ).fetchall()


def warnings(connection):
    return connection.execute("select warnings from ops.load_batch order by batch_id").fetchall()


# What a good file stores


def test_a_good_file_is_stored_typed(warehouse, tmp_path):
    deliver(tmp_path, "2026-03-09", "invoice_lines_2026-W10_v1.csv", text_of(INVOICE_HEADER, LINE_1, LINE_2))

    result = load(warehouse, tmp_path)

    assert not result.blocked
    [file] = result.files
    assert (file.contract, file.period, file.version) == ("erp_invoice_lines", "2026-W10", 1)
    assert (file.file_name, file.received_on) == ("invoice_lines_2026-W10_v1.csv", date(2026, 3, 9))
    assert (file.status, file.rows_read, file.rows_loaded, file.rows_quarantined) == ("loaded", 2, 2, 0)
    rows = warehouse.execute(
        "select source_row, invoice_number, line_number, invoice_date, sales_rep_code, customer_tax_id, product_code, "
        "units, unit_price, gross_amount, discount_amount, tax_amount, deal_ref, received_on, file_week, file_version "
        "from raw.erp_invoice_line order by source_row"
    ).fetchall()
    codes = ("R16", "11222333000100", "P01")
    amounts = (Decimal("100.00"), Decimal("1000.00"), Decimal("50.00"), Decimal("171.00"))
    origin = (date(2026, 3, 9), "2026-W10", 1)
    assert rows[0] == (2, "001001", 1, date(2026, 3, 5), *codes, 10, *amounts, "D1", *origin)
    assert rows[1][0] == 3
    assert rows[1][12] is None


def test_columns_are_matched_by_name_in_any_order(warehouse, tmp_path):
    content = text_of("cancelled_on;invoice_number", "2026-03-29;001003")
    deliver(tmp_path, "2026-03-30", "cancellations_2026-W13_v1.csv", content)

    load(warehouse, tmp_path)

    assert warehouse.execute("select invoice_number, cancelled_on from raw.erp_cancellation").fetchall() == [
        ("001003", date(2026, 3, 29))
    ]


@pytest.mark.parametrize("newline", ["\n", "\r\n"])
def test_source_row_is_the_line_of_the_file(warehouse, tmp_path, newline):
    lines = [CANCELLATION_HEADER, '"00\n1";2026-03-29', "001003;2026-03-29", "001004;bad"]
    content = newline.join(lines) + newline
    deliver(tmp_path, "2026-03-30", "cancellations_2026-W13_v1.csv", content)

    load(warehouse, tmp_path)

    rows = warehouse.execute("select source_row from raw.erp_cancellation order by 1").fetchall()
    assert rows == [(2,), (4,)]
    assert quarantined(warehouse)[0][0] == 5


def test_a_target_line_gives_one_row_per_month(warehouse, tmp_path):
    line = ["R16", "MEDICAL_DEVICES", 1500.25, None, "1.234,56", *[None] * 9]
    deliver(tmp_path, "2025-12-29", "targets_2026_v1.xlsx", workbook(TARGET_HEADER, line))

    result = load(warehouse, tmp_path)

    assert (result.files[0].rows_read, result.files[0].rows_loaded) == (1, 1)
    rows = warehouse.execute(
        "select source_row, month_start, sales_rep_code, product_line_code, target_amount, target_year, received_on, "
        "file_version from raw.target_cell order by month_start"
    ).fetchall()
    amounts = [Decimal("1500.25"), None, Decimal("1234.56"), *[None] * 9]
    assert rows == [
        (2, date(2026, month, 1), "R16", "MEDICAL_DEVICES", amount, 2026, date(2025, 12, 29), 1)
        for month, amount in enumerate(amounts, start=1)
    ]


# The same file again


def two_empty_weeks(landing):
    deliver(landing, "2026-03-09", "returns_2026-W10_v1.csv", text_of(RETURN_HEADER))
    deliver(landing, "2026-03-16", "returns_2026-W11_v1.csv", text_of(RETURN_HEADER))


def test_second_load_adds_nothing(warehouse, tmp_path):
    two_empty_weeks(tmp_path)
    bad_line = LINE_2.replace("800.00", "abc")
    deliver(tmp_path, "2026-03-09", "invoice_lines_2026-W10_v1.csv", text_of(INVOICE_HEADER, LINE_1, bad_line))
    deliver(tmp_path, "2026-03-30", "cancellations_2026-W13_v1.csv", text_of(CANCELLATION_HEADER, "001003;2026-03-29"))
    line = ["R16", "MEDICAL_DEVICES", *[100] * 12]
    deliver(tmp_path, "2025-12-29", "targets_2026_v1.xlsx", workbook(TARGET_HEADER, line))
    first_run = load(warehouse, tmp_path)
    first = stored(warehouse)

    second_run = load(warehouse, tmp_path)

    assert {file.status for file in first_run.files} == {"loaded"}
    assert {file.status for file in second_run.files} == {"known"}
    assert len(second_run.files) == 5
    assert len(first["raw.erp_invoice_line"]) == len(first["ops.quarantine"]) == 1
    assert stored(warehouse) == first
    assert not second_run.blocked


def test_two_empty_weeks_with_equal_bytes_are_both_loaded(warehouse, tmp_path):
    two_empty_weeks(tmp_path)

    load(warehouse, tmp_path)

    assert batches(warehouse) == [
        ("2026-W10", 1, "loaded", None, 0, 0, 0),
        ("2026-W11", 1, "loaded", None, 0, 0, 0),
    ]


# Rejected files


def test_renamed_column_rejects_the_file(warehouse, tmp_path, caplog):
    renamed = INVOICE_HEADER.replace("tax_amount", "vat_amount")
    deliver(tmp_path, "2026-03-09", "invoice_lines_2026-W10_v1.csv", text_of(renamed, LINE_1))

    result = load(warehouse, tmp_path)

    assert result.blocked
    assert (result.files[0].status, result.files[0].error_code) == ("rejected", "MISSING_COLUMN")
    assert batches(warehouse) == [("2026-W10", 1, "rejected", "MISSING_COLUMN", 0, 0, 0)]
    assert count(warehouse, "raw.erp_invoice_line") == count(warehouse, "ops.quarantine") == 0
    assert "tax_amount" in caplog.text


def test_missing_target_month_rejects_the_file(warehouse, tmp_path):
    deliver(tmp_path, "2025-12-29", "targets_2026_v1.xlsx", workbook(TARGET_HEADER[:-1], ["R16", "MEDICAL_DEVICES"]))

    assert load(warehouse, tmp_path).files[0].error_code == "MISSING_COLUMN"


def test_rejected_file_blocks_again(warehouse, tmp_path):
    deliver(tmp_path, "2026-03-30", "cancellations_2026-W13_v1.csv", text_of("invoice_number;when", "1;2026-03-29"))
    assert load(warehouse, tmp_path).blocked
    [(batch_id, first_run)] = warehouse.execute("select batch_id, run_id from ops.load_batch").fetchall()

    second = load(warehouse, tmp_path)

    assert second.blocked
    assert second.files[0].status == "rejected"
    [(same_batch, second_run)] = warehouse.execute("select batch_id, run_id from ops.load_batch").fetchall()
    assert same_batch == batch_id
    assert second_run > first_run


@pytest.mark.parametrize("first_seen", ["2026-03-30", "2026-04-06"])
def test_rejected_bytes_delivered_twice_keep_the_first_date(warehouse, tmp_path, first_seen):
    name, content = "cancellations_2026-W13_v1.csv", text_of("invoice_number;when")
    deliver(tmp_path, first_seen, name, content)
    load(warehouse, tmp_path)

    # The other copy appears later, whichever of the two dates it has.
    for received_on in ("2026-03-30", "2026-04-06"):
        deliver(tmp_path, received_on, name, content)
    result = load(warehouse, tmp_path)

    assert [file.status for file in result.files] == ["rejected", "rejected"]
    assert warehouse.execute("select received_on from ops.load_batch").fetchall() == [(date(2026, 3, 30),)]


def test_a_rejected_file_that_left_the_folder_still_blocks(warehouse, tmp_path):
    name = "cancellations_2026-W13_v1.csv"
    deliver(tmp_path, "2026-03-30", name, text_of("invoice_number;when"))
    load(warehouse, tmp_path)
    (tmp_path / "erp" / "2026-03-30" / name).unlink()

    assert load(warehouse, tmp_path).blocked
    assert not load(warehouse, tmp_path, as_of=date(2026, 3, 29)).blocked


def test_a_good_file_in_the_place_of_a_rejected_one_stops_the_block(warehouse, tmp_path):
    name = "cancellations_2026-W13_v1.csv"
    deliver(tmp_path, "2026-03-30", name, text_of("invoice_number;when"))
    assert load(warehouse, tmp_path).blocked

    deliver(tmp_path, "2026-03-30", name, text_of(CANCELLATION_HEADER, "001003;2026-03-29"))

    assert not load(warehouse, tmp_path).blocked
    assert not load(warehouse, tmp_path).blocked
    assert count(warehouse, "raw.erp_cancellation") == 1


def test_a_rejected_file_that_passes_is_loaded_in_the_same_row(warehouse, tmp_path):
    deliver(tmp_path, "2026-03-30", "cancellations_2026-W13_v1.csv", text_of(CANCELLATION_HEADER, "001003;2026-03-29"))
    load(warehouse, tmp_path)
    # As if an older program had refused the same bytes.
    warehouse.execute("delete from raw.erp_cancellation")
    warehouse.execute(
        "update ops.load_batch set status = 'rejected', error_code = 'MISSING_COLUMN', rows_read = 0, rows_loaded = 0"
    )

    result = load(warehouse, tmp_path)

    assert not result.blocked
    assert batches(warehouse) == [("2026-W13", 1, "loaded", None, 1, 1, 0)]
    assert count(warehouse, "raw.erp_cancellation") == 1


def test_higher_version_clears_a_rejection(warehouse, tmp_path):
    deliver(tmp_path, "2026-03-30", "cancellations_2026-W13_v1.csv", text_of("invoice_number;when", "1;2026-03-29"))
    deliver(tmp_path, "2026-04-06", "cancellations_2026-W13_v2.csv", text_of(CANCELLATION_HEADER, "001003;2026-03-29"))

    assert load(warehouse, tmp_path, as_of=date(2026, 4, 5)).blocked
    assert not load(warehouse, tmp_path, as_of=date(2026, 4, 6)).blocked
    assert batches(warehouse) == [
        ("2026-W13", 1, "rejected", "MISSING_COLUMN", 0, 0, 0),
        ("2026-W13", 2, "loaded", None, 1, 1, 0),
    ]


def test_a_rejected_correction_blocks_although_the_first_version_loaded(warehouse, tmp_path):
    # Version 10 is higher than version 9, although it comes first in text order.
    deliver(tmp_path, "2026-03-30", "cancellations_2026-W13_v9.csv", text_of(CANCELLATION_HEADER, "001003;2026-03-29"))
    deliver(tmp_path, "2026-04-06", "cancellations_2026-W13_v10.csv", text_of("invoice_number", "001003"))

    assert load(warehouse, tmp_path).blocked


@pytest.mark.parametrize("version", ["0000000010", "1000000000", "2147483647"])
def test_a_rejected_version_of_ten_digits_blocks(warehouse, tmp_path, version):
    good = text_of(CANCELLATION_HEADER, "001003;2026-03-29")
    deliver(tmp_path, "2026-03-30", "cancellations_2026-W13_v9.csv", good)
    deliver(tmp_path, "2026-04-06", f"cancellations_2026-W13_v{version}.csv", text_of("invoice_number", "001003"))

    result = load(warehouse, tmp_path)

    assert [file.status for file in result.files] == ["loaded", "rejected"]
    assert result.blocked


@pytest.mark.parametrize(
    ("written", "version"),
    [("2147483647", 2147483647), ("1000000000", 1000000000), ("0000000002", 2), ("00000000000002", 2)],
)
def test_a_version_is_read_by_its_value(warehouse, tmp_path, written, version):
    good = text_of(CANCELLATION_HEADER, "001003;2026-03-29")
    deliver(tmp_path, "2026-03-30", f"cancellations_2026-W13_v{written}.csv", good)

    result = load(warehouse, tmp_path)

    assert [file.version for file in result.files] == [version]
    assert warehouse.execute("select file_version from raw.erp_cancellation").fetchall() == [(version,)]


@pytest.mark.parametrize("written", ["2147483648", "02147483648", "9999999999", "10000000000"])
def test_a_version_too_big_for_the_database_is_ignored_and_logged(warehouse, tmp_path, caplog, written):
    name = f"cancellations_2026-W13_v{written}.csv"
    deliver(tmp_path, "2026-03-30", name, text_of(CANCELLATION_HEADER, "001003;2026-03-29"))

    result = load(warehouse, tmp_path)

    assert result.files == []
    assert batches(warehouse) == []
    assert name in caplog.text


def test_the_later_delivery_of_one_version_decides(warehouse, tmp_path):
    name = "cancellations_2026-W13_v1.csv"
    deliver(tmp_path, "2026-03-30", name, text_of("invoice_number"))
    deliver(tmp_path, "2026-04-06", name, text_of(CANCELLATION_HEADER))
    assert not load(warehouse, tmp_path).blocked

    deliver(tmp_path, "2026-04-13", name, text_of("cancelled_on"))
    assert load(warehouse, tmp_path).blocked


GOOD_TARGETS = workbook(TARGET_HEADER, ["R16", "MEDICAL_DEVICES", *[100] * 12])


@pytest.mark.parametrize(
    ("name", "content"),
    [
        ("cancellations_2026-W13_v1.csv", b""),
        ("cancellations_2026-W13_v1.csv", b"\n001003;2026-03-29\n"),
        ("cancellations_2026-W13_v1.csv", b"001003;2026-03-29\n"),
        ("cancellations_2026-W13_v1.csv", b"invoice_number;cancelled_on\n0010\x0003;2026-03-29\n"),
        ("cancellations_2026-W13_v1.csv", "invoice_number;cancelled_on\n".encode("utf-16")),
        ("cancellations_2026-W13_v1.csv", b"invoice_number;cancelled_on\n\x81;2026-03-29\n"),
        ("cancellations_2026-W13_v1.csv", b'invoice_number;cancelled_on\n"001003;2026-03-29\n001004;2026-03-29\n'),
        ("cancellations_2026-W13_v1.csv", b"invoice_number;cancelled_on;cancelled_on\n001003;2026-03-29;2026-03-28\n"),
        ("targets_2026_v1.xlsx", b"not a workbook"),
        ("targets_2026_v1.xlsx", GOOD_TARGETS[: len(GOOD_TARGETS) // 2]),
        ("targets_2026_v1.xlsx", workbook(TARGET_HEADER, sheet="Sheet1")),
        ("targets_2026_v1.xlsx", workbook()),
        ("targets_2026_v1.xlsx", workbook([*TARGET_HEADER, "2026-12"])),
    ],
    ids=["empty", "blank-first-line", "no-header", "nul", "utf-16", "no-encoding", "open-quote", "repeated-column",
         "not-a-workbook", "cut-workbook", "no-sheet", "empty-sheet", "repeated-month"],
)  # fmt: skip
def test_a_file_that_cannot_be_read_is_rejected(warehouse, tmp_path, name, content):
    deliver(tmp_path, "2026-03-30", name, content)

    result = load(warehouse, tmp_path)

    assert result.blocked
    [batch] = batches(warehouse)
    assert batch[2:] == ("rejected", "UNREADABLE_FILE", 0, 0, 0)
    assert count(warehouse, "raw.erp_cancellation") == count(warehouse, "raw.target_cell") == 0


def test_a_rejected_file_does_not_stop_the_others(warehouse, tmp_path):
    deliver(tmp_path, "2026-03-09", "invoice_lines_2026-W10_v1.csv", b"")
    deliver(tmp_path, "2026-03-30", "cancellations_2026-W13_v1.csv", text_of(CANCELLATION_HEADER, "001003;2026-03-29"))

    result = load(warehouse, tmp_path)

    assert [file.status for file in result.files] == ["rejected", "loaded"]
    assert result.blocked


def targets_of(year, *lines):
    header = ["sales_rep_code", "product_line_code", *(f"{year}-{month:02d}" for month in range(1, 13))]
    return workbook(header, *lines)


@pytest.mark.parametrize(
    "lines",
    [[["R16", "MEDICAL_DEVICES", *[100] * 12]], [["R16", "MEDICAL_DEVICES", *[None] * 12]], []],
    ids=["good-line", "no-amounts", "no-lines"],
)
def test_a_year_outside_the_calendar_rejects_only_its_file(warehouse, tmp_path, lines):
    deliver(tmp_path, "2025-12-22", "targets_0000_v1.xlsx", targets_of("0000", *lines))
    deliver(tmp_path, "2025-12-29", "targets_2026_v1.xlsx", GOOD_TARGETS)

    result = load(warehouse, tmp_path)

    assert batches(warehouse) == [
        ("0000", 1, "rejected", "UNREADABLE_FILE", 0, 0, 0),
        ("2026", 1, "loaded", None, 1, 1, 0),
    ]
    assert warehouse.execute("select distinct target_year from raw.target_cell").fetchall() == [(2026,)]
    assert result.blocked


@pytest.mark.parametrize("year", ["0001", "9999"])
def test_the_first_and_last_year_of_the_calendar_load(warehouse, tmp_path, year):
    line = ["R16", "MEDICAL_DEVICES", *[100] * 12]
    deliver(tmp_path, "2025-12-29", f"targets_{year}_v1.xlsx", targets_of(year, line))

    assert load(warehouse, tmp_path).files[0].status == "loaded"
    assert count(warehouse, "raw.target_cell") == 12


# Warnings


def test_extra_column_warns(warehouse, tmp_path):
    deliver(
        tmp_path,
        "2026-03-30",
        "cancellations_2026-W13_v1.csv",
        text_of("invoice_number;reason;cancelled_on", "001003;late;2026-03-29"),
    )

    result = load(warehouse, tmp_path)

    assert not result.blocked
    assert result.files[0].warnings == [{"code": "EXTRA_COLUMN", "column": "reason"}]
    assert warnings(warehouse) == [([{"code": "EXTRA_COLUMN", "column": "reason"}],)]
    assert count(warehouse, "raw.erp_cancellation") == 1


def test_extra_column_of_a_workbook_warns(warehouse, tmp_path):
    line = ["R16", "MEDICAL_DEVICES", *[100] * 12, "note"]
    deliver(tmp_path, "2025-12-29", "targets_2026_v1.xlsx", workbook([*TARGET_HEADER, "2025-12"], line))

    load(warehouse, tmp_path)

    assert warnings(warehouse) == [([{"code": "EXTRA_COLUMN", "column": "2025-12"}],)]
    assert count(warehouse, "raw.target_cell") == 12


@pytest.mark.parametrize(
    ("encoding", "expected"),
    [("utf-8", []), ("utf-8-sig", []), ("cp1252", [{"code": "OLD_ENCODING"}])],
)
def test_encodings(warehouse, tmp_path, encoding, expected):
    money = LINE_1.replace("1000.00", "R$\u00a01.000,00").replace("D1", "Negócio")
    content = text_of(INVOICE_HEADER, money).encode(encoding)
    deliver(tmp_path, "2026-03-09", "invoice_lines_2026-W10_v1.csv", content)

    load(warehouse, tmp_path)

    assert warnings(warehouse) == [(expected,)]
    rows = warehouse.execute("select invoice_number, gross_amount, deal_ref from raw.erp_invoice_line").fetchall()
    assert rows == [("001001", Decimal("1000.00"), "Negócio")]


# Quarantine


def test_row_balance(warehouse, tmp_path):
    csv_text = text_of(INVOICE_HEADER, LINE_1, LINE_2.replace("800.00", "abc"), LINE_2, "001002;1")
    deliver(tmp_path, "2026-03-09", "invoice_lines_2026-W10_v1.csv", csv_text)
    book = workbook(
        TARGET_HEADER,
        ["R16", "MEDICAL_DEVICES", *[100] * 12],
        [None] * 14,
        ["R17", "MEDICAL_DEVICES", *[100] * 11, "abc"],
        ["R18", "MEDICAL_DEVICES", *[None] * 12],
    )
    deliver(tmp_path, "2025-12-29", "targets_2026_v1.xlsx", book)

    result = load(warehouse, tmp_path)

    # Both files: contract order puts the CSV first.
    assert batches(warehouse) == [("2026-W10", 1, "loaded", None, 4, 2, 2), ("2026", 1, "loaded", None, 3, 2, 1)]
    assert all(file.rows_read == file.rows_loaded + file.rows_quarantined for file in result.files)
    assert count(warehouse, "raw.erp_invoice_line") == 2
    assert count(warehouse, "raw.target_cell") == 24
    assert [row[0] for row in quarantined(warehouse)] == [4, 3, 5]


def test_the_worked_example_loads_without_quarantine(warehouse, tmp_path):
    result = load(warehouse, write_landing(tmp_path), as_of=date(2026, 4, 27))

    assert not result.blocked
    assert {file.status for file in result.files} == {"loaded"}
    assert count(warehouse, "ops.quarantine") == 0
    assert all(file.rows_read == file.rows_loaded for file in result.files)
    assert count(warehouse, "raw.erp_invoice_line") == 8
    assert count(warehouse, "raw.erp_cancellation") == 1
    assert count(warehouse, "raw.erp_return_line") == 3
    assert count(warehouse, "raw.target_cell") == 24
    corrected = warehouse.execute(
        "select file_version, received_on, discount_amount from raw.erp_invoice_line where invoice_number = '001006' "
        "order by 1"
    ).fetchall()
    assert corrected == [(1, date(2026, 3, 16), Decimal("0.00")), (2, date(2026, 4, 20), Decimal("20.00"))]
    targets = warehouse.execute(
        "select product_line_code, month_start, target_amount from raw.target_cell "
        "where target_amount is not null order by 1"
    ).fetchall()
    assert targets == [
        ("HOSPITAL_SOLUTIONS", date(2026, 3, 1), Decimal("600.00")),
        ("MEDICAL_DEVICES", date(2026, 3, 1), Decimal("1500.00")),
    ]


def test_the_worked_example_is_written_with_equal_bytes(tmp_path):
    def contents(folder):
        return {path.relative_to(folder): path.read_bytes() for path in folder.rglob("*") if path.is_file()}

    first = contents(write_landing(tmp_path / "first"))

    assert len(first) == 8 * 3 + 2
    assert contents(write_landing(tmp_path / "second")) == first
    # Two quick calls could agree by chance, so the workbook must not hold the time of writing at all.
    path = tmp_path / "first" / "targets" / "2025-12-29" / "targets_2026_v1.xlsx"
    with ZipFile(path) as archive:
        assert {entry.date_time for entry in archive.infolist()} == {(1980, 1, 1, 0, 0, 0)}
    properties = load_workbook(path).properties
    assert properties.created == properties.modified == datetime(2000, 1, 1)


def test_the_worked_example_files_look_like_deliveries(tmp_path):
    erp = write_landing(tmp_path) / "erp"

    empty_week = {path.name: path.read_text(encoding="utf-8") for path in (erp / "2026-04-13").iterdir()}
    assert empty_week == {
        "invoice_lines_2026-W15_v1.csv": text_of(INVOICE_HEADER),
        "cancellations_2026-W15_v1.csv": text_of(CANCELLATION_HEADER),
        "returns_2026-W15_v1.csv": text_of(RETURN_HEADER),
    }
    line = "001006;1;2026-03-12;R16;11.222.333/0001-00;P07;1;400.00;400.00;{};D9"
    first = (erp / "2026-03-16" / "invoice_lines_2026-W11_v1.csv").read_text(encoding="utf-8")
    second = (erp / "2026-04-20" / "invoice_lines_2026-W11_v2.csv").read_text(encoding="utf-8")
    assert first == text_of(INVOICE_HEADER, line.format("0.00;72.00"))
    assert second == text_of(INVOICE_HEADER, line.format("20.00;68.40"))


def test_quarantine_keeps_the_text_and_every_error(warehouse, tmp_path):
    line = "001001;1;05/03/2026;R16;11.222.333/0001-00;P01;;100.00;1.234;50.00;171.00;"
    deliver(tmp_path, "2026-03-09", "invoice_lines_2026-W10_v1.csv", text_of(INVOICE_HEADER, line))

    load(warehouse, tmp_path)

    [(source_row, reason, column, errors, raw_row)] = quarantined(warehouse)
    assert (source_row, reason, column) == (2, "BAD_DATE", "invoice_date")
    assert errors == [
        {"reason_code": "BAD_DATE", "column_name": "invoice_date"},
        {"reason_code": "MISSING_VALUE", "column_name": "units"},
        {"reason_code": "AMBIGUOUS_NUMBER", "column_name": "gross_amount"},
    ]
    assert raw_row == dict(zip(INVOICE_HEADER.split(";"), line.split(";"), strict=True))


def test_first_error_follows_the_contract_and_not_the_file(warehouse, tmp_path):
    deliver(tmp_path, "2026-03-30", "cancellations_2026-W13_v1.csv", text_of("cancelled_on;invoice_number", "bad;"))

    load(warehouse, tmp_path)

    assert quarantined(warehouse)[0][1:3] == ("MISSING_VALUE", "invoice_number")


def test_a_broken_row_rule_goes_to_quarantine(warehouse, tmp_path):
    line = LINE_1.replace("1000.00", "1000.01")
    deliver(tmp_path, "2026-03-09", "invoice_lines_2026-W10_v1.csv", text_of(INVOICE_HEADER, line))

    load(warehouse, tmp_path)

    [(_, reason, column, errors, _)] = quarantined(warehouse)
    assert (reason, column) == ("ROW_RULE", None)
    assert [error["rule"] for error in errors] == ["gross_amount = units * unit_price"]


@pytest.mark.parametrize("line", ["001003", "001003;2026-03-29;x", ""])
def test_a_line_with_the_wrong_number_of_fields_goes_to_quarantine(warehouse, tmp_path, line):
    content = text_of(CANCELLATION_HEADER, line, "001004;2026-03-29")
    deliver(tmp_path, "2026-03-30", "cancellations_2026-W13_v1.csv", content)

    load(warehouse, tmp_path)

    [(source_row, reason, column, errors, raw_row)] = quarantined(warehouse)
    assert (source_row, reason, column) == (2, "ROW_RULE", None)
    assert "2 fields" in errors[0]["rule"]
    assert raw_row == (line.split(";") if line else [])
    assert count(warehouse, "raw.erp_cancellation") == 1


def test_one_bad_target_cell_sends_the_whole_line_to_quarantine(warehouse, tmp_path):
    line = ["R16", "MEDICAL_DEVICES", 100.5, 0, *[None] * 10]
    deliver(tmp_path, "2025-12-29", "targets_2026_v1.xlsx", workbook(TARGET_HEADER, line))

    load(warehouse, tmp_path)

    [(source_row, reason, column, _, raw_row)] = quarantined(warehouse)
    assert (source_row, reason, column) == (2, "OUT_OF_RANGE", "2026-02")
    assert (raw_row["2026-01"], raw_row["2026-02"], raw_row["2026-03"]) == ("100.5", "0", None)
    assert count(warehouse, "raw.target_cell") == 0


def test_a_formula_without_a_result_is_not_an_empty_target(warehouse, tmp_path):
    line = ["R16", "MEDICAL_DEVICES", "=100*2", *[None] * 11]
    deliver(tmp_path, "2025-12-29", "targets_2026_v1.xlsx", workbook(TARGET_HEADER, line))

    load(warehouse, tmp_path)

    [(_, reason, column, _, raw_row)] = quarantined(warehouse)
    assert (reason, column, raw_row["2026-01"]) == ("BAD_NUMBER", "2026-01", "=100*2")


def test_a_target_outside_the_named_columns_is_not_lost(warehouse, tmp_path):
    line = ["R16", "MEDICAL_DEVICES", *[100] * 12, 999]
    deliver(tmp_path, "2025-12-29", "targets_2026_v1.xlsx", workbook(TARGET_HEADER, line))

    load(warehouse, tmp_path)

    assert quarantined(warehouse)[0][1] == "ROW_RULE"


# Which files are looked at


def test_names_that_fit_no_contract_are_ignored_and_logged(warehouse, tmp_path, caplog):
    good = text_of(CANCELLATION_HEADER)
    deliver(tmp_path, "2025-12-29", "~$targets_2026_v1.xlsx", b"lock")
    deliver(tmp_path, "2026-03-30", "cancellations_2026-W13.csv", good)
    deliver(tmp_path, "2026-03-30", "cancellations_2026-W13_v99999999999.csv", good)
    deliver(tmp_path, "20260330", "cancellations_2026-W13_v1.csv", good)
    deliver(tmp_path, "2026-03-30", "targets_2026_v1.csv", good)
    (tmp_path / "notes.txt").write_text("x", encoding="utf-8")

    with caplog.at_level(logging.WARNING):
        result = load(warehouse, tmp_path)

    assert result.files == []
    assert not result.blocked
    assert batches(warehouse) == []
    for name in ("~$targets_2026_v1.xlsx", "cancellations_2026-W13.csv", "v99999999999", "20260330",
                 "targets_2026_v1.csv", "notes.txt"):  # fmt: skip
        assert name in caplog.text


def test_an_earlier_as_of_keeps_the_rows_and_opens_no_later_file(warehouse, tmp_path, monkeypatch):
    deliver(tmp_path, "2026-03-30", "cancellations_2026-W13_v1.csv", text_of(CANCELLATION_HEADER, "001003;2026-03-29"))
    deliver(tmp_path, "2026-04-06", "cancellations_2026-W14_v1.csv", text_of(CANCELLATION_HEADER, "001005;2026-04-02"))
    deliver(tmp_path, "2026-04-06", "invoice_lines_2026-W14_v1.csv", b"")
    assert load(warehouse, tmp_path, as_of=date(2026, 4, 6)).blocked
    before = stored(warehouse)
    opened = []
    read_bytes = Path.read_bytes

    def record(path):
        opened.append(path.name)
        return read_bytes(path)

    monkeypatch.setattr(Path, "read_bytes", record)
    result = load(warehouse, tmp_path, as_of=date(2026, 4, 5))

    assert opened == ["cancellations_2026-W13_v1.csv"]
    assert [file.period for file in result.files] == ["2026-W13"]
    assert not result.blocked
    assert len(before["raw.erp_cancellation"]) == 2
    assert stored(warehouse) == before


def test_a_second_version_is_stored_beside_the_first(warehouse, tmp_path):
    deliver(tmp_path, "2026-03-09", "invoice_lines_2026-W10_v1.csv", text_of(INVOICE_HEADER, LINE_1))
    load(warehouse, tmp_path)
    [first] = warehouse.execute("select * from raw.erp_invoice_line").fetchall()

    corrected = LINE_1.replace("50.00;171.00", "100.00;162.00")
    deliver(tmp_path, "2026-03-16", "invoice_lines_2026-W10_v2.csv", text_of(INVOICE_HEADER, corrected))
    load(warehouse, tmp_path)

    rows = warehouse.execute("select * from raw.erp_invoice_line order by file_version").fetchall()
    assert len(rows) == 2
    assert rows[0] == first
    assert warehouse.execute(
        "select file_version, discount_amount from raw.erp_invoice_line order by 1"
    ).fetchall() == [(1, Decimal("50.00")), (2, Decimal("100.00"))]


# Interruptions and parallel runs


def on_insert(connection, body):
    """Run ``body`` (PL/pgSQL) before a cancellation with number STOP is stored."""
    connection.execute(
        "create function raw.interfere() returns trigger language plpgsql as "
        f"$$ begin if new.invoice_number = 'STOP' then {body}; end if; return new; end $$"
    )
    connection.execute(
        "create trigger interfere before insert on raw.erp_cancellation for each row execute function raw.interfere()"
    )


def test_a_lost_connection_leaves_nothing_of_the_file(warehouse, tmp_path):
    deliver(tmp_path, "2026-03-23", "cancellations_2026-W12_v1.csv", text_of(CANCELLATION_HEADER, "001002;2026-03-20"))
    deliver(
        tmp_path,
        "2026-03-30",
        "cancellations_2026-W13_v1.csv",
        text_of(CANCELLATION_HEADER, "001003;2026-03-29", "001004;bad", "STOP;2026-03-29"),
    )
    on_insert(warehouse, "perform pg_terminate_backend(pg_backend_pid())")

    connection = db.connect(autocommit=True)
    with pytest.raises(psycopg.OperationalError):
        load(connection, tmp_path)
    connection.close()

    assert batches(warehouse) == [("2026-W12", 1, "loaded", None, 1, 1, 0)]
    assert count(warehouse, "raw.erp_cancellation") == 1
    assert count(warehouse, "ops.quarantine") == 0

    warehouse.execute("drop trigger interfere on raw.erp_cancellation")
    load(warehouse, tmp_path)

    assert batches(warehouse)[1] == ("2026-W13", 1, "loaded", None, 3, 2, 1)
    assert count(warehouse, "raw.erp_cancellation") == 3


def wait_until(condition, seconds=20):
    deadline = time.monotonic() + seconds
    while not condition():
        assert time.monotonic() < deadline, "the expected state never came"
        time.sleep(0.02)


def test_two_runs_at_once_store_one_copy(warehouse, tmp_path):
    lines = text_of(CANCELLATION_HEADER, "STOP;2026-03-29", "001004;bad")
    deliver(tmp_path, "2026-03-30", "cancellations_2026-W13_v1.csv", lines)
    on_insert(warehouse, "perform pg_advisory_xact_lock_shared(1)")
    results, errors = [], []

    def run():
        try:
            with db.connect(autocommit=True) as connection:
                results.append(load(connection, tmp_path))
        except Exception as error:  # shown by the assertion below
            errors.append(error)

    def waiting():
        return warehouse.execute("select count(*) from pg_locks where not granted").fetchone()[0]

    # The first run stops in the middle of the file, and the second one starts the same file meanwhile.
    warehouse.execute("select pg_advisory_lock(1)")
    threads = [threading.Thread(target=run) for _ in range(2)]
    try:
        threads[0].start()
        wait_until(lambda: waiting() == 1)
        threads[1].start()
        wait_until(lambda: waiting() == 2)
    finally:
        warehouse.execute("select pg_advisory_unlock(1)")
        for thread in threads:
            if thread.ident:
                thread.join(timeout=20)

    assert errors == []
    assert sorted(result.files[0].status for result in results) == ["known", "loaded"]
    assert batches(warehouse) == [("2026-W13", 1, "loaded", None, 2, 1, 1)]
    assert count(warehouse, "raw.erp_cancellation") == count(warehouse, "ops.quarantine") == 1


def test_the_loader_refuses_a_connection_that_would_hold_every_file_in_one_transaction(warehouse, tmp_path):
    with db.connect() as connection, pytest.raises(ValueError, match="autocommit"):
        load_files(connection, tmp_path, LATE, 1)


@pytest.mark.parametrize("state", ["transaction-block", "begin", "failed-transaction"])
def test_the_loader_refuses_a_connection_with_an_open_transaction(warehouse, tmp_path, state):
    deliver(tmp_path, "2026-03-30", "cancellations_2026-W13_v1.csv", text_of(CANCELLATION_HEADER, "001003;2026-03-29"))
    run_id = start_run(warehouse, LATE)

    with db.connect(autocommit=True) as connection:
        if state == "transaction-block":
            with connection.transaction(), pytest.raises(ValueError, match="transaction"):
                load_files(connection, tmp_path, LATE, run_id)
        else:
            connection.execute("begin")
            if state == "failed-transaction":
                with pytest.raises(psycopg.errors.DivisionByZero):
                    connection.execute("select 1 / 0")
            with pytest.raises(ValueError, match="transaction"):
                load_files(connection, tmp_path, LATE, run_id)
            connection.execute("rollback")
        # The same connection is good again once the transaction is over.
        assert batches(warehouse) == []
        assert load_files(connection, tmp_path, LATE, run_id).files[0].status == "loaded"
