select
    batch_id,
    source_row,
    file_week as period,
    received_on,
    file_version,
    return_number,
    line_number,
    posted_on,
    invoice_number,
    invoice_line_number,
    sales_rep_code,
    product_code,
    units,
    gross_amount,
    discount_amount,
    tax_amount
from {{ source('raw', 'erp_return_line') }}
