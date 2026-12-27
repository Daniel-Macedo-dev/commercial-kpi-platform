"""Loading the CRM: what is stored, what is refused, what is tried again, and what happens after a stop."""

import hashlib
import json
import threading
from collections import Counter
from datetime import UTC, date, datetime
from functools import cache
from zoneinfo import ZoneInfo

import httpx2
import psycopg
import pytest
from fastapi.testclient import TestClient

from pipeline import db
from pipeline.contracts import load_contracts
from pipeline.crm import CrmLoadError, crm_client, load_crm
from pipeline.files import start_run
from simulator.build import build_world
from simulator.crm_api import create_app
from tests.worked_example_files import crm_transport

pytestmark = pytest.mark.db

ACCOUNTS, REPS = "/v1/accounts", "/v1/sales_reps"
TERRITORIES, DEALS = "/v1/territory_assignments", "/v1/opportunities"
TABLES = {
    ACCOUNTS: "crm_account",
    REPS: "crm_sales_rep",
    TERRITORIES: "crm_territory_assignment",
    DEALS: "crm_opportunity",
}
CONTRACTS = {contract.endpoint: contract for contract in load_contracts().values() if contract.endpoint}
LATER = date(2026, 6, 30)
STAMP = "%Y-%m-%dT%H:%M:%SZ"


# An API that only gives the answers it was told to


def page_of(*items, next_page=None):
    return httpx2.Response(200, json={"items": items, "next_page": next_page})


class Script:
    """The answers of each endpoint in order; without any, one empty page. An exception is raised."""

    def __init__(self, answers):
        self.answers = {endpoint: list(of_endpoint) for endpoint, of_endpoint in answers.items()}
        self.requests = []

    def __call__(self, request):
        self.requests.append(request)
        if request.url.path not in self.answers:
            return page_of()
        answer = self.answers[request.url.path].pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer

    def client(self):
        return httpx2.Client(base_url="http://crm.test", transport=httpx2.MockTransport(self))

    def asked(self, endpoint):
        """The parameters of each request to the endpoint."""
        return [dict(request.url.params) for request in self.requests if request.url.path == endpoint]


def account(account_id="A001", updated_at="2026-01-05T12:00:00Z", **changes):
    return {"account_id": account_id, "name": "Clinic One", "tax_id": None, "updated_at": updated_at} | changes


def item(product_code="P01", units=1, amount="10.00", **changes):
    return {"product_code": product_code, "units": units, "amount": amount} | changes


def deal(opportunity_id="D1", updated_at="2026-03-04T15:00:00Z", **changes):
    return {
        "opportunity_id": opportunity_id,
        "account_id": "A001",
        "sales_rep_code": "R16",
        "stage": "open",
        "created_at": "2026-03-04T15:00:00Z",
        "closed_at": None,
        "updated_at": updated_at,
        "items": [item()],
    } | changes


# The real app of the simulated CRM, in memory


@cache
def small_world():
    """A few deals a week: enough for more than one page of them."""
    return build_world(42, LATER, deals_per_week=(2, 3))


def simulated_crm(as_of=LATER, unstable=False):
    """A function that makes clients of one running CRM, which shows the end of the day ``as_of``.

    ``unstable`` is the fault F10: pages that fail or repeat a row, and closed deals that are edited 28 days later.
    """
    app = create_app(small_world(), as_of, ("F10",) if unstable else ())
    return lambda: TestClient(app)


def all_records(client, endpoint):
    """Every record as sent, read without the loader."""
    rows, page = [], 1
    while page is not None:
        answer = client.get(endpoint, params={"page": page})
        if answer.status_code in (429, 500):
            answer = client.get(endpoint, params={"page": page})
        rows += answer.json()["items"]
        page = answer.json()["next_page"]
    return rows


def key_of(endpoint, record):
    return tuple(record[name] for name in CONTRACTS[endpoint].key)


def by_version(endpoint, records):
    return {(*key_of(endpoint, record), record["updated_at"]): record for record in records}


def newest(endpoint, records):
    return {key_of(endpoint, record): record for record in sorted(records, key=lambda row: row["updated_at"])}


# Loading and looking


