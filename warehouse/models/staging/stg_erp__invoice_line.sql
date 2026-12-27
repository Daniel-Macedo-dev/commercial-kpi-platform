select
    batch_id,
    source_row,
    file_week as period,
    received_on,
    file_version,
    invoice_number,
    line_number,
    invoice_date,
    sales_rep_code,
    customer_tax_id,
    product_code,
    units,
    unit_price,
    gross_amount,
    discount_amount,
    tax_amount,
    deal_ref
from {{ source('raw', 'erp_invoice_line') }}
