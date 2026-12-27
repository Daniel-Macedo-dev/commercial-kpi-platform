"""The dashboard on the warehouse: the three states of the database and the numbers on screen."""

import io
import json
import socket
import time
from decimal import Decimal
from pathlib import Path

import pandas as pd
import psycopg
import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

from src.i18n import t

ROOT = Path(__file__).resolve().parents[1]
APP_PATH = ROOT / "app.py"
EXPECTED = json.loads((ROOT / "tests" / "fixtures" / "worked_example" / "expected.json").read_text(encoding="utf-8"))


def _closed_port() -> str:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return str(probe.getsockname()[1])


# The whole module: the build of the worked example is shared by the module and asks for the marker there.
# The tests without a database fixture need no server and never skip.
pytestmark = pytest.mark.db


@pytest.fixture(autouse=True)
def _isolated(request, monkeypatch):
    """No cached result crosses tests, and a test without a test database never reads one of this computer."""
    if not {"db_connection", "worked_example_marts"} & set(request.fixturenames):
        monkeypatch.setenv("KPI_DB_HOST", "127.0.0.1")
        monkeypatch.setenv("KPI_DB_PORT", _closed_port())
    st.cache_data.clear()
    yield
    st.cache_data.clear()


def _app(lang: str = "en") -> AppTest:
    app = AppTest.from_file(str(APP_PATH), default_timeout=60).run()
    if lang != "en":
        app.sidebar.selectbox(key="lang_selector").set_value(lang).run()
    return app


def _metrics(app: AppTest) -> dict[str, str]:
    return {metric.label: metric.value.replace("\\$", "$") for metric in app.metric}


def _texts(app: AppTest) -> str:
    groups = (app.markdown, app.caption, app.info, app.warning, app.error)
    return "\n".join(element.value for group in groups for element in group)


def _table(app: AppTest, column: str) -> pd.DataFrame:
    """The first table of the screen that has ``column``."""
    return next(table.value for table in app.dataframe if column in table.value.columns)


def _amount(text: str) -> Decimal:
    return Decimal(text.replace("R$ ", "").replace(",", ""))


def _assert_example(app: AppTest, lang: str, notice: str) -> None:
    assert not app.exception
    assert t(lang, notice) in [warning.value for warning in app.warning]
    # The eight figures of the Excel example.
    assert len(app.metric) == 8
    assert t(lang, "total_revenue") in _metrics(app)
    assert len(app.sidebar.file_uploader) == 0


# ── The database is not there ─────────────────────────────────────────────────

@pytest.mark.parametrize("lang", ["en", "pt"])
def test_app_without_database_says_so_and_shows_the_example(lang: str) -> None:
    started = time.monotonic()
    app = AppTest.from_file(str(APP_PATH), default_timeout=60).run()

    assert time.monotonic() - started < 10
    if lang != "en":
        app.sidebar.selectbox(key="lang_selector").set_value(lang).run()
    assert app.sidebar.radio(key="source_selector").value == "warehouse"
    _assert_example(app, lang, "wh_no_database")
    assert "docker compose up -d" in app.warning[0].value


def test_app_with_a_server_that_never_answers(monkeypatch) -> None:
    with socket.socket() as silent:
        silent.bind(("127.0.0.1", 0))
        silent.listen()
        monkeypatch.setenv("KPI_DB_PORT", str(silent.getsockname()[1]))

        started = time.monotonic()
        app = _app()
        elapsed = time.monotonic() - started

    assert elapsed < 10
    _assert_example(app, "en", "wh_no_database")


class _LostConnection:
    """A connection that opens and then fails at the first query."""

    read_only = False

    def __enter__(self):
        return self

    def __exit__(self, *error):
        return False

    def execute(self, *query):
        raise psycopg.OperationalError("server closed the connection unexpectedly")


def test_database_that_stops_after_connecting_and_is_not_cached(monkeypatch) -> None:
    opened = []

    def connect(**options):
        opened.append(options)
        return _LostConnection()

    monkeypatch.setattr("pipeline.db.connect", connect)

    app = _app()
    _assert_example(app, "en", "wh_no_database")
    app.run()

    assert len(opened) == 2
    assert all(options == {"connect_timeout": 3} for options in opened)


# ── A file of the user ────────────────────────────────────────────────────────

