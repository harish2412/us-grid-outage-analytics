-- Events in scope for the restoration forecast (D-133, D-136). An event is in scope when it
-- lasts more than two hours, the prediction moment of forecast.prediction_hours in
-- config/pipeline.yml, and has a county customer count. Suspect events hold a possible frozen
-- feed or an empty slot. When T90 came by the moment, only the remaining hours are forecast.
-- Events that never reach T90, or are cut off by the end of the data, have only a lower bound.
WITH data_end AS (
    SELECT MAX(t90_search_end) AS last_end
    FROM workspace.outages_marts.fct_outage_events
),

events AS (
    SELECT
        e.year,
        e.duration_hours > 2 AND f.county_customers IS NOT NULL AS in_scope,
        e.possible_frozen_feed OR e.empty_hours > 0 AS is_suspect,
        e.t90_reached AND e.restored_at <= f.prediction_at AS t90_by_moment,
        NOT e.t90_reached AS t90_not_reached,
        e.event_end >= d.last_end AS cut_off
    FROM workspace.outages_marts.fct_outage_events AS e
    INNER JOIN workspace.outages_marts.fct_restoration_features AS f
        ON e.event_id = f.event_id
    CROSS JOIN data_end AS d
),

labeled AS (
    SELECT
        CAST(year AS STRING) AS start_year,
        in_scope,
        is_suspect,
        t90_by_moment,
        t90_not_reached,
        cut_off
    FROM events
    UNION ALL
    SELECT
        'all' AS start_year,
        in_scope,
        is_suspect,
        t90_by_moment,
        t90_not_reached,
        cut_off
    FROM events
)

SELECT
    start_year,
    COUNT(*) AS events,
    COUNT_IF(in_scope) AS in_scope,
    COUNT_IF(in_scope AND is_suspect) AS suspect,
    COUNT_IF(in_scope AND t90_by_moment) AS t90_by_the_moment,
    COUNT_IF(in_scope AND t90_not_reached) AS t90_not_reached,
    COUNT_IF(in_scope AND cut_off) AS cut_off
FROM labeled
GROUP BY start_year
ORDER BY start_year = 'all' ASC, start_year ASC
