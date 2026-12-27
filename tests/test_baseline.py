"""Baseline guard: the sample KPIs and the dashboard start-up must not drift."""
import csv
import io
import json
import warnings
from pathlib import Path

import pandas as pd
import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

from src.data_cleaning import clean
from src.data_loader import load_default
from src.display_map import col_headers
from src.i18n import t
from src.kpi_calculator import compute_all

APP_PATH = Path(__file__).resolve().parents[1] / "app.py"

SAMPLE_PRODUCTS = {
    "Medical Devices": {"Suture Kit A", "Portable Scanner B", "Catheter Set C", "Bone Plate Set D"},
    "Hospital Solutions": {"Ward Equipment Set A", "Hospital Bed B", "Infusion Stand C", "Wound Dressing D"},
    "Consumer Health Simulation": {
        "Home Health Kit A", "Daily Vitamin Pack B", "First Aid Kit C", "Digital Thermometer D",
    },
    "Clinical Products": {"Assay Kit A", "Rapid Test Kit B", "Sample Tube Set C", "Slide Stain Kit D"},
    "Patient Care": {"Support Brace A", "Recovery Pillow B", "Feeding Set C", "Walking Aid D"},
}


def test_sample_workbook_uses_generic_product_names() -> None:
    sample = load_default()

    products = {line: set(group["Product"]) for line, group in sample.groupby("Product Line")}

    assert products == SAMPLE_PRODUCTS


def test_sample_kpis_match_baseline() -> None:
    kpis = compute_all(clean(load_default()))

    assert kpis["total_revenue"] == pytest.approx(17_674_670.84, abs=0.005)
    assert kpis["total_target"] == pytest.approx(18_123_053.09, abs=0.005)
    assert kpis["target_achievement"] == pytest.approx(0.975259, abs=5e-7)
    assert kpis["total_units_sold"] == 20_184
    assert kpis["discount_rate"] == pytest.approx(0.1318, abs=5e-5)


@pytest.fixture(autouse=True)
def _no_database(monkeypatch: pytest.MonkeyPatch) -> None:
    """The app opens on the warehouse: a closed port keeps these tests away from any database of this computer."""
    monkeypatch.setenv("KPI_DB_HOST", "127.0.0.1")
    monkeypatch.setenv("KPI_DB_PORT", "1")


def _start_on_upload() -> AppTest:
    app = AppTest.from_file(str(APP_PATH), default_timeout=60).run()
    app.sidebar.radio(key="source_selector").set_value("upload").run()
    return app


@pytest.mark.parametrize("lang", ["en", "pt"])
def test_app_starts_with_eight_metrics_and_no_pandas_deprecation(lang: str) -> None:
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        app = _start_on_upload()
        if lang != "en":
            app.sidebar.selectbox(key="lang_selector").set_value(lang).run()

    assert not app.exception
    assert app.sidebar.selectbox(key="lang_selector").value == lang
    assert len(app.metric) == 8
    pandas_deprecations = [
        str(w.message)
        for w in caught
        if w.category.__module__.startswith("pandas")
        and issubclass(w.category, (DeprecationWarning, PendingDeprecationWarning, FutureWarning))
    ]
    assert pandas_deprecations == []


# ── Uploaded data, in place of the sample ─────────────────────────────────────

# AppTest cannot upload a file, so the default loader returns the test frame instead.

def _upload_frame(**columns: list) -> pd.DataFrame:
    data = {
        "Date": ["2026-03-05", "2026-03-10", "2026-03-20"],
        "Region": ["North", "South", "South"],
        "Channel": ["Hospital", "Retail", "Retail"],
        "Product Line": ["Medical Devices", "Patient Care", "Patient Care"],
        "Product": ["Suture Kit A", "Support Brace A", "Feeding Set C"],
        "Sales Representative": ["Alice Santos", "Bruno Lima", "Bruno Lima"],
        "Revenue": [1500.0, 800.0, 400.0],
        "Target": [1000.0, 1000.0, 500.0],
        "Opportunities": [10, 10, 5],
        "Conversions": [5, 2, 1],
        "Units Sold": [10, 8, 4],
        "Discount": [0.10, 0.05, 0.0],
    }
    return pd.DataFrame(data | columns)


@pytest.fixture
def run_app(monkeypatch: pytest.MonkeyPatch):
    def run(frame: pd.DataFrame, lang: str) -> AppTest:
        monkeypatch.setattr("src.data_loader.load_default", lambda: frame.copy())
        app = _start_on_upload()
        if lang != "en":
            app.sidebar.selectbox(key="lang_selector").set_value(lang).run()
        return app

    st.cache_data.clear()
    yield run
    st.cache_data.clear()


def _metrics(app: AppTest) -> dict[str, str]:
    return {metric.label: metric.value for metric in app.metric}


@pytest.mark.parametrize("lang", ["en", "pt"])
def test_app_with_no_target_at_all(run_app, lang: str) -> None:
    app = run_app(_upload_frame(Target=[0, 0, 0]), lang)

    assert not app.exception
    metrics = _metrics(app)
    assert len(metrics) == 9
    for key in ["total_target", "target_achievement", "gap_to_target"]:
        assert metrics[t(lang, key)] == t(lang, "no_target")
    assert metrics[t(lang, "sales_without_target")] == ("R\\$ 2,700" if lang == "en" else "R\\$ 2.700")
    table = app.dataframe[-1].value
    assert set(table["Target Achievement"]) == {t(lang, "no_target")}
    assert set(table["Gap to Target"]) == {t(lang, "no_target")}


