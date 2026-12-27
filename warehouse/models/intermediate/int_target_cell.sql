-- The cells of the workbook lines that count. An empty amount means that there is no target.
select
    batch_id,
    source_row,
    ranked.period,
    ranked.received_on,
    ranked.file_version,
    cell.sales_rep_code,
    cell.product_line_code,
    cell.target_year,
    cell.month_start,
    cell.target_amount
from ({{ ranked_lines('targets') }}) as ranked
inner join {{ ref('stg_targets__target_cell') }} as cell using (batch_id, source_row)
where ranked.copy_number = 1
