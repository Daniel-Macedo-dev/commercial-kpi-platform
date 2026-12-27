import io

import pandas as pd
import streamlit as st

from src import charts, warehouse_source, warehouse_view
from src import display_map as dm
from src import kpi_calculator as kpi
from src.data_cleaning import clean_with_report
from src.data_loader import load_default, load_from_upload
from src.i18n import SUPPORTED_LANGS, escape_markdown, format_money, format_number, format_percent, t
from src.insights import (
    DEFAULT_HOUSE_MARK,
    build_dimension_diagnostics,
    generate_executive_summary,
)
from src.insights import generate as generate_insights

st.set_page_config(
    page_title="Commercial KPI Dashboard",
    page_icon="📊",
    layout="wide",
)

# Shown where a measure other than the target ones cannot be computed.
_NO_DATA = "—"

# ── Data loading ──────────────────────────────────────────────────────────────

@st.cache_data
def _load_default_cached() -> tuple[pd.DataFrame, dict[str, int]]:
    return clean_with_report(load_default())


def load_data(uploaded_file) -> tuple[pd.DataFrame, dict[str, int]]:
    if uploaded_file is not None:
        return clean_with_report(load_from_upload(uploaded_file))
    return _load_default_cached()


def render_data_quality(report: dict[str, int], lang: str) -> None:
    """Say how much of the file could not be read, if anything."""
    if not report:
        return
    messages = [t(lang, "quality_title")]
    cells = {col: count for col, count in report.items() if col != "Date"}
    if cells:
        columns = ", ".join(f"{col}: {format_number(count, lang)}" for col, count in cells.items())
        total = format_number(sum(cells.values()), lang)
        messages.append(t(lang, "quality_cells", n=total, columns=columns))
    if "Date" in report:
        messages.append(t(lang, "quality_dates", n=format_number(report["Date"], lang)))
    st.warning(" ".join(messages))


# ── Display copy ──────────────────────────────────────────────────────────────

def _make_display_df(df: pd.DataFrame, lang: str) -> pd.DataFrame:
    """Return a copy of df with categorical values translated for display.

    Calculations always use the raw df; charts and tables use this copy.
    """
    if lang != "pt":
        return df
    copy = df.copy()
    copy["Region"] = dm.translate_series(copy["Region"], "region", lang)
    copy["Channel"] = dm.translate_series(copy["Channel"], "channel", lang)
    copy["Product Line"] = dm.translate_series(copy["Product Line"], "product_line", lang)
    return copy


# ── Sidebar ───────────────────────────────────────────────────────────────────

def sidebar_lang() -> str:
    lang_labels = {"en": "English", "pt": "Português"}
    selected = st.sidebar.selectbox(
        "Language / Idioma",
        options=SUPPORTED_LANGS,
        format_func=lambda x: lang_labels.get(x, x),
        key="lang_selector",
    )
    st.sidebar.divider()
    return selected


def _checkbox_filter(
    label: str,
    display_options: list[str],
    raw_options: list[str],
    select_all_label: str,
    key: str,
) -> list[str]:
    """Sidebar multi-filter using expander + checkboxes.

    Returns raw (English) dataset values of the checked items.
    An empty list means no restriction — identical semantics to an
    unselected st.multiselect (apply_filters skips the dimension).
    Replaces st.multiselect to eliminate the hardcoded English 'Select all' label.
    """
    selected_raw: list[str] = []
    with st.sidebar.expander(label):
        all_sel = st.checkbox(select_all_label, key=f"_all_{key}")
        if not all_sel:
            for disp, raw in zip(display_options, raw_options, strict=False):
                safe = raw.replace(" ", "_")
                if st.checkbox(disp, key=f"_cb_{key}_{safe}"):
                    selected_raw.append(raw)
    # all_sel=True → empty list → apply_filters skips this dimension (shows all)
    return selected_raw


