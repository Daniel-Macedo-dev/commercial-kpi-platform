"""The dashboard on the warehouse: the three states of the database and the numbers on screen."""

import io
import json
import socket
import time
from contextlib import contextmanager
from datetime import date
from decimal import Decimal
from pathlib import Path

import pandas as pd
import psycopg
import pytest
import streamlit as st
from streamlit.proto.WidgetStates_pb2 import WidgetState
from streamlit.testing.v1 import AppTest
from streamlit.testing.v1.element_tree import Radio

from src import warehouse_view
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
    return Decimal(text.replace("\u2060", "").replace("R$ ", "").replace(",", ""))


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


def test_source_survives_every_change_of_language(monkeypatch) -> None:
    app = _upload()
    # A browser keeps the text of the choice until the server sends another one. AppTest would translate it by itself.
    held = t("en", "source_upload")
    monkeypatch.setattr(Radio, "_widget_state", property(lambda radio: WidgetState(id=radio.id, string_value=held)))

    def after_a_run() -> None:
        nonlocal held
        assert not app.exception
        radio = app.sidebar.radio(key="source_selector")
        if radio.proto.set_value:
            held = radio.proto.raw_value
        assert radio.value == "upload"

    for lang in ("pt", "en", "pt"):
        app.sidebar.selectbox(key="lang_selector").set_value(lang).run()
        after_a_run()
        app.run()
        after_a_run()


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


def _sample_notes(app: AppTest, lang: str) -> tuple[int, int]:
    """How often the note on the sample is on the screen: in the main area, and anywhere."""
    note = t(lang, "sample_note")
    main, anywhere = ([caption.value for caption in area.caption].count(note) for area in (app.main, app))
    return main, anywhere


@pytest.mark.parametrize("lang,stem", [("en", "fictitious"), ("pt", "fictíci")])
def test_the_sample_without_a_database_says_that_its_data_is_fictitious(lang: str, stem: str) -> None:
    app = _app(lang)

    assert not app.exception
    assert stem in t(lang, "sample_note").lower()
    assert _sample_notes(app, lang) == (1, 1)


@pytest.mark.parametrize("lang", ["en", "pt"])
def test_the_note_on_the_sample_is_not_there_with_a_file_of_the_user(lang: str) -> None:
    app = _app(lang)
    app.sidebar.radio(key="source_selector").set_value("upload").run()
    assert _sample_notes(app, lang) == (1, 1)

    app.sidebar.file_uploader(key="excel_upload").set_value(("mine.xlsx", _workbook(), "application/xlsx")).run()
    assert not app.exception
    assert _sample_notes(app, lang) == (0, 0)

    app.sidebar.file_uploader(key="excel_upload").set_value(None).run()
    assert _sample_notes(app, lang) == (1, 1)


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
    assert all(amount.lstrip("-\u2060").startswith("R$\u00a0") and " " not in amount for amount in reasons["Amount"])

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
        assert list(table["Status"]) == ["Failure", "Warning", "Warning", "Passed"]
        assert table["Check"].iloc[0] == "File refused"
        assert any("The last run failed on" in error.value and "2026-04-27" in error.value for error in app.error)
    finally:
        connection.execute("delete from ops.quality_check where run_id = %s", [run_id])
        connection.execute("delete from ops.run where run_id = %s", [run_id])


@contextmanager
def _run(connection, status: str | None, findings: dict | None = None, as_of: date | None = None):
    """A run after the one of the worked example, with its checks; ``status`` None leaves it running."""
    from pipeline import checks
    from pipeline.files import finish_run, start_run
    from tests.conftest import WORKED_EXAMPLE_AS_OF

    run_id = start_run(connection, as_of or WORKED_EXAMPLE_AS_OF)
    try:
        for code, subjects in (findings or {}).items():
            checks.write(connection, run_id, code, [(f"S{number}", 1, None) for number in range(subjects)])
        if status:
            finish_run(connection, run_id, status)
        yield run_id
    finally:
        connection.execute("delete from ops.quality_check where run_id = %s", [run_id])
        connection.execute("delete from ops.run where run_id = %s", [run_id])


_WARNINGS = {"NO_TAX_ID": 2, "DUPLICATE_LINES": 6, "SHARED_TAX_ID": 1, "NO_TARGET": 3}


