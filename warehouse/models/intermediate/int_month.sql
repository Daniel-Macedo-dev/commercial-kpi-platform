-- From the first month with a delivery, an invoice or a return to the month of the run, without gaps.
with first_days as (
    select min(received_on) as first_day
    from {{ source('ops', 'load_batch') }}
    where
        contract in ('erp_invoice_lines', 'erp_cancellations', 'erp_returns')
        and received_on <= {{ as_of() }}
    union all
    select min(invoice_date) from {{ ref('int_invoice_line') }}
    union all
    select min(posted_on) from {{ ref('int_return_line') }}
),

months as (
    select
        cast(
            generate_series(
                date_trunc('month', cast(min(first_day) as timestamp)),
                cast({{ as_of() }} as timestamp),
                interval '1 month'
            ) as date
        ) as month_start
    from first_days
)

select
    month_start,
    {{ closes_on('month_start') }} as closes_on,
    {{ as_of() }} > {{ closes_on('month_start') }} as is_closed
from months