def sidebar_filters(df: pd.DataFrame, lang: str) -> dict:
    st.sidebar.header(t(lang, "filters"))

    date_min = df["Date"].min().date()
    date_max = df["Date"].max().date()

    # format controls the display inside the input box; the popup calendar is
    # Streamlit-native and may show English month/day names regardless of lang.
    date_fmt = "DD/MM/YYYY" if lang == "pt" else "YYYY/MM/DD"
    date_start = st.sidebar.date_input(
        t(lang, "start_date"),
        value=date_min,
        min_value=date_min,
        max_value=date_max,
        format=date_fmt,
    )
    date_end = st.sidebar.date_input(
        t(lang, "end_date"),
        value=date_max,
        min_value=date_min,
        max_value=date_max,
        format=date_fmt,
    )

    sel_all = t(lang, "select_all")

    raw_regions = sorted(df["Region"].unique())
    regions = _checkbox_filter(
        t(lang, "region"),
        dm.translate_options(raw_regions, "region", lang),
        raw_regions,
        sel_all,
        "region",
    )

    raw_channels = sorted(df["Channel"].unique())
    channels = _checkbox_filter(
        t(lang, "channel"),
        dm.translate_options(raw_channels, "channel", lang),
        raw_channels,
        sel_all,
        "channel",
    )

    raw_pls = sorted(df["Product Line"].unique())
    product_lines = _checkbox_filter(
        t(lang, "product_line"),
        dm.translate_options(raw_pls, "product_line", lang),
        raw_pls,
        sel_all,
        "product_line",
    )

    # Products: brand names kept in English across all modes
    raw_products = sorted(df["Product"].unique())
    products = _checkbox_filter(
        t(lang, "product"),
        raw_products,
        raw_products,
        sel_all,
        "product",
    )

    return {
        "date_start": date_start,
        "date_end": date_end,
        "regions": regions,
        "channels": channels,
        "product_lines": product_lines,
        "products": products,
    }


def apply_filters(df: pd.DataFrame, filters: dict) -> pd.DataFrame:
    mask = (
        (df["Date"] >= pd.Timestamp(filters["date_start"]))
        & (df["Date"] <= pd.Timestamp(filters["date_end"]))
    )
    if filters["regions"]:
        mask &= df["Region"].isin(filters["regions"])
    if filters["channels"]:
        mask &= df["Channel"].isin(filters["channels"])
    if filters["product_lines"]:
        mask &= df["Product Line"].isin(filters["product_lines"])
    if filters["products"]:
        mask &= df["Product"].isin(filters["products"])
    return df[mask]


# ── KPI cards ─────────────────────────────────────────────────────────────────

def _money_figure(value: float | None, lang: str, missing: str) -> str:
    return missing if value is None else escape_markdown(format_money(value, lang, places=0))


def _percent_figure(value: float | None, lang: str, missing: str) -> str:
    return missing if value is None else format_percent(value, lang)


def render_kpi_cards(df: pd.DataFrame, lang: str) -> None:
    k = kpi.compute_all(df)
    no_target = t(lang, "no_target")

    col1, col2, col3, col4 = st.columns(4)
    col1.metric(
        t(lang, "total_revenue"),
        _money_figure(k["total_revenue"], lang, _NO_DATA),
        help=t(lang, "help_revenue"),
        border=True,
    )
    col2.metric(
        t(lang, "total_target"),
        _money_figure(k["total_target"], lang, no_target),
        help=t(lang, "help_target"),
        border=True,
    )
    achievement = k["target_achievement"]
    delta, delta_color = None, "normal"
    if achievement is not None:
        points = format_percent(achievement - 1.0, lang)
        sign = "+" if achievement > 1.0 and points != format_percent(0, lang) else ""
        delta = f"{sign}{points} {t(lang, 'vs_goal')}"
        if points == format_percent(0, lang):
            delta_color = "off"
    col3.metric(
        t(lang, "target_achievement"),
        _percent_figure(achievement, lang, no_target),
        delta=delta,
        delta_color=delta_color,
        help=t(lang, "help_achievement"),
        border=True,
    )
    col4.metric(
        t(lang, "gap_to_target"),
        _money_figure(k["gap_to_target"], lang, no_target),
        help=t(lang, "help_gap"),
        border=True,
    )

    if round(k["sales_without_target"], 2):
        # Directly below achievement, which leaves these sales out.
        st.columns(4)[2].metric(
            t(lang, "sales_without_target"),
            _money_figure(k["sales_without_target"], lang, _NO_DATA),
            help=t(lang, "help_without_target"),
            border=True,
        )

    col5, col6, col7, col8 = st.columns(4)
    col5.metric(
        t(lang, "conversion_rate"),
        _percent_figure(k["conversion_rate"], lang, _NO_DATA),
        help=t(lang, "help_conversion"),
        border=True,
    )
    col6.metric(
        t(lang, "price_per_unit"),
        _money_figure(k["average_price_per_unit"], lang, _NO_DATA),
        help=t(lang, "help_price_per_unit"),
        border=True,
    )
    col7.metric(
        t(lang, "discount_rate"),
        _percent_figure(k["discount_rate"], lang, _NO_DATA),
        help=t(lang, "help_discount"),
        border=True,
    )
    col8.metric(
        t(lang, "units_sold"),
        format_number(k["total_units_sold"], lang),
        help=t(lang, "help_units"),
        border=True,
    )
    st.caption(t(lang, "not_in_file"))


