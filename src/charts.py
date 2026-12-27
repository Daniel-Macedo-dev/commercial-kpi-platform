import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

from pipeline.labels import label
from src.i18n import format_money, format_percent
from src.kpi_calculator import summarize_by

# One colour per meaning, used by every chart and table tint.
COLORS = {
    "net_sales": "#2563EB",  # also the main action
    "target": "#64748B",  # also last year
    "passed": "#0F766E",  # also explained
    "warning": "#B45309",  # also unexplained
    "failed": "#B91C1C",  # also below target
}
# Shades of the net sales blue, for the parts of one total.
BLUE_SHADES = ["#1E3A8A", "#1D4ED8", COLORS["net_sales"], "#60A5FA", "#93C5FD"]

_SEPARATORS = {"en": ".,", "pt": ",."}

# ── Chart label translations ──────────────────────────────────────────────────

_LABELS: dict[str, dict[str, str]] = {
    "en": {
        "revenue": "Revenue",
        "revenue_with_target": "Sales with target",
        "without_target": "Sales without target",
        "target": "Target",
        "month": "Month",
        "amount_axis": "Amount (R$)",
        "revenue_axis": "Revenue (R$)",
        "conversion_rate": "Conversion Rate",
        "channel": "Channel",
        "achievement_pct": "Achievement %",
        "share": "Share",
        "no_data": "no data",
        "no_target": "no target",
        "no_target_list": "No target: {names}",
        "reference_100": "100% target",
        "title_monthly_trend": "Monthly Revenue Trend",
        "title_monthly_vs": "Monthly Revenue vs Target",
        "title_by_region": "Revenue by Region",
        "title_by_channel": "Revenue by Channel",
        "title_by_pl": "Revenue by Product Line",
        "title_top_n": "Top {n} Products by Revenue",
        "title_conversion": "Conversion Rate by Channel",
        "title_revenue_vs_achievement": "Revenue and Achievement by Region",
    },
    "pt": {
        "revenue": "Receita",
        "revenue_with_target": "Vendas com meta",
        "without_target": "Vendas sem meta",
        "target": "Meta",
        "month": "Mês",
        "amount_axis": "Valor (R$)",
        "revenue_axis": "Receita (R$)",
        "conversion_rate": "Taxa de Conversão",
        "channel": "Canal",
        "achievement_pct": "Atingimento %",
        "share": "Participação",
        "no_data": "sem dados",
        "no_target": "sem meta",
        "no_target_list": "Sem meta: {names}",
        "reference_100": "Meta 100%",
        "title_monthly_trend": "Tendência Mensal de Receita",
        "title_monthly_vs": "Receita vs Meta Mensal",
        "title_by_region": "Receita por Região",
        "title_by_channel": "Receita por Canal",
        "title_by_pl": "Receita por Linha de Produto",
        "title_top_n": "Top {n} Produtos por Receita",
        "title_conversion": "Taxa de Conversão por Canal",
        "title_revenue_vs_achievement": "Receita e Atingimento por Região",
    },
}


def _lbl(lang: str, key: str, **kw: object) -> str:
    d = _LABELS.get(lang, _LABELS["en"])
    text = d.get(key, _LABELS["en"].get(key, key))
    return text.format(**kw) if kw else text


# ── Shared pieces ─────────────────────────────────────────────────────────────

def _money_texts(values: pd.Series, lang: str) -> list[str]:
    """Hover texts for money values; empty where there is no value."""
    return ["" if pd.isna(v) else format_money(v, lang, places=0) for v in values]


def _month_labels(months: pd.Series, lang: str) -> list[str]:
    """Axis labels for month keys such as "2025-01", written "01/2025" in Portuguese."""
    if lang == "pt":
        return [f"{month[5:7]}/{month[:4]}" for month in months]
    return list(months)


def _month_axis(fig: go.Figure, labels: list[str]) -> None:
    """A category axis, so Plotly does not turn the months into English date names."""
    fig.update_xaxes(type="category", categoryorder="array", categoryarray=labels, tickangle=-45)


def _finish(fig: go.Figure, lang: str) -> go.Figure:
    """Layout shared by every chart: number separators and room for titles and labels."""
    fig.update_layout(
        separators=_SEPARATORS.get(lang, _SEPARATORS["en"]),
        title_font_size=14,
        margin=dict(l=10, r=10),
    )
    fig.update_xaxes(automargin=True)
    fig.update_yaxes(automargin=True)
    return fig


