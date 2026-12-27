-- The workbook of the next year arrives in December. Its months appear when dim_date reaches that year.
select
    month_start,
    sales_rep_code,
    product_line_code,
    target_amount
from {{ ref('int_target_cell') }}
where
    target_amount is not null
    and month_start <= (select max(date_day) from {{ ref('dim_date') }})
