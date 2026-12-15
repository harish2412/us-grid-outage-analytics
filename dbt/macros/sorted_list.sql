{# A text list of a column's values in sorted order. dbt.listagg ignores the order on Databricks,
   so the list would change between runs. #}
{% macro sorted_list(column, delimiter=", ") %}
    {{ return(adapter.dispatch("sorted_list")(column, delimiter)) }}
{% endmacro %}

{% macro default__sorted_list(column, delimiter) %}
    STRING_AGG({{ column }}, '{{ delimiter }}' ORDER BY {{ column }})
{% endmacro %}

{% macro databricks__sorted_list(column, delimiter) %}
    ARRAY_JOIN(ARRAY_SORT(COLLECT_LIST({{ column }})), '{{ delimiter }}')
{% endmacro %}
