-- State figures come from gold, not from adding up counties. Puerto Rico is capped at the island
-- total (D-073) and Connecticut's 2025 customers count once (D-105).
SELECT
    year,
    state_abbr,
    CAST(counties_reporting AS BIGINT) AS counties_reporting,
    CAST(counties_with_denominator AS BIGINT) AS counties_with_denominator,
    CAST(customers AS BIGINT) AS customers,
    CAST(events AS BIGINT) AS events,
    customer_hours_lost,
    customer_hours_per_1000,
    rank_in_year
FROM {{ source('outages', 'gold_state_reliability') }}
