-- What was invoiced for each deal, by invoice, month and product. The deal is named on the line, not on the invoice.
-- Lines without a deal have an empty deal_ref, which names no deal.
select
    coalesce(deal_ref, '') as deal_ref,
    invoice_number,
    cast(date_trunc('month', invoice_date) as date) as month_start,
    product_code,
    status,
    min(sales_rep_code) as sales_rep_code,
    cast(sum(units) as integer) as units,
    cast(sum(gross_amount - discount_amount) as numeric(14, 2)) as invoiced_amount
from {{ ref('fct_invoice_line') }}
group by 1, 2, 3, 4, 5