# ── Executive summary ─────────────────────────────────────────────────────────

_STATUS_FN = {
    "good": st.success,
    "warning": st.warning,
    "bad": st.error,
    "neutral": st.info,
}


def render_executive_summary(df: pd.DataFrame, lang: str, house_mark: float) -> None:
    st.subheader(t(lang, "executive_summary"))
    # Always pass raw df — insights.py translates dimension names internally
    items = generate_executive_summary(df, lang=lang, house_mark=house_mark)
    if not items:
        st.info(t(lang, "no_summary"))
        return
    for item in items:
        render_fn = _STATUS_FN.get(item["status"], st.info)
        render_fn(f"**{item['label']}:** {item['text']}")


# ── Charts ────────────────────────────────────────────────────────────────────

def render_charts(display_df: pd.DataFrame, lang: str) -> None:
    """Render all Plotly charts. Receives a display df with translated values."""
    st.subheader(t(lang, "revenue_trends"))
    col1, col2 = st.columns(2)
    col1.plotly_chart(charts.monthly_revenue_trend(display_df, lang), width="stretch")
    col2.plotly_chart(charts.monthly_target_vs_revenue(display_df, lang), width="stretch")

    st.subheader(t(lang, "revenue_breakdown"))
    col3, col4 = st.columns(2)
    col3.plotly_chart(charts.revenue_by_region(display_df, lang), width="stretch")
    col4.plotly_chart(charts.revenue_by_channel(display_df, lang), width="stretch")

    st.plotly_chart(charts.revenue_vs_achievement_by_region(display_df, lang), width="stretch")

    col5, col6 = st.columns(2)
    col5.plotly_chart(charts.revenue_by_product_line(display_df, lang), width="stretch")
    col6.plotly_chart(charts.top_products(display_df, lang=lang), width="stretch")

    st.subheader(t(lang, "sales_efficiency"))
    st.plotly_chart(charts.conversion_rate_by_channel(display_df, lang), width="stretch")


# ── Performance diagnostics ───────────────────────────────────────────────────

_DIM_CATEGORY = {"Region": "region", "Channel": "channel", "Product Line": "product_line"}


def _fill_missing(frame: pd.DataFrame, columns: list[str], text: str) -> None:
    """Write *text* in the missing cells of *columns*, so that no grid or file shows "None"."""
    for col in columns:
        if col in frame.columns and frame[col].isna().any():
            frame[col] = frame[col].astype(object).where(frame[col].notna(), text)


def _cell(formatter):
    """A table formatter that leaves the texts already written in missing cells."""
    return lambda v: v if isinstance(v, str) else formatter(v)


def _table_formats(lang: str, money: list[str], percent: list[str], counts: list[str]) -> dict:
    formats = {col: _cell(lambda v: format_money(v, lang, places=0)) for col in money}
    formats |= {col: _cell(lambda v: format_percent(v, lang)) for col in percent}
    formats |= {col: _cell(lambda v: format_number(v, lang)) for col in counts}
    return formats


def _column_config(columns: pd.Index, lang: str, right_aligned: list[str]) -> dict:
    """Header labels and alignment of a table.

    ``st.dataframe`` ignores the header labels of a Styler, so they are set here. A column
    listed in *right_aligned* stays so even when one of its cells holds a text.
    """
    headers = dm.col_headers(lang)
    return {
        col: st.column_config.Column(headers.get(col, col), alignment="right" if col in right_aligned else None)
        for col in columns
    }


