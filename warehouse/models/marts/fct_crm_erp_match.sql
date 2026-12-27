with differences as (
    select * from {{ ref('int_match_uninvoiced') }}
    union all
    select * from {{ ref('int_match_timing') }}
    union all
    select * from {{ ref('int_match_difference') }}
    union all
    select * from {{ ref('int_match_no_deal') }}
),

lowest_invoices as (
    select
        deal_ref as opportunity_id,
        min(invoice_number collate "C") as invoice_number
    from {{ ref('int_deal_invoice') }}
    where status = 'valid'
    group by deal_ref
),

-- A won deal without any difference has one row of 0.00, with its lowest invoice number.
matched as (
    select
        deal.opportunity_id,
        lowest.invoice_number,
        cast(date_trunc('month', deal.closed_on) as date) as month_start,
        deal.sales_rep_code,
        'MATCHED' as reason_code,
        cast(0 as numeric(14, 2)) as difference_amount
    from {{ ref('fct_opportunity') }} as deal
    left join lowest_invoices as lowest using (opportunity_id)
    where
        deal.stage = 'won'
        and not exists (select 1 from differences where differences.opportunity_id = deal.opportunity_id)
),

comparison as (
    select * from differences
    union all
    select * from matched
)

select
    md5(
        coalesce(opportunity_id, '') || '|' || coalesce(invoice_number, '') || '|' || reason_code || '|'
        || to_char(month_start, 'YYYY-MM-DD')
    ) as match_key,
    month_start,
    opportunity_id,
    cast(invoice_number as text) as invoice_number,
    sales_rep_code,
    reason_code,
    cast(difference_amount as numeric(14, 2)) as difference_amount,
    reason_code <> 'AMOUNT_DIFFERS' as is_explained
from comparison
