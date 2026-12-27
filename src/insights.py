import pandas as pd

from src.display_map import to_display
from src.i18n import escape_markdown, format_money, format_number, format_percent
from src.kpi_calculator import compute_all, revenue_with_target, summarize_by

# The house mark is an internal rule for conversion, adjustable in the sidebar.
DEFAULT_HOUSE_MARK = 0.30


def _money(value: float, lang: str) -> str:
    return escape_markdown(format_money(value, lang, places=0))


def _mark(value: float, lang: str) -> str:
    places = 0 if round(value * 100, 6).is_integer() else 1
    return format_percent(value, lang, places=places)


# ── Insights ──────────────────────────────────────────────────────────────────

def generate(df: pd.DataFrame, lang: str = "en", *, house_mark: float = DEFAULT_HOUSE_MARK) -> list[str]:
    if df.empty:
        return (
            ["Nenhum dado disponível para os filtros selecionados."]
            if lang == "pt"
            else ["No data available for the selected filters."]
        )

    kpis = compute_all(df)
    insights: list[str] = []

    achievement = kpis["target_achievement"]
    gap = kpis["gap_to_target"]
    untargeted = kpis["sales_without_target"]
    conv_rate = kpis["conversion_rate"]
    disc_rate = kpis["discount_rate"]
    mark = _mark(house_mark, lang)

    if lang == "pt":
        best_region = to_display(kpis["best_region"], "region", lang)
        best_pl = to_display(kpis["best_product_line"], "product_line", lang)
        best_channel = to_display(kpis["best_channel"], "channel", lang)

        if achievement is None:
            target_text = (
                "Não há meta nesta seleção, então atingimento e gap não são medidos. "
                f"A receita é de {_money(kpis['total_revenue'], lang)}."
            )
        else:
            pct = format_percent(achievement, lang)
            if achievement >= 1.0:
                target_text = (
                    f"Atingimento de meta em {pct} — a equipe está acima da meta. "
                    "Mantenha o ritmo atual e identifique fatores de sucesso replicáveis."
                )
            elif achievement >= 0.9:
                target_text = (
                    f"Atingimento de meta em {pct} — próximo da meta, mas ainda não atingido. "
                    f"Um gap de {_money(abs(gap), lang)} ainda precisa ser fechado. "
                    "Foque em oportunidades de alto potencial."
                )
            else:
                target_text = (
                    f"Atingimento de meta em {pct} — significativamente abaixo da meta. "
                    f"O gap de receita é {_money(abs(gap), lang)}. "
                    "Investigue canais e regiões com baixo desempenho."
                )
            if round(untargeted, 2):
                target_text += f" Vendas sem meta de {_money(untargeted, lang)} ficam fora do atingimento."
        insights.append(target_text)

        insights.append(
            f"A região '{best_region}' lidera em receita absoluta. "
            "Considere suas práticas comerciais como referência, mas verifique o atingimento "
            "de meta antes de classificá-la como a de melhor desempenho."
        )
        insights.append(
            f"'{best_pl}' é a linha de produto mais forte em receita. "
            "Garanta estoque adequado e foco dos representantes nessa linha."
        )

        if conv_rate is None:
            insights.append("Não há oportunidades nesta seleção, então não há taxa de conversão.")
        else:
            opening = f"Taxa de conversão geral de {format_percent(conv_rate, lang)}"
            if conv_rate < house_mark:
                insights.append(
                    f"{opening} — abaixo da referência interna da casa de {mark}. "
                    "Revise o funil de vendas quanto à qualificação e acompanhamento de leads."
                )
            elif conv_rate >= 0.50:
                insights.append(
                    f"{opening} — desempenho forte, igual ou acima da referência interna da casa de {mark}. "
                    "A equipe está convertendo uma alta proporção de oportunidades identificadas."
                )
            else:
                insights.append(
                    f"{opening} — desempenho moderado, igual ou acima da referência interna da casa de {mark}. "
                    "Há espaço para melhorar a qualidade dos leads e as táticas de conversão."
                )

        insights.append(
            f"'{best_channel}' é o canal de maior receita. "
            "Avalie se outros canais podem se beneficiar de estratégias comerciais similares."
        )

        if disc_rate is not None and disc_rate > 0.15:
            insights.append(
                f"Taxa de desconto de {format_percent(disc_rate, lang)} — acima do limite de cautela de 15%. "
                "Descontos elevados podem comprimir a margem. Revise as políticas de aprovação."
            )
        elif disc_rate is not None and disc_rate > 0.10:
            insights.append(
                f"Taxa de desconto de {format_percent(disc_rate, lang)} — dentro do intervalo aceitável, "
                "mas vale monitorar. "
                "Certifique-se de que os descontos são usados de forma estratégica, não reativa."
            )
    else:
        best_region = kpis["best_region"]
        best_pl = kpis["best_product_line"]
        best_channel = kpis["best_channel"]

        if achievement is None:
            target_text = (
                "There is no target in this selection, so achievement and gap are not measured. "
                f"Revenue is {_money(kpis['total_revenue'], lang)}."
            )
        else:
            pct = format_percent(achievement, lang)
            if achievement >= 1.0:
                target_text = (
                    f"Target achievement is {pct} — the team is performing above target. "
                    "Sustain the current momentum and identify replicable success factors."
                )
            elif achievement >= 0.9:
                target_text = (
                    f"Target achievement is {pct} — close to target but not yet there. "
                    f"A gap of {_money(abs(gap), lang)} remains. Focus on closing high-potential opportunities."
                )
            else:
                target_text = (
                    f"Target achievement is {pct} — significantly below target. "
                    f"Revenue gap is {_money(abs(gap), lang)}. Investigate underperforming channels and regions."
                )
            if round(untargeted, 2):
                target_text += f" Sales without target of {_money(untargeted, lang)} are left out of achievement."
        insights.append(target_text)

        insights.append(
            f"The '{best_region}' region leads in absolute revenue. "
            "Consider its commercial practices as a reference, but cross-check target "
            "achievement before labelling it the top performer."
        )
        insights.append(
            f"'{best_pl}' is the strongest product line by revenue. "
            "Ensure adequate inventory and sales rep focus for this line."
        )

        if conv_rate is None:
            insights.append("There are no opportunities in this selection, so there is no conversion rate.")
        else:
            opening = f"Overall conversion rate is {format_percent(conv_rate, lang)}"
            if conv_rate < house_mark:
                insights.append(
                    f"{opening} — below the house mark of {mark}. "
                    "Review the sales funnel for qualification and follow-up effectiveness."
                )
            elif conv_rate >= 0.50:
                insights.append(
                    f"{opening} — strong performance, at or above the house mark of {mark}. "
                    "The team is converting a high share of identified opportunities."
                )
            else:
                insights.append(
                    f"{opening} — moderate performance, at or above the house mark of {mark}. "
                    "There is room to improve lead quality and conversion tactics."
                )

        insights.append(
            f"'{best_channel}' is the highest-revenue channel. "
            "Evaluate whether other channels can benefit from similar commercial strategies."
        )

        if disc_rate is not None and disc_rate > 0.15:
            insights.append(
                f"Discount rate is {format_percent(disc_rate, lang)} — above the 15% caution threshold. "
                "High discounting can erode margin. Review discount approval policies."
            )
        elif disc_rate is not None and disc_rate > 0.10:
            insights.append(
                f"Discount rate is {format_percent(disc_rate, lang)} — within acceptable range "
                "but worth monitoring. "
                "Ensure discounts are being used strategically rather than reactively."
            )

    return insights


