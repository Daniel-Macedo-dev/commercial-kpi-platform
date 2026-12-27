-- Won deals whose valid invoices, of any month, do not add up to the amount of the deal. The part that the units not
-- invoiced explain is PARTIAL_INVOICE; the rest is AMOUNT_DIFFERS. Both go in the closing month.
with invoices as (
    select *
    from {{ ref('int_deal_invoice') }}
    where status = 'valid'
),

invoiced as (
    select
        deal_ref as opportunity_id,
        sum(invoiced_amount) as amount
    from invoices
    group by deal_ref
),

invoiced_products as (
    select
        deal_ref as opportunity_id,
        product_code,
        sum(units) as units
    from invoices
    group by deal_ref, product_code
),

-- Each item is rounded to the cent before the sum.
missing as (
    select
        item.opportunity_id,
        count(*) as items,
        sum(round(item.amount * greatest(item.units - coalesce(sold.units, 0), 0) / item.units, 2)) as amount
    from {{ ref('int_deal_item') }} as item
    left join invoiced_products as sold using (opportunity_id, product_code)
    group by item.opportunity_id
),

differences as (
    select
        deal.opportunity_id,
        cast(date_trunc('month', deal.closed_on) as date) as month_start,
        deal.sales_rep_code,
        missing.items,
        missing.amount as partial_amount,
        deal.amount - invoiced.amount - missing.amount as rest
    from {{ ref('fct_opportunity') }} as deal
    inner join invoiced using (opportunity_id)
    inner join missing using (opportunity_id)
    where deal.stage = 'won' and deal.amount <> invoiced.amount
),

-- A rest of at most one cent per item of the deal comes from rounding, when something is missing.
split as (
    select
        *,
        partial_amount <> 0 and abs(rest) <= 0.01 * items as is_rounding
    from differences
)

select
    split.opportunity_id,
    cast(null as text) as invoice_number,
    split.month_start,
    split.sales_rep_code,
    part.reason_code,
    cast(part.amount as numeric(14, 2)) as difference_amount
from split
cross join lateral (
    values
    ('PARTIAL_INVOICE', case when is_rounding then partial_amount + rest else partial_amount end),
    ('AMOUNT_DIFFERS', case when is_rounding then 0 else rest end)
) as part (reason_code, amount)
where part.amount <> 0
