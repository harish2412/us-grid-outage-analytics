-- Expected values for 10_report_numbers.dax, computed with DuckDB from the gold exports, not from the model.
-- Run it from the repo root as described in docs/runbook.md. It covers the numbers the redesign put on
-- screen that no other check holds (D-151).
WITH events AS (
    SELECT * FROM 'data/gold_exports/fct_outage_events.parquet'
),

predictions AS (
    SELECT * FROM 'data/gold_exports/fct_restoration_predictions.parquet'
),

counties AS (
    SELECT fips_code, county FROM read_csv('data/gold_exports/summary/dim_county.csv', all_varchar = TRUE)
),

cohort AS (
    SELECT
        year,
        SUM(customer_hours_lost) AS hours,
        SUM(events) AS events,
        SUM(customer_hours_lost) / SUM(customers) * 1000 AS per_1k
    FROM 'data/gold_exports/fct_county_year.parquet'
    WHERE in_fixed_cohort
    GROUP BY year
),

matched AS (
    SELECT
        YEAR(event_start_date) AS year,
        SUM(CASE WHEN is_matched THEN customer_hours_lost ELSE 0 END) / SUM(customer_hours_lost) AS share
    FROM events
    GROUP BY YEAR(event_start_date)
),

changes AS (
    SELECT
        cur.year,
        (cur.per_1k / prev.per_1k - 1) * 100 AS per_1k_change,
        (cur.hours / prev.hours - 1) * 100 AS hours_change,
        (cur.events / prev.events - 1) * 100 AS events_change,
        (m_cur.share - m_prev.share) * 100 AS matched_points
    FROM cohort AS cur
    INNER JOIN cohort AS prev ON cur.year - 1 = prev.year
    INNER JOIN matched AS m_cur ON cur.year = m_cur.year
    INNER JOIN matched AS m_prev ON prev.year = m_prev.year
),

stops AS (
    SELECT * FROM (
        VALUES
        (1, 'TX', DATE '2024-07-08', DATE '2024-07-09'),
        (2, 'FL', DATE '2024-08-05', DATE '2024-08-09'),
        (2, 'GA', DATE '2024-08-05', DATE '2024-08-09'),
        (3, 'LA', DATE '2024-09-11', DATE '2024-09-12'),
        (4, 'SC', DATE '2024-09-26', DATE '2024-09-28'),
        (4, 'GA', DATE '2024-09-26', DATE '2024-09-28'),
        (4, 'NC', DATE '2024-09-26', DATE '2024-09-28'),
        (4, 'FL', DATE '2024-09-26', DATE '2024-09-28'),
        (5, 'FL', DATE '2024-10-09', DATE '2024-10-11'),
        (6, NULL, DATE '2024-01-01', DATE '2024-12-31')
    ) AS t (stop_order, state_abbr, start_date, end_date)
),

stop_events AS (
    SELECT
        s.stop_order,
        e.event_id,
        e.fips_code,
        e.state_abbr,
        e.customer_hours_lost,
        e.is_matched
    FROM stops AS s
    INNER JOIN events AS e
        ON
            e.event_start_date BETWEEN s.start_date AND s.end_date
            AND (s.state_abbr IS NULL OR e.state_abbr = s.state_abbr)
),

stop_totals AS (
    SELECT
        stop_order,
        SUM(customer_hours_lost) AS hours,
        COUNT(*) AS events,
        SUM(CASE WHEN is_matched THEN customer_hours_lost ELSE 0 END) / SUM(customer_hours_lost) * 100 AS matched_pct
    FROM stop_events
    GROUP BY stop_order
),

stop_largest AS (
    SELECT
        se.stop_order,
        c.county || ', ' || se.state_abbr AS county,
        se.customer_hours_lost,
        ROW_NUMBER() OVER (PARTITION BY se.stop_order ORDER BY se.customer_hours_lost DESC, se.event_id ASC) AS place
    FROM stop_events AS se
    INNER JOIN counties AS c ON se.fips_code = c.fips_code
),

months AS (
    SELECT
        DATE_TRUNC('month', event_start_date) AS month_start,
        SUM(customer_hours_lost) AS hours
    FROM events
    GROUP BY DATE_TRUNC('month', event_start_date)
),

month_worst AS (
    SELECT
        DATE_TRUNC('month', e.event_start_date) AS month_start,
        c.county || ', ' || e.state_abbr AS county,
        ROW_NUMBER() OVER (
            PARTITION BY DATE_TRUNC('month', e.event_start_date) ORDER BY e.customer_hours_lost DESC, e.event_id ASC
        ) AS place
    FROM events AS e
    INNER JOIN counties AS c ON e.fips_code = c.fips_code
),

