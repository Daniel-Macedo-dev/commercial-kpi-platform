-- In every month the rows of the comparison add up to the CRM won amount minus the invoiced amount.
{{ config(meta={'check_code': 'COMPARISON_RESIDUAL'}) }}

with comparison as (
    select
        month_start,
        sum(difference_amount) as amount
    from {{ ref('fct_crm_erp_match') }}
    group by month_start
),

won as (
    select
        cast(date_trunc('month', closed_on) as date) as month_start,
        sum(amount) as amount
    from {{ ref('fct_opportunity') }}
    where stage = 'won'
    group by 1
),

invoiced as (
    select
        cast(date_trunc('month', invoice_date) as date) as month_start,
        sum(gross_amount - discount_amount) as amount
    from {{ ref('fct_invoice_line') }}
    where status = 'valid'
    group by 1
),

expected as (
    select
        month_start,
        coalesce(won.amount, 0) - coalesce(invoiced.amount, 0) as amount
    from won
    full join invoiced using (month_start)
)

select
    month_start,
    comparison.amount as found,
    expected.amount as expected
from comparison
full join expected using (month_start)
where coalesce(comparison.amount, 0) <> coalesce(expected.amount, 0)
