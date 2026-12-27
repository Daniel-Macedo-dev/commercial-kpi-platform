-- The joins to dimensions keep every deal: a deal without its dimension row fails a test instead of disappearing.
with deals as (
    select
        opportunity_id,
        account_id,
        sales_rep_code,
        stage,
        cast(created_at at time zone 'America/Sao_Paulo' as date) as created_on,
        cast(closed_at at time zone 'America/Sao_Paulo' as date) as closed_on
    from {{ ref('int_crm_opportunity') }}
),

amounts as (
    select
        opportunity_id,
        sum(amount) as amount
    from {{ ref('int_deal_item') }}
    group by opportunity_id
)

select
    deal.opportunity_id,
    customer.customer_key,
    deal.sales_rep_code,
    deal.stage,
    deal.created_on,
    deal.closed_on,
    cast(amounts.amount as numeric(14, 2)) as amount
from deals as deal
left join amounts using (opportunity_id)
left join {{ ref('int_customer_account') }} as account using (account_id)
left join {{ ref('dim_customer') }} as customer
    on
        customer.customer_id = account.customer_id
        and coalesce(deal.closed_on, deal.created_on) between customer.valid_from and customer.valid_to
