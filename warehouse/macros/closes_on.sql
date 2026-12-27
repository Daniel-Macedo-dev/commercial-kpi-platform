{#- The closing day of a month: day 10 of the next one. The month is closed when as_of is later than this day. -#}
{% macro closes_on(month_start) -%}
    cast({{ month_start }} + interval '1 month' as date) + 9
{%- endmacro %}
