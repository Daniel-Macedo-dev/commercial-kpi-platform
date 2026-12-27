select
    batch_id,
    source_row,
    period,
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
from ({{ ranked_lines('erp_invoice_lines') }}) as ranked
where copy_number = 1
