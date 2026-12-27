"""Every shared name exists in both languages."""

import pytest

from pipeline import labels

CODES = {
    "term": (
        "gross_sales discounts discount_rate taxes returns net_sales invoiced_amount valid_invoices target "
        "net_sales_with_target achievement gap_to_target net_sales_without_target units average_order_value "
        "average_price_per_unit deals_won deals_lost win_rate crm_won_amount crm_minus_erp explained_difference "
        "unexplained_difference year_to_date same_month_last_year growth net_sales_at_close change_after_close "
        "closes_on"
    ),
    "reason": "MATCHED TIMING INVOICE_CANCELLED PARTIAL_INVOICE NOT_INVOICED NO_DEAL AMOUNT_DIFFERS",
    "check": (
        "FILE_REJECTED KEY_CONFLICT ROW_BALANCE UNIQUE_KEY ORPHAN_KEY NET_SALES_BALANCE COMPARISON_RESIDUAL "
        "MISSING_FILE FILE_REPLACED DUPLICATE_LINES EXTRA_COLUMN OLD_ENCODING QUARANTINED_ROWS "
        "RETURN_WITHOUT_INVOICE SHARED_TAX_ID NO_TAX_ID NO_TARGET INFERRED_CUSTOMER UNEXPLAINED_DIFFERENCE"
    ),
    "severity": "block warn",
    "status": "pass fail",
}
TABLES = {
    "term": labels.TERMS,
    "reason": labels.REASONS,
    "check": labels.CHECKS,
    "severity": labels.SEVERITIES,
    "status": labels.STATUSES,
}


@pytest.mark.parametrize("kind", CODES)
def test_every_code_has_a_short_name_in_both_languages(kind):
    assert set(TABLES[kind]) == set(CODES[kind].split())
    for code, names in TABLES[kind].items():
        assert set(names) == {"en", "pt"}
        for lang in ("en", "pt"):
            assert labels.label(kind, code, lang) == names[lang]
            assert 1 <= len(names[lang].split()) <= 8, (code, lang)


@pytest.mark.parametrize(
    ("kind", "code", "lang"),
    [("measure", "net_sales", "en"), ("term", "profit", "en"), ("term", "net_sales", "es")],
)
def test_an_unknown_kind_code_or_language_raises(kind, code, lang):
    with pytest.raises(KeyError):
        labels.label(kind, code, lang)