# ── Dimension diagnostics ─────────────────────────────────────────────────────

_DIAGNOSTIC_COLUMNS = ["Revenue", "Target", "Achievement %", "Gap to Target", "Sales without Target"]


def _aggregate_dimension(df: pd.DataFrame, dim: str) -> pd.DataFrame:
    grouped = summarize_by(df, dim)[[dim, *_DIAGNOSTIC_COLUMNS]]
    return grouped.sort_values("Revenue", ascending=False).reset_index(drop=True)


def build_dimension_diagnostics(df: pd.DataFrame) -> dict[str, pd.DataFrame]:
    """
    Return a dict mapping each dimension name to an aggregated diagnostic DataFrame.

    Columns per DataFrame: <dim>, Revenue, Target, Achievement %, Gap to Target, Sales without Target.
    Achievement % is stored as a decimal (0.975 = 97.5%); callers format as needed.
    Target, Achievement % and Gap to Target are NaN for a group without a target.
    """
    if df.empty:
        return {}
    return {
        "Region": _aggregate_dimension(df, "Region"),
        "Channel": _aggregate_dimension(df, "Channel"),
        "Product Line": _aggregate_dimension(df, "Product Line"),
    }


# ── Executive summary ─────────────────────────────────────────────────────────

def _revenue_item(df: pd.DataFrame, kpis: dict, lang: str) -> dict:
    pt = lang == "pt"
    label = "Performance de Receita" if pt else "Revenue Performance"
    revenue = _money(kpis["total_revenue"], lang)
    achievement = kpis["target_achievement"]

    if achievement is None:
        text = (
            f"Receita total de {revenue}. Não há meta nesta seleção, então atingimento e gap não são medidos."
            if pt
            else f"Total revenue of {revenue}. There is no target in this selection, "
            "so achievement and gap are not measured."
        )
        return {"label": label, "text": text, "status": "neutral"}

    pct = format_percent(achievement, lang)
    target = _money(kpis["total_target"], lang)
    gap = _money(abs(kpis["gap_to_target"]), lang)
    untargeted = kpis["sales_without_target"]
    mixed = bool(round(untargeted, 2))

    subject = f"Receita total de {revenue}" if pt else f"Total revenue of {revenue}"
    if mixed:
        targeted = _money(revenue_with_target(df), lang)
        subject = (
            f"Receita com meta de {targeted} (receita total de {revenue})"
            if pt
            else f"Revenue with a target of {targeted} (total revenue {revenue})"
        )

    if achievement >= 1.0:
        status = "good"
        text = (
            f"{subject} atingiu {pct} da meta de {target} — a equipe está acima do objetivo."
            if pt
            else f"{subject} reached {pct} of the {target} target — the team is performing above goal."
        )
    elif achievement >= 0.9:
        status = "warning"
        text = (
            f"{subject} está em {pct} da meta de {target}. Um gap de {gap} ainda precisa ser fechado."
            if pt
            else f"{subject} is at {pct} of the {target} target. A gap of {gap} remains to close."
        )
    else:
        status = "bad"
        text = (
            f"{subject} representa {pct} da meta de {target} — significativamente abaixo do objetivo, "
            f"com um deficit de {gap}."
            if pt
            else f"{subject} stands at {pct} of the {target} target — significantly below goal "
            f"with a {gap} shortfall."
        )

    if mixed:
        text += (
            f" Vendas sem meta: {_money(untargeted, lang)}, fora do atingimento."
            if pt
            else f" Sales without target: {_money(untargeted, lang)}, not counted in achievement."
        )
    return {"label": label, "text": text, "status": status}