def _achievement_color(series: pd.Series) -> list[str]:
    """Return per-cell background-color CSS for Achievement % (a ratio)."""
    result = []
    for v in series:
        if isinstance(v, str):
            result.append("")  # no target, no tint
            continue
        if v >= 1.0:
            meaning = "passed"
        elif v >= 0.9:
            meaning = "warning"  # within 10 pp of target
        else:
            meaning = "failed"
        result.append(f"background-color: {charts.COLORS[meaning]}26")
    return result


def render_diagnostics(df: pd.DataFrame, lang: str) -> None:
    st.subheader(t(lang, "diagnostics"))
    st.caption(t(lang, "diagnostics_caption"))
    # Aggregate on raw df to keep calculations correct
    diagnostics = build_dimension_diagnostics(df)
    if not diagnostics:
        return

    tab_labels = [
        t(lang, "tab_region"),
        t(lang, "tab_channel"),
        t(lang, "tab_product_line"),
    ]
    tabs = st.tabs(tab_labels)

    for tab, (dim, diag_df) in zip(tabs, diagnostics.items(), strict=False):
        with tab:
            display = diag_df.copy()
            if not display["Sales without Target"].round(2).any():
                display = display.drop(columns="Sales without Target")
            _fill_missing(display, ["Target", "Achievement %", "Gap to Target"], t(lang, "no_target"))

            # Translate dimension values for display
            cat = _DIM_CATEGORY.get(dim, "")
            if cat:
                display[dim] = dm.translate_series(display[dim], cat, lang)

            money = [c for c in ["Revenue", "Target", "Gap to Target", "Sales without Target"] if c in display]
            percent = ["Achievement %"]
            formats = _table_formats(lang, money=money, percent=percent, counts=[])
            styler = display.style.format(formats).apply(_achievement_color, subset=percent)

            st.dataframe(
                styler,
                width="stretch",
                hide_index=True,
                column_config=_column_config(display.columns, lang, right_aligned=money + percent),
            )


# ── Insights ──────────────────────────────────────────────────────────────────

def render_insights(df: pd.DataFrame, lang: str, house_mark: float) -> None:
    st.subheader(t(lang, "insights"))
    for insight in generate_insights(df, lang=lang, house_mark=house_mark):
        st.info(insight)


# ── Data table ────────────────────────────────────────────────────────────────

_DISPLAY_COLS = [
    "Date", "Region", "Channel", "Product Line", "Product",
    "Sales Representative", "Revenue", "Target", "Target Achievement",
    "Gap to Target", "Opportunities", "Conversions", "Conversion Rate",
    "Units Sold", "Average Price per Unit", "Discount",
]
_PCT_COLS = ["Target Achievement", "Conversion Rate", "Discount"]
_CURRENCY_COLS = ["Revenue", "Target", "Gap to Target", "Average Price per Unit"]
_COUNT_COLS = ["Opportunities", "Conversions", "Units Sold"]
_TARGET_COLS = ["Target", "Target Achievement", "Gap to Target"]


def _build_display_df(df: pd.DataFrame, lang: str) -> pd.DataFrame:
    cols = [c for c in _DISPLAY_COLS if c in df.columns]
    display = df[cols].sort_values("Date", ascending=False).copy()
    display["Target"] = display["Target"].where(display["Target"] > 0)
    _fill_missing(display, _TARGET_COLS, t(lang, "no_target"))
    _fill_missing(display, ["Conversion Rate", "Average Price per Unit"], _NO_DATA)
    return display.reset_index(drop=True)


def _get_styler(display_df: pd.DataFrame, lang: str):
    fmt = _table_formats(lang, money=_CURRENCY_COLS, percent=_PCT_COLS, counts=_COUNT_COLS)
    fmt["Date"] = lambda x: x.strftime("%d/%m/%Y") if hasattr(x, "strftime") else str(x)
    return display_df.style.format(fmt)


