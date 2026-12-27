from decimal import Decimal

import pytest

from src.charts import _LABELS
from src.i18n import _T, SUPPORTED_LANGS, format_money, format_number, format_percent, t


def test_supported_langs_contains_en_and_pt() -> None:
    assert "en" in SUPPORTED_LANGS
    assert "pt" in SUPPORTED_LANGS


def test_english_key_returns_string() -> None:
    result = t("en", "page_title")
    assert isinstance(result, str)
    assert len(result) > 0


def test_portuguese_key_differs_from_english() -> None:
    assert t("pt", "page_title") != t("en", "page_title")


def test_missing_key_falls_back_to_key_name() -> None:
    result = t("en", "nonexistent_key_xyz")
    assert result == "nonexistent_key_xyz"


def test_missing_lang_falls_back_to_english() -> None:
    result = t("fr", "page_title")
    assert result == t("en", "page_title")


def test_kwargs_interpolated_rows_shown() -> None:
    result = t("en", "rows_shown", n=format_number(1234, "en"))
    assert "1,234" in result


def test_kwargs_interpolated_err_invalid() -> None:
    result = t("en", "err_invalid", msg="bad file")
    assert "bad file" in result


def test_pt_rows_shown_interpolation() -> None:
    result = t("pt", "rows_shown", n=500)
    assert "500" in result


@pytest.mark.parametrize("texts", [_T, _LABELS], ids=["ui", "chart_labels"])
def test_every_key_exists_in_both_languages(texts: dict) -> None:
    assert set(texts["en"]) == set(texts["pt"])


@pytest.mark.parametrize("lang,stem", [("en", "fiction"), ("pt", "fictíci")])
def test_subtitle_leaves_the_fictitious_note_to_the_status_line(lang: str, stem: str) -> None:
    assert stem not in t(lang, "subtitle").lower()
    assert t(lang, "subtitle").endswith(".")


# ── Number formats ────────────────────────────────────────────────────────────

@pytest.mark.parametrize("value,en,pt", [
    (Decimal("1234.56"), "R$ 1,234.56", "R$ 1.234,56"),
    (1234, "R$ 1,234.00", "R$ 1.234,00"),
    (-5.0, "-R$ 5.00", "-R$ 5,00"),
    (0, "R$ 0.00", "R$ 0,00"),
    (-0.001, "R$ 0.00", "R$ 0,00"),
    (999.995, "R$ 1,000.00", "R$ 1.000,00"),
    (1_234_567.891, "R$ 1,234,567.89", "R$ 1.234.567,89"),
])
def test_format_money(value: Decimal | int | float, en: str, pt: str) -> None:
    assert format_money(value, "en") == en
    assert format_money(value, "pt") == pt


def test_format_money_whole_reais_rounds_half_up() -> None:
    assert format_money(17_674_670.84, "pt", places=0) == "R$ 17.674.671"
    assert format_money(2.5, "en", places=0) == "R$ 3"


@pytest.mark.parametrize("value,en,pt", [
    (Decimal("0.975"), "97.5%", "97,5%"),
    (1, "100.0%", "100,0%"),
    (-0.025, "-2.5%", "-2,5%"),
    (0, "0.0%", "0,0%"),
    (-0.0001, "0.0%", "0,0%"),
    (999.995, "99,999.5%", "99.999,5%"),
    (1_500_000.5, "150,000,050.0%", "150.000.050,0%"),
])
def test_format_percent(value: Decimal | int | float, en: str, pt: str) -> None:
    assert format_percent(value, "en") == en
    assert format_percent(value, "pt") == pt


@pytest.mark.parametrize("value,en,pt", [
    (Decimal("20184"), "20,184", "20.184"),
    (7, "7", "7"),
    (-1500.0, "-1,500", "-1.500"),
    (0, "0", "0"),
    (-0.4, "0", "0"),
    (999.995, "1,000", "1.000"),
    (2_500_000, "2,500,000", "2.500.000"),
])
def test_format_number(value: Decimal | int | float, en: str, pt: str) -> None:
    assert format_number(value, "en") == en
    assert format_number(value, "pt") == pt
