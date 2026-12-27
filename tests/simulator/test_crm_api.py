"""The simulated CRM over HTTP: contracts, paging, the date it shows and the faults of F10."""

import json
import random
import re
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

from simulator import crm_api
from simulator.build import build_world
from simulator.crm_api import create_app
from tests.simulator.helpers import ROOT

AS_OF = date(2026, 12, 21)
EARLIER = date(2026, 6, 30)
SAO_PAULO = ZoneInfo("America/Sao_Paulo")
CONTRACTS = {
    name: json.loads((ROOT / "contracts" / f"crm_{name}.json").read_text(encoding="utf-8"))
    for name in ("accounts", "sales_reps", "opportunities", "territory_assignments")
}
DEALS = "opportunities"
FORMS = {
    "text": r".+",
    "money": r"\d+\.\d{2}",
    "date": r"\d{4}-\d{2}-\d{2}",
    "timestamp": r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z",
    "tax_id": r"[A-Z0-9]{14}",
}
ROW_RULES = {
    "closed_at is null exactly when stage = open": lambda row: (row["closed_at"] is None) == (row["stage"] == "open"),
}
every_endpoint = pytest.mark.parametrize("name", CONTRACTS)
with_and_without_f10 = pytest.mark.parametrize("faults", [(), ("F10",)], ids=["plain", "F10"])


@pytest.fixture(scope="module")
def world():
    return build_world(42, AS_OF)


@pytest.fixture(scope="module")
def earlier_world():
    return build_world(42, EARLIER)


@pytest.fixture(scope="module")
def small_world():
    """A few hundred deals, for tests that need a new app but not many records."""
    return build_world(42, date(2025, 2, 28))


@pytest.fixture(scope="module")
def clients(world):
    """Shared by tests that try each failed page again, which leaves no error behind."""
    return {faults: client_for(world, faults=faults) for faults in ((), ("F10",))}


@pytest.fixture(scope="module")
def plain(clients):
    """All pages of each endpoint, without faults."""
    return {name: read_pages(clients[()], name) for name in CONTRACTS}


@pytest.fixture(scope="module")
def faulty(clients):
    """All pages of each endpoint, with F10."""
    return {name: read_pages(clients["F10",], name) for name in CONTRACTS}


def client_for(world, as_of=AS_OF, faults=()):
    return TestClient(create_app(world, as_of, faults))


def get(client, name, **params):
    return client.get(CONTRACTS[name]["endpoint"], params=params)


def read_page(client, name, **params):
    """One page; a temporary error is tried once more."""
    answer = get(client, name, **params)
    if answer.status_code in (429, 500):
        answer = get(client, name, **params)
    assert answer.status_code == 200, answer.text
    body = answer.json()
    assert list(body) == ["items", "next_page"]
    return body


def read_pages(client, name, **params):
    pages, page = [], 1
    while page is not None:
        body = read_page(client, name, page=page, **params)
        assert body["next_page"] in (None, page + 1)
        pages.append(body["items"])
        page = body["next_page"]
    return pages


def rows_of(pages):
    return [row for page in pages for row in page]


def key_of(name, row):
    return tuple(row[column] for column in CONTRACTS[name]["key"])


def latest(name, rows):
    """The newest version of each record."""
    result = {}
    for row in rows:
        known = result.get(key_of(name, row))
        if known is None or row["updated_at"] >= known["updated_at"]:
            result[key_of(name, row)] = row
    return result


def stamp(moment):
    return None if moment is None else moment.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def moment(text):
    return datetime.strptime(text, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)


def world_records(world, name):
    if name == "accounts":
        return [
            {"account_id": a.account_id, "name": a.name, "tax_id": a.tax_id, "updated_at": stamp(a.updated_at)}
            for a in world.accounts
        ]
    if name == "sales_reps":
        return [
            {
                "sales_rep_code": r.sales_rep_code,
                "name": r.name,
                "region_code": r.region_code,
                "channel_code": r.channel_code,
                "updated_at": stamp(r.updated_at),
            }
            for r in world.reps
        ]
    if name == "territory_assignments":
        return [
            {
                "account_id": t.account_id,
                "region_code": t.region_code,
                "valid_from": str(t.valid_from),
                "updated_at": stamp(t.updated_at),
            }
            for t in world.territory_assignments
        ]
    return [
        {
            "opportunity_id": d.opportunity_id,
            "account_id": d.account_id,
            "sales_rep_code": d.sales_rep_code,
            "stage": d.stage,
            "created_at": stamp(d.created_at),
            "closed_at": stamp(d.closed_at),
            "updated_at": stamp(d.updated_at),
            "items": [
                {"product_code": i.product_code, "units": i.units, "amount": str(i.gross_amount - i.discount_amount)}
                for i in d.items
            ],
        }
        for d in world.deals
    ]


