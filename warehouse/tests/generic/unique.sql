{#- The built-in test, with the code of its check. A key of the source files says KEY_CONFLICT in its own config. -#}
{% test unique(model, column_name) %}
    {{ config(meta={'check_code': 'UNIQUE_KEY'}) }}
    {%- set macro = adapter.dispatch('test_unique', 'dbt') %}
    {{ macro(model, column_name) }}
{% endtest %}
