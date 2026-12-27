"""The warehouse screen of the dashboard. It draws what ``src.warehouse_source`` reads and calculates nothing."""

from collections import Counter
from datetime import date

import pandas as pd
import streamlit as st

from pipeline.labels import label
from src import charts
from src import warehouse_source as source
from src.i18n import escape_markdown, format_money, format_number, format_percent, t

# Widget keys of the filters, by the name the measures give each one.
FILTER_KEYS = {
    "region_code": ("wh_region", "region"),
    "channel_code": ("wh_channel", "channel"),
    "sales_rep_code": ("wh_rep", "sales_rep"),
    "product_line_code": ("wh_product_line", "product_line"),
    "product_code": ("wh_product", "product"),
}
_MONTHS_KEY = "wh_months"
_DASH = "–"
_NOTICES = {source.NO_DATABASE: "wh_no_database", source.NO_MARTS: "wh_no_marts"}


def keep_filters() -> None:
    """Keep the selections when a filter gets a new identity (language) or is not drawn (other source)."""
    for key in (_MONTHS_KEY, *(key for key, _ in FILTER_KEYS.values())):
        if key in st.session_state:
            st.session_state[key] = st.session_state[key]


def render_unavailable(state: str, lang: str) -> None:
    st.warning(t(lang, _NOTICES[state]))


# ── Texts ─────────────────────────────────────────────────────────────────────

def _month(month: date, lang: str) -> str:
    return f"{month:%m/%Y}" if lang == "pt" else f"{month:%Y-%m}"


def _day(day: date, lang: str) -> str:
    return f"{day:%d/%m/%Y}" if lang == "pt" else day.isoformat()


def _money(value, missing: str, lang: str) -> str:
    return missing if value is None else format_money(value, lang)


def _percent(value, missing: str, lang: str) -> str:
    return missing if value is None else format_percent(value, lang)


def _plain_number(value, lang: str) -> str:
    """A count or an amount without currency, as the checks write them."""
    if value is None:
        return _DASH
    if value == int(value):
        return format_number(value, lang)
    return format_money(value, lang).replace("R$ ", "")


def _frame(rows: list[dict], columns: list[str], tints: dict | None):
    """The rows as a frame; ``tints`` gives each column one colour name of COLORS (or None) by row."""
    shown = frame = pd.DataFrame(rows, columns=columns)
    if tints:
        shown = frame.style
        for column, meanings in tints.items():
            styles = ["" if m is None else f"background-color: {charts.COLORS[m]}26" for m in meanings]
            shown = shown.apply(lambda _, styles=styles: styles, subset=[column])
    return shown


def _table(rows: list[dict], columns: list[str], right: list[str], tints: dict | None = None) -> None:
    """A table of texts already formatted."""
    st.dataframe(
        _frame(rows, columns, tints),
        width="stretch",
        hide_index=True,
        column_config={name: st.column_config.Column(alignment="right") for name in right},
    )


def _static_table(rows: list[dict], columns: list[str], tints: dict | None = None) -> None:
    """A static table wraps its texts, so that a phone shows every column."""
    st.table(_frame(rows, columns, tints), hide_index=True)


def _unbroken_minus(text: str) -> str:
    """A browser may wrap between "-" and "R$"; a word joiner keeps the sign with its amount."""
    return "-\u2060" + text[1:] if text.startswith("-R$") else text


def _unbroken_money(value, missing: str, lang: str) -> str:
    """Money for a static table: it never wraps after the sign or between the currency and the number."""
    return _unbroken_minus(_money(value, missing, lang).replace(" ", "\u00a0")) if value is not None else missing


# ── Sidebar ───────────────────────────────────────────────────────────────────