def load(connection, client, as_of=LATER, sleep=lambda seconds: None):
    return load_crm(connection, client, start_run(connection, as_of), as_of, sleep=sleep)


def stored(connection, endpoint):
    """The rows of the table in the form of the API's records."""
    columns = CONTRACTS[endpoint].columns
    rows = connection.execute(
        f"select {', '.join(column.name for column in columns)} from raw.{TABLES[endpoint]} order by updated_at, 1"
    ).fetchall()

    def as_sent(value):
        if isinstance(value, datetime):
            return value.astimezone(UTC).strftime(STAMP)
        return value.isoformat() if isinstance(value, date) else value

    return [{column.name: as_sent(value) for column, value in zip(columns, row, strict=True)} for row in rows]


def all_stored(connection):
    return {endpoint: stored(connection, endpoint) for endpoint in TABLES}


def empty_tables(connection):
    connection.execute(f"truncate {', '.join(f'raw.{table}' for table in TABLES.values())}")


def batches(connection):
    return connection.execute(
        "select contract, rows_read, rows_loaded, rows_quarantined from ops.load_batch order by batch_id"
    ).fetchall()


def quarantined(connection):
    return connection.execute(
        "select source_row, reason_code, column_name, errors, raw_row from ops.quarantine order by batch_id, source_row"
    ).fetchall()


def ids(connection, endpoint=ACCOUNTS):
    return [key_of(endpoint, row)[0] for row in stored(connection, endpoint)]


# What is stored


def test_good_records_are_stored_typed(warehouse):
    good_deal = deal(items=[item("P07", 2, "800.5"), item("P01", 10, "R$ 1.234,56")])
    script = Script({ACCOUNTS: [page_of(account(tax_id="12.abc.345/01de-00"))], DEALS: [page_of(good_deal)]})

    counts = load(warehouse, script.client())

    assert list(counts) == ["crm_accounts", "crm_sales_reps", "crm_territory_assignments", "crm_opportunities"]
    of_deals = counts["crm_opportunities"]
    assert (of_deals.rows_read, of_deals.rows_loaded, of_deals.rows_quarantined) == (1, 1, 0)
    assert warehouse.execute("select tax_id, updated_at from raw.crm_account").fetchall() == [
        ("12ABC34501DE00", datetime(2026, 1, 5, 12, tzinfo=UTC))
    ]
    assert warehouse.execute("select closed_at, items from raw.crm_opportunity").fetchall() == [
        (None, [item("P07", 2, "800.50"), item("P01", 10, "1234.56")])
    ]


def test_each_endpoint_has_one_batch_per_run(warehouse):
    script = Script({ACCOUNTS: [page_of(account(), next_page=2), page_of(account("A002"))]})
    run_id = start_run(warehouse, LATER)

    load_crm(warehouse, script.client(), run_id, LATER, sleep=None)

    rows = warehouse.execute(
        "select run_id, contract, period, file_name, file_version, received_on, status, sha256, rows_read, warnings "
        "from ops.load_batch order by batch_id"
    ).fetchall()
    # In each endpoint, the first request asks for page 1.
    first_requests = [request for request in script.requests if request.url.params["page"] == "1"]
    assert [request.url.path for request in first_requests] == list(TABLES)
    assert rows == [
        (run_id, CONTRACTS[endpoint].name, f"run-{run_id}", endpoint, 1, LATER, "loaded",
         hashlib.sha256(request.url.raw_path).hexdigest(), 2 if endpoint == ACCOUNTS else 0, [])
        for endpoint, request in zip(TABLES, first_requests, strict=True)
    ]  # fmt: skip


def test_the_batch_is_there_before_the_first_answer(warehouse):
    seen = []

    def answer(request):
        with db.connect() as other:
            seen.append(batches(other))
        return httpx2.Response(404)

    with pytest.raises(CrmLoadError):
        load(warehouse, httpx2.Client(base_url="http://crm.test", transport=httpx2.MockTransport(answer)))

    assert seen == [[("crm_accounts", 0, 0, 0)]]