def _revenue_bars(data: pd.DataFrame, category: str, lang: str, *, horizontal: bool = False) -> go.Figure:
    """Revenue by category, in one colour."""
    label_ref = "%{y}" if horizontal else "%{x}"
    fig = go.Figure(go.Bar(
        x=data["Revenue"] if horizontal else data[category],
        y=data[category] if horizontal else data["Revenue"],
        orientation="h" if horizontal else "v",
        marker_color=COLORS["net_sales"],
        customdata=_money_texts(data["Revenue"], lang),
        hovertemplate=f"<b>{label_ref}</b><br>{_lbl(lang, 'revenue')}: %{{customdata}}<extra></extra>",
    ))
    money_axis = dict(title=_lbl(lang, "revenue_axis"), tickformat=",.0f")
    if horizontal:
        fig.update_layout(xaxis=money_axis)
    else:
        fig.update_layout(yaxis=money_axis)
    return fig


# ── Chart builders ────────────────────────────────────────────────────────────

def monthly_revenue_trend(df: pd.DataFrame, lang: str = "en") -> go.Figure:
    monthly = df.groupby("Month")["Revenue"].sum().reset_index().sort_values("Month")
    rev = _lbl(lang, "revenue")
    months = _month_labels(monthly["Month"], lang)
    fig = go.Figure(go.Scatter(
        x=months, y=monthly["Revenue"],
        mode="lines+markers",
        line_color=COLORS["net_sales"],
        marker_color=COLORS["net_sales"],
        customdata=_money_texts(monthly["Revenue"], lang),
        hovertemplate=f"<b>%{{x}}</b><br>{rev}: %{{customdata}}<extra></extra>",
    ))
    fig.update_layout(
        title=_lbl(lang, "title_monthly_trend"),
        xaxis_title=_lbl(lang, "month"),
        yaxis=dict(title=_lbl(lang, "revenue_axis"), tickformat=",.0f"),
        hovermode="x unified",
    )
    _month_axis(fig, months)
    return _finish(fig, lang)


def monthly_target_vs_revenue(df: pd.DataFrame, lang: str = "en") -> go.Figure:
    monthly = summarize_by(df, "Month").sort_values("Month")
    has_untargeted = bool((monthly["Sales without Target"].round(2) != 0).any())
    untargeted = monthly["Sales without Target"].where(monthly["Sales without Target"].round(2) != 0)

    series = [
        (
            _lbl(lang, "revenue_with_target" if has_untargeted else "revenue"),
            monthly["Revenue with Target"].where(monthly["Target"].notna()),
            COLORS["net_sales"],
        ),
        (_lbl(lang, "target"), monthly["Target"], COLORS["target"]),
    ]
    if has_untargeted:
        series.append((_lbl(lang, "without_target"), untargeted, COLORS["warning"]))

    months = _month_labels(monthly["Month"], lang)
    fig = go.Figure()
    for name, values, color in series:
        fig.add_bar(
            x=months, y=values,
            name=name,
            marker_color=color,
            customdata=_money_texts(values, lang),
            hovertemplate=f"<b>%{{x}}</b><br>{name}: %{{customdata}}<extra></extra>",
        )

    for month, target, amount in zip(months, monthly["Target"], untargeted.fillna(0), strict=True):
        if pd.isna(target):
            # Written above whatever bar the month has, so the two never overlap.
            fig.add_annotation(
                x=month, y=max(float(amount), 0.0),
                text=_lbl(lang, "no_target"),
                textangle=-90, yanchor="bottom", showarrow=False, font_size=10,
            )

    fig.update_layout(
        title=_lbl(lang, "title_monthly_vs"),
        barmode="group",
        xaxis_title=_lbl(lang, "month"),
        yaxis=dict(title=_lbl(lang, "amount_axis"), tickformat=",.0f", rangemode="tozero"),
        legend=dict(orientation="h", x=0, xanchor="left", y=-0.4, yanchor="top"),
    )
    _month_axis(fig, months)
    return _finish(fig, lang)