def _workbook() -> bytes:
    frame = pd.DataFrame({
        "Date": ["2026-03-05"], "Region": ["North"], "Channel": ["Retail"], "Product Line": ["Patient Care"],
        "Product": ["Support Brace A"], "Sales Representative": ["Alice Santos"], "Revenue": [1234.0],
        "Target": [1000.0], "Opportunities": [10], "Conversions": [5], "Units Sold": [10], "Discount": [0.1],
    })
    buffer = io.BytesIO()
    frame.to_excel(buffer, index=False)
    return buffer.getvalue()


def _upload() -> AppTest:
    app = _app()
    app.sidebar.radio(key="source_selector").set_value("upload").run()
    app.sidebar.file_uploader(key="excel_upload").set_value(("mine.xlsx", _workbook(), "application/xlsx")).run()
    assert _metrics(app)["Total Revenue"] == "R$ 1,234"
    return app


def test_uploaded_file_survives_a_change_of_language_and_of_source() -> None:
    app = _upload()

    app.sidebar.selectbox(key="lang_selector").set_value("pt").run()
    assert _metrics(app)["Receita Total"] == "R$ 1.234"
    assert _metrics(app)["Atingimento de Meta"] == "123,4%"

    app.sidebar.radio(key="source_selector").set_value("warehouse").run()
    assert _metrics(app)["Receita Total"] != "R$ 1.234"
    app.sidebar.radio(key="source_selector").set_value("upload").run()
    app.sidebar.selectbox(key="lang_selector").set_value("en").run()
    assert not app.exception
    assert _metrics(app)["Total Revenue"] == "R$ 1,234"


def test_source_survives_every_change_of_language() -> None:
    app = _upload()

    for lang in ("pt", "en", "pt"):
        app.sidebar.selectbox(key="lang_selector").set_value(lang).run()

        assert not app.exception
        assert app.sidebar.radio(key="source_selector").value == "upload"


def test_removing_the_file_returns_to_the_example() -> None:
    app = _upload()

    app.sidebar.file_uploader(key="excel_upload").set_value(None).run()

    assert _metrics(app)["Total Revenue"] == "R$ 17,674,671"


def test_kept_file_can_be_removed_after_the_source_changed() -> None:
    app = _upload()
    app.sidebar.radio(key="source_selector").set_value("warehouse").run()
    app.sidebar.radio(key="source_selector").set_value("upload").run()

    app.sidebar.button(key="remove_upload").click().run()

    assert _metrics(app)["Total Revenue"] == "R$ 17,674,671"


# ── A database without published tables ───────────────────────────────────────
# Keep these before the tests of the worked example, which share one build of the module.

@pytest.mark.parametrize("lang", ["en", "pt"])
def test_database_without_marts_has_its_own_sentence(db_connection, lang: str) -> None:
    from tests.warehouse.conftest import drop_schemas

    drop_schemas(db_connection)

    app = _app(lang)

    _assert_example(app, lang, "wh_no_marts")
    assert "python -m pipeline" in app.warning[0].value


# ── The worked example ────────────────────────────────────────────────────────

def _select(app: AppTest, key: str, values: list) -> AppTest:
    app.sidebar.multiselect(key=key).set_value(values).run()
    assert not app.exception
    return app


def test_opens_on_the_last_closed_month_with_the_expected_figures(worked_example_marts) -> None:
    app = _app()

    assert not app.exception
    assert not app.sidebar.radio(key="source_selector").value != "warehouse"
    assert "2026-03 (closed)" in _texts(app)
    assert "2026-04-27" in _texts(app)
    march = EXPECTED["cases"]["march_total"]
    metrics = _metrics(app)
    assert metrics["Net sales"] == f"R$ {Decimal(march['net_sales']):,}" == "R$ 2,656.80"
    assert metrics["Target"] == f"R$ {Decimal(march['target']):,}" == "R$ 2,100.00"
    assert metrics["Achievement"] == "91.4%"
    assert metrics["Net sales without target"] == "R$ 738.00"


def test_rep_without_target_shows_no_target(worked_example_marts) -> None:
    app = _app()

    reps = _table(app, "Sales rep")
    [row] = reps[reps["Sales rep"].str.endswith("(R23)")].to_dict("records")

    assert row["Net sales"] == "R$ 738.00"
    assert (row["Target"], row["Achievement"]) == ("no target", "no target")


def test_a_product_selected_says_why_target_is_empty(worked_example_marts) -> None:
    [product] = worked_example_marts.execute("select min(product_code) from marts.fct_invoice_line").fetchone()

    app = _select(_app(), "wh_product", [product])

    metrics = _metrics(app)
    assert metrics["Target"] == metrics["Achievement"] == metrics["CRM won amount"] == "does not apply"
    assert "does not apply with a product selected" in [caption.value for caption in app.caption]