storm_names AS (
    SELECT * FROM (
        VALUES
        (DATE '2022-09-01', 'Fiona and Ian'),
        (DATE '2022-12-01', 'Elliott'),
        (DATE '2023-02-01', 'Michigan ice'),
        (DATE '2024-07-01', 'Beryl'),
        (DATE '2024-09-01', 'Helene'),
        (DATE '2024-10-01', 'Milton')
    ) AS t (month_start, storm)
),

marked_months AS (
    SELECT
        m.month_start,
        m.hours,
        n.storm,
        w.county
    FROM months AS m
    INNER JOIN month_worst AS w ON m.month_start = w.month_start AND w.place = 1
    LEFT JOIN storm_names AS n ON m.month_start = n.month_start
    WHERE m.hours >= 125000000 OR m.month_start = DATE '2022-12-01'
),

-- A county name gives way to a larger marked month next to it, so the labels do not collide
crowded_months AS (
    SELECT DISTINCT m.month_start
    FROM marked_months AS m
    INNER JOIN marked_months AS n
        ON
            n.month_start IN (m.month_start - INTERVAL 1 MONTH, m.month_start + INTERVAL 1 MONTH)
            AND n.hours > m.hours
),

labelled_months AS (
    SELECT
        m.month_start,
        m.hours,
        COALESCE(m.storm, m.county) AS label
    FROM marked_months AS m
    LEFT JOIN crowded_months AS c ON m.month_start = c.month_start
    WHERE m.storm IS NOT NULL OR c.month_start IS NULL
),

default_event AS (
    SELECT e.*
    FROM events AS e
    WHERE
        YEAR(e.event_start_date) = 2025
        AND NOT e.is_unverified
        AND EXISTS (SELECT 1 FROM predictions AS p WHERE p.event_id = e.event_id AND NOT p.is_suspect)
    ORDER BY e.customer_hours_lost DESC, e.event_id ASC
    LIMIT 1
),

rows AS (
    SELECT 'change ' || year || ' cohort hours per 1k pct' AS item, PRINTF('%.1f', ROUND(per_1k_change, 1)) AS value
    FROM changes
    UNION ALL
    SELECT 'change ' || year || ' cohort customer-hours pct', PRINTF('%.1f', ROUND(hours_change, 1)) FROM changes
    UNION ALL
    SELECT 'change ' || year || ' cohort events pct', PRINTF('%.1f', ROUND(events_change, 1)) FROM changes
    UNION ALL
    SELECT 'change ' || year || ' matched points', PRINTF('%.1f', ROUND(matched_points, 1)) FROM changes
    UNION ALL
    SELECT 'story ' || stop_order || ' customer-hours', PRINTF('%.0f', ROUND(hours, 0)) FROM stop_totals
    UNION ALL
    SELECT 'story ' || stop_order || ' events', CAST(events AS VARCHAR) FROM stop_totals
    UNION ALL
    SELECT 'story ' || stop_order || ' matched pct', PRINTF('%.1f', ROUND(matched_pct, 1)) FROM stop_totals
    UNION ALL
    SELECT 'story ' || stop_order || ' largest event', county FROM stop_largest WHERE place = 1
    UNION ALL
    SELECT 'story ' || stop_order || ' largest customer-hours', PRINTF('%.0f', ROUND(customer_hours_lost, 0))
    FROM stop_largest WHERE place = 1
    UNION ALL
    SELECT 'month ' || STRFTIME(month_start, '%Y-%m') || ' customer-hours', PRINTF('%.0f', ROUND(hours, 0))
    FROM labelled_months
    UNION ALL
    SELECT 'month ' || STRFTIME(month_start, '%Y-%m') || ' label', label FROM labelled_months
    UNION ALL
    SELECT 'event default id', event_id FROM default_event
    UNION ALL
    SELECT 'event default start', STRFTIME(event_start, '%Y-%m-%d %H:%M') FROM default_event
    UNION ALL
    SELECT 'event default hours', PRINTF('%.2f', duration_hours) FROM default_event
    UNION ALL
    SELECT 'event default peak', CAST(peak_customers_out AS VARCHAR) FROM default_event
    UNION ALL
    SELECT 'event default customer-hours', PRINTF('%.0f', ROUND(customer_hours_lost, 0)) FROM default_event
    UNION ALL
    SELECT 'event default storm type', storm_event_type FROM default_event
    UNION ALL
    SELECT 'event default spans dropout', CAST(spans_dropout AS VARCHAR) FROM default_event
)

SELECT
    item AS "Item",
    value AS "Value"
FROM rows
ORDER BY item
