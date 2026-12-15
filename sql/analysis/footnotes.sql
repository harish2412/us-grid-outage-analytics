-- Numbers behind the footnotes of docs/findings.md (D-123). One row per number, so every footnote
-- can be checked like the result tables.
WITH pr_blackout AS (
    SELECT
        COUNT(*) AS events,
        SUM(customer_hours_lost) AS customer_hours,
        MAX(empty_hours) AS empty_hours
    FROM workspace.outages_marts.fct_outage_events
    WHERE
        state_abbr = 'PR'
        AND empty_hours > 0
        AND event_start >= TIMESTAMP '2025-04-15 00:00:00'
        AND event_start < TIMESTAMP '2025-04-17 00:00:00'
),

empty_slots AS (
    SELECT
        COUNT(*) AS events,
        SUM(empty_hours) AS empty_hours,
        SUM(CASE WHEN empty_hours >= 0.5 * duration_hours THEN 1 ELSE 0 END) AS half_empty
    FROM workspace.outages_marts.fct_outage_events
    WHERE empty_hours > 0
),

frozen AS (
    SELECT year, SUM(CASE WHEN possible_frozen_feed THEN 1 ELSE 0 END) AS events
    FROM workspace.outages_marts.fct_outage_events
    GROUP BY year
),

ct_rows AS (
    SELECT geography_change, COUNT(*) AS county_rows
    FROM workspace.outages_marts.fct_county_year
    WHERE geography_change IS NOT NULL
    GROUP BY geography_change
),

svi_cover AS (
    SELECT
        SUM(CASE WHEN svi_quartile IS NOT NULL THEN 1 ELSE 0 END) AS with_svi,
        SUM(CASE WHEN svi_quartile IS NULL THEN 1 ELSE 0 END) AS without_svi
    FROM workspace.outages_marts.dim_county
    WHERE ranking_eligible
),

matched AS (
    SELECT
        s.year,
        100.0 * SUM(CASE WHEN s.is_matched THEN 1 ELSE 0 END) / COUNT(*) AS events_pct,
        100.0 * SUM(CASE WHEN s.is_matched THEN e.customer_hours_lost ELSE 0 END)
        / NULLIF(SUM(e.customer_hours_lost), 0) AS customer_hours_pct
    FROM workspace.outages_marts.fct_event_storm AS s
    INNER JOIN workspace.outages_marts.fct_outage_events AS e
        ON s.event_id = e.event_id
    GROUP BY s.year
),

numbers AS (
    SELECT 'pr_blackout' AS topic, 'events' AS measure, CAST(NULL AS BIGINT) AS year, events AS value
    FROM pr_blackout
    UNION ALL
    SELECT 'pr_blackout', 'customer_hours', NULL, ROUND(customer_hours) FROM pr_blackout
    UNION ALL
    SELECT 'pr_blackout', 'empty_hours', NULL, empty_hours FROM pr_blackout
    UNION ALL
    SELECT 'empty_slots', 'events', NULL, events FROM empty_slots
    UNION ALL
    SELECT 'empty_slots', 'empty_hours', NULL, empty_hours FROM empty_slots
    UNION ALL
    SELECT 'empty_slots', 'events_half_empty', NULL, half_empty FROM empty_slots
    UNION ALL
    SELECT 'frozen_feed', 'events', year, events FROM frozen
    UNION ALL
    SELECT 'connecticut', CONCAT(geography_change, '_rows'), 2025, county_rows FROM ct_rows
    UNION ALL
    SELECT 'svi', 'rankable_counties_with_svi', NULL, with_svi FROM svi_cover
    UNION ALL
    SELECT 'svi', 'rankable_counties_without_svi', NULL, without_svi FROM svi_cover
    UNION ALL
    SELECT 'storm_match', 'events_pct', year, ROUND(events_pct, 1) FROM matched
    UNION ALL
    SELECT 'storm_match', 'customer_hours_pct', year, ROUND(customer_hours_pct, 1) FROM matched
    UNION ALL
    SELECT 'coverage', CONCAT(county_set, '_counties'), year, counties_with_denominator
    FROM workspace.outages_marts.fct_year_totals
)

SELECT topic, measure, year, CAST(value AS DECIMAL(18, 2)) AS value
FROM numbers
ORDER BY topic, measure, year