def assert_contract(name, row):
    assert_record(CONTRACTS[name]["columns"], row)
    for rule in CONTRACTS[name]["row_rules"]:
        assert ROW_RULES[rule](row), f"{rule} fails for {row}"


def assert_record(columns, record):
    assert list(record) == [column["name"] for column in columns]
    for column in columns:
        assert_value(column, record[column["name"]])


def assert_value(column, value):
    name = column["name"]
    if value is None:
        assert column["nullable"], f"{name} is null"
        return
    if column["type"] == "list":
        assert len(value) >= column["min_items"]
        for item in value:
            assert_record(column["items"], item)
        keys = [tuple(item[part] for part in column["unique_by"]) for item in value]
        assert len(keys) == len(set(keys))
        return
    if column["type"] == "integer":
        assert type(value) is int, f"{name}={value!r}"
    else:
        assert isinstance(value, str), f"{name}={value!r}"
        assert re.fullmatch(FORMS[column["type"]], value), f"{name}={value}"
    if column["type"] == "date":
        date.fromisoformat(value)
    if column["type"] == "timestamp":
        moment(value)
    if "pattern" in column:
        assert re.fullmatch(column["pattern"], value), f"{name}={value}"
    if "allowed" in column:
        assert value in column["allowed"], f"{name}={value}"
    if "minimum" in column:
        assert Decimal(value) >= Decimal(column["minimum"]), f"{name}={value}"


def with_accounts(world, count):
    """A world with `count` accounts, given in the wrong order."""
    accounts = [replace(world.accounts[0], account_id=f"A{number:04d}") for number in range(count, 0, -1)]
    return replace(world, accounts=tuple(accounts), deals=())


def edited_at(closed_at):
    return (closed_at + timedelta(days=28)).replace(hour=12, minute=0, second=0)


def drawn_deals(world):
    """The deals that the F10 stream chooses, whether or not they are closed."""
    stream = random.Random(f"{world.seed}:F10")
    return [deal for deal in world.deals if stream.random() < 1 / 40]


def edited_deals(world, as_of):
    return {
        deal.opportunity_id: deal
        for deal in drawn_deals(world)
        if deal.closed_at and edited_at(deal.closed_at).astimezone(SAO_PAULO).date() <= as_of
    }


# Records and pages


@with_and_without_f10
def test_health(clients, faults):
    for _ in range(3):
        answer = clients[faults].get("/health")
        assert (answer.status_code, answer.json()) == (200, {"status": "ok"})


@every_endpoint
def test_all_pages_give_every_record_once(world, plain, name):
    rows = rows_of(plain[name])
    expected = world_records(world, name)

    assert expected
    assert len(rows) == len(expected)
    assert latest(name, rows) == latest(name, expected)


@every_endpoint
def test_records_obey_their_contract(plain, faulty, name):
    for row in rows_of(plain[name]) + rows_of(faulty[name]):
        assert_contract(name, row)


def test_records_with_f9_follow_the_contract():
    day = date(2025, 2, 28)
    client = client_for(build_world(42, day, ("F9",)), day, ("F9",))
    records = {name: rows_of(read_pages(client, name)) for name in CONTRACTS}
    tax_ids = {row["account_id"]: row["tax_id"] for row in records["accounts"]}
    five = tax_ids["A005"]

    assert tax_ids["A081"] == f"{five[:2]}.{five[2:5]}.{five[5:8]}/{five[8:12]}-{five[12:]}"
    assert tax_ids["A012"] is None
    for name, rows in records.items():
        for row in rows:
            if name == "accounts" and row["account_id"] == "A081":
                # The contract is about the tax ID after cleaning, without its punctuation.
                row = row | {"tax_id": re.sub(r"[./ -]", "", row["tax_id"])}
            assert_contract(name, row)