def test_the_next_load_asks_from_the_highest_time_in_utc(warehouse):
    pages = [page_of(account("A001", "2026-01-05T01:30:00Z"), account("A002", "2026-01-06T02:00:00Z"))]
    script = Script({ACCOUNTS: [*pages, page_of(next_page=None)]})
    warehouse.execute("set time zone 'America/Sao_Paulo'")

    for _ in range(2):
        load(warehouse, script.client())

    assert script.asked(ACCOUNTS) == [{"page": "1"}, {"updated_since": "2026-01-06T02:00:00Z", "page": "1"}]
    assert script.asked(REPS) == [{"page": "1"}] * 2


def test_records_after_the_date_of_the_run_are_stored(warehouse):
    script = Script({ACCOUNTS: [page_of(account(updated_at="2027-01-01T00:00:00Z"))]})

    load(warehouse, script.client(), as_of=date(2026, 3, 31))

    assert ids(warehouse) == ["A001"]


def test_the_worked_example_loads_without_quarantine(warehouse):
    with httpx2.Client(base_url="http://crm.test", transport=crm_transport()) as client:
        load(warehouse, client, as_of=date(2026, 4, 27))
        sent = {endpoint: all_records(client, endpoint) for endpoint in TABLES}

    assert batches(warehouse) == [
        ("crm_accounts", 2, 2, 0),
        ("crm_sales_reps", 2, 2, 0),
        ("crm_territory_assignments", 2, 2, 0),
        ("crm_opportunities", 9, 9, 0),
    ]
    assert quarantined(warehouse) == []
    for endpoint in (REPS, TERRITORIES, DEALS):
        assert stored(warehouse, endpoint) == sent[endpoint]
    assert [row["tax_id"] for row in stored(warehouse, ACCOUNTS)] == ["11222333000100", "12ABC34501DE00"]


def test_the_worked_example_answers_like_the_api():
    with httpx2.Client(base_url="http://crm.test", transport=crm_transport()) as client:
        everything = client.get(DEALS).json()
        since = client.get(DEALS, params={"updated_since": "2026-03-29T18:00:00Z", "page": 1}).json()

        assert [row["opportunity_id"] for row in everything["items"]] == [
            "D1", "D5", "D9", "D6", "D7", "D8", "D3", "D4", "D2"
        ]  # fmt: skip
        assert everything["next_page"] is None
        assert [row["opportunity_id"] for row in since["items"]] == ["D4", "D2"]
        assert client.get(DEALS, params={"page": 2}).json() == {"items": [], "next_page": None}
        assert client.get("/v1/other").status_code == 404


def test_the_default_client_is_for_this_computer():
    with crm_client() as client, crm_client("http://crm.test") as other:
        assert str(client.base_url).rstrip("/") == "http://127.0.0.1:36433"
        assert client.timeout == httpx2.Timeout(10)
        assert str(other.base_url).rstrip("/") == "http://crm.test"


# Trying again

SERVER_ERROR = httpx2.Response(500)


@pytest.mark.parametrize(
    ("failures", "waits"),
    [
        ([httpx2.Response(429, headers={"Retry-After": "1"})], [1]),
        ([httpx2.Response(429, headers={"Retry-After": "7"}), SERVER_ERROR], [7, 2]),
        ([httpx2.Response(503, headers={"Retry-After": "0"})], [0]),
        ([httpx2.Response(429)], [1]),
        ([httpx2.Response(429, headers={"Retry-After": "Wed, 21 Oct 2026 07:28:00 GMT"})], [1]),
        ([httpx2.Response(429, headers={"Retry-After": "1.5"})], [1]),
        ([httpx2.Response(429, headers={"Retry-After": "-3"})], [1]),
        ([SERVER_ERROR] * 4, [1, 2, 4, 8]),
        ([httpx2.Response(502), httpx2.Response(599)], [1, 2]),
        ([httpx2.ReadTimeout("slow"), httpx2.ConnectTimeout("slow")], [1, 2]),
        ([httpx2.ConnectError("refused"), httpx2.ReadError("reset")], [1, 2]),
        ([httpx2.RemoteProtocolError("closed without an answer")], [1]),
    ],
)
def test_a_temporary_failure_is_tried_again(warehouse, failures, waits):
    script = Script({ACCOUNTS: [page_of(account(), next_page=2), *failures, page_of(account("A002"))]})
    slept = []

    load(warehouse, script.client(), sleep=slept.append)

    assert slept == waits
    assert ids(warehouse) == ["A001", "A002"]
    assert [params["page"] for params in script.asked(ACCOUNTS)] == ["1", *["2"] * (len(failures) + 1)]