@pytest.mark.parametrize("lang,achievement,without", [
    ("en", "150.0%", "R\\$ 1,200"),
    ("pt", "150,0%", "R\\$ 1.200"),
])
def test_app_with_one_rep_without_target(run_app, lang: str, achievement: str, without: str) -> None:
    app = run_app(_upload_frame(Target=[1000, 0, 0]), lang)

    assert not app.exception
    metrics = _metrics(app)
    assert len(metrics) == 9
    assert metrics[t(lang, "target_achievement")] == achievement
    assert metrics[t(lang, "sales_without_target")] == without
    assert not app.warning or all(t(lang, "quality_title") not in w.value for w in app.warning)


@pytest.mark.parametrize("lang", ["en", "pt"])
def test_table_headers_are_translated_and_figures_stay_right_aligned(run_app, lang: str) -> None:
    app = run_app(_upload_frame(Target=[1000, 0, 0]), lang)

    headers = col_headers(lang)
    figures = {
        "Revenue", "Target", "Gap to Target", "Sales without Target", "Achievement %",
        "Target Achievement", "Conversion Rate", "Discount", "Average Price per Unit",
    }
    assert len(app.dataframe) == 4  # three diagnostics tabs and the filtered data
    for table in app.dataframe:
        config = json.loads(table.proto.columns)
        for column in table.value.columns:
            if lang == "pt":
                assert column in headers, column
            assert config[column]["label"] == headers.get(column, column)
            if column in figures:
                assert config[column]["alignment"] == "right", column


def _sentences(app: AppTest) -> list[str]:
    return [box.value for boxes in (app.success, app.info, app.warning, app.error) for box in boxes]


@pytest.mark.parametrize("lang,mark_name,below", [
    ("en", "house mark", "below the house mark of 40%"),
    ("pt", "referência interna da casa", "abaixo da referência interna da casa de 40%"),
])
def test_app_house_mark_changes_the_sentences(run_app, lang: str, mark_name: str, below: str) -> None:
    # 8 conversions in 25 opportunities: 32%, between the default mark and the new one.
    app = run_app(_upload_frame(), lang)
    before = [text for text in _sentences(app) if mark_name in text]

    app.sidebar.number_input(key="house_mark").set_value(40).run()
    after = [text for text in _sentences(app) if mark_name in text]

    assert not app.exception
    # One sentence in the executive summary and one in the insights.
    assert len(before) == len(after) == 2
    assert all("30%" in text and below not in text for text in before)
    assert all(below in text and "30%" not in text for text in after)
    assert t(lang, "not_in_file") in [caption.value for caption in app.caption]


@pytest.mark.parametrize("lang", ["en", "pt"])
def test_app_reports_unreadable_cells_and_dates(run_app, lang: str) -> None:
    frame = _upload_frame(
        Date=["2026-03-05", "2026-03-10", "not-a-date"],
        Revenue=["abc", 800.0, 400.0],
        **{"Units Sold": [10, "inf", 4]},
    )

    app = run_app(frame, lang)

    assert not app.exception
    notices = [w.value for w in app.warning if w.value.startswith(t(lang, "quality_title"))]
    assert len(notices) == 1
    for name in ["Revenue: 1", "Units Sold: 1", "Date"]:
        assert name in notices[0]


@pytest.mark.parametrize("lang", ["en", "pt"])
def test_app_with_a_selection_without_rows(run_app, lang: str) -> None:
    app = run_app(_upload_frame(), lang)

    app.checkbox(key="_cb_region_North").check()
    app.checkbox(key="_cb_channel_Retail").check()
    app.run()

    assert not app.exception
    assert len(app.metric) == 0
    assert [w.value for w in app.warning] == [t(lang, "warn_no_data")]


@pytest.mark.parametrize("lang", ["en", "pt"])
def test_app_with_no_row_left_after_cleaning(run_app, lang: str) -> None:
    app = run_app(_upload_frame(Date=["x", "y", "z"]), lang)

    assert not app.exception
    assert len(app.metric) == 0
    assert app.warning[0].value.startswith(t(lang, "quality_title"))
    assert app.warning[1].value == t(lang, "warn_no_data")


@pytest.mark.parametrize("lang", ["en", "pt"])
def test_csv_exports_name_the_missing_target(lang: str) -> None:
    import app as dashboard

    frame = clean(_upload_frame(Target=[1000, 0, 0]))
    no_target = t(lang, "no_target")

    filtered = dashboard._filtered_csv(frame, lang).decode("utf-8-sig")
    diagnostics = dashboard._diagnostics_csv(frame, lang).decode("utf-8-sig")
    summary = dashboard._kpi_summary_csv(compute_all(clean(_upload_frame(Target=[0, 0, 0]))), lang)

    assert f",{no_target},{no_target}," in filtered
    rows = list(csv.DictReader(io.StringIO(filtered)))
    assert [row["Target"] for row in rows] == ["1000", no_target, no_target]
    assert "Sales without Target" in diagnostics.splitlines()[0]
    assert f"Region,South,1200.0,{no_target},{no_target},{no_target},1200.0" in diagnostics
    text = summary.decode("utf-8-sig")
    for label in ["Total Target (R$)", "Target Achievement (%)", "Gap to Target (R$)"]:
        assert f"{label},{no_target}" in text
    assert "Sales without Target (R$),2700.0" in text
