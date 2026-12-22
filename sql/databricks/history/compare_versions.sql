-- Rows of one table that differ between two Delta versions (D-166). scripts/time_travel.py fills
-- the placeholders. It passes only the columns both versions have. Databricks reads a version only
-- within 168 hours of its commit.
WITH older AS (
    SELECT
        ${shared_columns},
        ${row_key} AS row_key
    FROM ${history_table} VERSION AS OF ${before_version}
    WHERE ${row_filter}
),

newer AS (
    SELECT
        ${shared_columns},
        ${row_key} AS row_key
    FROM ${history_table} VERSION AS OF ${after_version}
    WHERE ${row_filter}
)

SELECT
    COALESCE(n.row_key, o.row_key) AS row_key,
    CASE
        WHEN o.row_key IS NULL THEN 'added'
        WHEN n.row_key IS NULL THEN 'removed'
        ELSE 'changed'
    END AS change_type,
    TO_JSON(STRUCT(o.*)) AS row_before,
    TO_JSON(STRUCT(n.*)) AS row_after
FROM older AS o
FULL OUTER JOIN newer AS n
    ON o.row_key = n.row_key
-- <=> treats two empty values as equal, so a row on one side only still differs.
WHERE NOT (TO_JSON(STRUCT(o.*)) <=> TO_JSON(STRUCT(n.*)))
ORDER BY row_key