def net_sales_by_month(rows: list[tuple], lang: str = "en", *, with_target: bool = True) -> go.Figure:
    """Net sales and target by month of the warehouse; ``rows`` are (month label, net sales, target)."""
    months = [month for month, _, _ in rows]
    series = [("net_sales", [net for _, net, _ in rows])]
    if with_target:
        series.append(("target", [target for _, _, target in rows]))

    fig = go.Figure()
    for code, values in series:
        name = label("term", code, lang)
        fig.add_bar(
            x=months,
            y=[None if value is None else float(value) for value in values],
            name=name,
            marker_color=COLORS[code],
            customdata=["" if value is None else format_money(value, lang) for value in values],
            hovertemplate=f"<b>%{{x}}</b><br>{name}: %{{customdata}}<extra></extra>",
        )
    for month, net, target in rows:
        if net is None and target is None:
            missing = "no_data"
        elif with_target and target is None:
            missing = "no_target"
        else:
            continue
        fig.add_annotation(
            x=month, y=max(float(net or 0), 0.0),
            text=_lbl(lang, missing),
            textangle=-90, yanchor="bottom", showarrow=False, font_size=10,
        )
    fig.update_layout(
        barmode="group",
        xaxis_title=_lbl(lang, "month"),
        yaxis=dict(title=_lbl(lang, "amount_axis"), tickformat=",.0f"),
        legend=dict(orientation="h", x=0, xanchor="left", y=1.02, yanchor="bottom"),
    )
    _month_axis(fig, months)
    # Plotly picks the angle, so the 13 labels stay apart on a phone.
    fig.update_xaxes(tickangle=None)
    return _finish(fig, lang)


def revenue_by_region(df: pd.DataFrame, lang: str = "en") -> go.Figure:
    by_region = (
        df.groupby("Region")["Revenue"].sum()
        .reset_index()
        .sort_values("Revenue", ascending=False)
    )
    fig = _revenue_bars(by_region, "Region", lang)
    fig.update_layout(title=_lbl(lang, "title_by_region"))
    return _finish(fig, lang)


def revenue_by_channel(df: pd.DataFrame, lang: str = "en") -> go.Figure:
    by_channel = (
        df.groupby("Channel")["Revenue"].sum()
        .reset_index()
        .sort_values("Revenue", ascending=False)
    )
    by_channel = by_channel[by_channel["Revenue"] > 0]
    total = by_channel["Revenue"].sum()
    shares = [format_percent(v / total, lang) for v in by_channel["Revenue"]]
    colors = [BLUE_SHADES[i % len(BLUE_SHADES)] for i in range(len(by_channel))]
    rev = _lbl(lang, "revenue")

    fig = go.Figure(go.Pie(
        labels=by_channel["Channel"],
        values=by_channel["Revenue"],
        sort=False,
        marker=dict(colors=colors, line=dict(color="#FFFFFF", width=1)),
        text=shares,
        texttemplate="%{label}<br>%{text}",
        textposition="inside",
        insidetextorientation="horizontal",
        customdata=_money_texts(by_channel["Revenue"], lang),
        hovertemplate=(
            f"<b>%{{label}}</b><br>{rev}: %{{customdata}}<br>{_lbl(lang, 'share')}: %{{text}}<extra></extra>"
        ),
    ))
    fig.update_layout(
        title=_lbl(lang, "title_by_channel"),
        legend=dict(orientation="h", x=0, xanchor="left", y=-0.05, yanchor="top"),
    )
    return _finish(fig, lang)


def revenue_by_product_line(df: pd.DataFrame, lang: str = "en") -> go.Figure:
    by_pl = (
        df.groupby("Product Line")["Revenue"].sum()
        .reset_index()
        .sort_values("Revenue", ascending=True)
    )
    fig = _revenue_bars(by_pl, "Product Line", lang, horizontal=True)
    fig.update_layout(title=_lbl(lang, "title_by_pl"))
    return _finish(fig, lang)


def top_products(df: pd.DataFrame, n: int = 10, lang: str = "en") -> go.Figure:
    by_product = (
        df.groupby("Product")["Revenue"].sum()
        .nlargest(n)
        .reset_index()
        .sort_values("Revenue", ascending=True)
    )
    fig = _revenue_bars(by_product, "Product", lang, horizontal=True)
    fig.update_layout(title=_lbl(lang, "title_top_n", n=n))
    return _finish(fig, lang)


