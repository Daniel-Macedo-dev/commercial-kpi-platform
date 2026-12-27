-- The copies that the line views leave out, one row per line of the source file.
select
    'erp_invoice_lines' as contract,
    period,
    batch_id,
    source_row,
    invoice_number,
    line_number,
    cast(null as text) as return_number,
    cast(null as text) as sales_rep_code,
    cast(null as text) as product_line_code
from ({{ ranked_lines('erp_invoice_lines') }}) as ranked
where copy_number > 1

union all

select 'erp_cancellations', period, batch_id, source_row, invoice_number, null, null, null, null
from ({{ ranked_lines('erp_cancellations') }}) as ranked
where copy_number > 1

union all

select 'erp_returns', period, batch_id, source_row, null, line_number, return_number, null, null
from ({{ ranked_lines('erp_returns') }}) as ranked
where copy_number > 1

union all

select 'targets', period, batch_id, source_row, null, null, null, sales_rep_code, product_line_code
from ({{ ranked_lines('targets') }}) as ranked
where copy_number > 1
