{#- The newest version of each CRM record, edited up to the end of the as_of day in São Paulo. -#}
{% macro latest_crm_version(relation, key) -%}
    {%- set key = key | join(', ') -%}
    select distinct on ({{ key }}) *
    from {{ relation }}
    where updated_at < cast({{ as_of() }} + 1 as timestamp) at time zone 'America/Sao_Paulo'
    order by {{ key }}, updated_at desc
{%- endmacro %}
