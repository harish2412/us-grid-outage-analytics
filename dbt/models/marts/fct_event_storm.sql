SELECT
    m.event_id,
    m.fips_code,
    m.state_abbr,
    m.year,
    CAST(e.event_start AS DATE) AS event_start_date,
    m.storm_event_type,
    m.storm_event_type <> 'unmatched' AS is_matched,
    m.storm_event_id,
    m.storm_episode_id,
    m.storm_begin_utc,
    m.storm_end_utc,
    m.overlap_hours,
    m.candidate_storms,
    m.match_approximate
FROM {{ source('outages', 'gold_event_storm_match') }} AS m
INNER JOIN {{ source('outages', 'gold_outage_events') }} AS e
    ON m.event_id = e.event_id
