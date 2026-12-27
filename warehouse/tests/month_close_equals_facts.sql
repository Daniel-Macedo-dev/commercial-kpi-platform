-- Net sales now, which is computed with the values at close, equals the sum of the published lines of each month.
-- A month with lines and no row fails too.
{{ config(meta={'check_code': 'NET_SALES_BALANCE'}) }}

with amounts as (
    select invoice_date as day, gross_amount - discount_amount - tax_amount as net_amount
    from {{ ref('fct_invoice_line') }}
    where status = 'valid'
    union all
    select posted_on, -net_amount
    from {{ ref('fct_return_line') }}
),

months as (
    select cast(date_trunc('month', day) as date) as month_start, sum(net_amount) as net_sales
    from amounts
    group by 1
)

select month_start, net_sales_now, net_sales
from {{ ref('fct_month_close') }}
full join months using (month_start)
where net_sales_now is null or net_sales_now <> coalesce(net_sales, 0)
