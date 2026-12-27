{#- Fails for each combination of values that more than one row has: the test of a key of several columns. -#}
{% test unique_combination(model, columns) %}
{{ config(meta={'check_code': 'UNIQUE_KEY'}) }}
select
    {{ columns | join(', ') }},
    count(*) as rows_with_key
from {{ model }}
group by {{ columns | join(', ') }}
having count(*) > 1
{% endtest %}
