-- The joins to dimensions keep every line: a line without its dimension row fails a test instead of disappearing.
select
    line.invoice_number,
    line.line_number,
    line.invoice_date,
    customer.customer_key,
    line.product_code,
    product.product_line_code,
    line.sales_rep_code,
    line.units,
    line.unit_price,
    line.gross_amount,
    line.discount_amount,
    line.tax_amount,
    case when cancellation.invoice_number is null then 'valid' else 'cancelled' end as status,
    cancellation.cancelled_on,
    line.deal_ref,
    line.received_on,
    line.file_version
from {{ ref('int_invoice_line') }} as line
left join {{ ref('int_cancellation') }} as cancellation using (invoice_number)
left join {{ ref('dim_product') }} as product using (product_code)
left join {{ ref('dim_customer') }} as customer
    on
        customer.tax_id = line.customer_tax_id
        and line.invoice_date between customer.valid_from and customer.valid_to