def _filters(overview: dict, lang: str) -> tuple[list[date], dict]:
    st.header(t(lang, "filters"))
    months = sorted(overview["months"], reverse=True)
    default = overview["last_closed_month"] or overview["as_of"].replace(day=1)
    st.session_state.setdefault(_MONTHS_KEY, [default])
    st.session_state[_MONTHS_KEY] = [m for m in st.session_state[_MONTHS_KEY] if m in months]
    selected = st.multiselect(
        t(lang, "month"),
        months,
        format_func=lambda month: _month(month, lang),
        key=_MONTHS_KEY,
        placeholder=t(lang, "choose_options"),
    )

    filters = {}
    for name, (key, text) in FILTER_KEYS.items():
        names = overview["options"][name]
        if key in st.session_state:
            st.session_state[key] = [code for code in st.session_state[key] if code in names]
        codes = st.multiselect(
            t(lang, text),
            list(names),
            format_func=lambda code, names=names: names[code][lang],
            key=key,
            placeholder=t(lang, "choose_options"),
        )
        if codes:
            filters[name] = codes
    return sorted(selected), filters


# ── Sections ──────────────────────────────────────────────────────────────────

def _status(overview: dict, months: list[date], lang: str) -> None:
    states = ", ".join(
        f"{_month(month, lang)} ({t(lang, 'wh_closed' if overview['months'][month] else 'wh_open')})"
        for month in months
    )
    as_of = _day(overview["as_of"], lang)
    st.markdown(t(lang, "wh_status", months=states or _DASH, as_of=as_of))
    if overview["failed_on"]:
        st.error(t(lang, "wh_run_failed", failed_on=_day(overview["failed_on"], lang), as_of=as_of))
    for severity, text, show in (("block", "wh_blocking_failures", st.error), ("warn", "wh_warnings", st.warning)):
        failed = Counter(row[1] for row in overview["checks"] if row[5] == "fail" and row[0] == severity)
        if failed:
            names = ", ".join(
                f"{label('check', code, lang)}: {format_number(count, lang)}" for code, count in failed.most_common(3)
            )
            show(escape_markdown(t(lang, text, n=format_number(failed.total(), lang), names=names)))


def _metric(column, name: str, value: str, lang: str, *, reason: str | None = None, **options) -> None:
    column.metric(label("term", name, lang), escape_markdown(_unbroken_minus(value)), border=True, **options)
    if reason:
        column.caption(reason)


def _figures(totals: dict, filters: dict, lang: str) -> None:
    no_data, no_target = t(lang, "wh_no_data"), t(lang, "no_target")
    of_product = "product_code" in filters
    reason = t(lang, "wh_not_with_product") if of_product else None

    def of_target(key: str, formatter) -> str:
        if of_product:
            return t(lang, "wh_not_apply")
        return formatter(totals[key], no_target, lang)

    achievement = totals["achievement"]
    delta, delta_color = None, "normal"
    if achievement is not None:
        points = format_percent(achievement - 1, lang)
        zero = points == format_percent(0, lang)
        sign = "+" if achievement > 1 and not zero else ""
        delta = f"{sign}{points} {t(lang, 'vs_goal')}"
        delta_color = "off" if zero else "normal"

    first = st.columns(4)
    _metric(first[0], "net_sales", _money(totals["net_sales"], no_data, lang), lang)
    _metric(first[1], "target", of_target("target", _money), lang, reason=reason)
    _metric(
        first[2], "achievement", of_target("achievement", _percent), lang,
        reason=reason, delta=delta, delta_color=delta_color,
    )
    _metric(first[3], "gap_to_target", of_target("gap_to_target", _money), lang, reason=reason)

    second = st.columns(4)
    _metric(
        second[0], "net_sales_without_target",
        t(lang, "wh_not_apply") if of_product else _money(totals["net_sales_without_target"], no_data, lang),
        lang, reason=reason, help=t(lang, "wh_help_without_target"),
    )
    year_to_date = _money(totals["year_to_date"], no_data, lang)
    _metric(second[1], "year_to_date", year_to_date, lang, help=t(lang, "wh_help_time"))
    _metric(second[2], "same_month_last_year", _money(totals["same_month_last_year"], no_data, lang), lang)
    _metric(second[3], "growth", _percent(totals["growth"], no_data, lang), lang)

    third = st.columns(4)
    _metric(third[0], "discount_rate", _percent(totals["discount_rate"], no_data, lang), lang)
    _metric(third[1], "returns", _money(totals["returns"], no_data, lang), lang)
    _metric(third[2], "average_order_value", _money(totals["average_order_value"], no_data, lang), lang)
    _metric(third[3], "average_price_per_unit", _money(totals["average_price_per_unit"], no_data, lang), lang)