def render_data_table(df: pd.DataFrame, lang: str) -> None:
    st.subheader(t(lang, "filtered_data"))
    display_df = _build_display_df(df, lang)

    # Translate categorical values in the display copy
    for col, cat in [("Region", "region"), ("Channel", "channel"), ("Product Line", "product_line")]:
        if col in display_df.columns:
            display_df[col] = dm.translate_series(display_df[col], cat, lang)

    st.dataframe(
        _get_styler(display_df, lang),
        width="stretch",
        hide_index=True,
        column_config=_column_config(display_df.columns, lang, right_aligned=_CURRENCY_COLS + _PCT_COLS),
    )
    st.caption(t(lang, "rows_shown", n=format_number(len(df), lang)))


# ── Exports ───────────────────────────────────────────────────────────────────

def _csv_bytes(frame: pd.DataFrame) -> bytes:
    return frame.to_csv(index=False).encode("utf-8-sig")


def _filtered_csv(df: pd.DataFrame, lang: str) -> bytes:
    copy = df.copy()
    # As objects, the targets that stay keep their own number format.
    copy["Target"] = copy["Target"].astype(object).where(copy["Target"] > 0)
    _fill_missing(copy, _TARGET_COLS, t(lang, "no_target"))
    return _csv_bytes(copy)


def _kpi_summary_csv(k: dict, lang: str) -> bytes:
    no_target = t(lang, "no_target")

    def number(key: str, scale: int = 1, missing: str = "") -> float | str:
        return missing if k[key] is None else round(k[key] * scale, 2)

    rows = [
        ("Total Revenue (R$)", number("total_revenue")),
        ("Total Target (R$)", number("total_target", missing=no_target)),
        ("Target Achievement (%)", number("target_achievement", scale=100, missing=no_target)),
        ("Gap to Target (R$)", number("gap_to_target", missing=no_target)),
        ("Sales without Target (R$)", number("sales_without_target")),
        ("Total Opportunities", k["total_opportunities"]),
        ("Total Conversions", k["total_conversions"]),
        ("Conversion Rate (%)", number("conversion_rate", scale=100)),
        ("Total Units Sold", k["total_units_sold"]),
        ("Average Price per Unit (R$)", number("average_price_per_unit")),
        ("Discount Rate (%)", number("discount_rate", scale=100)),
        ("Best Region", k["best_region"]),
        ("Best Product Line", k["best_product_line"]),
        ("Best Channel", k["best_channel"]),
    ]
    return _csv_bytes(pd.DataFrame(rows, columns=["Metric", "Value"], dtype=object))


def _diagnostics_csv(df: pd.DataFrame, lang: str) -> bytes:
    diagnostics = build_dimension_diagnostics(df)
    frames = []
    for dim, diag_df in diagnostics.items():
        copy = diag_df.copy()
        copy.insert(0, "Dimension", dim)
        copy = copy.rename(columns={dim: "Category"})
        copy["Achievement %"] = (copy["Achievement %"] * 100).round(2)
        for col in ["Revenue", "Target", "Gap to Target", "Sales without Target"]:
            copy[col] = copy[col].round(2)
        _fill_missing(copy, ["Target", "Achievement %", "Gap to Target"], t(lang, "no_target"))
        frames.append(copy)
    return _csv_bytes(pd.concat(frames, ignore_index=True))


def render_exports(filtered: pd.DataFrame, lang: str) -> None:
    st.subheader(t(lang, "export"))
    k = kpi.compute_all(filtered)

    col1, col2, col3 = st.columns(3)
    col1.download_button(
        label=t(lang, "btn_filtered"),
        data=_filtered_csv(filtered, lang),
        file_name="kpi_filtered_data.csv",
        mime="text/csv",
        help=t(lang, "help_btn_filtered"),
    )
    col2.download_button(
        label=t(lang, "btn_kpi"),
        data=_kpi_summary_csv(k, lang),
        file_name="kpi_summary.csv",
        mime="text/csv",
        help=t(lang, "help_btn_kpi"),
    )
    col3.download_button(
        label=t(lang, "btn_diagnostics"),
        data=_diagnostics_csv(filtered, lang),
        file_name="kpi_diagnostics.csv",
        mime="text/csv",
        help=t(lang, "help_btn_diagnostics"),
    )


# ── Main ──────────────────────────────────────────────────────────────────────

_SOURCES = ["warehouse", "upload"]
_UPLOAD_KEY = "excel_upload"
# The name and bytes of the uploaded file: they outlive the uploader, which is not drawn with the other source.
_KEPT_UPLOAD = "kept_upload"


