"""Load the delivered files of the ERP and the target workbooks into ``raw``.

Each file is one transaction. A bad row goes to ``ops.quarantine`` with its reason, a bad file is rejected whole, and
a file that was loaded before is left alone.
"""

import codecs
import csv
import hashlib
import io
import logging
from collections import Counter
from dataclasses import dataclass, field
from datetime import MAXYEAR, MINYEAR, date
from pathlib import Path

import openpyxl
from psycopg import sql
from psycopg.pq import TransactionStatus
from psycopg.types.json import Jsonb

from pipeline.contracts import Contract, load_contracts
from pipeline.parsing import MAX_INTEGER, ROW_RULE, Refused, as_text, is_empty, parse_date, parse_row

log = logging.getLogger(__name__)

MISSING_COLUMN = "MISSING_COLUMN"
UNREADABLE_FILE = "UNREADABLE_FILE"

ERP_TABLES = {
    "erp_invoice_lines": "erp_invoice_line",
    "erp_cancellations": "erp_cancellation",
    "erp_returns": "erp_return_line",
}


class RejectedFile(Exception):
    """A file of which nothing can be loaded."""

    def __init__(self, error_code, detail):
        super().__init__(detail)
        self.error_code = error_code


@dataclass(frozen=True)
class Delivery:
    """A file in the landing folder whose name fits a contract."""

    contract: Contract
    period: str
    version: int
    received_on: date
    path: Path


@dataclass
class Table:
    """The content of a file: the names of its columns and its lines, as (line number, values)."""

    header: list
    lines: list
    warnings: list = field(default_factory=list)


@dataclass
class FileResult:
    """What happened to one file. ``known`` means loaded by an earlier run: nothing was written."""

    contract: str
    period: str
    version: int
    file_name: str
    received_on: date
    status: str = "loaded"  # loaded, rejected or known
    error_code: str | None = None
    rows_read: int = 0
    rows_loaded: int = 0
    rows_quarantined: int = 0
    warnings: list = field(default_factory=list)


@dataclass
class LoadResult:
    files: list[FileResult]
    # True when the highest version received of some file is rejected: nothing may be published.
    blocked: bool


def start_run(connection, as_of):
    """Record a new run and return its ``run_id``."""
    return connection.execute("insert into ops.run (as_of) values (%s) returning run_id", [as_of]).fetchone()[0]


def finish_run(connection, run_id, status):
    """Close a running run as ``published`` or ``failed``."""
    finished = connection.execute(
        "update ops.run set status = %s, finished_at = clock_timestamp() where run_id = %s and status = 'running'",
        [status, run_id],
    )
    if finished.rowcount != 1:
        raise ValueError(f"run {run_id} is not running")


def load_files(connection, landing, as_of, run_id):
    """Load every file received up to ``as_of``, in the order of delivery. Later ones are not opened."""
    if not connection.autocommit:
        raise ValueError("load_files needs an autocommit connection: each file is a transaction of its own")
    if connection.info.transaction_status != TransactionStatus.IDLE:
        raise ValueError("load_files needs a connection with no open transaction, whose rollback would undo the files")
    contracts = [contract for contract in load_contracts().values() if contract.file_pattern]
    results = [load_file(connection, delivery, run_id) for delivery in find_deliveries(landing, contracts, as_of)]
    return LoadResult(results, is_blocked(connection, contracts, results, as_of))


# Finding the files


def find_deliveries(landing, contracts, as_of):
    """The files of ``landing/<source>/<delivery date>/`` that fit a contract; other names are logged."""
    deliveries = []
    for source in sorted(Path(landing).iterdir()):
        of_source = [contract for contract in contracts if contract.source == source.name]
        if not of_source or not source.is_dir():
            log.warning("Ignored, no contract for it: %s", source.name)
            continue
        for folder in sorted(source.iterdir()):
            received_on = delivery_date(folder)
            if received_on is None:
                log.warning("Ignored, not the folder of a delivery date: %s/%s", source.name, folder.name)
            elif received_on <= as_of:
                for path in sorted(folder.iterdir()):
                    delivery = match_contract(path, of_source, received_on)
                    if delivery is None:
                        log.warning("Ignored, the name fits no contract: %s/%s/%s", source.name, folder.name, path.name)
                    else:
                        deliveries.append(delivery)
    return sorted(deliveries, key=lambda delivery: (delivery.received_on, delivery.path.name))


def delivery_date(folder):
    try:
        return parse_date(folder.name) if folder.is_dir() else None
    except Refused:
        return None


def match_contract(path, contracts, received_on):
    for contract in contracts:
        match = contract.file_pattern.fullmatch(path.name)
        # A version that the database cannot hold is not a version.
        if match and path.is_file() and int(match[2]) <= MAX_INTEGER:
            return Delivery(contract, match[1], int(match[2]), received_on, path)
    return None


# Loading one file


