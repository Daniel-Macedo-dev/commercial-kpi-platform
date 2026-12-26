"""`python -m simulator.crm_api`: serve the simulated CRM on this computer."""

import argparse
import random
import re
from bisect import bisect_left
from collections.abc import Collection
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from threading import Lock
from typing import Annotated

import uvicorn
from fastapi import FastAPI, HTTPException, Query
from pydantic import BeforeValidator

from simulator import world as w
from simulator.build import build_world, parse_faults

HOST = "127.0.0.1"
PAGE_SIZE = 100
EDITED_SHARE = 1 / 40
EDIT_DELAY = timedelta(days=28)
TIMESTAMP_FORM = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z")
TIMESTAMP_FORMAT = "%Y-%m-%dT%H:%M:%SZ"

# When the record was updated, its key in the contract, and the record as sent.
Row = tuple[datetime, tuple[str, ...], dict]


def _parse_timestamp(text: str) -> datetime:
    if not TIMESTAMP_FORM.fullmatch(text):
        raise ValueError("expected a timestamp like 2026-03-04T15:00:00Z")
    return datetime.strptime(text, TIMESTAMP_FORMAT).replace(tzinfo=UTC)


Timestamp = Annotated[datetime, BeforeValidator(_parse_timestamp)]


def _timestamp(moment: datetime) -> str:
    return moment.astimezone(UTC).strftime(TIMESTAMP_FORMAT)


def _account_rows(world: w.World) -> list[Row]:
    return [
        (
            account.updated_at,
            (account.account_id,),
            {
                "account_id": account.account_id,
                "name": account.name,
                "tax_id": account.tax_id or None,
                "updated_at": _timestamp(account.updated_at),
            },
        )
        for account in world.accounts
    ]


def _sales_rep_rows(world: w.World) -> list[Row]:
    return [
        (
            rep.updated_at,
            (rep.sales_rep_code,),
            {
                "sales_rep_code": rep.sales_rep_code,
                "name": rep.name,
                "region_code": rep.region_code,
                "channel_code": rep.channel_code,
                "updated_at": _timestamp(rep.updated_at),
            },
        )
        for rep in world.reps
    ]


def _territory_rows(world: w.World) -> list[Row]:
    return [
        (
            assignment.updated_at,
            (assignment.account_id, assignment.valid_from.isoformat()),
            {
                "account_id": assignment.account_id,
                "region_code": assignment.region_code,
                "valid_from": assignment.valid_from.isoformat(),
                "updated_at": _timestamp(assignment.updated_at),
            },
        )
        for assignment in world.territory_assignments
    ]


def _deal_row(deal: w.Deal) -> Row:
    record = {
        "opportunity_id": deal.opportunity_id,
        "account_id": deal.account_id,
        "sales_rep_code": deal.sales_rep_code,
        "stage": deal.stage,
        "created_at": _timestamp(deal.created_at),
        "closed_at": None if deal.closed_at is None else _timestamp(deal.closed_at),
        "updated_at": _timestamp(deal.updated_at),
        "items": [
            {"product_code": item.product_code, "units": item.units, "amount": f"{item.amount:.2f}"}
            for item in deal.items
        ],
    }
    return deal.updated_at, (deal.opportunity_id,), record


def _before_the_edit(deal: w.Deal) -> Row:
    """The deal as it was at closing: one unit too many in its first item."""
    updated_at, key, record = _deal_row(deal)
    first = record["items"][0]
    units = first["units"] + 1
    amount = (Decimal(first["amount"]) * units / first["units"]).quantize(w.CENT, ROUND_HALF_UP)
    first.update(units=units, amount=f"{amount:.2f}")
    return updated_at, key, record


def _deal_rows(world: w.World, as_of: date, with_edits: bool) -> list[Row]:
    rng = random.Random(f"{world.seed}:F10")
    rows = []
    for deal in world.deals:
        # Drawn for every deal, open ones too, so that the date never changes who is chosen.
        chosen = rng.random() < EDITED_SHARE
        if w.local_date(deal.created_at) > as_of:
            continue
        if deal.closed_at is not None and w.local_date(deal.closed_at) > as_of:
            deal = replace(deal, stage="open", closed_at=None, updated_at=deal.created_at)
        if with_edits and chosen and deal.closed_at is not None:
            edited_at = (deal.closed_at.astimezone(UTC) + EDIT_DELAY).replace(hour=12, minute=0, second=0)
            if w.local_date(edited_at) <= as_of:
                rows.append(_before_the_edit(deal))
                deal = replace(deal, updated_at=edited_at)
        rows.append(_deal_row(deal))
    return rows


class _TemporaryErrors:
    """Some pages fail on every other request."""

    def __init__(self) -> None:
        self._failed: set[tuple] = set()
        self._lock = Lock()

    def check(self, endpoint: str, updated_since: datetime | None, page: int) -> None:
        if page % 5 not in (1, 2):
            return
        request = (endpoint, updated_since, page)
        with self._lock:
            if request in self._failed:
                self._failed.remove(request)
                return
            self._failed.add(request)
        if page % 5 == 1:
            raise HTTPException(429, headers={"Retry-After": "1"})
        raise HTTPException(500)


def create_app(world: w.World, as_of: date, faults: Collection[str] = ()) -> FastAPI:
    """The CRM as it was at the end of the `as_of` day in São Paulo."""
    with_f10 = "F10" in faults
    # With F10, each page starts again with the last row of the page before it.
    step = PAGE_SIZE - 1 if with_f10 else PAGE_SIZE
    errors = _TemporaryErrors()
    app = FastAPI(title="Simulated CRM")

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    def add_endpoint(path: str, all_rows: list[Row]) -> None:
        rows = sorted((row for row in all_rows if w.local_date(row[0]) <= as_of), key=lambda row: row[:2])

        @app.get(path)
        def read_page(updated_since: Timestamp | None = None, page: Annotated[int, Query(ge=1)] = 1) -> dict:
            if with_f10:
                errors.check(path, updated_since, page)
            first = 0 if updated_since is None else bisect_left(rows, updated_since, key=lambda row: row[0])
            start = first + (page - 1) * step
            end = start + PAGE_SIZE
            # A page that would only repeat the last row is after the last one.
            has_new_rows = page == 1 or start + PAGE_SIZE - step < len(rows)
            return {
                "items": [record for _, _, record in rows[start:end]] if has_new_rows else [],
                "next_page": page + 1 if end < len(rows) else None,
            }

    add_endpoint("/v1/accounts", _account_rows(world))
    add_endpoint("/v1/sales_reps", _sales_rep_rows(world))
    add_endpoint("/v1/opportunities", _deal_rows(world, as_of, with_edits=with_f10))
    add_endpoint("/v1/territory_assignments", _territory_rows(world))
    return app


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="python -m simulator.crm_api", description=__doc__)
    parser.add_argument("--as-of", type=date.fromisoformat, default=date(2026, 12, 21), help="default: %(default)s")
    parser.add_argument("--seed", type=int, default=42, help="default: %(default)s")
    parser.add_argument("--faults", default="", help="names such as F1,F10, or all (every fault except F4)")
    parser.add_argument("--port", type=int, default=36433, help="default: %(default)s")
    arguments = parser.parse_args(argv)

    try:
        faults = parse_faults(arguments.faults)
    except ValueError as error:
        parser.error(str(error))
    try:
        world = build_world(arguments.seed, arguments.as_of, faults)
    except NotImplementedError as error:
        parser.error(str(error))
    uvicorn.run(create_app(world, arguments.as_of, faults), host=HOST, port=arguments.port)


if __name__ == "__main__":
    main()
