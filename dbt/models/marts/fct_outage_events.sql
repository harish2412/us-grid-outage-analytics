SELECT
    e.event_id,
    e.fips_code,
    e.state_abbr,
    e.year,
    CAST(e.event_start AS DATE) AS event_start_date,
    CAST(e.event_end AS DATE) AS event_end_date,
    e.event_start,
    e.event_end,
    e.duration_hours,
    e.peak_customers_out,
    e.customer_hours_lost,
    e.customer_hours_lost_raw,
    CAST(e.county_customers AS BIGINT) AS county_customers,
    e.peak_out_per_1000,
    e.customer_hours_per_1000,
    e.event_threshold,
    e.ranking_eligible,
    e.spans_feed_gap,
    e.spans_dropout,
    e.implausible_readings,
    e.flat_reading_hours,
    e.flat_reading_hours > {{ var('flat_reading_flag_hours') }} AS possible_frozen_feed,
    e.empty_hours,
    r.peak_at,
    r.restored_at,
    r.t90_hours,
    r.t90_reached,
    r.search_end AS t90_search_end,
    u.event_id IS NOT NULL AS is_unverified,
    u.unverified_reason
FROM {{ source('outages', 'gold_outage_events') }} AS e
LEFT JOIN {{ source('outages', 'gold_event_restoration') }} AS r
    ON e.event_id = r.event_id
LEFT JOIN {{ ref('unverified_events') }} AS u
    ON e.event_id = u.event_id