def test_each_page_has_its_own_five_attempts(warehouse):
    failures = [SERVER_ERROR] * 4
    script = Script({ACCOUNTS: [*failures, page_of(account(), next_page=2), *failures, page_of(account("A002"))]})
    slept = []

    load(warehouse, script.client(), sleep=slept.append)

    assert slept == [1, 2, 4, 8] * 2


@pytest.mark.parametrize(
    ("last", "status"), [(httpx2.Response(503), 503), (httpx2.Response(429), 429), (httpx2.ReadTimeout("slow"), None)]
)
def test_the_fifth_failure_stops_the_load_and_keeps_the_earlier_pages(warehouse, last, status):
    script = Script({ACCOUNTS: [page_of(account(), next_page=2), *[SERVER_ERROR] * 4, last]})
    slept = []

    with pytest.raises(CrmLoadError) as stopped:
        load(warehouse, script.client(), sleep=slept.append)

    error = stopped.value
    assert (error.endpoint, error.page, error.status) == (ACCOUNTS, 2, status)
    assert all(part in str(error) for part in (ACCOUNTS, "page 2", str(status)))
    assert slept == [1, 2, 4, 8]
    assert len(script.requests) == 6
    assert ids(warehouse) == ["A001"]
    assert batches(warehouse) == [("crm_accounts", 1, 1, 0)]


@pytest.mark.parametrize("status", [400, 401, 404, 422, 201, 204, 304])
def test_any_other_answer_stops_at_once(warehouse, status):
    script = Script({ACCOUNTS: [page_of(account(), next_page=2), httpx2.Response(status)]})
    slept = []

    with pytest.raises(CrmLoadError) as stopped:
        load(warehouse, script.client(), sleep=slept.append)

    assert (stopped.value.endpoint, stopped.value.page, stopped.value.status) == (ACCOUNTS, 2, status)
    assert (slept, len(script.requests)) == ([], 2)
    assert ids(warehouse) == ["A001"]


RECORD = json.dumps(account("A002"))


@pytest.mark.parametrize(
    "body",
    [
        "",
        "<html></html>",
        "[]",
        "null",
        '{"next_page": null}',
        '{"items": []}',
        '{"items": null, "next_page": null}',
        '{"items": {}, "next_page": null}',
        '{"items": "A002", "next_page": null}',
        '{"items": [], "next_page": 3}',
        '{"items": [NaN], "next_page": null}',
        *(f'{{"items": [{RECORD}], "next_page": {next_page}}}'
          for next_page in ("1", "2", "4", "0", "-1", '"3"', "3.0", "true", "false", '""', "[]")),
    ],
)  # fmt: skip
def test_an_answer_out_of_contract_stops_at_once(warehouse, body):
    script = Script({ACCOUNTS: [page_of(account(), next_page=2), httpx2.Response(200, text=body)]})
    slept = []

    with pytest.raises(CrmLoadError) as stopped:
        load(warehouse, script.client(), sleep=slept.append)

    assert (stopped.value.endpoint, stopped.value.page, stopped.value.status) == (ACCOUNTS, 2, 200)
    assert (slept, len(script.requests)) == ([], 2)
    assert ids(warehouse) == ["A001"]
    assert batches(warehouse) == [("crm_accounts", 1, 1, 0)]


def test_an_answer_that_cannot_be_unpacked_stops_at_once(warehouse):
    def answer(request):
        return httpx2.Response(200, headers={"Content-Encoding": "gzip"}, stream=httpx2.ByteStream(b"not gzip"))

    client = httpx2.Client(base_url="http://crm.test", transport=httpx2.MockTransport(answer))
    slept = []

    with pytest.raises(CrmLoadError):
        load(warehouse, client, sleep=slept.append)

    assert slept == []


# Quarantine


