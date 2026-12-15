-- Restoration forecast features, one row per outage event, each as it stood at the event's
-- prediction moment, forecast_prediction_hours after the start (D-133, D-134).
--
-- Only data stamped before that moment is read. A reading stamped at a slot arrives after its
-- 15-minute run, so the last usable slot is the one before the moment. Readings are used at
-- their raw value, because the dropout and spike flags look at later readings. Storms count only
-- when they began before the moment. Earlier events of the same county all ended before this one
-- started, so their outcomes are known. tests/test_forecast_features.py proves that every column
-- stays the same when everything from the moment on is removed or blanked.
{%- set interval = var('interval_minutes') %}
{%- set hours = var('forecast_prediction_hours') %}
{%- set slots = (hours * 60 // interval) | int %}
{%- set hour_slots = (60 // interval) | int %}

WITH events AS (
    SELECT
        event_id,
        fips_code,
        state_abbr,
        year,
        event_start,
        {{ dbt.dateadd('minute', hours * 60, 'event_start') }} AS prediction_at,
        {{ dbt.dateadd('minute', (slots - 1) * interval, 'event_start') }} AS last_slot
    FROM {{ ref('fct_outage_events') }}
),

offsets AS (
{%- for k in range(slots) %}
    SELECT {{ k }} AS slot_offset{% if not loop.last %}
    UNION ALL{% endif %}
{%- endfor %}
),

window_slots AS (
    SELECT
        e.event_id,
        e.fips_code,
        o.slot_offset,
        {{ dbt.dateadd('minute', 'o.slot_offset * ' ~ interval, 'e.event_start') }} AS slot_time
    FROM events AS e
    CROSS JOIN offsets AS o
),

county AS (
    SELECT
        c.fips_code,
        c.customers,
        c.census_region,
        c.geography_type,
        t.event_threshold
    FROM {{ ref('dim_county') }} AS c
    INNER JOIN {{ source('outages', 'gold_event_thresholds') }} AS t
        ON c.fips_code = t.fips_code
),

-- The implausible flag looks at one reading against the county's customers (D-028), so it is
-- known as soon as the reading arrives.
readings AS (
    SELECT
        w.event_id,
        w.slot_offset,
        s.customers_out,
        c.customers,
        c.event_threshold
    FROM window_slots AS w
    INNER JOIN {{ source('outages', 'silver_outages') }} AS s
        ON w.fips_code = s.fips_code AND w.slot_time = s.reading_time
    INNER JOIN county AS c
        ON w.fips_code = c.fips_code
    WHERE NOT s.is_implausible
),

so_far AS (
    SELECT
        event_id,
        COUNT(*) AS readings_so_far,
        SUM(CASE WHEN customers_out >= event_threshold THEN 1 ELSE 0 END) AS slots_above_threshold,
        MAX(customers_out) AS peak_so_far,
        MAX(CASE WHEN slot_offset = 0 THEN customers_out END) AS out_at_start,
        MAX(CASE WHEN slot_offset = {{ slots - 1 - hour_slots }} THEN customers_out END) AS out_hour_before,
        MAX(CASE WHEN slot_offset = {{ slots - 1 }} THEN customers_out END) AS out_last_slot,
        SUM(LEAST(customers_out, COALESCE(customers, customers_out))) * {{ interval }} / 60.0
            AS customer_hours_so_far
    FROM readings
    GROUP BY event_id
),

peak_offsets AS (
    SELECT
        r.event_id,
        MIN(r.slot_offset) AS peak_offset
    FROM readings AS r
    INNER JOIN so_far AS f
        ON r.event_id = f.event_id AND r.customers_out = f.peak_so_far
    GROUP BY r.event_id
),

-- Other counties of the state at or above their own threshold in the last usable slot.
state_slots AS (
    SELECT DISTINCT
        state_abbr,
        last_slot
    FROM events
),

state_out AS (
    SELECT
        s.state_abbr,
        s.reading_time,
        COUNT(*) AS counties_out
    FROM {{ source('outages', 'silver_outages') }} AS s
    INNER JOIN state_slots AS l
        ON s.state_abbr = l.state_abbr AND s.reading_time = l.last_slot
    INNER JOIN {{ source('outages', 'gold_event_thresholds') }} AS t
        ON s.fips_code = t.fips_code
    WHERE s.customers_out >= t.event_threshold AND NOT s.is_implausible
    GROUP BY s.state_abbr, s.reading_time
),

storm_rows AS (
    SELECT
        event_id AS storm_id,
        event_type,
        begin_utc,
        end_utc,
        eaglei_fips AS fips_code
    FROM {{ source('outages', 'silver_storm_events') }}
    WHERE eaglei_covered
    UNION ALL
    SELECT
        event_id,
        event_type,
        begin_utc,
        end_utc,
        eaglei_fips_alt
    FROM {{ source('outages', 'silver_storm_events') }}
    WHERE eaglei_covered AND eaglei_fips_alt IS NOT NULL
),

-- The storm window of D-068 cut at the moment. A storm counts when it began before the moment
-- and had not ended more than the lag before the event started. A storm still going at the
-- moment passes the second test whatever its end, so no end after the moment is needed. The
-- severity order of the final match picks among them. The overlap it also uses needs the
-- event's end, so the earliest begin breaks ties instead.
storm_candidates AS (
    SELECT
        e.event_id,
        r.storm_id,
        t.storm_event_type,
        t.severity_rank,
        r.begin_utc
    FROM events AS e
    INNER JOIN storm_rows AS r
        ON e.fips_code = r.fips_code
       AND {{ dbt.dateadd('hour', -var('storm_lead_hours'), 'r.begin_utc') }} < e.prediction_at
       AND {{ dbt.dateadd('hour', var('storm_lag_hours'), 'r.end_utc') }} > e.event_start
    INNER JOIN {{ ref('dim_event_type') }} AS t
        ON r.event_type = t.storm_event_type
    WHERE t.is_storm
),

storm_counts AS (
    SELECT
        event_id,
        COUNT(DISTINCT storm_id) AS storms_so_far
    FROM storm_candidates
    GROUP BY event_id
),

storm_known AS (
    SELECT
        event_id,
        storm_event_type
    FROM storm_candidates
    QUALIFY ROW_NUMBER() OVER (
        PARTITION BY event_id ORDER BY severity_rank ASC, begin_utc ASC, storm_id ASC
    ) = 1
),

-- Every earlier event of a county ended before the next one started, and its T90 search stopped
-- there too (D-131), so these rows hold no later information.
history AS (
    SELECT
        event_id,
        COUNT(*) OVER earlier AS past_events,
        SUM(CASE WHEN duration_hours > {{ hours }} THEN 1 ELSE 0 END) OVER earlier AS past_long_events,
        AVG(CASE WHEN duration_hours > {{ hours }} THEN LN(duration_hours - {{ hours }}) END) OVER earlier
            AS past_mean_log_remaining_hours,
        AVG(CASE WHEN t90_reached THEN LN(t90_hours) END) OVER earlier AS past_mean_log_t90_hours,
        LAG(event_end) OVER (PARTITION BY fips_code ORDER BY event_start) AS last_event_end
    FROM {{ ref('fct_outage_events') }}
    WINDOW earlier AS (
        PARTITION BY fips_code ORDER BY event_start ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING
    )
)

SELECT
    e.event_id,
    e.fips_code,
    e.state_abbr,
    e.year,
    e.event_start,
    e.prediction_at,
    c.census_region,
    c.geography_type,
    c.customers AS county_customers,
    c.event_threshold,
    CAST(EXTRACT(MONTH FROM e.prediction_at) AS INT) AS prediction_month,
    CAST(EXTRACT(HOUR FROM e.prediction_at) AS INT) AS prediction_hour_utc,
    COALESCE(f.readings_so_far, 0) AS readings_so_far,
    COALESCE(f.slots_above_threshold, 0) AS slots_above_threshold,
    f.out_at_start,
    f.out_hour_before,
    f.out_last_slot,
    f.peak_so_far,
    CAST(LEAST(f.peak_so_far, COALESCE(c.customers, f.peak_so_far)) AS DOUBLE) / c.customers
        AS peak_share_so_far,
    CAST(f.out_last_slot AS DOUBLE) / f.peak_so_far AS last_share_of_peak,
    ({{ slots - 1 }} - p.peak_offset) * {{ interval }} / 60.0 AS hours_since_peak,
    f.customer_hours_so_far,
    COALESCE(o.counties_out, 0)
    - CASE WHEN f.out_last_slot >= c.event_threshold THEN 1 ELSE 0 END AS other_counties_out,
    COALESCE(k.storm_event_type, 'none') AS storm_type_so_far,
    COALESCE(n.storms_so_far, 0) AS storms_so_far,
    h.past_events,
    COALESCE(h.past_long_events, 0) AS past_long_events,
    h.past_mean_log_remaining_hours,
    h.past_mean_log_t90_hours,
    {{ dbt.datediff('h.last_event_end', 'e.event_start', 'minute') }} / 60.0 AS hours_since_last_event
FROM events AS e
INNER JOIN history AS h
    ON e.event_id = h.event_id
LEFT JOIN county AS c
    ON e.fips_code = c.fips_code
LEFT JOIN so_far AS f
    ON e.event_id = f.event_id
LEFT JOIN peak_offsets AS p
    ON e.event_id = p.event_id
LEFT JOIN state_out AS o
    ON e.state_abbr = o.state_abbr AND e.last_slot = o.reading_time
LEFT JOIN storm_known AS k
    ON e.event_id = k.event_id
LEFT JOIN storm_counts AS n
    ON e.event_id = n.event_id
