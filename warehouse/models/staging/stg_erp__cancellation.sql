select
    batch_id,
    source_row,
    file_week as period,
    received_on,
    file_version,
    invoice_number,
    cancelled_on
from {{ source('raw', 'erp_cancellation') }}
