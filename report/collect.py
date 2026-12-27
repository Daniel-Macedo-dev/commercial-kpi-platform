"""Reads what the weekly report shows from the published tables. The measures come from `pipeline.measures`."""

from decimal import Decimal

from pipeline.labels import label
from pipeline.measures import last_closed_month, measures, published_as_of
from report.data import CheckLine, DifferenceLine, RepLine, ReportData, SummaryLine

# The terms of the summary, in the order of the definitions, then the two values of the close: (name, kind of number).
SUMMARY = (
    ("gross_sales", "money"),
    ("discounts", "money"),
    ("discount_rate", "percent"),
    ("taxes", "money"),
    ("returns", "money"),
    ("net_sales", "money"),
    ("invoiced_amount", "money"),
    ("valid_invoices", "count"),
    ("target", "money"),
    ("achievement", "percent"),
    ("gap_to_target", "money"),
    ("net_sales_without_target", "money"),
    ("units", "count"),
    ("average_order_value", "money"),
    ("average_price_per_unit", "money"),
    ("win_rate", "percent"),
    ("crm_won_amount", "money"),
    ("crm_minus_erp", "money"),
    ("explained_difference", "money"),
    ("unexplained_difference", "money"),
    ("year_to_date", "money"),
    ("same_month_last_year", "money"),
    ("growth", "percent"),
    ("net_sales_at_close", "money"),
    ("change_after_close", "money"),
)
NEED_A_TARGET = ("target", "achievement", "gap_to_target")

ZERO = Decimal("0.00")


def read_report(connection) -> ReportData:
    """The report of the last published run, for its last closed month."""
    as_of = published_as_of(connection)
    if as_of is None:
        raise LookupError("No run is published yet: there is nothing to report.")
    month = last_closed_month(connection)
    return ReportData(
        as_of=as_of,
        month=month,
        summary=_summary(connection, month),
        reps=_reps(connection, month) if month else [],
        differences=_differences(connection, month) if month else [],
        checks=_checks(connection),
    )


def _summary(connection, month):
    figures = measures(connection, [month])[0] if month else {}
    return [
        SummaryLine(
            label("term", term, "pt"), figures.get(term), kind, "sem meta" if term in NEED_A_TARGET else "sem dado"
        )
        for term, kind in SUMMARY
    ]


def _reps(connection, month):
    described = {
        code: names
        for code, *names in connection.execute(
            "select sales_rep_code, name, region_pt, channel_pt from marts.dim_sales_rep"
        )
    }
    groups = measures(connection, [month], group_by=("sales_rep_code",))
    return [
        RepLine(
            group["sales_rep_code"],
            *described[group["sales_rep_code"]],
            net_sales_with_target=group["net_sales_with_target"] or ZERO,
            net_sales_without_target=group["net_sales_without_target"] or ZERO,
            target=group["target"],
            achievement=group["achievement"],
            gap_to_target=group["gap_to_target"],
        )
        for group in sorted(groups, key=lambda group: group["sales_rep_code"])
        # A group of deals or comparison rows alone is a rep with no sale, return or target.
        if group["gross_sales"] is not None or group["target"] is not None
    ]


def _differences(connection, month):
    rows = connection.execute(
        "select opportunity_id, invoice_number, sales_rep_code, reason_code, difference_amount "
        "from marts.fct_crm_erp_match where month_start = %s and reason_code <> 'MATCHED' "
        "order by opportunity_id, invoice_number, reason_code, match_key",
        [month],
    )
    return [
        DifferenceLine(deal, invoice, rep, label("reason", reason, "pt"), amount)
        for deal, invoice, rep, reason, amount in rows
    ]


def _checks(connection):
    rows = connection.execute(
        "select check_code, subject, severity, expected, found, status, detail from marts.fct_quality_check "
        'where is_latest_run order by check_code, subject collate "C"'
    )
    return [
        CheckLine(
            label("check", code, "pt"),
            subject,
            label("severity", severity, "pt"),
            expected,
            found,
            label("status", status, "pt"),
            detail,
            failed=status == "fail",
        )
        for code, subject, severity, expected, found, status, detail in rows
    ]
