-- Q4. How long large outages last, by the storm type that explains them (D-125). A large outage
-- peaks at 10,000 or more customers out, the same line the event threshold must always keep
-- (D-039).
--
-- hours is the event's duration. It runs until fewer customers are out than the county
-- threshold, so it includes the long tail, the slow last hours while the final customers above
-- the threshold wait for crews. T90 leaves that tail out. It runs from the peak until 90% of the
-- peak is back (D-131), and it is reported for the usable events that reach it. Possible frozen
-- feeds (D-044) and events holding empty 2025 slots (D-104) have durations I cannot trust, so
-- they are counted but left out of the percentiles. hours_per_customer is the event's
-- customer-hours over its peak, the hours the average peak customer was out. Types with fewer
-- than 10 usable events share one row, since a median of a handful of events says little.
WITH large AS (
    SELECT
        s.storm_event_type,
        e.duration_hours,
        e.t90_hours,
        e.possible_frozen_feed,
        e.customer_hours_lost / e.peak_customers_out AS hours_per_customer,
        e.empty_hours > 0 AS has_empty_slots
    FROM workspace.outages_marts.fct_outage_events AS e
    INNER JOIN workspace.outages_marts.fct_event_storm AS s
        ON e.event_id = s.event_id
    WHERE e.peak_customers_out >= 10000
),

usable AS (
    SELECT storm_event_type
    FROM large
    WHERE NOT possible_frozen_feed AND NOT has_empty_slots
    GROUP BY storm_event_type
    HAVING COUNT(*) >= 10
),

labeled AS (
    SELECT
        COALESCE(u.storm_event_type, 'Other storm types') AS storm_type,
        l.duration_hours,
        l.t90_hours,
        l.hours_per_customer,
        l.possible_frozen_feed,
        l.has_empty_slots
    FROM large AS l
    LEFT JOIN usable AS u
        ON l.storm_event_type = u.storm_event_type
    UNION ALL
    SELECT
        'All large outages',
        duration_hours,
        t90_hours,
        hours_per_customer,
        possible_frozen_feed,
        has_empty_slots
    FROM large
),

counts AS (
    SELECT
        storm_type,
        COUNT(*) AS events,
        SUM(CASE WHEN possible_frozen_feed THEN 1 ELSE 0 END) AS frozen_feed,
        SUM(CASE WHEN has_empty_slots AND NOT possible_frozen_feed THEN 1 ELSE 0 END) AS empty_slots,
        SUM(CASE WHEN NOT possible_frozen_feed AND NOT has_empty_slots THEN 1 ELSE 0 END) AS events_used,
        SUM(
            CASE WHEN NOT possible_frozen_feed AND NOT has_empty_slots AND t90_hours IS NOT NULL THEN 1 ELSE 0 END
        ) AS t90_events
    FROM labeled
    GROUP BY storm_type
),

kept AS (
    SELECT
        storm_type,
        PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY duration_hours) AS median_hours,
        PERCENTILE_CONT(0.9) WITHIN GROUP (ORDER BY duration_hours) AS p90_hours,
        PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY hours_per_customer) AS median_hours_per_customer,
        PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY t90_hours) AS median_t90_hours,
        PERCENTILE_CONT(0.9) WITHIN GROUP (ORDER BY t90_hours) AS p90_t90_hours
    FROM labeled
    WHERE NOT possible_frozen_feed AND NOT has_empty_slots
    GROUP BY storm_type
)

SELECT
    c.storm_type,
    c.events,
    c.frozen_feed,
    c.empty_slots,
    c.events_used,
    CAST(k.median_hours AS DECIMAL(10, 2)) AS median_hours,
    CAST(k.p90_hours AS DECIMAL(10, 2)) AS p90_hours,
    CAST(k.median_hours_per_customer AS DECIMAL(10, 2)) AS median_hours_per_customer,
    c.t90_events,
    CAST(k.median_t90_hours AS DECIMAL(10, 2)) AS median_t90_hours,
    CAST(k.p90_t90_hours AS DECIMAL(10, 2)) AS p90_t90_hours
FROM counts AS c
LEFT JOIN kept AS k
    ON c.storm_type = k.storm_type
ORDER BY
    c.storm_type = 'All large outages' ASC,
    c.storm_type = 'Other storm types' ASC,
    k.median_hours DESC,
    c.storm_type ASC
