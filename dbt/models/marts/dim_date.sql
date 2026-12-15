-- Whole calendar years from the first event start to the last event end, so Power BI can mark it
-- as a date table. Dates are UTC days, like every time in the pipeline (D-017).
WITH bounds AS (
    SELECT
        MIN(EXTRACT(YEAR FROM event_start)) AS first_year,
        MAX(EXTRACT(YEAR FROM event_end)) AS last_year
    FROM {{ source('outages', 'gold_outage_events') }}
),

digits AS (
    SELECT 0 AS d UNION ALL SELECT 1 UNION ALL SELECT 2 UNION ALL SELECT 3 UNION ALL SELECT 4
    UNION ALL SELECT 5 UNION ALL SELECT 6 UNION ALL SELECT 7 UNION ALL SELECT 8 UNION ALL SELECT 9
),

-- 0 to 9,999 days, about 27 years.
numbers AS (
    SELECT ones.d + 10 * tens.d + 100 * hundreds.d + 1000 * thousands.d AS n
    FROM digits AS ones
    CROSS JOIN digits AS tens
    CROSS JOIN digits AS hundreds
    CROSS JOIN digits AS thousands
),

first_day AS (
    SELECT
        CAST(CONCAT(CAST(first_year AS {{ dbt.type_string() }}), '-01-01') AS DATE) AS day_zero,
        last_year
    FROM bounds
),

days AS (
    SELECT CAST({{ dbt.dateadd('day', 'n.n', 'f.day_zero') }} AS DATE) AS date_day, f.last_year
    FROM numbers AS n
    CROSS JOIN first_day AS f
),

calendar AS (
    SELECT
        date_day,
        EXTRACT(YEAR FROM date_day) AS year,
        EXTRACT(QUARTER FROM date_day) AS quarter,
        EXTRACT(MONTH FROM date_day) AS month,
        EXTRACT(DAY FROM date_day) AS day_of_month,
        -- 2000-01-03 was a Monday. Engines number weekdays differently, so count from it.
        {{ dbt.datediff("CAST('2000-01-03' AS DATE)", 'date_day', 'day') }} % 7 + 1 AS iso_day_of_week
    FROM days
    WHERE EXTRACT(YEAR FROM date_day) <= last_year
)

SELECT
    date_day,
    CAST(year AS INT) AS year,
    CAST(quarter AS INT) AS quarter,
    CAST(month AS INT) AS month,
    CASE month
        WHEN 1 THEN 'January' WHEN 2 THEN 'February' WHEN 3 THEN 'March'
        WHEN 4 THEN 'April' WHEN 5 THEN 'May' WHEN 6 THEN 'June'
        WHEN 7 THEN 'July' WHEN 8 THEN 'August' WHEN 9 THEN 'September'
        WHEN 10 THEN 'October' WHEN 11 THEN 'November' WHEN 12 THEN 'December'
    END AS month_name,
    CAST(day_of_month AS INT) AS day_of_month,
    CAST(iso_day_of_week AS INT) AS iso_day_of_week,
    CASE iso_day_of_week
        WHEN 1 THEN 'Monday' WHEN 2 THEN 'Tuesday' WHEN 3 THEN 'Wednesday' WHEN 4 THEN 'Thursday'
        WHEN 5 THEN 'Friday' WHEN 6 THEN 'Saturday' WHEN 7 THEN 'Sunday'
    END AS day_name,
    iso_day_of_week >= 6 AS is_weekend
FROM calendar