def load_file(connection, delivery, run_id):
    content = delivery.path.read_bytes()
    identity = (delivery.contract.name, delivery.period, delivery.version, hashlib.sha256(content).hexdigest())
    result = FileResult(*identity[:3], delivery.path.name, delivery.received_on)
    with connection.transaction():
        # Another run may be loading the same file: wait for it, then look at what it stored.
        connection.execute("select pg_advisory_xact_lock(hashtextextended(%s, 0))", ["|".join(map(str, identity))])
        known = connection.execute(
            "select 1 from ops.load_batch "
            "where contract = %s and period = %s and file_version = %s and sha256 = %s and status = 'loaded'",
            identity,
        ).fetchone()
        if known:
            result.status = "known"
            return result
        try:
            check_year(delivery)
            columns = delivery.contract.columns_for(delivery.period)
            table = read_table(delivery.contract, content)
            table.warnings += check_header(table.header, columns)
        except RejectedFile as rejected:
            log.error("Rejected %s (%s): %s", delivery.path.name, rejected.error_code, rejected)
            result.status, result.error_code = "rejected", rejected.error_code
            save_batch(connection, run_id, identity, result)
            return result
        good, bad = check_lines(table, columns, delivery.contract.row_rules)
        result.warnings = table.warnings
        result.rows_read, result.rows_loaded, result.rows_quarantined = len(table.lines), len(good), len(bad)
        batch_id, received_on = save_batch(connection, run_id, identity, result)
        insert_good_rows(connection, delivery, batch_id, received_on, good)
        insert_rows(connection, "ops", "quarantine", [{"batch_id": batch_id, **row} for row in bad])
    return result


def save_batch(connection, run_id, identity, result):
    """Write the row of the file, or update the one of an earlier rejection."""
    return connection.execute(
        """
        insert into ops.load_batch as batch (
            contract, period, file_version, sha256, run_id, file_name, received_on, status, rows_read, rows_loaded,
            rows_quarantined, warnings, error_code
        )
        values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        on conflict (contract, period, file_version, sha256) do update set
            run_id = excluded.run_id,
            file_name = excluded.file_name,
            -- The same bytes may arrive on two dates; the first one counts, whatever the order of the runs.
            received_on = least(batch.received_on, excluded.received_on),
            status = excluded.status,
            rows_read = excluded.rows_read,
            rows_loaded = excluded.rows_loaded,
            rows_quarantined = excluded.rows_quarantined,
            warnings = excluded.warnings,
            error_code = excluded.error_code
        returning batch_id, received_on
        """,
        [
            *identity,
            run_id,
            result.file_name,
            result.received_on,
            result.status,
            result.rows_read,
            result.rows_loaded,
            result.rows_quarantined,
            Jsonb(result.warnings),
            result.error_code,
        ],
    ).fetchone()


def insert_good_rows(connection, delivery, batch_id, received_on, good):
    origin = {"batch_id": batch_id, "received_on": received_on, "file_version": delivery.version}
    if delivery.contract.month_columns:
        insert_rows(connection, "raw", "target_cell", [cell for line in good for cell in target_cells(line, origin)])
    else:
        rows = [{**origin, "file_week": delivery.period, "source_row": number, **row} for number, row in good]
        insert_rows(connection, "raw", ERP_TABLES[delivery.contract.name], rows)


def target_cells(line, origin):
    """One row for each month of a workbook line, also for an empty one."""
    source_row, values = line
    codes = {name: values[name] for name in ("sales_rep_code", "product_line_code")}
    for month, amount in values.items():
        if month not in codes:
            month_start = date.fromisoformat(f"{month}-01")
            yield {
                **origin,
                **codes,
                "source_row": source_row,
                "month_start": month_start,
                "target_year": month_start.year,
                "target_amount": amount,
            }


def insert_rows(connection, schema, table, rows):
    """Insert dictionaries that all have the same keys, the names of the columns."""
    if not rows:
        return
    statement = sql.SQL("insert into {} ({}) values ({})").format(
        sql.Identifier(schema, table),
        sql.SQL(", ").join(map(sql.Identifier, rows[0])),
        sql.SQL(", ").join(map(sql.Placeholder, rows[0])),
    )
    with connection.cursor() as cursor:
        cursor.executemany(statement, rows)


# Reading and checking the content


def check_year(delivery):
    """A file with month columns needs a year that has months: the calendar has no year 0000."""
    if delivery.contract.month_columns and not MINYEAR <= int(delivery.period) <= MAXYEAR:
        raise RejectedFile(UNREADABLE_FILE, f"{delivery.period} is not a year of the calendar")


def read_table(contract, content):
    return read_workbook(contract, content) if contract.format == "xlsx" else read_csv(contract, content)


