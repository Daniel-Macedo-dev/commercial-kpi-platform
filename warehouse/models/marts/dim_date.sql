with days as (
    select
        cast(day as date) as date_day,
        cast(date_trunc('month', day) as date) as month_start
    from generate_series(
        timestamp '2024-11-01',
        date_trunc('year', cast({{ as_of() }} as timestamp)) + interval '1 year - 1 day',
        interval '1 day'
    ) as day
)

select
    date_day,
    month_start,
    cast(extract(month from date_day) as integer) as month_number,
    cast(extract(quarter from date_day) as integer) as quarter,
    cast(extract(year from date_day) as integer) as year,
    {{ as_of() }} > {{ closes_on('month_start') }} as month_is_closed,
    {{ closes_on('month_start') }} as closes_on
from days
