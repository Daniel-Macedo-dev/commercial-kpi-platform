-- The invoice is looked up by its number alone: the returned line itself may be in quarantine.
with invoices as (
    select distinct on (invoice_number)
        invoice_number,
        customer_tax_id
    from {{ ref('int_invoice_line') }}
    order by invoice_number, line_number
)

select
    line.return_number,
    line.line_number,
    line.posted_on,
    customer.customer_key,
    line.product_code,
    product.product_line_code,
    line.sales_rep_code,
    line.units,
    line.gross_amount,
    line.discount_amount,
    line.tax_amount,
    line.gross_amount - line.discount_amount - line.tax_amount as net_amount,
    line.invoice_number,
    invoice.invoice_number is not null as invoice_found
from {{ ref('int_return_line') }} as line
left join invoices as invoice on invoice.invoice_number = line.invoice_number
left join {{ ref('dim_product') }} as product using (product_code)
left join {{ ref('dim_customer') }} as customer
    on
        customer.tax_id = invoice.customer_tax_id
        and line.posted_on between customer.valid_from and customer.valid_to
