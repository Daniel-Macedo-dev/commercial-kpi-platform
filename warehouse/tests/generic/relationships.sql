{#- The built-in test, with the code of its check. -#}
{% test relationships(model, column_name, to, field) %}
    {{ config(meta={'check_code': 'ORPHAN_KEY'}) }}
    {%- set macro = adapter.dispatch('test_relationships', 'dbt') %}
    {{ macro(model, column_name, to, field) }}
{% endtest %}