def read_csv(contract, content):
    text, warnings = decode(content)
    if "\0" in text:
        raise RejectedFile(UNREADABLE_FILE, "it has a NUL character")
    # Strict: a quote that is never closed would otherwise swallow the lines after it.
    reader = csv.reader(io.StringIO(text, newline=""), delimiter=contract.delimiter, strict=True)
    lines, start = [], 1
    try:
        for values in reader:
            lines.append((start, values))
            start = reader.line_num + 1  # A quoted value may hold line breaks.
    except csv.Error as error:
        raise RejectedFile(UNREADABLE_FILE, f"line {start}: {error}") from None
    header = lines[0][1] if lines else []
    return Table(header, lines[1:], warnings)


def decode(content):
    content = content.removeprefix(codecs.BOM_UTF8)
    try:
        return content.decode("utf-8"), []
    except UnicodeDecodeError:
        pass
    try:
        return content.decode("cp1252"), [{"code": "OLD_ENCODING"}]
    except UnicodeDecodeError:
        raise RejectedFile(UNREADABLE_FILE, "it is neither UTF-8 nor Windows-1252") from None


def read_workbook(contract, content):
    # The first copy has the results of the formulas, the second one the formulas.
    results, formulas = (open_sheet(content, contract.sheet, data_only=data_only) for data_only in (True, False))
    lines = [
        (number, [cell_text(*cells) for cells in zip(*rows, strict=True)])
        for number, rows in enumerate(zip(results.iter_rows(), formulas.iter_rows(), strict=True), start=1)
    ]
    header = [None if is_empty(name) else name for name in lines[0][1]] if lines else []
    return Table(header, [line for line in lines[1:] if not all(map(is_empty, line[1]))])


def open_sheet(content, name, data_only):
    try:
        workbook = openpyxl.load_workbook(io.BytesIO(content), data_only=data_only)
    except Exception as error:  # A damaged workbook raises almost anything: zip, XML, key and value errors.
        raise RejectedFile(UNREADABLE_FILE, f"the workbook cannot be opened: {error}") from None
    for sheet in workbook.worksheets:
        if sheet.title == name:
            return sheet
    raise RejectedFile(UNREADABLE_FILE, f"it has no sheet {name}")


def cell_text(result, formula):
    """The text of a cell. A formula that was never calculated gives the formula: the cell is not empty."""
    value = result.value
    if value is None:
        value = getattr(formula.value, "text", formula.value)
    return as_text(value)


def check_header(header, columns):
    """The warnings of a good header; raises ``RejectedFile`` for a bad one."""
    names = [name for name in header if name is not None]
    expected = [column.name for column in columns]
    missing = [name for name in expected if name not in names]
    if len(missing) == len(expected):
        raise RejectedFile(UNREADABLE_FILE, "it has no header")
    repeated = [name for name, times in Counter(names).items() if times > 1]
    if repeated:
        raise RejectedFile(UNREADABLE_FILE, f"repeated columns: {', '.join(repeated)}")
    if missing:
        raise RejectedFile(MISSING_COLUMN, f"missing columns: {', '.join(missing)}")
    return [{"code": "EXTRA_COLUMN", "column": name} for name in names if name not in expected]


def check_lines(table, columns, row_rules):
    """The good lines as (line number, typed row), and the bad ones as rows of ``ops.quarantine``."""
    good, bad = [], []
    for source_row, values in table.lines:
        # A value under no column name is a field too many.
        if len(values) != len(table.header) or any(
            name is None and not is_empty(value) for name, value in zip(table.header, values, strict=True)
        ):
            received = values
            rule = f"the line has the {len(table.header)} fields of the header"
            errors = [{"reason_code": ROW_RULE, "column_name": None, "rule": rule}]
        else:
            received = {name: value for name, value in zip(table.header, values, strict=True) if name is not None}
            row, errors = parse_row(columns, row_rules, received)
        if errors:
            bad.append(
                {
                    "source_row": source_row,
                    "reason_code": errors[0]["reason_code"],
                    "column_name": errors[0]["column_name"],
                    "errors": Jsonb(errors),
                    "raw_row": Jsonb(received),
                }
            )
        else:
            good.append((source_row, row))
    return good, bad


# Deciding


def is_blocked(connection, contracts, results, as_of):
    """True when, for some contract and period, the highest version received up to ``as_of`` is rejected.

    If one version arrived more than once, the later delivery counts. Files that are stored but no longer in the
    landing folder were received too.
    """
    stored = connection.execute(
        "select contract, period, file_version, received_on, status from ops.load_batch "
        "where contract = any(%s) and received_on <= %s order by batch_id",
        [[contract.name for contract in contracts], as_of],
    ).fetchall()
    present = [(file.contract, file.period, file.version, file.received_on, file.status) for file in results]
    in_folder = {file[:4] for file in present}
    received = [file for file in stored if file[:4] not in in_folder] + present
    latest = {}
    for contract, period, _, _, status in sorted(received, key=lambda file: file[2:4]):
        latest[contract, period] = status
    return "rejected" in latest.values()