def test_a_product_line_selected_says_why_the_comparison_is_empty(worked_example_marts) -> None:
    [line] = worked_example_marts.execute("select min(product_line_code) from marts.fct_invoice_line").fetchone()

    app = _select(_app(), "wh_product_line", [line])

    assert _metrics(app)["CRM minus ERP"] == "does not apply"
    assert "does not apply with a product line selected" in [caption.value for caption in app.caption]


def test_open_month_and_month_without_data_say_so(worked_example_marts) -> None:
    from datetime import date

    app = _select(_app(), "wh_months", [date(2026, 4, 1)])
    assert "2026-04 (open)" in _texts(app)
    [closes] = [table.value for table in app.table if "Net sales at close" in table.value.columns]
    assert list(closes["Net sales at close"]) == ["open month, no value at close"]

    _select(app, "wh_months", [date(2025, 6, 1)])
    assert _metrics(app)["Net sales"] == "no data"

    _select(app, "wh_months", [])
    assert t("en", "wh_select_month") in [info.value for info in app.info]


def test_language_change_keeps_the_filters(worked_example_marts) -> None:
    from datetime import date

    app = _select(_app(), "wh_months", [date(2026, 4, 1)])
    _select(app, "wh_rep", ["R16"])

    app.sidebar.selectbox(key="lang_selector").set_value("pt").run()

    assert not app.exception
    assert app.sidebar.multiselect(key="wh_months").value == [date(2026, 4, 1)]
    assert app.sidebar.multiselect(key="wh_rep").value == ["R16"]
    assert "04/2026 (aberto)" in _texts(app)


def test_difference_by_reason_adds_up_to_the_difference(worked_example_marts) -> None:
    app = _app()

    # Static tables, which wrap on a phone; their money never breaks after the currency.
    [reasons] = [table.value for table in app.table if "Kind" in table.value.columns]
    assert all(amount.lstrip("-").startswith("R$\u00a0") and " " not in amount for amount in reasons["Amount"])

    amounts = [_amount(amount.replace("\u00a0", " ")) for amount in reasons["Amount"]]
    assert sum(amounts) == Decimal(EXPECTED["cases"]["march_total"]["crm_minus_erp"])
    assert _metrics(app)["CRM minus ERP"] == "R$ 1,045.00"
    rows = _table(app, "Deal")
    assert list(rows.loc[rows["Deal"] == "–", "Invoice"]) == ["001002"]
    assert list(rows.loc[rows["Deal"] == "D4", "Invoice"]) == ["–"]


def test_every_check_of_the_last_run_is_listed_and_a_failed_run_is_said(worked_example_marts) -> None:
    from pipeline import checks
    from pipeline.files import finish_run, start_run
    from tests.conftest import WORKED_EXAMPLE_AS_OF

    connection = worked_example_marts
    run_id = start_run(connection, WORKED_EXAMPLE_AS_OF)
    try:
        checks.write(connection, run_id, "ROW_BALANCE", [])
        checks.write(connection, run_id, "NO_TAX_ID", [("A9", 1, None), ("A10", 1, None)])
        checks.write(connection, run_id, "FILE_REJECTED", [("erp_returns|2026-W10", 1, None)])
        finish_run(connection, run_id, "failed")

        app = _app()

        table = _table(app, "Check")
        [count] = connection.execute("select count(*) from ops.quality_check where run_id = %s", [run_id]).fetchone()
        assert len(table) == count == 4
        assert list(table["Status"]) == ["Failed", "Failed", "Failed", "Passed"]
        assert table["Check"].iloc[0] == "File refused"
        assert any("The last run failed on" in error.value and "2026-04-27" in error.value for error in app.error)
    finally:
        connection.execute("delete from ops.quality_check where run_id = %s", [run_id])
        connection.execute("delete from ops.run where run_id = %s", [run_id])


def test_database_that_stops_while_reading_the_figures(worked_example_marts, monkeypatch) -> None:
    def stop(*arguments, **options):
        raise psycopg.OperationalError("terminating connection due to administrator command")

    monkeypatch.setattr("pipeline.measures.measures", stop)

    app = _app()

    _assert_example(app, "en", "wh_no_database")
    assert len(app.sidebar.multiselect) == 0
