{#-
    The lines of the current files of a contract, with copy_number: 1 for the line that counts, 2 and more for its
    identical copies, in the same file or in another one. Two lines are identical when every column of the contract is
    equal; partition by puts two nulls together. In a target workbook the line is the unit, so its months are
    compared as one value.

    The files are those of the date of the run. To choose lines for several dates at once, give a relation with the
    columns of the macro current_files: the lines then have its cutoff, and each date has its own copy numbers.
-#}
{% macro ranked_lines(contract, files_by_cutoff=none) -%}
    {#- Only the view of this contract is referenced: a model depends on what it reads, and on nothing else. -#}
    {%- if contract == 'erp_invoice_lines' -%}
        {%- set lines = ref('stg_erp__invoice_line') -%}
        {%- set columns = [
            'invoice_number', 'line_number', 'invoice_date', 'sales_rep_code', 'customer_tax_id', 'product_code',
            'units', 'unit_price', 'gross_amount', 'discount_amount', 'tax_amount', 'deal_ref'
        ] -%}
    {%- elif contract == 'erp_cancellations' -%}
        {%- set lines = ref('stg_erp__cancellation') -%}
        {%- set columns = ['invoice_number', 'cancelled_on'] -%}
    {%- elif contract == 'erp_returns' -%}
        {%- set lines = ref('stg_erp__return_line') -%}
        {%- set columns = [
            'return_number', 'line_number', 'posted_on', 'invoice_number', 'invoice_line_number', 'sales_rep_code',
            'product_code', 'units', 'gross_amount', 'discount_amount', 'tax_amount'
        ] -%}
    {%- elif contract == 'targets' -%}
        {%- set lines = '(' ~ workbook_lines() ~ ')' -%}
        {%- set columns = ['sales_rep_code', 'product_line_code', 'target_year', 'target_amounts'] -%}
    {%- endif -%}
    {%- set columns = columns | join(', ') -%}
    select
        {% if files_by_cutoff %}cutoff,{% endif %}
        batch_id,
        source_row,
        current_file.period,
        current_file.received_on,
        current_file.file_version,
        {{ columns }},
        row_number() over (
            partition by {% if files_by_cutoff %}cutoff, {% endif %}{{ columns }}
            order by current_file.received_on, batch_id, source_row
        ) as copy_number
    from {{ lines }} as line
    inner join {{ files_by_cutoff or ref('int_current_file') }} as current_file using (batch_id)
{%- endmacro %}


{#- One row per workbook line, with the amounts of its months as one value. -#}
{% macro workbook_lines() -%}
    select
        batch_id,
        source_row,
        sales_rep_code,
        product_line_code,
        target_year,
        jsonb_object_agg(month_start, target_amount) as target_amounts
    from {{ ref('stg_targets__target_cell') }}
    group by batch_id, source_row, sales_rep_code, product_line_code, target_year
{%- endmacro %}
