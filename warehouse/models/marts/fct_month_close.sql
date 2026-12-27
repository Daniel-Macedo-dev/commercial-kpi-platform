with net_sales as (
    select * from {{ ref('int_month_net_sales') }}
),

months as (
    select
        month.month_start,
        month.closes_on,
        month.is_closed,
        -- An open month has no value at close; a closed one without lines has 0.00.
        case when month.is_closed then coalesce(at_close.net_sales, 0) end as net_sales_at_close,
        coalesce(at_run.net_sales, 0) as net_sales_now
    from {{ ref('int_month') }} as month
    left join net_sales as at_close
        on at_close.month_start = month.month_start and at_close.cutoff = month.closes_on
    left join net_sales as at_run
        on at_run.month_start = month.month_start and at_run.cutoff = {{ as_of() }}
)

select
    month_start,
    closes_on,
    is_closed,
    net_sales_at_close,
    net_sales_now,
    net_sales_now - net_sales_at_close as change_after_close
from months
