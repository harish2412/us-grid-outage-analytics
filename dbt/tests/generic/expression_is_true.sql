{# Fails on every row where the expression is false. A NULL result passes, like COUNT_IF in the
   quality gates. #}
{% test expression_is_true(model, expression) %}
SELECT *
FROM {{ model }}
WHERE NOT ({{ expression }})
{% endtest %}
