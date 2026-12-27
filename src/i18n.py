"""UI translations and number formats for English (en) and Portuguese (pt)."""

from decimal import ROUND_HALF_UP, Decimal

_T: dict[str, dict[str, str]] = {
    "en": {
        # ── Page ──────────────────────────────────────────────────────────────
        "page_title": "Commercial KPI Dashboard",
        "subtitle": "An interactive portfolio dashboard for commercial analytics.",
        # ── Sidebar ───────────────────────────────────────────────────────────
        "language_label": "Language / Idioma",
        "data_source": "Data Source",
        "upload_label": "Upload Excel file (.xlsx)",
        "using_sample": (
            "Using the built-in **fictional sample dataset**.  \n"
            "Upload your own `.xlsx` file above to analyze your own data."
        ),
        "house_mark": "House conversion mark (%)",
        "help_house_mark": "A house rule, adjustable here. Conversion below it is flagged.",
        # ── Filters ───────────────────────────────────────────────────────────
        "filters": "Filters",
        "start_date": "Start date",
        "end_date": "End date",
        "region": "Region",
        "channel": "Channel",
        "product_line": "Product Line",
        "product": "Product",
        "select_all": "Select all",
        "choose_options": "Choose options",
        # ── KPI card labels ───────────────────────────────────────────────────
        "total_revenue": "Total Revenue",
        "total_target": "Total Target",
        "target_achievement": "Target Achievement",
        "gap_to_target": "Gap to Target",
        "sales_without_target": "Sales without target",
        "conversion_rate": "Conversion Rate",
        "price_per_unit": "Average Price per Unit",
        "discount_rate": "Discount Rate",
        "units_sold": "Units Sold",
        "no_target": "no target",
        "not_in_file": "Returns, CRM and month close are not in this file.",
        # ── KPI card help texts ───────────────────────────────────────────────
        "help_revenue": "Sum of all revenue in the selected period and filters.",
        "help_target": "Sum of the targets set per month, sales representative and product line.",
        "help_achievement": (
            "Revenue of the sales that have a target ÷ Total Target. Green = above 100%, red = below."
        ),
        "help_gap": "Revenue of the sales that have a target minus Total Target. Negative = below target.",
        "help_without_target": (
            "Revenue with no target for its month, sales representative and product line. "
            "Not counted in achievement or gap."
        ),
        "help_conversion": "Total Conversions ÷ Total Opportunities.",
        "help_price_per_unit": "Total Revenue ÷ Total Units Sold.",
        "help_discount": "Discounts divided by sales before discount, so big sales weigh more.",
        "help_units": "Total units sold across all products.",
        "vs_goal": "vs goal",
        # ── Data quality ──────────────────────────────────────────────────────
        "quality_title": "Data quality:",
        "quality_cells": "{n} unreadable numeric cell(s) counted as 0 ({columns}).",
        "quality_dates": "{n} row(s) without a readable date left out (column Date).",
        # ── Section headings ──────────────────────────────────────────────────
        "executive_summary": "Executive Summary",
        "revenue_trends": "Revenue Trends",
        "revenue_breakdown": "Revenue Breakdown",
        "sales_efficiency": "Sales Efficiency",
        "diagnostics": "Performance Diagnostics by Dimension",
        "diagnostics_caption": (
            "Revenue, Target, Achievement %, and Gap to Target broken down by "
            "Region, Channel, and Product Line for the current filter selection."
        ),
        "insights": "Automatic Insights",
        "export": "Export",
        "filtered_data": "Filtered Data",
        # ── Diagnostics tab labels ────────────────────────────────────────────
        "tab_region": "By Region",
        "tab_channel": "By Channel",
        "tab_product_line": "By Product Line",
        # ── Export buttons ────────────────────────────────────────────────────
        "btn_filtered": "Filtered Dataset (CSV)",
        "btn_kpi": "KPI Summary (CSV)",
        "btn_diagnostics": "Diagnostics by Dimension (CSV)",
        "help_btn_filtered": "All records matching the current filters.",
        "help_btn_kpi": "KPI totals for the current filter selection.",
        "help_btn_diagnostics": "Performance breakdown by Region, Channel, and Product Line.",
        # ── Messages ──────────────────────────────────────────────────────────
        "err_not_found": (
            "Sample dataset not found. "
            "Run `python src/sample_data_generator.py` to generate it, then restart the app."
        ),
        "err_invalid": "Could not load data: {msg}",
        "err_columns": (
            "Make sure your Excel file contains these required columns: "
            "**Date, Region, Channel, Product Line, Product, Sales Representative, "
            "Revenue, Target, Opportunities, Conversions, Units Sold, Discount.**"
        ),
        "warn_no_data": (
            "No data matches the selected filters. "
            "Try expanding the date range or clearing one or more filter selections."
        ),
        "warn_date_range": "Start date must be before or equal to end date. Please adjust the date range.",
        "rows_shown": "{n} rows shown",
        "no_summary": "No data available for summary.",
        # ── Sources ───────────────────────────────────────────────────────────
        "source_warehouse": "Data warehouse",
        "source_upload": "Excel upload",
        "sample_only": (
            "Showing the built-in **fictional sample dataset**.  \n"
            "To analyse your own file, select **Excel upload** above."
        ),
        "sample_note": "This is the built-in sample: its data is fictitious.",
        "kept_file": "Using your file: **{name}**",
        "remove_file": "Remove file",
        # ── Warehouse ─────────────────────────────────────────────────────────
        "wh_no_database": (
            "**The database does not answer**, so the Excel example is shown below. "
            "Start it with `docker compose up -d`, then refresh the page."
        ),
        "wh_no_marts": (
            "**The database has no published data yet** (no `marts`), so the Excel example is shown below. "
            "Run `python -m simulator --faults all`, then `python -m simulator.crm_api --faults all` "
            "(keep it running, in another terminal), then `python -m pipeline`: see docs/running-locally.md."
        ),
        "month": "Month",
        "sales_rep": "Sales rep",
        "wh_status": "**Months:** {months} · **Data as of** {as_of} · All data is fictitious.",
        "wh_closed": "closed",
        "wh_open": "open",
        "wh_run_failed": "The last run failed on {failed_on}; these are the numbers of {as_of}.",
        "wh_blocking_failures": "Blocking failures in the last run: {n} ({names}). Details at the end of the page.",
        "wh_warnings": (
            "Warnings in the last run: {n} ({names}). None of them stops publication. Details at the end of the page."
        ),
        "wh_result_failure": "Failure",
        "wh_result_warning": "Warning",
        "wh_select_month": "No month is selected. Select at least one month in the sidebar.",
        "wh_no_data": "no data",
        "wh_not_apply": "does not apply",
        "wh_not_with_product": "does not apply with a product selected",
        "wh_not_with_product_line": "does not apply with a product line selected",
        "wh_help_without_target": "Net sales with no target. Achievement leaves it out.",
        "wh_help_time": "Up to the last selected month.",
        "wh_by_month": "Net sales and target by month",
        "wh_by_dimension": "Results by region, channel, product line and sales rep",
        "wh_tab_line": "Line",
        "wh_crm": "CRM against ERP",
        "wh_by_reason": "Difference by reason",
        "wh_rows": "Rows behind the difference",
        "wh_reason": "Reason",
        "wh_kind": "Kind",
        "wh_explained": "Explained",
        "wh_unexplained": "Unexplained",
        "wh_amount": "Amount",
        "wh_deal": "Deal",
        "wh_invoice": "Invoice",
        "wh_no_difference": "No difference in this selection.",
        "wh_month_close": "Month close",
        "wh_close_unfiltered": "The month close covers all sales: the filters other than month do not apply.",
        "wh_net_sales_now": "Net sales now",
        "wh_open_month": "open month, no value at close",
        "wh_checks": "Checks of the last run",
        "wh_no_checks": "no data: the last run wrote no checks.",
        "wh_severity": "Severity",
        "wh_check": "Check",
        "wh_subject": "Subject",
        "wh_expected": "Expected",
        "wh_found": "Found",
        "wh_check_status": "Status",
    },

    "pt": {
        # ── Page ──────────────────────────────────────────────────────────────
        "page_title": "Dashboard de KPIs Comerciais",
        "subtitle": "Dashboard interativo de análise comercial para portfólio.",
        # ── Sidebar ───────────────────────────────────────────────────────────
        "language_label": "Language / Idioma",
        "data_source": "Fonte de Dados",
        "upload_label": "Carregar arquivo Excel (.xlsx)",
        "using_sample": (
            "Usando o **conjunto de dados fictício** padrão.  \n"
            "Carregue seu próprio arquivo `.xlsx` acima para analisar seus dados."
        ),
        "house_mark": "Referência interna de conversão (%)",
        "help_house_mark": "Uma regra da casa, ajustável aqui. Conversão abaixo dela é sinalizada.",
        # ── Filters ───────────────────────────────────────────────────────────
        "filters": "Filtros",
        "start_date": "Data inicial",
        "end_date": "Data final",
        "region": "Região",
        "channel": "Canal",
        "product_line": "Linha de Produto",
        "product": "Produto",
        "select_all": "Selecionar todos",
        "choose_options": "Escolha as opções",
        # ── KPI card labels ───────────────────────────────────────────────────
        "total_revenue": "Receita Total",
        "total_target": "Meta Total",
        "target_achievement": "Atingimento de Meta",
        "gap_to_target": "Gap para Meta",
        "sales_without_target": "Vendas sem meta",
        "conversion_rate": "Taxa de Conversão",
        "price_per_unit": "Preço médio por unidade",
        "discount_rate": "Taxa de desconto",
        "units_sold": "Unidades Vendidas",
        "no_target": "sem meta",
        "not_in_file": "Devoluções, CRM e fechamento do mês não constam neste arquivo.",
        # ── KPI card help texts ───────────────────────────────────────────────
        "help_revenue": "Soma de toda a receita no período e filtros selecionados.",
        "help_target": "Soma das metas definidas por mês, representante e linha de produto.",
        "help_achievement": (
            "Receita das vendas que têm meta ÷ Meta Total. Verde = acima de 100%, vermelho = abaixo."
        ),
        "help_gap": "Receita das vendas que têm meta menos a Meta Total. Negativo = abaixo da meta.",
        "help_without_target": (
            "Receita sem meta para o seu mês, representante e linha de produto. "
            "Não entra no atingimento nem no gap."
        ),
        "help_conversion": "Total de Conversões ÷ Total de Oportunidades.",
        "help_price_per_unit": "Receita Total ÷ Total de Unidades Vendidas.",
        "help_discount": "Descontos divididos pelas vendas antes do desconto; assim, vendas grandes pesam mais.",
        "help_units": "Total de unidades vendidas em todos os produtos.",
        "vs_goal": "vs meta",
        # ── Data quality ──────────────────────────────────────────────────────
        "quality_title": "Qualidade dos dados:",
        "quality_cells": "{n} célula(s) numérica(s) ilegível(is) contada(s) como 0 ({columns}).",
        "quality_dates": "{n} linha(s) sem data legível ficaram de fora (coluna Date).",
        # ── Section headings ──────────────────────────────────────────────────
        "executive_summary": "Sumário Executivo",
        "revenue_trends": "Tendência de Receita",
        "revenue_breakdown": "Detalhamento de Receita",
        "sales_efficiency": "Eficiência Comercial",
        "diagnostics": "Diagnóstico de Performance por Dimensão",
        "diagnostics_caption": (
            "Receita, Meta, Atingimento % e Gap por Região, Canal e "
            "Linha de Produto para a seleção de filtros atual."
        ),
        "insights": "Insights Automáticos",
        "export": "Exportar",
        "filtered_data": "Dados Filtrados",
        # ── Diagnostics tab labels ────────────────────────────────────────────
        "tab_region": "Por Região",
        "tab_channel": "Por Canal",
        "tab_product_line": "Por Linha de Produto",
        # ── Export buttons ────────────────────────────────────────────────────
        "btn_filtered": "Dados Filtrados (CSV)",
        "btn_kpi": "Resumo de KPIs (CSV)",
        "btn_diagnostics": "Diagnóstico por Dimensão (CSV)",
        "help_btn_filtered": "Todos os registros correspondentes aos filtros atuais.",
        "help_btn_kpi": "Totais de KPIs para a seleção de filtros atual.",
        "help_btn_diagnostics": "Detalhamento de performance por Região, Canal e Linha de Produto.",
        # ── Messages ──────────────────────────────────────────────────────────
        "err_not_found": (
            "Arquivo de dados não encontrado. "
            "Execute `python src/sample_data_generator.py` para gerá-lo e reinicie o app."
        ),
        "err_invalid": "Não foi possível carregar os dados: {msg}",
        "err_columns": (
            "Certifique-se de que seu arquivo Excel contenha estas colunas obrigatórias: "
            "**Date, Region, Channel, Product Line, Product, Sales Representative, "
            "Revenue, Target, Opportunities, Conversions, Units Sold, Discount.**"
        ),
        "warn_no_data": (
            "Nenhum dado corresponde aos filtros selecionados. "
            "Tente ampliar o intervalo de datas ou limpar uma ou mais seleções."
        ),
        "warn_date_range": "A data inicial deve ser anterior ou igual à data final. Por favor, ajuste o período.",
        "rows_shown": "{n} linhas exibidas",
        "no_summary": "Nenhum dado disponível para o resumo.",
        # ── Sources ───────────────────────────────────────────────────────────
        "source_warehouse": "Data warehouse",
        "source_upload": "Arquivo Excel",
        "sample_only": (
            "Mostrando o **conjunto de dados fictício** padrão.  \n"
            "Para analisar seu próprio arquivo, selecione **Arquivo Excel** acima."
        ),
        "sample_note": "Este é o exemplo incluído no app: os dados são fictícios.",
        "kept_file": "Usando seu arquivo: **{name}**",
        "remove_file": "Remover arquivo",
        # ── Warehouse ─────────────────────────────────────────────────────────
        "wh_no_database": (
            "**O banco de dados não responde**; por isso o exemplo em Excel aparece abaixo. "
            "Inicie o banco com `docker compose up -d` e atualize a página."
        ),
        "wh_no_marts": (
            "**O banco de dados ainda não tem dados publicados** (sem `marts`); por isso o exemplo em Excel "
            "aparece abaixo. Execute `python -m simulator --faults all`, depois "
            "`python -m simulator.crm_api --faults all` (deixe rodando, em outro terminal) e então "
            "`python -m pipeline`: veja docs/running-locally.md."
        ),
        "month": "Mês",
        "sales_rep": "Representante",
        "wh_status": "**Meses:** {months} · **Dados de** {as_of} · Todos os dados são fictícios.",
        "wh_closed": "fechado",
        "wh_open": "aberto",
        "wh_run_failed": "A última execução falhou em {failed_on}; estes são os números de {as_of}.",
        "wh_blocking_failures": (
            "Falhas que bloqueiam a publicação na última execução: {n} ({names}). Detalhes no fim da página."
        ),
        "wh_warnings": (
            "Avisos na última execução: {n} ({names}). Nenhum deles impede a publicação. Detalhes no fim da página."
        ),
        "wh_result_failure": "Falha",
        "wh_result_warning": "Aviso",
        "wh_select_month": "Nenhum mês selecionado. Selecione pelo menos um mês na barra lateral.",
        "wh_no_data": "sem dados",
        "wh_not_apply": "não se aplica",
        "wh_not_with_product": "não se aplica com um produto selecionado",
        "wh_not_with_product_line": "não se aplica com uma linha de produto selecionada",
        "wh_help_without_target": "Venda líquida sem meta. O atingimento não a considera.",
        "wh_help_time": "Até o último mês selecionado.",
        "wh_by_month": "Venda líquida e meta por mês",
        "wh_by_dimension": "Resultados por região, canal, linha de produto e representante",
        "wh_tab_line": "Linha",
        "wh_crm": "CRM contra ERP",
        "wh_by_reason": "Diferença por motivo",
        "wh_rows": "Linhas que formam a diferença",
        "wh_reason": "Motivo",
        "wh_kind": "Tipo",
        "wh_explained": "Explicada",
        "wh_unexplained": "Sem explicação",
        "wh_amount": "Valor",
        "wh_deal": "Negócio",
        "wh_invoice": "Nota",
        "wh_no_difference": "Sem diferença nesta seleção.",
        "wh_month_close": "Fechamento do mês",
        "wh_close_unfiltered": "O fechamento cobre todas as vendas: os filtros além do mês não se aplicam.",
        "wh_net_sales_now": "Venda líquida hoje",
        "wh_open_month": "mês aberto, sem valor no fechamento",
        "wh_checks": "Verificações da última execução",
        "wh_no_checks": "sem dados: a última execução não gravou verificações.",
        "wh_severity": "Gravidade",
        "wh_check": "Verificação",
        "wh_subject": "Item",
        "wh_expected": "Esperado",
        "wh_found": "Encontrado",
        "wh_check_status": "Situação",
    },
}

