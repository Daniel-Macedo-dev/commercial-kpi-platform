"""Baseline guard: the sample KPIs and the dashboard start-up must not drift."""
import warnings
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from src.data_cleaning import clean
from src.data_loader import load_default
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


@pytest.mark.parametrize("lang", ["en", "pt"])
def test_app_starts_with_eight_metrics_and_no_pandas_deprecation(lang: str) -> None:
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        app = AppTest.from_file(str(APP_PATH), default_timeout=60).run()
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