@pytest.mark.parametrize("lang,status,findings,blocking,warnings,words", [
    pytest.param(
        "en", "published", _WARNINGS, [],
        [
            "Warnings in the last run: 12 (Same line sent twice: 6, Sale without a target: 3, "
            "Customer without a tax ID: 2). None of them stops publication. Details at the end of the page."
        ],
        ["Warning"] * 12,
        id="only_warnings",
    ),
    pytest.param(
        "en", "failed", {"FILE_REJECTED": 1, "ROW_BALANCE": 0},
        ["Blocking failures in the last run: 1 (File refused: 1). Details at the end of the page."],
        [],
        ["Failure", "Passed"],
        id="only_blocking",
    ),
    pytest.param(
        "pt", "failed", {"FILE_REJECTED": 1, "NO_TAX_ID": 2},
        [
            "Falhas que bloqueiam a publicação na última execução: 1 (Arquivo recusado: 1). "
            "Detalhes no fim da página."
        ],
        [
            "Avisos na última execução: 2 (Cliente sem CNPJ: 2). Nenhum deles impede a publicação. "
            "Detalhes no fim da página."
        ],
        ["Falha", "Aviso", "Aviso"],
        id="both",
    ),
    pytest.param("en", "published", {"ROW_BALANCE": 0, "NO_TAX_ID": 0}, [], [], ["Passed"] * 2, id="none"),
])
def test_warnings_are_told_apart_from_failures(
    worked_example_marts, lang: str, status: str, findings: dict, blocking: list, warnings: list, words: list
) -> None:
    with _run(worked_example_marts, status, findings):
        app = _app(lang)

        assert not app.exception
        run_failed = t(lang, "wh_run_failed").split("{")[0]
        assert [error.value for error in app.error if not error.value.startswith(run_failed)] == blocking
        assert [warning.value for warning in app.warning] == warnings
        column = "Status" if lang == "en" else "Situação"
        assert list(_table(app, column)[column]) == words


def test_a_failed_run_is_still_said_while_a_new_one_is_running(worked_example_marts) -> None:
    with _run(worked_example_marts, "failed"), _run(worked_example_marts, None):
        app = _app()

        assert any("The last run failed on" in error.value for error in app.error)


def test_a_publication_between_two_reads_shows_the_new_date(worked_example_marts) -> None:
    app = _app()
    assert "2026-04-27" in _texts(app)

    with _run(worked_example_marts, "published", as_of=date(2026, 5, 4)):
        _select(app, "wh_months", [date(2026, 4, 1)])

        assert "2026-04 (open)" in _texts(app)
        assert "2026-05-04" in _texts(app)
        assert "2026-04-27" not in _texts(app)


@pytest.mark.parametrize("read", ["last_closed_month", "measures"])
def test_a_publication_during_a_read_shows_the_new_date(worked_example_marts, monkeypatch, read: str) -> None:
    from pipeline import measures
    from pipeline.files import finish_run, start_run

    connection = worked_example_marts
    original = getattr(measures, read)
    published = []

    def publishing(*arguments, **options):
        if not published:
            published.append(start_run(connection, date(2026, 5, 4)))
            finish_run(connection, published[0], "published")
        return original(*arguments, **options)

    monkeypatch.setattr(measures, read, publishing)
    try:
        app = _app()

        assert not app.exception
        assert "2026-05-04" in _texts(app)
        assert "2026-04-27" not in _texts(app)
    finally:
        for run_id in published:
            connection.execute("delete from ops.run where run_id = %s", [run_id])


def test_a_code_without_a_name_shows_the_code(worked_example_marts) -> None:
    connection = worked_example_marts
    [line] = connection.execute("select min(product_line_code) from marts.fct_invoice_line").fetchone()
    rename = "update marts.dim_product_line set product_line_code = %s where product_line_code = %s"
    connection.execute(rename, ["GONE", line])
    try:
        app = _app()

        assert not app.exception
        assert line in list(_table(app, "Product Line")["Product Line"])
    finally:
        connection.execute(rename, [line, "GONE"])


@pytest.mark.parametrize("lang,stems", [("en", ("fictiti", "fictional")), ("pt", ("fictíci",))])
def test_the_page_says_once_that_the_data_is_fictitious(worked_example_marts, lang: str, stems: tuple) -> None:
    def times() -> int:
        return sum(_texts(app).lower().count(stem) for stem in stems)

    app = _app(lang)
    assert times() == 1

    _select(app, "wh_months", [])
    assert times() == 1


def test_the_minus_sign_of_an_amount_stays_with_it(worked_example_marts) -> None:
    app = _app()

    assert _metrics(app)["Gap to target"] == "-\u2060R$ 181.20"
    assert warehouse_view._unbroken_money(Decimal("-5"), "no data", "en") == "-\u2060R$\u00a05.00"


def test_database_that_stops_while_reading_the_figures(worked_example_marts, monkeypatch) -> None:
    def stop(*arguments, **options):
        raise psycopg.OperationalError("terminating connection due to administrator command")

    monkeypatch.setattr("pipeline.measures.measures", stop)

    app = _app()

    _assert_example(app, "en", "wh_no_database")
    assert len(app.sidebar.multiselect) == 0