def test_refused_records_go_to_quarantine_with_their_place(warehouse):
    bad = {
        2: deal("BAD", items=[item(amount="abc")]),
        4: deal("BAD", items=[item(amount=10.5)]),
        5: {name: value for name, value in deal("BAD").items() if name != "account_id"},
        7: deal("BAD", items=[item(), item(units=2)]),
        8: ["D9"],
    }
    received = [bad.get(place) or deal(f"D{place}") for place in range(1, 9)]
    script = Script({DEALS: [page_of(*received[:3], next_page=2), page_of(*received[3:])]})

    load(warehouse, script.client())

    assert ids(warehouse, DEALS) == ["D1", "D3", "D6"]
    assert batches(warehouse)[-1] == ("crm_opportunities", 8, 3, 5)
    assert [row[:3] for row in quarantined(warehouse)] == [
        (2, "BAD_NUMBER", "items"),
        (4, "BAD_NUMBER", "items"),
        (5, "MISSING_VALUE", "account_id"),
        (7, "ROW_RULE", "items"),
        (8, "ROW_RULE", None),
    ]
    assert [row[4] for row in quarantined(warehouse)] == list(bad.values())


def test_quarantine_lists_every_error_in_the_order_of_the_contract(warehouse):
    script = Script({DEALS: [page_of(deal(items=[], created_at=5, sales_rep_code="R99"), deal(stage="won"))]})

    load(warehouse, script.client())

    first, second = quarantined(warehouse)
    assert first[3] == [
        {"reason_code": "BAD_CODE", "column_name": "sales_rep_code"},
        {"reason_code": "BAD_DATE", "column_name": "created_at"},
        {"reason_code": "MISSING_VALUE", "column_name": "items"},
    ]
    rule = "closed_at is null exactly when stage = open"
    assert second[1:4] == ("ROW_RULE", None, [{"reason_code": "ROW_RULE", "column_name": None, "rule": rule}])


@pytest.mark.parametrize("record", [None, 5, "A001", [], True])
def test_a_record_that_is_not_an_object_is_refused(warehouse, record):
    load(warehouse, Script({ACCOUNTS: [page_of(record, account())]}).client())

    [(place, reason, column, _, raw_row)] = quarantined(warehouse)
    assert (place, reason, column, raw_row) == (1, "ROW_RULE", None, record)
    assert ids(warehouse) == ["A001"]


def test_no_object_or_list_is_stored_as_text(warehouse):
    names = [["Clinic"], {"name": "Clinic"}, 5, True]
    load(warehouse, Script({ACCOUNTS: [page_of(*(account(name=name) for name in names))]}).client())

    assert ids(warehouse) == []
    assert [row[1:3] for row in quarantined(warehouse)] == [("BAD_CODE", "name")] * 4


def test_values_that_the_database_cannot_hold_are_refused_and_shown_as_escapes(warehouse):
    body = (
        '{"next_page": null, "items": ['
        '{"account_id": "A\\u0000", "name": "\\ud800", "tax_id": 1e999, "updated_at": "2026-01-05T12:00:00Z", '
        '"\\u0000": 1}, '
        f"{json.dumps(account())}]}}"
    )
    load(warehouse, Script({ACCOUNTS: [httpx2.Response(200, text=body)]}).client())

    [(_, reason, column, errors, raw_row)] = quarantined(warehouse)
    assert (reason, column, len(errors)) == ("BAD_CODE", "account_id", 3)
    assert raw_row == {
        "account_id": "A\\u0000", "name": "\\ud800", "tax_id": "inf", "updated_at": "2026-01-05T12:00:00Z",
        "\\u0000": 1,
    }  # fmt: skip
    assert warehouse.execute("select warnings from ops.load_batch order by batch_id").fetchone() == (
        [{"code": "EXTRA_COLUMN", "column": "\\u0000"}],
    )
    assert ids(warehouse) == ["A001"]


def test_an_unknown_field_warns_once(warehouse):
    pages = [
        page_of(deal("D1", owner="x"), deal("D2", owner="y", items=[item(colour="red")]), next_page=2),
        page_of(deal("D3", owner="z", items=[item(colour="blue"), item("P02", size=1)])),
    ]
    script = Script({DEALS: pages})

    counts = load(warehouse, script.client())

    expected = [{"code": "EXTRA_COLUMN", "column": name} for name in ("owner", "items.colour", "items.size")]
    assert counts["crm_opportunities"].warnings == expected
    assert warehouse.execute("select warnings from ops.load_batch order by batch_id").fetchall()[-1] == (expected,)
    assert ids(warehouse, DEALS) == ["D1", "D2", "D3"]
    assert stored(warehouse, DEALS)[2]["items"] == [item(), item("P02")]


