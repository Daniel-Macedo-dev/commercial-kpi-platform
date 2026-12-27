-- A view, so that after a failed run the reader sees the new failed check beside the old tables.
{{ config(materialized='view') }}

select
    found.run_id,
    found.check_code,
    found.subject,
    found.severity,
    found.expected,
    found.found,
    found.status,
    found.detail,
    run.status as run_status,
    run.as_of,
    run.started_at,
    found.run_id = (select max(run_id) from {{ source('ops', 'run') }}) as is_latest_run
from {{ source('ops', 'quality_check') }} as found
inner join {{ source('ops', 'run') }} as run using (run_id)
