-- Q1. The 20 largest outage events of 2022 to 2025 by customer-hours lost, with the storm that
-- best explains each one and the flags the findings footnote (D-123).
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
)

SELECT
    t.event_rank,
    t.event_id,
    c.county,
    t.state_abbr AS state,
    t.event_start,
    CAST(t.duration_hours AS DECIMAL(10, 2)) AS hours,
    t.peak_customers_out AS peak_out,
    CAST(t.peak_out_per_1000 / 10 AS DECIMAL(10, 1)) AS peak_share_pct,
    CAST(t.customer_hours_lost AS DECIMAL(18, 0)) AS customer_hours,
    s.storm_event_type AS storm_type,
    CAST(s.overlap_hours AS DECIMAL(10, 2)) AS overlap_hours,
    CAST(100 * t.running_customer_hours / o.all_customer_hours AS DECIMAL(10, 2)) AS running_share_pct,
    CONCAT_WS(
        ', ',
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
ORDER BY t.event_rank