# Versions


def test_the_first_stored_content_of_a_version_stays(warehouse):
    first, second = deal(items=[item(units=1)]), deal(items=[item(units=2)])
    script = Script({DEALS: [page_of(first), page_of(second, deal("D2"))]})

    load(warehouse, script.client())
    load(warehouse, script.client())

    assert stored(warehouse, DEALS) == [first, deal("D2")]
    assert batches(warehouse)[-1] == ("crm_opportunities", 2, 1, 0)
    assert quarantined(warehouse) == []


def test_repeated_records_are_stored_and_counted_once(warehouse):
    script = Script({ACCOUNTS: [page_of(account(), account("A002"), next_page=2), page_of(account("A002"))]})

    load(warehouse, script.client())

    assert batches(warehouse)[0] == ("crm_accounts", 3, 2, 0)


def test_every_version_is_stored_and_the_newest_equal_those_of_a_calm_api(warehouse):
    unstable, calm = simulated_crm(unstable=True), simulated_crm()
    load(warehouse, unstable())
    with_faults = all_stored(warehouse)
    empty_tables(warehouse)
    load(warehouse, calm())
    without = all_stored(warehouse)

    assert quarantined(warehouse) == []
    for endpoint in TABLES:
        sent = by_version(endpoint, all_records(unstable(), endpoint))
        assert by_version(endpoint, with_faults[endpoint]) == sent
        assert len(with_faults[endpoint]) == len(sent)
    edited = {
        key
        for key, row in newest(DEALS, with_faults[DEALS]).items()
        if sum(key_of(DEALS, other) == key for other in with_faults[DEALS]) == 2 and row["closed_at"]
    }
    assert edited
    for endpoint in TABLES:
        expected = newest(endpoint, without[endpoint])
        found = newest(endpoint, with_faults[endpoint])
        for key in edited if endpoint == DEALS else ():
            assert found[key]["updated_at"] > expected[key]["updated_at"]
            expected[key] = expected[key] | {"updated_at": found[key]["updated_at"]}
        assert found == expected


def test_a_second_load_adds_nothing(warehouse):
    client_of = simulated_crm(unstable=True)
    load(warehouse, client_of())
    first = all_stored(warehouse)

    counts = load(warehouse, client_of())

    assert all(first.values())
    assert all_stored(warehouse) == first
    assert [count.rows_loaded for count in counts.values()] == [0, 0, 0, 0]


def day_of(record):
    moment = datetime.strptime(record["updated_at"], STAMP).replace(tzinfo=UTC)
    return moment.astimezone(ZoneInfo("America/Sao_Paulo")).date()


def day_before_a_change():
    """A day whose last deal has other content under the same ``updated_at`` when the CRM is seen later."""
    later = by_version(DEALS, all_records(simulated_crm(unstable=True)(), DEALS))
    versions = Counter(key for key, _ in later)
    for day in sorted({day_of(record) for (key, _), record in later.items() if versions[key] > 1}):
        last = max(all_records(simulated_crm(day, True)(), DEALS), key=lambda record: record["updated_at"])
        [version] = by_version(DEALS, [last])
        if later.get(version, last) != last:
            return day, version
    raise AssertionError("no deal of this CRM changes that way")


def test_a_later_date_only_adds_new_versions_and_an_earlier_one_deletes_nothing(warehouse):
    day, changed = day_before_a_change()
    load(warehouse, simulated_crm(day, True)(), as_of=day)
    before = {endpoint: by_version(endpoint, rows) for endpoint, rows in all_stored(warehouse).items()}

    later = simulated_crm(unstable=True)
    load(warehouse, later())

    after = {endpoint: by_version(endpoint, rows) for endpoint, rows in all_stored(warehouse).items()}
    sent = by_version(DEALS, all_records(later(), DEALS))
    assert sent[changed] != before[DEALS][changed]
    for endpoint, rows in before.items():
        assert {version: after[endpoint][version] for version in rows} == rows
    since = max(version[-1] for version in before[DEALS])
    assert after[DEALS].keys() - before[DEALS].keys() == {
        version for version in sent if version[-1] >= since and version not in before[DEALS]
    }
    assert len(after[DEALS]) > len(before[DEALS])

    everything = all_stored(warehouse)
    load(warehouse, simulated_crm(day, True)(), as_of=day)
    assert all_stored(warehouse) == everything
    assert quarantined(warehouse) == []


