select
    batch_id,
    source_row,
    period,
    received_on,
    file_version,
    invoice_number,
    cancelled_on
from ({{ ranked_lines('erp_cancellations') }}) as ranked
where copy_number = 1
