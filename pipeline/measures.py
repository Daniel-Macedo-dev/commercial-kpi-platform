"""Every measure of the business, calculated here from the published tables (schema ``marts``) for all readers.

One query adds up what the published rows hold; the measures are then derived from those totals. Amounts and ratios are
``Decimal`` and not rounded: round them with ``round_half_up`` only when showing them. An empty measure is ``None``.
"""

from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from psycopg import sql
from psycopg.rows import dict_row

DIMENSIONS = ("month", "region_code", "channel_code", "sales_rep_code", "product_line_code")
FILTERS = (*DIMENSIONS, "product_code")

# One row for each thing that counts in some measure, all with the same columns. A column a row has nothing to say about
# is 0, or null where a measure has to tell "none" from 0. Region and channel are those of the rep on the row.
TOTALS = """
    with facts as (
        select
            'sale' as source, cast(date_trunc('month', invoice_date) as date) as month, sales_rep_code,
            product_line_code, product_code, invoice_number, gross_amount as gross, discount_amount as discount,
            tax_amount as tax, 0 as returned, units, cast(null as numeric) as target, 0 as won, 0 as lost,
            0 as crm_won, 0 as explained, 0 as unexplained
        from marts.fct_invoice_line
        where status = 'valid'
        union all
        select
            'return', cast(date_trunc('month', posted_on) as date), sales_rep_code, product_line_code, product_code,
            null, 0, 0, 0, net_amount, 0, null, 0, 0, 0, 0, 0
        from marts.fct_return_line
        union all
        select
            'target', month_start, sales_rep_code, product_line_code, null, null, 0, 0, 0, 0, 0, target_amount,
            0, 0, 0, 0, 0
        from marts.fct_target_month
        union all
        select
            'deal', cast(date_trunc('month', closed_on) as date), sales_rep_code, null, null, null, 0, 0, 0, 0, 0,
            null, cast(stage = 'won' as integer), cast(stage = 'lost' as integer),
            case when stage = 'won' then amount else 0 end, 0, 0
        from marts.fct_opportunity
        where stage in ('won', 'lost')
        union all
        select
            'match', month_start, sales_rep_code, null, null, null, 0, 0, 0, 0, 0, null, 0, 0, 0,
            case when is_explained then difference_amount else 0 end,
            case when is_explained then 0 else difference_amount end
        from marts.fct_crm_erp_match
    ),

    described as (
        select
            facts.*, rep.region_code, rep.channel_code,
            -- A target is set per month, rep and product line.
            count(target) over (partition by month, sales_rep_code, product_line_code) > 0 as has_target
        from facts
        inner join marts.dim_sales_rep as rep using (sales_rep_code)
    )

    select
        {groups}
        count(*) filter (where source in ('sale', 'return')) > 0 as has_sales,
        count(*) filter (where source in ('sale', 'deal', 'match')) > 0 as has_crm,
        sum(gross) as gross_sales,
        sum(discount) as discounts,
        sum(tax) as taxes,
        sum(returned) as returns,
        sum(units) as units,
        count(distinct invoice_number) as valid_invoices,
        sum(target) as target,
        sum(gross - discount - tax - returned) filter (where has_target) as net_sales_with_target,
        sum(won) as deals_won,
        sum(lost) as deals_lost,
        sum(crm_won) as crm_won_amount,
        sum(explained) as explained_difference,
        sum(unexplained) as unexplained_difference
    from described
    where {conditions}
    {grouping}
"""


def round_half_up(value, places):
    """``value`` with ``places`` decimals, halves away from zero; ``None`` stays ``None``."""
    return None if value is None else Decimal(value).quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP)


def published_as_of(connection):
    """The ``as_of`` date of the last published run, or ``None`` when no run is published."""
    row = connection.execute(
        "select as_of from ops.run where status = 'published' order by run_id desc limit 1"
    ).fetchone()
    return row[0] if row else None


def last_closed_month(connection):
    """The first day of the last closed month of ``marts.fct_month_close``, or ``None`` when no month is closed."""
    return connection.execute("select max(month_start) from marts.fct_month_close where is_closed").fetchone()[0]


def measures(connection, months, group_by=(), filters=None):
    """The measures of the selected months: one dictionary per group, or exactly one without ``group_by``.

    ``months`` is a list of first days of month. ``group_by`` takes the names of ``DIMENSIONS`` and ``filters`` those of
    ``FILTERS``; a filter value is one value, or a list, tuple or set of values. Any other name raises ``ValueError``.

    Each dictionary has the ``group_by`` names and every measure. A group appears when it has a valid sale, a return, a
    target, a closed deal or a comparison row; deals and comparison rows have no product, so they make no group and give
    no value under a product or product line.
    """
    group_by = tuple(group_by)
    filters = {name: _as_list(value) for name, value in (filters or {}).items()}
    unknown = [name for name in group_by if name not in DIMENSIONS] + [name for name in filters if name not in FILTERS]
    if unknown:
        raise ValueError(f"unknown names: {', '.join(map(repr, unknown))}")
    selected = set(months)
    if "month" in filters:
        selected &= set(filters.pop("month"))
    selected = sorted(selected)

    of_product = "product_code" in filters
    compared = not (of_product or "product_line_code" in filters or "product_line_code" in group_by)
    groups = _totals(connection, selected, group_by, filters, compared)

    # The time measures belong to one month, which may not be after the month of the published data.
    as_of = published_as_of(connection)
    latest = as_of.replace(day=1) if as_of else date.min
    last_selected = max((month for month in selected if month <= latest), default=None)
    references = [group["month"] if "month" in group_by else last_selected for group in groups]
    references = [month if month and month <= latest else None for month in references]
    others = tuple(name for name in group_by if name != "month")
    history = _net_sales_history(connection, {month for month in references if month}, others, filters)

    # The value at close is kept per month, for all sales of the month.
    closes = _month_closes(connection) if not filters and set(group_by) <= {"month"} else {}

    results = []
    for group, reference in zip(groups, references, strict=True):
        figures = {name: group[name] for name in group_by}
        figures.update(_sales(group))
        figures.update(_targets(group, figures["net_sales"], applies=not of_product))
        figures.update(_crm(group, figures["invoiced_amount"], applies=compared))
        figures.update(_time(history, tuple(group[name] for name in others), reference))
        of_group = [group["month"]] if "month" in group_by else selected
        at_close = closes.get(of_group[0]) if len(of_group) == 1 else None
        figures["net_sales_at_close"], figures["change_after_close"] = at_close or (None, None)
        results.append(figures)
    return results