@every_endpoint
def test_pages_are_full_up_to_the_last(plain, name):
    *full, last = plain[name]

    assert all(len(page) == 100 for page in full)
    assert 1 <= len(last) <= 100
    assert (len(full) > 0) == (name == DEALS)


@every_endpoint
def test_order_is_updated_at_then_key(plain, faulty, name):
    for pages in (plain[name], faulty[name]):
        order = [(row["updated_at"], *key_of(name, row)) for row in rows_of(pages)]
        assert order == sorted(order)


def test_order_uses_the_whole_key(small_world):
    first = small_world.territory_assignments[0]
    moves = tuple(replace(first, valid_from=date(2026, month, 1)) for month in (3, 1, 2))
    client = client_for(replace(small_world, territory_assignments=moves))

    rows = read_page(client, "territory_assignments")["items"]

    assert [row["valid_from"] for row in rows] == ["2026-01-01", "2026-02-01", "2026-03-01"]


def test_page_defaults_to_the_first(clients, plain):
    assert read_page(clients[()], DEALS)["items"] == plain[DEALS][0]


@pytest.mark.parametrize(
    ("stored", "sent"), [(None, None), ("", None), ("11.222.333/0001-99", "11.222.333/0001-99")]
)
def test_tax_id_is_null_when_empty_and_otherwise_sent_as_it_is(small_world, stored, sent):
    changed = replace(small_world, accounts=(replace(small_world.accounts[0], tax_id=stored),))

    assert read_page(client_for(changed), "accounts")["items"][0]["tax_id"] == sent