SUPPORTED_LANGS = list(_T.keys())


def t(lang: str, key: str, **kwargs: object) -> str:
    """Return the translated string for *lang* and *key*.

    Falls back to English when the key or language is missing.
    Named *kwargs* are interpolated into the string with str.format().
    """
    text: str = _T.get(lang, _T["en"]).get(key) or _T["en"].get(key, key)
    return text.format(**kwargs) if kwargs else text


# ── Number formats ────────────────────────────────────────────────────────────

_PT_SEPARATORS = str.maketrans(",.", ".,")


def _round(value: Decimal | int | float, places: int) -> Decimal:
    """Round half up, through the decimal text of *value*."""
    return Decimal(str(value)).quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP)


def _digits(number: Decimal, lang: str) -> str:
    """Unsigned digits of an already rounded number, with the separators of *lang*."""
    text = f"{number.copy_abs():,f}"
    return text.translate(_PT_SEPARATORS) if lang == "pt" else text


def _sign(number: Decimal) -> str:
    # A negative zero is not below zero, so "-0" is never written.
    return "-" if number < 0 else ""


def format_money(value: Decimal | int | float, lang: str, places: int = 2) -> str:
    number = _round(value, places)
    return f"{_sign(number)}R$ {_digits(number, lang)}"


def format_percent(value: Decimal | int | float, lang: str, places: int = 1) -> str:
    """Format a ratio as a percentage: 0.975 is 97.5%."""
    number = _round(Decimal(str(value)) * 100, places)
    return f"{_sign(number)}{_digits(number, lang)}%"


def format_number(value: Decimal | int | float, lang: str) -> str:
    number = _round(value, 0)
    return f"{_sign(number)}{_digits(number, lang)}"


def escape_markdown(text: str) -> str:
    """Keep Streamlit markdown from reading "$" as the start of a formula."""
    return text.replace("$", "\\$")