def _as_list(value):
    return list(value) if isinstance(value, (list, tuple, set, frozenset)) else [value]


def _totals(connection, months, group_by, filters, compared):
    """The sums of the facts of ``months``, by the columns of ``group_by``. The names have been checked before."""
    columns = [sql.Identifier(name) for name in group_by]
    conditions = [sql.SQL("month = any(%s)")]
    conditions += [sql.SQL("{} = any(%s)").format(sql.Identifier(name)) for name in filters]
    if not compared:
        conditions.append(sql.SQL("source not in ('deal', 'match')"))
    query = sql.SQL(TOTALS).format(
        groups=sql.SQL("").join(column + sql.SQL(", ") for column in columns),
        conditions=sql.SQL(" and ").join(conditions),
        grouping=sql.SQL("group by {}").format(sql.SQL(", ").join(columns)) if columns else sql.SQL(""),
    )
    with connection.cursor(row_factory=dict_row) as cursor:
        return cursor.execute(query, [months, *filters.values()]).fetchall()


def _net_sales_history(connection, references, others, filters):
    """Net sales by (values of ``others``, month), for the months the time measures of ``references`` look at."""
    if not references:
        return {}
    months = {date(month.year, number, 1) for month in references for number in range(1, month.month + 1)}
    months |= {_year_before(month) for month in references}
    rows = _totals(connection, sorted(months), ("month", *others), filters, compared=False)
    return {
        (tuple(row[name] for name in others), row["month"]): _sales(row)["net_sales"]
        for row in rows
        if row["has_sales"]
    }


def _year_before(month):
    return month.replace(year=month.year - 1)


def _month_closes(connection):
    rows = connection.execute("select month_start, net_sales_at_close, change_after_close from marts.fct_month_close")
    return {month: (at_close, change) for month, at_close, change in rows}


def _ratio(numerator, denominator):
    if numerator is None or not denominator:
        return None
    return Decimal(numerator) / Decimal(denominator)


def _sales(totals):
    names = ("gross_sales", "discounts", "taxes", "returns", "units", "valid_invoices")
    sales = {name: totals[name] if totals["has_sales"] else None for name in names}
    net_sales = invoiced = None
    if totals["has_sales"]:
        invoiced = sales["gross_sales"] - sales["discounts"]
        net_sales = invoiced - sales["taxes"] - sales["returns"]
    return {
        **sales,
        "net_sales": net_sales,
        "invoiced_amount": invoiced,
        "discount_rate": _ratio(sales["discounts"], sales["gross_sales"]),
        "average_order_value": _ratio(invoiced, sales["valid_invoices"]),
        "average_price_per_unit": _ratio(invoiced, sales["units"]),
    }


def _targets(totals, net_sales, applies):
    names = ("target", "net_sales_with_target", "achievement", "gap_to_target", "net_sales_without_target")
    if not applies:
        return dict.fromkeys(names)
    target, with_target = totals["target"], None
    if target is not None:
        with_target = totals["net_sales_with_target"] or Decimal(0)
    return {
        "target": target,
        "net_sales_with_target": with_target,
        "achievement": _ratio(with_target, target),
        "gap_to_target": None if target is None else with_target - target,
        "net_sales_without_target": None if net_sales is None else net_sales - (with_target or 0),
    }


def _crm(totals, invoiced, applies):
    names = ("deals_won", "deals_lost", "crm_won_amount", "explained_difference", "unexplained_difference")
    if not (applies and totals["has_crm"]):
        return dict.fromkeys((*names, "crm_minus_erp", "win_rate"))
    crm = {name: totals[name] for name in names}
    return {
        **crm,
        "crm_minus_erp": crm["crm_won_amount"] - (invoiced or 0),
        "win_rate": _ratio(crm["deals_won"], crm["deals_won"] + crm["deals_lost"]),
    }


def _time(history, key, month):
    if month is None:
        return dict.fromkeys(("year_to_date", "same_month_last_year", "growth"))
    so_far = [history.get((key, date(month.year, number, 1))) for number in range(1, month.month + 1)]
    so_far = [amount for amount in so_far if amount is not None]
    last_year = history.get((key, _year_before(month)))
    growth = None
    if last_year is not None and last_year > 0:
        growth = (history.get((key, month)) or Decimal(0)) / last_year - 1
    return {
        "year_to_date": sum(so_far) if so_far else None,
        "same_month_last_year": last_year,
        "growth": growth,
    }
