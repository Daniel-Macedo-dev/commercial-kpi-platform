-- Invoices of a won deal in another month than the closing: added to the closing month, taken from the invoice month.
with other_month as (
    select
        deal.opportunity_id,
        invoice.invoice_number,
        cast(date_trunc('month', deal.closed_on) as date) as closing_month,
        invoice.month_start as invoice_month,
        min(invoice.sales_rep_code) as sales_rep_code,
        sum(invoice.invoiced_amount) as amount
    from {{ ref('fct_opportunity') }} as deal
    inner join {{ ref('int_deal_invoice') }} as invoice on invoice.deal_ref = deal.opportunity_id
    where
        deal.stage = 'won'
        and invoice.status = 'valid'
        and invoice.month_start <> cast(date_trunc('month', deal.closed_on) as date)
    group by 1, 2, 3, 4
)

select
    opportunity_id,
    invoice_number,
    side.month_start,
    min(sales_rep_code) as sales_rep_code,
    'TIMING' as reason_code,
    cast(sum(side.amount) as numeric(14, 2)) as difference_amount
from other_month
cross join lateral (values (closing_month, amount), (invoice_month, -amount)) as side (month_start, amount)
group by opportunity_id, invoice_number, side.month_start
having sum(side.amount) <> 0
