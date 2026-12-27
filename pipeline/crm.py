"""Load the records of the CRM from its API into ``raw``.

Each page is one transaction. The API sends the records in the order of their ``updated_at``, so a load that stopped
continues from the highest one stored. A temporary failure is tried again; a bad record goes to ``ops.quarantine``.
"""

import hashlib
import logging
import math
import time
from decimal import Decimal

import httpx2
from psycopg import sql
from psycopg.pq import TransactionStatus
from psycopg.types.json import Jsonb

from pipeline.contracts import load_contracts
from pipeline.files import FileResult, insert_rows, save_batch
from pipeline.parsing import DIGITS, ROW_RULE, UNSTORABLE, parse_row

log = logging.getLogger(__name__)

DEFAULT_URL = "http://127.0.0.1:36433"
TIMEOUT_SECONDS = 10
# The seconds to wait after each failed attempt; the attempt after the last one is final.
WAITS = (1, 2, 4, 8)
LOST = (httpx2.TimeoutException, httpx2.NetworkError, httpx2.RemoteProtocolError)

# The tables in the order of loading.
CRM_TABLES = {
    "crm_accounts": "crm_account",
    "crm_sales_reps": "crm_sales_rep",
    "crm_territory_assignments": "crm_territory_assignment",
    "crm_opportunities": "crm_opportunity",
}


class CrmLoadError(Exception):
    """The API gave no usable answer. ``status`` is that of the last answer, ``None`` when there was none."""

    def __init__(self, endpoint, page, status, detail):
        super().__init__(f"{endpoint}, page {page}, status {status}: {detail}")
        self.endpoint = endpoint
        self.page = page
        self.status = status


def crm_client(base_url=DEFAULT_URL):
    """A client for ``load_crm``; close it after use."""
    return httpx2.Client(base_url=base_url, timeout=TIMEOUT_SECONDS)


def load_crm(connection, client, run_id, as_of, sleep=time.sleep):
    """Load what is new in each endpoint and return its counts, a ``FileResult`` by the name of the contract.

    Each load needs a run of its own. Raises ``CrmLoadError`` when the API gives no usable answer; the pages before
    that stay.
    """
    if not connection.autocommit:
        raise ValueError("load_crm needs an autocommit connection: each page is a transaction of its own")
    if connection.info.transaction_status != TransactionStatus.IDLE:
        raise ValueError("load_crm needs a connection with no open transaction, whose rollback would undo the pages")
    contracts = load_contracts()
    return {name: load_endpoint(connection, client, contracts[name], run_id, as_of, sleep) for name in CRM_TABLES}


def load_endpoint(connection, client, contract, run_id, as_of, sleep):
    since = highest_updated_at(connection, contract)
    filters = {} if since is None else {"updated_since": since}
    first_request = str(httpx2.URL(contract.endpoint, params={**filters, "page": 1}))
    identity = (contract.name, f"run-{run_id}", 1, hashlib.sha256(first_request.encode()).hexdigest())
    result = FileResult(*identity[:3], contract.endpoint, as_of)
    save_batch(connection, run_id, identity, result)
    page = 1
    while page is not None:
        records, next_page = read_page(client, contract.endpoint, filters, page, sleep)
        good, bad = check_records(contract, records, result.rows_read + 1)
        with connection.transaction():
            # One writer at a time: two loads that store the same records in another order would block each other.
            connection.execute("select pg_advisory_xact_lock(hashtextextended(%s, 0))", [contract.name])
            result.rows_read += len(records)
            result.rows_loaded += insert_new(connection, contract, good)
            result.rows_quarantined += len(bad)
            result.warnings += [extra for extra in extra_fields(contract, records) if extra not in result.warnings]
            batch_id, _ = save_batch(connection, run_id, identity, result)
            insert_rows(connection, "ops", "quarantine", [{"batch_id": batch_id, **row} for row in bad])
        page = next_page
    return result


# Asking the API


def read_page(client, endpoint, filters, page, sleep):
    """The records of a page and the number of the next one."""
    response = get_page(client, endpoint, {**filters, "page": page}, sleep)
    try:
        body = response.json(parse_constant=refuse_constant)
    except (ValueError, RecursionError):
        raise CrmLoadError(endpoint, page, response.status_code, "the answer is not JSON") from None
    problem = problem_of(body, page)
    if problem:
        raise CrmLoadError(endpoint, page, response.status_code, problem)
    return body["items"], body["next_page"]