def _keep_upload() -> None:
    """Runs only when the user picks or removes a file in the uploader."""
    uploaded = st.session_state.get(_UPLOAD_KEY)
    if uploaded is None:
        _forget_upload()
    else:
        st.session_state[_KEPT_UPLOAD] = (uploaded.name, uploaded.getvalue())


def _forget_upload() -> None:
    st.session_state.pop(_KEPT_UPLOAD, None)


def _sidebar_upload(lang: str) -> io.BytesIO | None:
    widget = st.sidebar.file_uploader(t(lang, "upload_label"), type=["xlsx"], key=_UPLOAD_KEY, on_change=_keep_upload)
    kept = st.session_state.get(_KEPT_UPLOAD)
    if kept is None:
        st.sidebar.info(t(lang, "using_sample"))
        return None
    name, content = kept
    if widget is None:
        # The uploader came back empty, so it has no button of its own to remove the file.
        st.sidebar.success(t(lang, "kept_file", name=escape_markdown(name)))
        st.sidebar.button(t(lang, "remove_file"), key="remove_upload", on_click=_forget_upload)
    uploaded = io.BytesIO(content)
    uploaded.name = name
    return uploaded


def main() -> None:
    lang = sidebar_lang()
    warehouse_view.keep_filters()

    st.title(t(lang, "page_title"))
    st.markdown(t(lang, "subtitle"))

    st.sidebar.title(t(lang, "data_source"))
    # The option texts change with the language, and the browser holds the choice as its text: setting it again from
    # here sends the choice back under the new text.
    if "source_selector" in st.session_state:
        st.session_state["source_selector"] = st.session_state["source_selector"]
    source = st.sidebar.radio(
        t(lang, "data_source"),
        _SOURCES,
        format_func=lambda name: t(lang, f"source_{name}"),
        key="source_selector",
        label_visibility="collapsed",
    )
    if source == "upload":
        render_upload_screen(lang)
        return
    try:
        warehouse_view.render(lang)
    except warehouse_source.Unavailable as unavailable:
        warehouse_view.render_unavailable(unavailable.state, lang)
        render_upload_screen(lang, sample_only=True)


def render_upload_screen(lang: str, *, sample_only: bool = False) -> None:
    """The dashboard of the Excel file; with ``sample_only``, of the built-in example, without the uploader."""
    if sample_only:
        uploaded = None
        st.sidebar.info(t(lang, "sample_only"))
    else:
        uploaded = _sidebar_upload(lang)
    if uploaded is None:
        # In the main area: the sidebar, which also says it, is closed on a phone.
        st.caption(t(lang, "sample_note"))

    try:
        df, quality = load_data(uploaded)
    except FileNotFoundError:
        st.error(t(lang, "err_not_found"))
        st.stop()
    except ValueError as exc:
        st.error(t(lang, "err_invalid", msg=str(exc)))
        st.info(t(lang, "err_columns"))
        st.stop()

    render_data_quality(quality, lang)
    if df.empty:
        st.warning(t(lang, "warn_no_data"))
        st.stop()

    filters = sidebar_filters(df, lang)
    house_mark = st.sidebar.number_input(
        t(lang, "house_mark"),
        min_value=0,
        max_value=100,
        value=round(DEFAULT_HOUSE_MARK * 100),
        step=1,
        key="house_mark",
        help=t(lang, "help_house_mark"),
    ) / 100

    if filters["date_start"] > filters["date_end"]:
        st.warning(t(lang, "warn_date_range"))
        st.stop()

    filtered = apply_filters(df, filters)

    if filtered.empty:
        st.warning(t(lang, "warn_no_data"))
        st.stop()

    # Display copy: translated categorical values for charts and tables.
    # All calculations (KPI cards, exports, insights) use the raw filtered df.
    display_filtered = _make_display_df(filtered, lang)

    render_kpi_cards(filtered, lang)
    st.divider()
    render_executive_summary(filtered, lang, house_mark)
    st.divider()
    render_charts(display_filtered, lang)
    st.divider()
    render_diagnostics(filtered, lang)
    st.divider()
    render_insights(filtered, lang, house_mark)
    st.divider()
    render_exports(filtered, lang)
    st.divider()
    render_data_table(filtered, lang)


if __name__ == "__main__":
    main()
