-- Net sales by month in the published tables equal those of the current lines, before any join.
{{ config(meta={'check_code': 'NET_SALES_BALANCE'}) }}

with marts as (
    select invoice_date as day, gross_amount - discount_amount - tax_amount as net_amount
    from {{ ref('fct_invoice_line') }}
    where status = 'valid'
    union all
    select posted_on, -net_amount
    from {{ ref('fct_return_line') }}
),

lines as (
    select invoice_date as day, gross_amount - discount_amount - tax_amount as net_amount
    from {{ ref('int_invoice_line') }}
    where invoice_number not in (select invoice_number from {{ ref('int_cancellation') }})
    union all
    select posted_on, -(gross_amount - discount_amount - tax_amount)
    from {{ ref('int_return_line') }}
),

in_marts as (
    select cast(date_trunc('month', day) as date) as month_start, sum(net_amount) as net_sales
    from marts
    group by 1
),

in_lines as (
    select cast(date_trunc('month', day) as date) as month_start, sum(net_amount) as net_sales
    from lines
    group by 1
)

select month_start, in_marts.net_sales as found, in_lines.net_sales as expected
from in_marts
full join in_lines using (month_start)
where in_marts.net_sales is distinct from in_lines.net_sales
