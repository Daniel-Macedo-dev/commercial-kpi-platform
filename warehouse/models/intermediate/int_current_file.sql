-- A rejected file can be the current one: it has no lines, and an older version does not take its place.
select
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
from ({{ current_files('(select ' ~ as_of() ~ ' as cutoff)') }}) as current_file
