{#- The date of the run. It has no default: a forgotten date must stop the build, not change its numbers. -#}
{% macro as_of() -%}
    {%- if not var('as_of', none) -%}
        {{ exceptions.raise_compiler_error(
            "The variable as_of is missing: it is the date of the run. Use python -m pipeline.build, "
            ~ "or give dbt --vars '{\"as_of\": \"2026-04-27\"}'."
        ) }}
    {%- endif -%}
    cast('{{ var("as_of") }}' as date)
{%- endmacro %}
