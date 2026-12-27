select
    batch_id,
    source_row,
    month_start,
    received_on,
    file_version,
    sales_rep_code,
    product_line_code,
    target_year,
    target_amount
from {{ source('raw', 'target_cell') }}
