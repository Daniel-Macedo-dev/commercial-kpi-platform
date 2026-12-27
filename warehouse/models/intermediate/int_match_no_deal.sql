-- Valid invoiced amounts with no won deal behind them, one row per invoice.
select
    cast(null as text) as opportunity_id,
    invoice.invoice_number,
    invoice.month_start,
    min(invoice.sales_rep_code) as sales_rep_code,
    'NO_DEAL' as reason_code,
    cast(-sum(invoice.invoiced_amount) as numeric(14, 2)) as difference_amount
from {{ ref('int_deal_invoice') }} as invoice
where
    invoice.status = 'valid'
    and not exists (
        select 1 from {{ ref('fct_opportunity') }} as deal
        where deal.opportunity_id = invoice.deal_ref and deal.stage = 'won'
    )
group by invoice.invoice_number, invoice.month_start
having sum(invoice.invoiced_amount) <> 0
