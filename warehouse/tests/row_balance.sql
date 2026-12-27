-- For each current file: rows read = rows loaded + rows in quarantine, and rows loaded = lines in the model +
-- identical copies removed. The files that fail are written to the output, because dbt only shows their number.
{{ config(meta={'check_code': 'ROW_BALANCE'}) }}

{% set unbalanced_files %}
with source_lines as (
    select batch_id, source_row from {{ ref('int_invoice_line') }}
    union all
    select batch_id, source_row from {{ ref('int_cancellation') }}
    union all
    select batch_id, source_row from {{ ref('int_return_line') }}
    union all
    select distinct batch_id, source_row from {{ ref('int_target_cell') }}
    union all
    select batch_id, source_row from {{ ref('int_duplicate_line') }}
),

counted as (
    select batch_id, count(*) as lines_found
    from source_lines
    group by batch_id
)

select
    file_name,
    rows_read,
    rows_loaded,
    rows_quarantined,
    coalesce(lines_found, 0) as lines_found
from {{ ref('int_current_file') }}
left join counted using (batch_id)
where
    status = 'loaded'
    and (rows_read <> rows_loaded + rows_quarantined or rows_loaded <> coalesce(lines_found, 0))
{% endset %}

{% if execute %}
    {% for file in run_query(unbalanced_files) %}
        {% do log(
            'row_balance: ' ~ file['file_name'] ~ ' has ' ~ file['rows_read'] ~ ' rows read, '
            ~ file['rows_loaded'] ~ ' loaded, ' ~ file['rows_quarantined'] ~ ' in quarantine and '
            ~ file['lines_found'] ~ ' lines in the model or removed as copies',
            info=True
        ) %}
    {% endfor %}
{% endif %}

{{ unbalanced_files }}