def _results(results: dict, options: dict, filters: dict, lang: str) -> None:
    of_product = "product_code" in filters
    no_data, no_target = t(lang, "wh_no_data"), t(lang, "no_target")

    st.subheader(t(lang, "wh_by_month"))
    trend = [
        (_month(month, lang), row.get("net_sales"), row.get("target"))
        for month, row in results["trend"]
    ]
    st.plotly_chart(charts.net_sales_by_month(trend, lang, with_target=not of_product), width="stretch")
    if of_product:
        st.caption(t(lang, "wh_not_with_product"))

    st.subheader(t(lang, "wh_by_dimension"))
    dimensions = (
        ("region_code", "region", "region"),
        ("channel_code", "channel", "channel"),
        ("product_line_code", "wh_tab_line", "product_line"),
        ("sales_rep_code", "sales_rep", "sales_rep"),
    )
    # Short tab names: all four have to fit a phone.
    tabs = st.tabs([t(lang, tab) for _, tab, _ in dimensions])
    for tab, (name, _, heading) in zip(tabs, dimensions, strict=True):
        columns = [t(lang, heading)] + [
            label("term", term, lang)
            for term in ("net_sales", "target", "achievement", "gap_to_target", "net_sales_without_target")
        ]
        rows, tints = [], []
        for group in results["groups"][name]:
            achievement = group["achievement"]
            if of_product:
                of_target = [t(lang, "wh_not_apply")] * 4
            else:
                of_target = [
                    _money(group["target"], no_target, lang),
                    _percent(achievement, no_target, lang),
                    _money(group["gap_to_target"], no_target, lang),
                    _money(group["net_sales_without_target"], no_data, lang),
                ]
            code = group[name]
            shown = options[name].get(code, {}).get(lang, code)  # A code without a master record has no name.
            values = [shown, _money(group["net_sales"], no_data, lang), *of_target]
            rows.append(dict(zip(columns, values, strict=True)))
            tints.append(None if achievement is None else ("passed" if achievement >= 1 else "failed"))
        with tab:
            if not rows:
                st.info(no_data)
                continue
            _table(rows, columns, columns[1:], {columns[3]: tints})
            if of_product:
                st.caption(t(lang, "wh_not_with_product"))


def _crm(results: dict, filters: dict, lang: str) -> None:
    st.subheader(t(lang, "wh_crm"))
    totals = results["totals"]
    no_data = t(lang, "wh_no_data")
    reason = None
    if "product_code" in filters:
        reason = t(lang, "wh_not_with_product")
    elif "product_line_code" in filters:
        reason = t(lang, "wh_not_with_product_line")

    def figure(column, name: str, value: str) -> None:
        _metric(column, name, t(lang, "wh_not_apply") if reason else value, lang, reason=reason)

    first = st.columns(4)
    figure(first[0], "crm_won_amount", _money(totals["crm_won_amount"], no_data, lang))
    _metric(first[1], "invoiced_amount", _money(totals["invoiced_amount"], no_data, lang), lang)
    figure(first[2], "crm_minus_erp", _money(totals["crm_minus_erp"], no_data, lang))
    figure(first[3], "win_rate", _percent(totals["win_rate"], no_data, lang))
    second = st.columns(4)
    figure(second[0], "explained_difference", _money(totals["explained_difference"], no_data, lang))
    figure(second[1], "unexplained_difference", _money(totals["unexplained_difference"], no_data, lang))
    if reason:
        return

    st.markdown(f"**{t(lang, 'wh_by_reason')}**")
    if not results["reasons"]:
        st.info(t(lang, "wh_no_difference"))
        return
    columns = [t(lang, "wh_reason"), t(lang, "wh_amount"), t(lang, "wh_kind")]
    rows = [
        dict(zip(columns, [
            label("reason", code, lang),
            _unbroken_money(amount, no_data, lang),
            t(lang, "wh_explained" if explained else "wh_unexplained"),
        ], strict=True))
        for code, explained, amount in results["reasons"]
    ]
    kinds = ["passed" if explained else "warning" for _, explained, _ in results["reasons"]]
    _static_table(rows, columns, {columns[2]: kinds})

    st.markdown(f"**{t(lang, 'wh_rows')}**")
    # The amount comes before the long texts, so that a narrow screen shows it without scrolling.
    columns = [
        t(lang, "wh_deal"), t(lang, "wh_invoice"), t(lang, "wh_amount"), t(lang, "wh_reason"), t(lang, "month"),
    ]
    rows = [
        dict(zip(columns, [
            deal or _DASH,
            invoice or _DASH,
            format_money(amount, lang),
            label("reason", code, lang),
            _month(month, lang),
        ], strict=True))
        for month, deal, invoice, code, amount in results["rows"]
    ]
    _table(rows, columns, columns[2:3])


