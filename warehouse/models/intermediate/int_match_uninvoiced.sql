-- Won deals without a valid invoice: the whole amount is missing in the closing month.
select
    deal.opportunity_id,
    cast(null as text) as invoice_number,
    cast(date_trunc('month', deal.closed_on) as date) as month_start,
    deal.sales_rep_code,
    case
        when exists (
            select 1 from {{ ref('int_deal_invoice') }} as invoice
            where invoice.deal_ref = deal.opportunity_id and invoice.status = 'cancelled'
        ) then 'INVOICE_CANCELLED'
        else 'NOT_INVOICED'
    end as reason_code,
    deal.amount as difference_amount
from {{ ref('fct_opportunity') }} as deal
where
    deal.stage = 'won'
    and deal.amount <> 0
    and not exists (
        select 1 from {{ ref('int_deal_invoice') }} as invoice
        where invoice.deal_ref = deal.opportunity_id and invoice.status = 'valid'
    )
