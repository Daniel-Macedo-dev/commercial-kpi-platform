"""Reads of the published warehouse for the dashboard.

Every read is read-only. No formula lives here: measures come from ``pipeline.measures``, the rest are plain reads of
``marts`` and ``ops``. Results are kept for at most a minute, because a new run may publish at any time. A failure is
raised, so it is never kept: the next refresh tries again.
"""

from contextlib import contextmanager
from datetime import date

import psycopg
import streamlit as st

from pipeline import db
from pipeline import measures as kpi

CONNECT_TIMEOUT = 3
CACHE_SECONDS = 60
NO_DATABASE = "no_database"
NO_MARTS = "no_marts"
GROUPS = ("region_code", "channel_code", "product_line_code", "sales_rep_code")


class Unavailable(Exception):
    """The warehouse cannot be read; ``state`` is ``NO_DATABASE`` or ``NO_MARTS``."""

    def __init__(self, state: str):
        super().__init__(state)
        self.state = state


class Republished(Exception):
    """Another run was published since the screen started to be read: its date and figures would not match."""


@contextmanager
def _reading():
    try:
        with db.connect(connect_timeout=CONNECT_TIMEOUT) as connection:
            connection.read_only = True
            yield connection
    except psycopg.OperationalError as error:
        raise Unavailable(NO_DATABASE) from error


def _rows(connection, query: str, parameters=()) -> list[tuple]:
    return connection.execute(query, parameters).fetchall()


def _published(connection) -> tuple[int, date]:
    """The run that published the data and its ``as_of``; without any, the warehouse has nothing to show."""
    [found] = connection.execute(
        "select to_regclass('ops.run') is not null and to_regclass('marts.fct_month_close') is not null"
    ).fetchone()
    run = None
    if found:
        # Publication is atomic with this status, so the run identifies the published tables.
        run = connection.execute(
            "select run_id, as_of from ops.run where status = 'published' order by run_id desc limit 1"
        ).fetchone()
    if run is None:
        raise Unavailable(NO_MARTS)
    return run


def _still_published(connection, run_id: int) -> None:
    if _published(connection)[0] != run_id:
        raise Republished


@st.cache_data(ttl=CACHE_SECONDS, show_spinner=False)
def load_overview() -> dict:
    """What does not depend on the filters: months, filter options, the last run and its checks."""
    with _reading() as connection:
        run_id, as_of = _published(connection)
        months = dict(_rows(
            connection,
            "select distinct month_start, month_is_closed from marts.dim_date where month_start <= %s order by 1",
            [as_of],
        ))
        reps = _rows(
            connection,
            "select sales_rep_code, name, region_code, region_en, region_pt, channel_code, channel_en, channel_pt "
            "from marts.dim_sales_rep order by sales_rep_code",
        )
        product_lines = _rows(
            connection,
            "select product_line_code, name_en, name_pt from marts.dim_product_line order by product_line_code",
        )
        products = _rows(connection, "select product_code, name from marts.dim_product order by name, product_code")
        options = {
            "region_code": {row[2]: {"en": row[3], "pt": row[4]} for row in sorted(reps, key=lambda r: r[2])},
            "channel_code": {row[5]: {"en": row[6], "pt": row[7]} for row in sorted(reps, key=lambda r: r[5])},
            "sales_rep_code": {code: dict.fromkeys(("en", "pt"), f"{name} ({code})") for code, name, *_ in reps},
            "product_line_code": {code: {"en": en, "pt": pt} for code, en, pt in product_lines},
            "product_code": {code: dict.fromkeys(("en", "pt"), name) for code, name in products},
        }
        run = connection.execute(
            "select status, cast(coalesce(finished_at, started_at) at time zone 'America/Sao_Paulo' as date) "
            "from ops.run where status <> 'running' order by run_id desc limit 1"
        ).fetchone()
        checks = _rows(
            connection,
            "select severity, check_code, subject, expected, found, status from marts.fct_quality_check "
            "where run_id = (select max(run_id) from ops.run where status <> 'running') "
            "order by (status = 'fail') desc, (severity = 'block') desc, check_code, subject",
        )
        overview = {
            "run_id": run_id,
            "as_of": as_of,
            "months": months,
            "last_closed_month": kpi.last_closed_month(connection),
            "options": options,
            "failed_on": run[1] if run[0] == "failed" else None,
            "checks": checks,
        }
        _still_published(connection, run_id)
        return overview


def _months_up_to(last: date, count: int) -> list[date]:
    numbers = range(last.year * 12 + last.month - count, last.year * 12 + last.month)
    return [date(number // 12, number % 12 + 1, 1) for number in numbers]


def _comparison(connection, months: list[date], filters: dict) -> tuple[list[tuple], list[tuple]]:
    """The difference by reason, and the rows behind it. Callers have no product filter."""
    conditions = ["found.month_start = any(%s)", "found.reason_code <> 'MATCHED'"]
    parameters = [months]
    for name, column in (
        ("region_code", "rep.region_code"),
        ("channel_code", "rep.channel_code"),
        ("sales_rep_code", "found.sales_rep_code"),
    ):
        if name in filters:
            conditions.append(f"{column} = any(%s)")
            parameters.append(filters[name])
    source = (
        "from marts.fct_crm_erp_match as found "
        "inner join marts.dim_sales_rep as rep using (sales_rep_code) "
        f"where {' and '.join(conditions)} "
    )
    reasons = _rows(
        connection,
        f"select found.reason_code, found.is_explained, sum(found.difference_amount) {source}"
        "group by 1, 2 order by 2 desc, 1",
        parameters,
    )
    rows = _rows(
        connection,
        "select found.month_start, found.opportunity_id, found.invoice_number, found.reason_code, "
        f"found.difference_amount {source}order by 1, 4, 2, 3",
        parameters,
    )
    return reasons, rows


@st.cache_data(ttl=CACHE_SECONDS, show_spinner=False)
def load_results(run_id: int, months: tuple, filters: tuple) -> dict:
    """The figures of ``months`` under ``filters``, pairs of a name of ``measures.FILTERS`` and its codes.

    ``run_id`` is the publication they must come from; with another one published, raises ``Republished``.
    """
    months = sorted(months)
    filters = {name: list(values) for name, values in filters}
    with _reading() as connection:
        _still_published(connection, run_id)
        [totals] = kpi.measures(connection, months, filters=filters)
        trend = _months_up_to(months[-1], 13)
        by_month = {row["month"]: row for row in kpi.measures(connection, trend, ("month",), filters)}
        groups = {name: kpi.measures(connection, months, (name,), filters) for name in GROUPS}
        compared = not {"product_code", "product_line_code"} & filters.keys()
        reasons, rows = _comparison(connection, months, filters) if compared else ([], [])
        closes = {
            row[0]: row[1:]
            for row in _rows(
                connection,
                "select month_start, is_closed, net_sales_at_close, net_sales_now, change_after_close "
                "from marts.fct_month_close where month_start = any(%s)",
                [months],
            )
        }
        _still_published(connection, run_id)
    return {
        "totals": totals,
        "trend": [(month, by_month.get(month, {})) for month in trend],
        "groups": groups,
        "reasons": reasons,
        "rows": rows,
        "closes": closes,
    }
