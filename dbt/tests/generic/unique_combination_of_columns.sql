{% test unique_combination_of_columns(model, combination_of_columns) %}
SELECT {{ combination_of_columns | join(", ") }}, COUNT(*) AS rows_with_key
FROM {{ model }}
GROUP BY {{ combination_of_columns | join(", ") }}
HAVING COUNT(*) > 1
{% endtest %}
