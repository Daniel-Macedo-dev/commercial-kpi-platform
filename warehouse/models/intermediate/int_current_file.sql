-- A rejected file can be the current one: it has no lines, and an older version does not take its place.
select distinct on (contract, period)
    contract,
    period,
    batch_id,
    file_version,
    received_on,
    status,
    file_name,
    rows_read,
    rows_loaded,
    rows_quarantined
from {{ source('ops', 'load_batch') }}
where
    contract in ('erp_invoice_lines', 'erp_cancellations', 'erp_returns', 'targets')
    and received_on <= {{ as_of() }}
order by contract, period, file_version desc, received_on desc, batch_id desc
