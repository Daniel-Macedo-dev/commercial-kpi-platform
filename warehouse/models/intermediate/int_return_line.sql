select
    batch_id,
    source_row,
    period,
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
from ({{ ranked_lines('erp_returns') }}) as ranked
where copy_number = 1
