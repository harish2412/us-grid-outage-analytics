-- The storm types that explain at least one event, plus unmatched. Types left out of matching
-- (D-069) never reach a fact row, so they have no row here.
SELECT DISTINCT
    storm_event_type,
    severity_rank,
    storm_event_type <> 'unmatched' AS is_storm
FROM {{ source('outages', 'gold_event_storm_match') }}
