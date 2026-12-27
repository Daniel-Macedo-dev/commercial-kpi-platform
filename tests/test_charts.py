import pandas as pd
import pytest

from src import charts
from src.charts import BLUE_SHADES, COLORS


def _frame(targets: list[float]) -> pd.DataFrame:
    return pd.DataFrame({
        "Month": ["2025-01", "2025-01", "2025-02"],
        "Region": ["North", "South", "South"],
        "Channel": ["Hospital", "Retail", "Online"],
        "Product Line": ["Medical Devices", "Patient Care", "Patient Care"],
        "Product": ["Suture Kit A", "Support Brace A", "Feeding Set C"],
        "Sales Representative": ["Ana", "Bruno", "Bruno"],
        "Revenue": [1500.0, 800.0, 400.0],
        "Target": targets,
        "Opportunities": [10, 10, 0],
        "Conversions": [5, 2, 0],
    })


ALL_TARGETED = [1000.0, 1000.0, 500.0]

BUILDERS = [
    charts.monthly_revenue_trend,
    charts.monthly_target_vs_revenue,
    charts.revenue_by_region,
    charts.revenue_by_channel,
    charts.revenue_vs_achievement_by_region,
    charts.revenue_by_product_line,
    charts.top_products,
    charts.conversion_rate_by_channel,
]


def _texts(fig) -> list[str]:
    return [annotation.text for annotation in fig.layout.annotations]


@pytest.mark.parametrize("builder", BUILDERS)
@pytest.mark.parametrize("lang,separators", [("en", ".,"), ("pt", ",.")])
def test_separators_follow_the_language(builder, lang: str, separators: str) -> None:
    fig = builder(_frame(ALL_TARGETED), lang=lang)
    assert fig.layout.separators == separators
    assert fig.layout.xaxis.tickprefix is None
    assert fig.layout.yaxis.tickprefix is None


@pytest.mark.parametrize("builder", [
    charts.revenue_by_region,
    charts.revenue_by_product_line,
    charts.top_products,
    charts.conversion_rate_by_channel,
])
def test_single_measure_bar_charts_have_one_colour(builder) -> None:
    fig = builder(_frame(ALL_TARGETED))
    assert len(fig.data) == 1
    assert fig.data[0].marker.color == COLORS["net_sales"]


def test_trend_line_uses_the_net_sales_colour() -> None:
    fig = charts.monthly_revenue_trend(_frame(ALL_TARGETED))
    assert fig.data[0].line.color == COLORS["net_sales"]


def test_channel_pie_uses_shades_of_blue_only() -> None:
    fig = charts.revenue_by_channel(_frame(ALL_TARGETED), lang="pt")
    assert set(fig.data[0].marker.colors) <= set(BLUE_SHADES)
    assert list(fig.data[0].text) == ["55,6%", "29,6%", "14,8%"]


def test_money_hovers_are_formatted_by_language() -> None:
    fig = charts.revenue_by_region(_frame(ALL_TARGETED), lang="pt")
    assert list(fig.data[0].customdata) == ["R$ 1.500", "R$ 1.200"]


def test_monthly_chart_with_every_target() -> None:
    fig = charts.monthly_target_vs_revenue(_frame(ALL_TARGETED))
    assert [trace.name for trace in fig.data] == ["Revenue", "Target"]
    assert [trace.marker.color for trace in fig.data] == [COLORS["net_sales"], COLORS["target"]]
    assert _texts(fig) == []


@pytest.mark.parametrize("lang,names,no_target", [
    ("en", ["Sales with target", "Target", "Sales without target"], "no target"),
    ("pt", ["Vendas com meta", "Meta", "Vendas sem meta"], "sem meta"),
])
def test_monthly_chart_without_target(lang: str, names: list[str], no_target: str) -> None:
    fig = charts.monthly_target_vs_revenue(_frame([1000.0, 0.0, 0.0]), lang=lang)

    assert [trace.name for trace in fig.data] == names
    assert fig.data[2].marker.color == COLORS["warning"]
    assert list(fig.data[0].y)[0] == 1500.0
    assert list(fig.data[2].y) == [800.0, 400.0]
    # February has no target at all and says so, on its own month.
    assert _texts(fig) == [no_target]
    assert fig.layout.annotations[0].x == {"en": "2025-02", "pt": "02/2025"}[lang]
    assert fig.layout.annotations[0].x == fig.data[0].x[1]
    assert pd.isna(list(fig.data[1].y)[1])


@pytest.mark.parametrize("builder", [charts.monthly_revenue_trend, charts.monthly_target_vs_revenue])
@pytest.mark.parametrize("lang,labels", [("en", ["2025-12", "2026-01"]), ("pt", ["12/2025", "01/2026"])])
def test_month_axis_has_explicit_labels_in_month_order(builder, lang: str, labels: list[str]) -> None:
    frame = _frame(ALL_TARGETED).assign(Month=["2026-01", "2025-12", "2025-12"])

    fig = builder(frame, lang=lang)

    assert fig.layout.xaxis.type == "category"
    assert list(fig.layout.xaxis.categoryarray) == labels
    for trace in fig.data:
        assert list(trace.x) == labels


def test_scatter_colours_and_labels_each_region() -> None:
    fig = charts.revenue_vs_achievement_by_region(_frame(ALL_TARGETED), lang="pt")
    trace = fig.data[0]
    colors = dict(zip([text.split("<br>")[0] for text in trace.text], trace.marker.color, strict=True))
    assert colors == {"North": COLORS["passed"], "South": COLORS["failed"]}
    assert "North<br>150,0%" in trace.text


def test_scatter_names_regions_without_target() -> None:
    fig = charts.revenue_vs_achievement_by_region(_frame([1000.0, 0.0, 0.0]))
    assert [text.split("<br>")[0] for text in fig.data[0].text] == ["North"]
    assert "No target: South" in _texts(fig)


def test_scatter_renders_when_no_region_has_a_target() -> None:
    fig = charts.revenue_vs_achievement_by_region(_frame([0.0, 0.0, 0.0]), lang="pt")
    assert len(fig.data[0].x) == 0
    assert "Sem meta: North, South" in _texts(fig)


def test_channel_without_opportunities_says_no_data() -> None:
    fig = charts.conversion_rate_by_channel(_frame(ALL_TARGETED))
    assert dict(zip(fig.data[0].x, fig.data[0].text, strict=True))["Online"] == "no data"