def _month_close(results: dict, months: list[date], filters: dict, lang: str) -> None:
    st.subheader(t(lang, "wh_month_close"))
    if filters:
        st.caption(t(lang, "wh_close_unfiltered"))
    columns = [t(lang, "month")] + [
        label("term", term, lang) for term in ("net_sales_at_close", "net_sales", "change_after_close")
    ]
    columns[2] = t(lang, "wh_net_sales_now")
    no_data, still_open = t(lang, "wh_no_data"), t(lang, "wh_open_month")
    rows = []
    for month in months:
        close = results["closes"].get(month)
        if close is None:
            values = [no_data] * 3
        else:
            is_closed, at_close, now, change = close
            values = [
                _unbroken_money(at_close, no_data, lang) if is_closed else still_open,
                _unbroken_money(now, no_data, lang),
                _unbroken_money(change, no_data, lang) if is_closed else still_open,
            ]
        rows.append(dict(zip(columns, [_month(month, lang), *values], strict=True)))
    _static_table(rows, columns)


def _checks(checks: list[tuple], lang: str) -> None:
    st.subheader(t(lang, "wh_checks"))
    if not checks:
        st.info(t(lang, "wh_no_checks"))
        return
    columns = [
        t(lang, name)
        for name in ("wh_severity", "wh_check", "wh_subject", "wh_expected", "wh_found", "wh_check_status")
    ]
    rows = [
        dict(zip(columns, [
            label("severity", severity, lang),
            label("check", code, lang),
            subject,
            _plain_number(expected, lang),
            _plain_number(found, lang),
            label("status", status, lang) if status != "fail"
            else t(lang, "wh_result_warning" if severity == "warn" else "wh_result_failure"),
        ], strict=True))
        for severity, code, subject, expected, found, status in checks
    ]
    statuses = ["passed" if row[5] != "fail" else "warning" if row[0] == "warn" else "failed" for row in checks]
    severities = ["warning" if row[5] == "fail" and row[0] == "warn" else None for row in checks]
    _table(rows, columns, columns[3:5], {columns[5]: statuses, columns[0]: severities})


def _read_again() -> None:
    """A new run published between two reads: start over, so that date and figures come from the same one."""
    source.load_overview.clear()
    st.rerun()


def render(lang: str) -> None:
    """Draw the warehouse screen. Raises ``source.Unavailable``, before anything is left on the screen."""
    try:
        overview = source.load_overview()
    except source.Republished:
        _read_again()
    sidebar = st.sidebar.empty()
    with sidebar.container():
        months, filters = _filters(overview, lang)
    results = None
    if months:
        key = tuple((name, tuple(sorted(codes))) for name, codes in filters.items())
        try:
            results = source.load_results(overview["run_id"], tuple(months), key)
        except source.Unavailable:
            sidebar.empty()
            raise
        except source.Republished:
            _read_again()

    _status(overview, months, lang)
    if results is None:
        st.info(t(lang, "wh_select_month"))
        return
    _figures(results["totals"], filters, lang)
    st.divider()
    _results(results, overview["options"], filters, lang)
    st.divider()
    _crm(results, filters, lang)
    st.divider()
    _month_close(results, months, filters, lang)
    st.divider()
    _checks(overview["checks"], lang)