def _leader_item(region_diag: pd.DataFrame, best_region: str, lang: str) -> dict | None:
    """Flag a revenue leader that is below its target, or that has none."""
    rows = region_diag.loc[region_diag["Region"] == best_region]
    if rows.empty:
        return None
    pt = lang == "pt"
    label = "Líder de Receita vs Meta" if pt else "Revenue Leader vs Target"
    name = to_display(best_region, "region", lang)
    achievement = rows["Achievement %"].iloc[0]

    if pd.isna(achievement):
        text = (
            f"'{name}' lidera em receita absoluta e está sem meta, então não há atingimento para avaliar."
            if pt
            else f"'{name}' leads in absolute revenue and has no target, so there is no achievement to judge."
        )
        return {"label": label, "text": text, "status": "neutral"}
    if achievement >= 1.0:
        return None

    pct = format_percent(achievement, lang)
    text = (
        f"'{name}' lidera em receita absoluta, mas está abaixo da meta "
        f"com atingimento de {pct}. "
        "Receita elevada não garante bom desempenho em relação à meta — "
        "analise o gap regional antes de concluir sobre performance."
        if pt
        else f"'{name}' leads in absolute revenue but is below target "
        f"with an achievement of {pct}. "
        "High revenue alone does not indicate strong performance against target — "
        "review the regional gap before drawing conclusions."
    )
    return {"label": label, "text": text, "status": "warning" if achievement >= 0.85 else "bad"}


def _underperformer_item(region_diag: pd.DataFrame, lang: str) -> dict | None:
    """Name the lowest achievement, when at least two regions have a target to compare."""
    targeted = region_diag.dropna(subset=["Achievement %"])
    if len(targeted) < 2:
        return None
    worst = targeted.loc[targeted["Achievement %"].idxmin()]
    pct = format_percent(worst["Achievement %"], lang)
    gap = _money(abs(worst["Gap to Target"]), lang)
    name = to_display(worst["Region"], "region", lang)
    status = "warning" if worst["Achievement %"] >= 0.85 else "bad"
    if lang == "pt":
        return {
            "label": "Dimensão com Baixo Desempenho",
            "text": (
                f"A região '{name}' tem o menor atingimento, em {pct}, "
                f"com um gap de {gap} em relação à meta. "
                "Priorizar essa área para intervenção comercial pode acelerar a recuperação."
            ),
            "status": status,
        }
    return {
        "label": "Underperforming Dimension",
        "text": (
            f"The '{name}' region has the lowest achievement at {pct}, "
            f"with a gap of {gap} vs its target. "
            "Prioritising this area for commercial intervention may accelerate recovery."
        ),
        "status": status,
    }


