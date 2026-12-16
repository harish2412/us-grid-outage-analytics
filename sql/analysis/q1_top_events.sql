-- Q1. The 20 largest outage events of 2022 to 2025 by customer-hours lost, with the storm that
-- best explains each one and the flags the findings footnote (D-123).
--
-- The second part shows the Los Angeles event of January 2025 as recorded and without the two
-- readings of about 739,000 on 2025-01-09 at 02:45 and 03:00 UTC. The plateau rule leaves them in
-- because too few counties jump that far in the same slots (D-148), and I keep them in the data
-- but do not trust them (D-130, D-141). Leaving them out skips them like a flagged reading, so
-- the event keeps its hours and loses their customer-hours and peak. Only this part reads silver,
-- and only that county's 2025 readings. The notes of the first part mark every unverified event
-- (D-141).
--
-- Runs on the dbt marts. Decimals are cast to a fixed scale so both engines print the same.
WITH totals AS (
    SELECT SUM(customer_hours_lost) AS all_customer_hours
    FROM workspace.outages_marts.fct_outage_events
),

ranked AS (
    SELECT
        e.*,
        ROW_NUMBER() OVER (ORDER BY e.customer_hours_lost DESC, e.event_id ASC) AS event_rank
    FROM workspace.outages_marts.fct_outage_events AS e
),

top_events AS (
    SELECT
        r.*,
        SUM(r.customer_hours_lost) OVER (ORDER BY r.event_rank) AS running_customer_hours
    FROM ranked AS r
    WHERE r.event_rank <= 20
),

la_event AS (
    SELECT *
    FROM ranked
    WHERE event_id = '06037-202501071930'
),

la_readings AS (
    SELECT
        s.reading_time,
        s.customers_out,
        s.reading_time >= TIMESTAMP '2025-01-09 02:45:00'
        AND s.reading_time <= TIMESTAMP '2025-01-09 03:00:00' AS in_jump
    FROM workspace.outages.silver_outages AS s
    INNER JOIN la_event AS e
        ON
            s.fips_code = e.fips_code
            AND s.reading_time >= e.event_start
            AND s.reading_time < e.event_end
    WHERE
        s.year = 2025
        AND s.state_abbr = 'CA'
        AND NOT (s.is_dropout OR s.is_spike OR s.is_implausible OR s.is_plateau)
        AND s.customers_out >= e.event_threshold
),

la_without AS (
    SELECT
        e.customer_hours_lost
        - SUM(CASE WHEN r.in_jump THEN LEAST(r.customers_out, e.county_customers) ELSE 0 END)
        * 15 / 60.0 AS customer_hours_lost,
        MAX(CASE WHEN NOT r.in_jump THEN r.customers_out END) AS peak_customers_out,
        SUM(CASE WHEN r.in_jump THEN 1 ELSE 0 END) AS jump_readings
    FROM la_event AS e
    CROSS JOIN la_readings AS r
    GROUP BY e.customer_hours_lost
),

la_rank_without AS (
    SELECT
        w.peak_customers_out,
        w.customer_hours_lost,
        w.jump_readings,
        1 + COUNT(o.event_id) AS event_rank
    FROM la_without AS w
    LEFT JOIN workspace.outages_marts.fct_outage_events AS o
        ON
            w.customer_hours_lost < o.customer_hours_lost
            AND o.event_id <> '06037-202501071930'
    GROUP BY w.peak_customers_out, w.customer_hours_lost, w.jump_readings
),

la_versions AS (
    SELECT
        1 AS row_order,
        'all' AS readings_kept,
        e.event_rank,
        e.peak_customers_out,
        e.customer_hours_lost,
        CAST(NULL AS BIGINT) AS jump_readings
    FROM la_event AS e
    UNION ALL
    SELECT
        2,
        'all but the two',
        event_rank,
        peak_customers_out,
        customer_hours_lost,
        jump_readings
    FROM la_rank_without
)

SELECT
    'top' AS part,
    t.event_rank AS row_order,
    CAST(NULL AS STRING) AS readings_kept,
    t.event_rank,
    t.event_id,
    c.county,
    t.state_abbr AS state,
    t.event_start,
    CAST(t.duration_hours AS DECIMAL(10, 2)) AS hours,
    t.peak_customers_out AS peak_out,
    CAST(t.peak_out_per_1000 / 10 AS DECIMAL(10, 1)) AS peak_share_pct,
    CAST(t.customer_hours_lost AS DECIMAL(18, 0)) AS customer_hours,
    CAST(NULL AS BIGINT) AS readings_left_out,
    s.storm_event_type AS storm_type,
    CAST(s.overlap_hours AS DECIMAL(10, 2)) AS overlap_hours,
    CAST(100 * t.running_customer_hours / o.all_customer_hours AS DECIMAL(10, 2)) AS running_share_pct,
    CONCAT_WS(
        ', ',
        CASE WHEN t.is_unverified THEN 'unverified peak' END,
        CASE WHEN t.peak_customers_out > t.county_customers THEN 'peak above customers' END,
        CASE WHEN c.denominator_source = 'mcc_referee' THEN 'customers from MCC' END,
        CASE WHEN c.geography_type = 'pr_region' THEN 'Puerto Rico region' END,
        CASE WHEN t.spans_dropout THEN 'dropout skipped' END,
        CASE WHEN t.spans_feed_gap THEN 'feed gap inside' END,
        CASE WHEN t.empty_hours > 0 THEN 'empty slots inside' END,
        CASE WHEN t.possible_frozen_feed THEN 'possible frozen feed' END,
        CASE WHEN s.match_approximate THEN 'approximate match' END
    ) AS notes
FROM top_events AS t
INNER JOIN workspace.outages_marts.fct_event_storm AS s
    ON t.event_id = s.event_id
INNER JOIN workspace.outages_marts.dim_county AS c
    ON t.fips_code = c.fips_code
CROSS JOIN totals AS o
UNION ALL
SELECT
    'la',
    v.row_order,
    v.readings_kept,
    v.event_rank,
    e.event_id,
    c.county,
    e.state_abbr,
    e.event_start,
    CAST(e.duration_hours AS DECIMAL(10, 2)),
    v.peak_customers_out,
    CAST(100.0 * LEAST(v.peak_customers_out, e.county_customers) / e.county_customers AS DECIMAL(10, 1)),
    CAST(v.customer_hours_lost AS DECIMAL(18, 0)),
    v.jump_readings,
    NULL,
    NULL,
    NULL,
    NULL
FROM la_versions AS v
CROSS JOIN la_event AS e
INNER JOIN workspace.outages_marts.dim_county AS c
    ON e.fips_code = c.fips_code
ORDER BY part DESC, row_order ASC