def revenue_vs_achievement_by_region(df: pd.DataFrame, lang: str = "en") -> go.Figure:
    by_region = summarize_by(df, "Region")
    targeted = by_region.dropna(subset=["Achievement %"]).sort_values("Revenue")
    untargeted = [str(name) for name in by_region.loc[by_region["Achievement %"].isna(), "Region"]]

    rev = _lbl(lang, "revenue")
    ach = _lbl(lang, "achievement_pct")
    percents = [format_percent(v, lang) for v in targeted["Achievement %"]]

    fig = go.Figure(go.Scatter(
        x=targeted["Revenue"],
        y=targeted["Achievement %"],
        mode="markers+text",
        text=[f"{name}<br>{pct}" for name, pct in zip(targeted["Region"], percents, strict=True)],
        # Neighbours along the x axis alternate sides, so their labels collide less.
        textposition=["top center" if i % 2 == 0 else "bottom center" for i in range(len(targeted))],
        cliponaxis=False,
        marker=dict(
            size=14,
            color=[COLORS["passed"] if v >= 1.0 else COLORS["failed"] for v in targeted["Achievement %"]],
        ),
        customdata=[
            [money, pct, str(name)]
            for money, pct, name in zip(
                _money_texts(targeted["Revenue"], lang), percents, targeted["Region"], strict=True
            )
        ],
        hovertemplate=(
            f"<b>%{{customdata[2]}}</b><br>{rev}: %{{customdata[0]}}<br>{ach}: %{{customdata[1]}}<extra></extra>"
        ),
    ))
    fig.add_hline(
        y=1.0,
        line_dash="dash",
        line_color=COLORS["target"],
        annotation_text=_lbl(lang, "reference_100"),
        annotation_position="top right",
    )

    if untargeted:
        lines = [", ".join(untargeted[i:i + 3]) for i in range(0, len(untargeted), 3)]
        fig.add_annotation(
            xref="paper", yref="paper", x=0, y=0,
            xanchor="left", yanchor="bottom", align="left", showarrow=False,
            text=_lbl(lang, "no_target_list", names="<br>".join(lines)),
        )

    # Padding keeps the point labels inside a narrow chart.
    if not targeted.empty:
        low_x, high_x = targeted["Revenue"].min(), targeted["Revenue"].max()
        pad_x = (high_x - low_x) * 0.25 or abs(high_x) * 0.25 or 1.0
        fig.update_xaxes(range=[low_x - pad_x, high_x + pad_x])
    low_y = min([1.0, *targeted["Achievement %"]])
    high_y = max([1.0, *targeted["Achievement %"]])
    pad_y = max((high_y - low_y) * 0.3, 0.05)
    fig.update_yaxes(range=[low_y - pad_y, high_y + pad_y])

    fig.update_layout(
        title=_lbl(lang, "title_revenue_vs_achievement"),
        showlegend=False,
        xaxis=dict(title=_lbl(lang, "revenue_axis"), tickformat=",.0f"),
        yaxis=dict(title=ach, tickformat=".0%"),
    )
    return _finish(fig, lang)


def conversion_rate_by_channel(df: pd.DataFrame, lang: str = "en") -> go.Figure:
    by_channel = (
        df.groupby("Channel")[["Conversions", "Opportunities"]]
        .sum()
        .reset_index()
    )
    opportunities = by_channel["Opportunities"].where(by_channel["Opportunities"] != 0)
    by_channel["Conversion Rate"] = by_channel["Conversions"] / opportunities
    by_channel = by_channel.sort_values("Conversion Rate", ascending=False)

    conv = _lbl(lang, "conversion_rate")
    texts = [
        _lbl(lang, "no_data") if pd.isna(v) else format_percent(v, lang)
        for v in by_channel["Conversion Rate"]
    ]
    fig = px.bar(
        x=by_channel["Channel"],
        y=by_channel["Conversion Rate"].fillna(0),
        title=_lbl(lang, "title_conversion"),
        color_discrete_sequence=[COLORS["net_sales"]],
    )
    fig.update_traces(
        text=texts,
        texttemplate="%{text}",
        customdata=texts,
        hovertemplate=f"<b>%{{x}}</b><br>{conv}: %{{customdata}}<extra></extra>",
    )
    fig.update_layout(
        showlegend=False,
        xaxis_title=_lbl(lang, "channel"),
        yaxis=dict(title=conv, tickformat=".0%"),
    )
    return _finish(fig, lang)