def _conversion_item(kpis: dict, lang: str, house_mark: float) -> dict:
    pt = lang == "pt"
    label = "Performance de Conversão" if pt else "Conversion Performance"
    rate = kpis["conversion_rate"]
    if rate is None:
        text = (
            "Não há oportunidades nesta seleção, então não há taxa de conversão."
            if pt
            else "There are no opportunities in this selection, so there is no conversion rate."
        )
        return {"label": label, "text": text, "status": "neutral"}

    pct = format_percent(rate, lang)
    won = format_number(kpis["total_conversions"], lang)
    total = format_number(kpis["total_opportunities"], lang)
    mark = _mark(house_mark, lang)
    opening = (
        f"Taxa de conversão de {pct} ({won} de {total} oportunidades)"
        if pt
        else f"Conversion rate of {pct} ({won} of {total} opportunities)"
    )

    if rate < house_mark:
        status = "bad"
        text = (
            f"{opening} está abaixo da referência interna da casa de {mark}. "
            "Uma revisão da qualidade do pipeline e do processo de vendas é recomendada."
            if pt
            else f"{opening} is below the house mark of {mark}. "
            "A review of pipeline quality and the sales process is recommended."
        )
    elif rate >= 0.5:
        status = "good"
        text = (
            f"{opening} reflete forte desempenho do funil de vendas, "
            f"igual ou acima da referência interna da casa de {mark}."
            if pt
            else f"{opening} reflects strong funnel performance, at or above the house mark of {mark}."
        )
    else:
        status = "warning"
        text = (
            f"{opening} é moderada, igual ou acima da referência interna da casa de {mark}. "
            "Melhorar a qualificação de leads e o acompanhamento pode elevar essa métrica."
            if pt
            else f"{opening} is moderate, at or above the house mark of {mark}. "
            "Improving lead qualification and follow-up could lift this metric."
        )
    return {"label": label, "text": text, "status": status}


def _discount_item(kpis: dict, lang: str) -> dict:
    pt = lang == "pt"
    label = "Comportamento de Desconto" if pt else "Discount Behaviour"
    rate = kpis["discount_rate"]
    if rate is None:
        text = (
            "Não há vendas com receita positiva nesta seleção, então não há taxa de desconto."
            if pt
            else "There are no sales with positive revenue in this selection, so there is no discount rate."
        )
        return {"label": label, "text": text, "status": "neutral"}

    pct = format_percent(rate, lang)
    if rate > 0.15:
        status = "bad"
        text = (
            f"Taxa de desconto de {pct} ultrapassa o limite de cautela de 15%. "
            "Descontos elevados podem comprimir a margem — revisar as políticas de aprovação é recomendado."
            if pt
            else f"Discount rate of {pct} exceeds the 15% caution threshold. "
            "High discounting can compress margin — reviewing approval policies is advisable."
        )
    elif rate > 0.10:
        status = "warning"
        text = (
            f"Taxa de desconto de {pct} está dentro do intervalo aceitável, mas vale monitorar. "
            "Certifique-se de que os descontos refletem intenção estratégica, não pressão de preço reativa."
            if pt
            else f"Discount rate of {pct} is within acceptable range but worth monitoring. "
            "Ensure discounts reflect strategic intent rather than reactive price pressure."
        )
    else:
        status = "good"
        text = (
            f"Taxa de desconto de {pct} está em nível saudável. "
            "A equipe está mantendo boa disciplina de precificação."
            if pt
            else f"Discount rate of {pct} is at a healthy level. "
            "The team is maintaining good pricing discipline."
        )
    return {"label": label, "text": text, "status": status}


def generate_executive_summary(
    df: pd.DataFrame, lang: str = "en", *, house_mark: float = DEFAULT_HOUSE_MARK
) -> list[dict]:
    """
    Return a list of executive summary findings.

    Each dict has:
      label  – short title string
      text   – business-friendly narrative sentence
      status – 'good' | 'warning' | 'bad' | 'neutral'
    """
    if df.empty:
        return []

    kpis = compute_all(df)
    region_diag = _aggregate_dimension(df, "Region")

    if lang == "pt":
        drivers = {
            "label": "Principais Drivers Positivos",
            "text": (
                f"A região '{to_display(kpis['best_region'], 'region', lang)}' e a linha de produto "
                f"'{to_display(kpis['best_product_line'], 'product_line', lang)}' "
                f"lideraram em receita absoluta. O canal '{to_display(kpis['best_channel'], 'channel', lang)}' "
                "foi o canal de vendas com melhor desempenho no período selecionado."
            ),
            "status": "neutral",
        }
    else:
        drivers = {
            "label": "Main Positive Drivers",
            "text": (
                f"The '{kpis['best_region']}' region and '{kpis['best_product_line']}' product line "
                f"led in absolute revenue. The '{kpis['best_channel']}' channel was the "
                "strongest-performing sales channel in the selected period."
            ),
            "status": "neutral",
        }

    items = [
        _revenue_item(df, kpis, lang),
        drivers,
        _leader_item(region_diag, kpis["best_region"], lang),
        _underperformer_item(region_diag, lang),
        _conversion_item(kpis, lang, house_mark),
        _discount_item(kpis, lang),
    ]
    return [item for item in items if item is not None]