# Stops and parallel loads


class Stopped(Exception):
    pass


def stop_after(client, pages):
    """Make the client break when it would ask for one page more than ``pages``."""
    received = []

    def before(request):
        if len(received) == pages:
            raise Stopped

    def after(response):
        if response.status_code == 200:
            received.append(response)

    client.event_hooks = {"request": [before], "response": [after]}
    return client


def test_stopped_load_continues(warehouse):
    client_of = simulated_crm(unstable=True)
    load(warehouse, client_of())
    uninterrupted = all_stored(warehouse)
    pages = 0

    while True:
        empty_tables(warehouse)
        try:
            load(warehouse, stop_after(client_of(), pages))
            break
        except Stopped:
            pages += 1
        load(warehouse, client_of())
        assert all_stored(warehouse) == uninterrupted, f"stopped after {pages - 1} pages"

    # More than one page of deals, after at least one page of each of the others.
    assert pages > len(TABLES) + 1
    assert quarantined(warehouse) == []


def on_insert(connection, account_id, body):
    """Run ``body`` (PL/pgSQL) before the account is stored."""
    connection.execute(
        "create function raw.interfere() returns trigger language plpgsql as "
        f"$$ begin if new.account_id = '{account_id}' then {body}; end if; return new; end $$"
    )
    connection.execute(
        "create trigger interfere before insert on raw.crm_account for each row execute function raw.interfere()"
    )


def test_a_lost_connection_loses_only_the_page_being_written(warehouse):
    pages = [
        page_of(account("A001"), account("A002", name=5), next_page=2),
        page_of(account("A003"), account("A004", name=5, owner="x"), account("STOP")),
    ]
    on_insert(warehouse, "STOP", "perform pg_terminate_backend(pg_backend_pid())")

    connection = db.connect(autocommit=True)
    with pytest.raises(psycopg.OperationalError):
        load(connection, Script({ACCOUNTS: pages}).client())
    connection.close()

    assert ids(warehouse) == ["A001"]
    assert [row[0] for row in quarantined(warehouse)] == [2]
    assert batches(warehouse) == [("crm_accounts", 2, 1, 1)]
    assert warehouse.execute("select warnings from ops.load_batch").fetchall() == [([],)]


def test_two_loads_at_once_store_one_copy(warehouse):
    load(warehouse, simulated_crm()())
    expected = all_stored(warehouse)
    empty_tables(warehouse)
    warehouse.execute("truncate ops.load_batch cascade")
    both_have_the_page = threading.Barrier(2, timeout=20)
    errors = []

    def run():
        client = simulated_crm()()
        # Neither load writes a page before the other one has received the same page.
        client.event_hooks = {"response": [lambda response: both_have_the_page.wait()]}
        try:
            with db.connect(autocommit=True) as connection:
                load(connection, client)
        except Exception as error:  # shown by the assertion below
            both_have_the_page.abort()
            errors.append(error)

    threads = [threading.Thread(target=run) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=60)

    assert errors == []
    assert all_stored(warehouse) == expected
    assert len(batches(warehouse)) == 8
    for endpoint in TABLES:
        name = CONTRACTS[endpoint].name
        added = sum(loaded for contract, _, loaded, _ in batches(warehouse) if contract == name)
        assert added == len(expected[endpoint])


# The connection


def test_the_loader_refuses_a_connection_without_autocommit(warehouse):
    with db.connect() as connection, pytest.raises(ValueError, match="autocommit"):
        load_crm(connection, Script({}).client(), 1, LATER)


def test_the_loader_refuses_a_connection_with_an_open_transaction(warehouse):
    script = Script({})
    with warehouse.transaction(), pytest.raises(ValueError, match="transaction"):
        load_crm(warehouse, script.client(), 1, LATER)

    assert script.requests == []
