"""Names of the business terms, difference reasons and checks, in English and Portuguese."""


def _names(rows: dict[str, tuple[str, str]]) -> dict[str, dict[str, str]]:
    return {code: {"en": en, "pt": pt} for code, (en, pt) in rows.items()}


TERMS = _names({
    "gross_sales": ("Gross sales", "Venda bruta"),
    "discounts": ("Discount", "Desconto"),
    "discount_rate": ("Discount rate", "Taxa de desconto"),
    "taxes": ("Tax", "Imposto"),
    "returns": ("Returns", "Devoluções"),
    "net_sales": ("Net sales", "Venda líquida"),
    "invoiced_amount": ("Invoiced amount", "Valor faturado"),
    "valid_invoices": ("Valid invoices", "Notas válidas"),
    "target": ("Target", "Meta"),
    "net_sales_with_target": ("Net sales with target", "Venda líquida com meta"),
    "achievement": ("Achievement", "Atingimento"),
    "gap_to_target": ("Gap to target", "Diferença para a meta"),
    "net_sales_without_target": ("Net sales without target", "Venda líquida sem meta"),
    "units": ("Units", "Unidades"),
    "average_order_value": ("Average order value", "Ticket médio"),
    "average_price_per_unit": ("Average price per unit", "Preço médio por unidade"),
    "deals_won": ("Deals won", "Negócios ganhos"),
    "deals_lost": ("Deals lost", "Negócios perdidos"),
    "win_rate": ("Win rate", "Taxa de ganho"),
    "crm_won_amount": ("CRM won amount", "Valor ganho no CRM"),
    "crm_minus_erp": ("CRM minus ERP", "CRM menos ERP"),
    "explained_difference": ("Explained difference", "Diferença explicada"),
    "unexplained_difference": ("Unexplained difference", "Diferença sem explicação"),
    "year_to_date": ("Year to date", "Acumulado do ano"),
    "same_month_last_year": ("Same month last year", "Mesmo mês do ano anterior"),
    "growth": ("Growth", "Crescimento"),
    "net_sales_at_close": ("Net sales at close", "Venda líquida no fechamento"),
    "change_after_close": ("Change after close", "Mudança após o fechamento"),
    "closes_on": ("Closing day", "Dia do fechamento"),
})

REASONS = _names({
    "MATCHED": ("CRM and invoice agree", "CRM e nota batem"),
    "TIMING": ("Invoiced in another month", "Faturado em outro mês"),
    "INVOICE_CANCELLED": ("Invoice was cancelled", "Nota cancelada"),
    "PARTIAL_INVOICE": ("Only part was invoiced", "Só uma parte foi faturada"),
    "NOT_INVOICED": ("Won deal without an invoice", "Negócio ganho sem nota"),
    "NO_DEAL": ("Invoice without a won deal", "Nota sem negócio ganho"),
    "AMOUNT_DIFFERS": ("Different amount, reason unknown", "Valor diferente, motivo desconhecido"),
})

CHECKS = _names({
    "FILE_REJECTED": ("File refused", "Arquivo recusado"),
    "KEY_CONFLICT": ("Same key with different values", "Mesma chave com valores diferentes"),
    "ROW_BALANCE": ("Rows lost between file and table", "Linhas perdidas entre arquivo e tabela"),
    "UNIQUE_KEY": ("Repeated key", "Chave repetida"),
    "ORPHAN_KEY": ("Row without its master record", "Linha sem cadastro correspondente"),
    "NET_SALES_BALANCE": ("Net sales changed between steps", "Venda líquida mudou entre etapas"),
    "COMPARISON_RESIDUAL": ("CRM and ERP comparison does not add up", "Comparação CRM e ERP não fecha"),
    "MISSING_FILE": ("Weekly file did not arrive", "Arquivo da semana não chegou"),
    "FILE_REPLACED": ("File replaced by a new version", "Arquivo trocado por nova versão"),
    "DUPLICATE_LINES": ("Same line sent twice", "Linha enviada duas vezes"),
    "EXTRA_COLUMN": ("Unexpected new column", "Coluna nova inesperada"),
    "OLD_ENCODING": ("File in an old text encoding", "Arquivo em codificação antiga"),
    "QUARANTINED_ROWS": ("Unreadable rows in quarantine", "Linhas ilegíveis em quarentena"),
    "RETURN_WITHOUT_INVOICE": ("Return without its invoice", "Devolução sem a nota"),
    "SHARED_TAX_ID": ("Customers with the same tax ID", "Clientes com o mesmo CNPJ"),
    "NO_TAX_ID": ("Customer without a tax ID", "Cliente sem CNPJ"),
    "NO_TARGET": ("Sale without a target", "Venda sem meta"),
    "INFERRED_CUSTOMER": ("Invoiced customer missing from the CRM", "Cliente faturado fora do CRM"),
    "UNEXPLAINED_DIFFERENCE": ("Difference without an explanation", "Diferença sem explicação"),
})

SEVERITIES = _names({
    "block": ("Blocks publication", "Bloqueia a publicação"),
    "warn": ("Warning", "Aviso"),
})

STATUSES = _names({
    "pass": ("Passed", "Passou"),
    "fail": ("Failed", "Falhou"),
})

_KINDS = {"term": TERMS, "reason": REASONS, "check": CHECKS, "severity": SEVERITIES, "status": STATUSES}


def label(kind: str, code: str, lang: str) -> str:
    """The name of *code* in *lang* ("en" or "pt"); an unknown kind, code or language raises KeyError."""
    return _KINDS[kind][code][lang]