def get_page(client, endpoint, params, sleep):
    """The answer with status 200; temporary failures are tried again."""
    page = params["page"]
    for wait in (*WAITS, None):
        try:
            response = client.get(endpoint, params=params)
        except LOST as error:
            status, problem = None, f"no answer ({type(error).__name__})"
        except httpx2.RequestError as error:
            raise CrmLoadError(endpoint, page, None, f"the answer cannot be read: {error}") from error
        else:
            status, problem = response.status_code, "the API refused the request"
            if status == 200:
                return response
            if status != 429 and not 500 <= status <= 599:
                raise CrmLoadError(endpoint, page, status, problem)
            asked = response.headers.get("Retry-After", "")
            if wait is not None and DIGITS.fullmatch(asked):
                wait = int(asked)
        if wait is None:
            raise CrmLoadError(endpoint, page, status, f"{problem}, {len(WAITS) + 1} attempts")
        log.warning("%s, page %s, status %s: trying again in %s s", endpoint, page, status, wait)
        sleep(wait)


def refuse_constant(name):
    raise ValueError(f"{name} is not JSON")  # Python would read NaN and Infinity.


def problem_of(body, page):
    """What breaks the form of an answer, or ``None``."""
    if not isinstance(body, dict):
        return "the answer is not an object"
    missing = [name for name in ("items", "next_page") if name not in body]
    if missing:
        return f"the answer has no {' and no '.join(missing)}"
    items, next_page = body["items"], body["next_page"]
    if not isinstance(items, list):
        return "items is not a list"
    if next_page is not None:
        if type(next_page) is not int or next_page != page + 1:
            return f"next_page is neither null nor {page + 1}"
        if not items:
            return "a page without items has a next page"
    return None


# Checking the records


def check_records(contract, records, first_place):
    """The good records as typed rows, and the bad ones as rows of ``ops.quarantine``."""
    good, bad = [], []
    for place, record in enumerate(records, start=first_place):
        if isinstance(record, dict):
            row, errors = parse_row(contract.columns, contract.row_rules, record, from_json=True)
        else:
            errors = [{"reason_code": ROW_RULE, "column_name": None, "rule": "the record is an object"}]
        if errors:
            bad.append(
                {
                    "source_row": place,
                    "reason_code": errors[0]["reason_code"],
                    "column_name": errors[0]["column_name"],
                    "errors": Jsonb(errors),
                    "raw_row": Jsonb(storable(record)),
                }
            )
        else:
            good.append(row)
    return good, bad


def extra_fields(contract, records):
    """A warning for each field that the contract does not have, in the order received."""
    names = {}  # A dictionary keeps the order.
    for record in filter(is_object, records):
        names |= dict.fromkeys(unknown_names(contract.columns, record))
        for column in contract.columns:
            if column.type == "list" and isinstance(record.get(column.name), list):
                for item in filter(is_object, record[column.name]):
                    names |= dict.fromkeys(f"{column.name}.{name}" for name in unknown_names(column.items, item))
    return [{"code": "EXTRA_COLUMN", "column": storable(name)} for name in names]


def is_object(value):
    return isinstance(value, dict)


def unknown_names(columns, record):
    known = {column.name for column in columns}
    return [name for name in record if name not in known]


def storable(value):
    """The JSON value as ``jsonb`` can hold it: what PostgreSQL has no place for is shown as text."""
    if isinstance(value, str):
        return UNSTORABLE.sub(lambda match: f"\\u{ord(match[0]):04x}", value)
    if isinstance(value, float) and not math.isfinite(value):
        return str(value)  # A number such as 1e999, too big for a float.
    if isinstance(value, list):
        return [storable(item) for item in value]
    if isinstance(value, dict):
        return {storable(name): storable(item) for name, item in value.items()}
    return value


# The tables


def highest_updated_at(connection, contract):
    """The highest ``updated_at`` stored, as the API writes it, or ``None`` for an empty table."""
    statement = sql.SQL(
        """select to_char(max(updated_at) at time zone 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS"Z"') from {}"""
    ).format(sql.Identifier("raw", CRM_TABLES[contract.name]))
    return connection.execute(statement).fetchone()[0]


def insert_new(connection, contract, rows):
    """Insert the versions that are not stored yet and return how many. A stored one stays as it is."""
    if not rows:
        return 0
    names = [column.name for column in contract.columns]
    lists = [column.name for column in contract.columns if column.type == "list"]
    statement = sql.SQL("insert into {} ({}) values ({}) on conflict ({}) do nothing").format(
        sql.Identifier("raw", CRM_TABLES[contract.name]),
        sql.SQL(", ").join(map(sql.Identifier, names)),
        sql.SQL(", ").join(map(sql.Placeholder, names)),
        sql.SQL(", ").join(map(sql.Identifier, [*contract.key, "updated_at"])),
    )
    with connection.cursor() as cursor:
        cursor.executemany(statement, [row | {name: json_items(row[name]) for name in lists} for row in rows])
        return cursor.rowcount


def json_items(items):
    """The items of a deal for ``jsonb``, with amounts as text: a JSON number could lose cents."""
    return Jsonb(
        [
            {name: f"{value:.2f}" if isinstance(value, Decimal) else value for name, value in item.items()}
            for item in items
        ]
    )
