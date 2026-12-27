{#-
    The file that counts for each contract and period on each date: the highest version received until then, also when
    it is rejected. The argument is a relation with the column cutoff, one row per date.
-#}
{% macro current_files(dates) -%}
    select distinct on (cutoff, contract, period)
        cutoff,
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
    inner join {{ dates }} as cutoffs on received_on <= cutoff
    where contract in ('erp_invoice_lines', 'erp_cancellations', 'erp_returns', 'targets')
    order by cutoff, contract, period, file_version desc, received_on desc, batch_id desc
{%- endmacro %}