@pytest.mark.parametrize("count", [0, 1, 99, 100, 101, 199, 200, 201])
def test_page_boundaries(world, count):
    pages = read_pages(client_for(with_accounts(world, count)), "accounts")

    assert [row["account_id"] for row in rows_of(pages)] == [f"A{number:04d}" for number in range(1, count + 1)]
    assert len(pages) == max(1, -(-count // 100))
    assert all(len(page) <= 100 for page in pages)


@with_and_without_f10
@every_endpoint
def test_page_after_the_last_one_is_empty(clients, plain, faulty, name, faults):
    pages = (faulty if faults else plain)[name]

    for page in (len(pages) + 1, len(pages) + 2, 10**30):
        assert read_page(clients[faults], name, page=page) == {"items": [], "next_page": None}


# Parameters


@with_and_without_f10
def test_updated_since_includes_the_record_of_that_moment(clients, plain, faulty, faults):
    rows = rows_of((faulty if faults else plain)[DEALS])
    since = rows[len(rows) // 2]["updated_at"]

    found = rows_of(read_pages(clients[faults], DEALS, updated_since=since))

    assert found[0]["updated_at"] == since
    versions = {(row["opportunity_id"], row["updated_at"]) for row in rows if row["updated_at"] >= since}
    assert {(row["opportunity_id"], row["updated_at"]) for row in found} == versions


@pytest.mark.parametrize("name", ["accounts", "sales_reps", "territory_assignments"])
def test_updated_since_on_the_other_endpoints(clients, plain, name):
    client = clients[()]
    rows = rows_of(plain[name])
    last = moment(rows[-1]["updated_at"])

    assert read_page(client, name, updated_since=stamp(last))["items"] == rows
    assert read_page(client, name, updated_since=stamp(last + timedelta(seconds=1)))["items"] == []


@every_endpoint
@pytest.mark.parametrize(
    "params",
    [
        {"page": "0"},
        {"page": "-1"},
        {"page": "x"},
        {"page": ""},
        {"updated_since": ""},
        {"updated_since": "yesterday"},
        {"updated_since": "2026-03-04"},
        {"updated_since": "2026-03-04T15:00:00"},
        {"updated_since": "2026-03-04T15:00:00z"},
        {"updated_since": "2026-03-04T15:00:00+00:00"},
        {"updated_since": "2026-03-04T15:00:00.000Z"},
        {"updated_since": "2026-03-04 15:00:00Z"},
        {"updated_since": "2026-3-4T15:00:00Z"},
        {"updated_since": "2026-03-04T15:00:00Z\n"},
        {"updated_since": "٢٠٢٦-03-04T15:00:00Z"},
        {"updated_since": "2026-02-30T15:00:00Z"},
        {"updated_since": "2026-03-04T24:00:00Z"},
        {"updated_since": "2026-03-04T15:00:60Z"},
        {"updated_since": "0000-03-04T15:00:00Z"},
    ],
    ids=str,
)
def test_bad_parameters_answer_422(clients, name, params):
    assert get(clients[()], name, **params).status_code == 422


# The date the CRM shows


@with_and_without_f10
def test_world_built_later_shows_the_earlier_day(world, earlier_world, faults):
    built_later = client_for(world, EARLIER, faults)
    built_that_day = client_for(earlier_world, EARLIER, faults)

    for name in CONTRACTS:
        pages = read_pages(built_later, name)
        assert pages == read_pages(built_that_day, name)
        assert all(moment(row["updated_at"]).astimezone(SAO_PAULO).date() <= EARLIER for row in rows_of(pages))


def test_deal_that_closes_later_is_open(world):
    rows = latest(DEALS, rows_of(read_pages(client_for(world, EARLIER), DEALS)))
    deals = {(deal.opportunity_id,): deal for deal in world.deals}
    closes_later = [
        key for key in rows if deals[key].closed_at and deals[key].closed_at.astimezone(SAO_PAULO).date() > EARLIER
    ]

    assert closes_later
    for key in closes_later:
        assert (rows[key]["stage"], rows[key]["closed_at"]) == ("open", None)
        assert rows[key]["updated_at"] == rows[key]["created_at"] == stamp(deals[key].created_at)


def test_day_ends_at_midnight_in_sao_paulo(world):
    base = next(deal for deal in world.deals if deal.stage == "won")
    last_second = datetime(2026, 3, 31, 23, 59, 59, tzinfo=SAO_PAULO).astimezone(UTC)
    midnight = last_second + timedelta(seconds=1)
    created = datetime(2026, 3, 2, 12, tzinfo=UTC)
    still_open = replace(base, stage="open", closed_at=None)
    deals = (
        replace(base, opportunity_id="D1", created_at=created, closed_at=last_second, updated_at=last_second),
        replace(base, opportunity_id="D2", created_at=created, closed_at=midnight, updated_at=midnight),
        replace(still_open, opportunity_id="D3", created_at=last_second, updated_at=last_second),
        replace(still_open, opportunity_id="D4", created_at=midnight, updated_at=midnight),
    )
    accounts = tuple(
        replace(world.accounts[0], account_id=account_id, updated_at=updated_at)
        for account_id, updated_at in (("A1", last_second), ("A2", midnight))
    )
    client = client_for(replace(world, deals=deals, accounts=accounts), date(2026, 3, 31))

    rows = read_page(client, DEALS)["items"]

    assert [(row["opportunity_id"], row["stage"], row["updated_at"]) for row in rows] == [
        ("D2", "open", stamp(created)),
        ("D1", "won", "2026-04-01T02:59:59Z"),
        ("D3", "open", "2026-04-01T02:59:59Z"),
    ]
    assert [row["account_id"] for row in read_page(client, "accounts")["items"]] == ["A1"]


# F10: temporary errors


@every_endpoint
def test_f10_errors_come_on_every_other_request_of_some_pages(small_world, name):
    client = client_for(small_world, faults=("F10",))

    for page in range(1, 13):
        error = {1: 429, 2: 500}.get(page % 5, 200)
        answers = [get(client, name, page=page) for _ in range(4)]
        assert [answer.status_code for answer in answers] == [error, 200, error, 200], page
        for answer in answers:
            assert answer.headers.get("Retry-After") == ("1" if answer.status_code == 429 else None)


def test_without_f10_there_are_no_errors(small_world):
    client = client_for(small_world, faults=("F1", "F9"))

    assert {get(client, DEALS, page=page).status_code for page in range(1, 13)} == {200}


def test_f10_same_page_after_its_error_gives_the_same_rows(clients, faulty):
    for page in (1, 2):
        for _ in range(2):
            assert read_page(clients["F10",], DEALS, page=page)["items"] == faulty[DEALS][page - 1]


def test_f10_endpoints_and_filters_do_not_consume_each_others_errors(small_world):
    client = client_for(small_world, faults=("F10",))
    since = "2026-03-04T15:00:00Z"
    turns = [("accounts", {}), (DEALS, {}), (DEALS, {"updated_since": since}), ("sales_reps", {}), (DEALS, {"page": 2})]

    first = [get(client, name, **params).status_code for name, params in turns]
    second = [get(client, name, **params).status_code for name, params in turns]

    assert first == [429, 429, 429, 429, 500]
    assert second == [200] * 5


def test_f10_refused_request_does_not_count(small_world):
    client = client_for(small_world, faults=("F10",))

    assert get(client, DEALS, page=1, updated_since="bad").status_code == 422
    assert get(client, DEALS, page=1).status_code == 429
    assert get(client, DEALS, page="x").status_code == 422
    assert get(client, DEALS, page=1).status_code == 200


def test_f10_each_app_has_its_own_errors(small_world):
    first, second = (client_for(small_world, faults=("F10",)) for _ in range(2))

    assert get(first, DEALS).status_code == 429
    assert get(second, DEALS).status_code == 429


def test_f10_errors_alternate_under_concurrent_requests(small_world):
    app = create_app(small_world, AS_OF, ("F10",))

    with ThreadPoolExecutor(8) as pool:
        codes = list(pool.map(lambda _: get(TestClient(app), "sales_reps").status_code, range(40)))

    assert sorted(codes) == [200] * 20 + [429] * 20


# F10: repeated rows


def test_f10_last_row_of_a_page_opens_the_next(faulty):
    pages = faulty[DEALS]

    assert len(pages) > 2
    assert all(len(page) == 100 for page in pages[:-1])
    for page, following in zip(pages, pages[1:], strict=False):
        assert following[0] == page[-1]
        assert len(following) > 1


@pytest.mark.parametrize("count", [0, 1, 99, 100, 101, 198, 199, 200, 298, 299])
def test_f10_page_boundaries(world, count):
    client = client_for(with_accounts(world, count), faults=("F10",))
    pages = read_pages(client, "accounts")
    first, *others = [[row["account_id"] for row in page] for page in pages]

    assert first + [key for page in others for key in page[1:]] == [f"A{n:04d}" for n in range(1, count + 1)]
    assert all(2 <= len(page) <= 100 for page in others)
    assert len(first) <= 100
    # One page for up to 100 records; each other page brings up to 99 new ones.
    assert len(pages) == 1 + max(0, -(-(count - 100) // 99))
    assert read_page(client, "accounts", page=len(pages) + 1) == {"items": [], "next_page": None}


# F10: old records edited


@every_endpoint
def test_f10_cleaned_records_equal_those_without_it(world, plain, faulty, name):
    expected = latest(name, rows_of(plain[name]))
    if name == DEALS:
        for key, deal in edited_deals(world, AS_OF).items():
            expected[(key,)] = {**expected[(key,)], "updated_at": stamp(edited_at(deal.closed_at))}

    assert latest(name, rows_of(faulty[name])) == expected


def test_f10_edited_deals_come_in_two_versions(world, plain, faulty):
    right = latest(DEALS, rows_of(plain[DEALS]))
    versions = {}
    for row in rows_of(faulty[DEALS]):
        versions.setdefault(row["opportunity_id"], {})[row["updated_at"]] = row
    edited = edited_deals(world, AS_OF)

    assert {key for key, found in versions.items() if len(found) > 1} == set(edited)
    assert 1 / 60 < len(edited) / sum(deal.closed_at is not None for deal in world.deals) < 1 / 25
    for key, deal in edited.items():
        assert set(versions[key]) == {stamp(deal.closed_at), stamp(edited_at(deal.closed_at))}
        first, *others = right[(key,)]["items"]
        units = first["units"] + 1
        amount = (Decimal(first["amount"]) * units / first["units"]).quantize(Decimal("0.01"), ROUND_HALF_UP)
        assert versions[key][stamp(deal.closed_at)] == {
            **right[(key,)],
            "updated_at": stamp(deal.closed_at),
            "items": [{**first, "units": units, "amount": str(amount)}, *others],
        }


def test_f10_old_amount_is_rounded_half_up(world):
    deal = next(iter(edited_deals(world, AS_OF).values()))
    item = replace(deal.items[0], units=2, gross_amount=Decimal("0.03"), discount_amount=Decimal("0.00"))
    deals = tuple(replace(d, items=(item,)) if d is deal else d for d in world.deals)
    client = client_for(replace(world, deals=deals), faults=("F10",))

    rows = rows_of(read_pages(client, DEALS, updated_since=stamp(deal.closed_at)))

    amounts = [row["items"][0]["amount"] for row in rows if row["opportunity_id"] == deal.opportunity_id]
    assert list(dict.fromkeys(amounts)) == ["0.05", "0.03"]


def test_f10_edit_appears_on_its_day(world):
    deal = next(iter(edited_deals(world, AS_OF).values()))
    edit_day = edited_at(deal.closed_at).date()

    def versions(as_of):
        rows = rows_of(read_pages(client_for(world, as_of, ("F10",)), DEALS, updated_since=stamp(deal.closed_at)))
        found = {row["updated_at"]: row for row in rows if row["opportunity_id"] == deal.opportunity_id}
        return [found[key]["items"][0]["units"] for key in sorted(found)]

    units = deal.items[0].units
    assert versions(edit_day - timedelta(days=1)) == [units]
    assert versions(edit_day) == [units + 1, units]


def test_f10_later_as_of_keeps_the_earlier_edits(earlier_world, faulty):
    def edits(pages):
        rows = {(row["opportunity_id"], row["updated_at"]): row for row in rows_of(pages) if row["closed_at"]}
        return {key: row for key, row in rows.items() if row["updated_at"] > row["closed_at"]}

    before = edits(read_pages(client_for(earlier_world, EARLIER, ("F10",)), DEALS))
    after = edits(faulty[DEALS])

    assert before
    assert before == {
        key: row for key, row in after.items() if moment(key[1]).astimezone(SAO_PAULO).date() <= EARLIER
    }


# A client that stops


@with_and_without_f10
def test_client_that_restarts_ends_with_the_same_records(clients, plain, faulty, faults):
    def stored(rows):
        return {(row["opportunity_id"], row["updated_at"]): row for row in rows}

    client = clients[faults]
    before = [row for page in (1, 2) for row in read_page(client, DEALS, page=page)["items"]]
    after = rows_of(read_pages(client, DEALS, updated_since=before[-1]["updated_at"]))
    uninterrupted = rows_of((faulty if faults else plain)[DEALS])

    assert len(after) < len(uninterrupted)
    assert stored(before + after) == stored(uninterrupted)


# The command


@pytest.fixture
def served(monkeypatch):
    """What the command would serve, without opening a port."""
    calls = []
    monkeypatch.setattr("uvicorn.run", lambda app, **options: calls.append((app, options)))
    return calls


def test_command_serves_the_chosen_world_on_this_computer_only(served):
    day = date(2025, 3, 31)
    crm_api.main(["--as-of", "2025-03-31", "--seed", "7", "--faults", "F10", "--port", "5000"])

    [(app, options)] = served
    assert (options["host"], options["port"]) == ("127.0.0.1", 5000)
    expected = client_for(build_world(7, day), day, ("F10",))
    client = TestClient(app)
    assert get(client, DEALS).status_code == get(expected, DEALS).status_code == 429
    assert read_pages(client, DEALS) == read_pages(expected, DEALS)


def test_command_defaults(served, small_world, monkeypatch):
    built = []
    monkeypatch.setattr(crm_api, "build_world", lambda *arguments: built.append(arguments) or small_world)

    crm_api.main([])

    [(app, options)] = served
    assert built == [(42, AS_OF, ())]
    assert (options["host"], options["port"]) == ("127.0.0.1", 36433)
    assert get(TestClient(app), DEALS).status_code == 200


def test_command_refuses_an_unknown_fault(served, capsys):
    with pytest.raises(SystemExit) as stopped:
        crm_api.main(["--faults", "F99"])

    assert stopped.value.code == 2
    assert "error: unknown faults: 'F99'" in capsys.readouterr().err
    assert not served


def test_command_refuses_a_fault_that_is_not_available(served, capsys, monkeypatch):
    def unavailable(seed, as_of, faults):
        raise NotImplementedError(f"faults not available yet: {', '.join(faults)}")

    monkeypatch.setattr(crm_api, "build_world", unavailable)
    with pytest.raises(SystemExit) as stopped:
        crm_api.main(["--faults", "F1,F10"])

    assert stopped.value.code == 2
    assert "error: faults not available yet: F1, F10" in capsys.readouterr().err
    assert not served
