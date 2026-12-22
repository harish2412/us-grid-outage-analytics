-- Gold outage events: county outage events built from silver readings (D-038 to D-044).
--
-- Placeholders written as a dollar sign and a name in braces are filled from config/pipeline.yml
-- by scripts/sql_params.py before the file runs. The same rendered SQL runs on Databricks and, for
-- testing, in DuckDB.

SET TIME ZONE 'UTC';

-- D-038: every 15-minute slot from the first reading to the last. A slot that no county reports
-- is a nationwide feed gap. Collected slots are numbered 1, 2, 3 in run_index, so the distance
-- between two readings in run_index never counts feed gaps.
CREATE OR REPLACE TABLE workspace.outages.gold_collection_runs AS
WITH reported AS (
    SELECT reading_time, COUNT(*) AS counties_reporting
    FROM workspace.outages.silver_outages
    GROUP BY reading_time
),
bounds AS (
    SELECT MIN(reading_time) AS first_slot, MAX(reading_time) AS last_slot
    FROM reported
),
slots AS (
    SELECT EXPLODE(SEQUENCE(first_slot, last_slot, INTERVAL '${interval_minutes}' MINUTE)) AS slot_time
    FROM bounds
)
SELECT
    s.slot_time,
    YEAR(s.slot_time) AS year,
    ROW_NUMBER() OVER (ORDER BY s.slot_time) AS slot_number,
    COALESCE(r.counties_reporting, 0) AS counties_reporting,
    r.reading_time IS NULL AS is_feed_gap,
    CASE
        WHEN r.reading_time IS NOT NULL
        THEN COUNT(r.reading_time) OVER (ORDER BY s.slot_time ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW)
    END AS run_index
FROM slots AS s
LEFT JOIN reported AS r
    ON s.slot_time = r.reading_time;

COMMENT ON TABLE workspace.outages.gold_collection_runs IS
    'Every 15-minute slot (UTC) with nationwide feed gaps marked. run_index numbers the collected slots (D-038).';

-- D-039: one threshold per county, scaled to its denominator. Counties without a denominator
-- get the floor.
CREATE OR REPLACE TABLE workspace.outages.gold_event_thresholds AS
SELECT
    fips_code,
    customers,
    has_denominator,
    CAST(${event_threshold_share} AS DOUBLE) AS threshold_share,
    CAST(
        GREATEST(${event_min_customers}, CEIL(COALESCE(customers, 0) * ${event_threshold_share}))
        AS INT
    ) AS event_threshold
FROM workspace.outages.dim_county_customers;

COMMENT ON TABLE workspace.outages.gold_event_thresholds IS
    'Event threshold per county, the larger of the floor and the share times the customers, rounded up (D-039).';

-- D-040 to D-042: gaps and islands per county. Flagged readings (dropout, spike, implausible,
-- plateau) and feed gaps are skipped when the gap since the last qualifying reading is measured.
CREATE OR REPLACE TABLE workspace.outages.gold_outage_events AS
-- D-104: a run of empty slots up to the configured length is skipped the same way, so an outage
-- on both sides of it stays one event. Consecutive slots share the same slot minus row number.
WITH empty_islands AS (
    SELECT
        fips_code,
        reading_time,
        reading_time - INTERVAL '1' MINUTE * CAST(
            ${interval_minutes} * ROW_NUMBER() OVER (PARTITION BY fips_code ORDER BY reading_time) AS INT
        ) AS island
    FROM workspace.outages.silver_empty_slots
),
bridged_empties AS (
    SELECT fips_code, reading_time
    FROM empty_islands
    QUALIFY COUNT(*) OVER (PARTITION BY fips_code, island) <= ${max_bridged_empty_slots}
),
readings AS (
    SELECT
        s.fips_code,
        s.reading_time,
        s.customers_out,
        s.is_dropout,
        s.is_implausible,
        s.is_dropout OR s.is_spike OR s.is_implausible OR s.is_plateau AS is_flagged,
        FALSE AS is_empty,
        r.slot_number,
        r.run_index,
        t.customers,
        t.event_threshold
    FROM workspace.outages.silver_outages AS s
    INNER JOIN workspace.outages.gold_collection_runs AS r
        ON s.reading_time = r.slot_time
    INNER JOIN workspace.outages.gold_event_thresholds AS t
        ON s.fips_code = t.fips_code
    UNION ALL
    -- An empty slot carries no value, so it never qualifies, never splits and adds no hours.
    SELECT
        b.fips_code,
        b.reading_time,
        CAST(NULL AS INT),
        FALSE,
        FALSE,
        TRUE,
        TRUE,
        r.slot_number,
        r.run_index,
        t.customers,
        t.event_threshold
    FROM bridged_empties AS b
    INNER JOIN workspace.outages.gold_collection_runs AS r
        ON b.reading_time = r.slot_time
    INNER JOIN workspace.outages.gold_event_thresholds AS t
        ON b.fips_code = t.fips_code
    WHERE NOT r.is_feed_gap
),
marked AS (
    SELECT
        *,
        NOT is_flagged AND customers_out >= event_threshold AS is_qualifying,
        NOT is_flagged AND customers_out = 0 AS is_zero
    FROM readings
),
-- Valid readings below the threshold count toward the gap exactly like missing slots, so only
-- the rows that can extend, end or be skipped inside an event are kept.
running AS (
    SELECT
        *,
        SUM(CAST(is_flagged AS INT)) OVER w AS flagged_so_far,
        SUM(CAST(is_zero AS INT)) OVER w AS zeros_so_far,
        SUM(CAST(is_dropout AS INT)) OVER w AS dropouts_so_far,
        SUM(CAST(is_implausible AS INT)) OVER w AS implausible_so_far,
        SUM(CAST(is_empty AS INT)) OVER w AS empties_so_far
    FROM marked
    WHERE is_qualifying OR is_zero OR is_flagged
    WINDOW w AS (PARTITION BY fips_code ORDER BY reading_time ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW)
),
qualifying AS (
    SELECT
        *,
        LAG(run_index) OVER q AS prev_run_index,
        LAG(flagged_so_far) OVER q AS prev_flagged,
        LAG(zeros_so_far) OVER q AS prev_zeros
    FROM running
    WHERE is_qualifying
    WINDOW q AS (PARTITION BY fips_code ORDER BY reading_time)
),
-- Counted gap = collected slots between two qualifying readings minus the flagged readings among
-- them. An explicit zero in between always starts a new event (D-025).
starts AS (
    SELECT
        *,
        CASE
            WHEN prev_run_index IS NULL THEN 1
            WHEN zeros_so_far > prev_zeros THEN 1
            WHEN run_index - prev_run_index - 1 - (flagged_so_far - prev_flagged) > ${max_bridged_slots} THEN 1
            ELSE 0
        END AS is_event_start
    FROM qualifying
),
numbered AS (
    SELECT
        *,
        SUM(is_event_start) OVER (
            PARTITION BY fips_code ORDER BY reading_time ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
        ) AS event_number
    FROM starts
),
-- D-044: a feed that freezes repeats one value for days. Each change of value inside an event
-- starts a new value run, and the longest run is reported, not removed.
value_changes AS (
    SELECT
        fips_code,
        event_number,
        reading_time,
        slot_number,
        CASE
            WHEN customers_out = LAG(customers_out) OVER (PARTITION BY fips_code, event_number ORDER BY reading_time)
            THEN 0
            ELSE 1
        END AS is_new_value
    FROM numbered
),
value_runs AS (
    SELECT
        fips_code,
        event_number,
        slot_number,
        SUM(is_new_value) OVER (
            PARTITION BY fips_code, event_number ORDER BY reading_time ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
        ) AS value_run
    FROM value_changes
),
flat_runs AS (
    SELECT fips_code, event_number, MAX(slot_number) - MIN(slot_number) + 1 AS run_slots
    FROM value_runs
    GROUP BY fips_code, event_number, value_run
),
longest_flat AS (
    SELECT fips_code, event_number, MAX(run_slots) AS flat_slots
    FROM flat_runs
    GROUP BY fips_code, event_number
),
events AS (
    SELECT
        fips_code,
        event_number,
        MIN(reading_time) AS event_start,
        MAX(reading_time) + INTERVAL '${interval_minutes}' MINUTE AS event_end,
        CAST((MAX(slot_number) - MIN(slot_number) + 1) * ${interval_minutes} / 60.0 AS DOUBLE) AS duration_hours,
        MAX(customers_out) AS peak_customers_out,
        CAST(
            SUM(LEAST(customers_out, COALESCE(customers, customers_out))) * ${interval_minutes} / 60.0
            AS DOUBLE
        ) AS customer_hours_lost,
        CAST(SUM(customers_out) * ${interval_minutes} / 60.0 AS DOUBLE) AS customer_hours_lost_raw,
        ANY_VALUE(customers) AS county_customers,
        ANY_VALUE(event_threshold) AS event_threshold,
        MAX(run_index) - MIN(run_index) < MAX(slot_number) - MIN(slot_number) AS spans_feed_gap,
        MAX(dropouts_so_far) > MIN(dropouts_so_far) AS spans_dropout,
        MAX(implausible_so_far) > MIN(implausible_so_far) AS implausible_readings,
        CAST((MAX(empties_so_far) - MIN(empties_so_far)) * ${interval_minutes} / 60.0 AS DOUBLE) AS empty_hours
    FROM numbered
    GROUP BY fips_code, event_number
),
counties AS (
    SELECT
        fips_code,
        ANY_VALUE(county) AS county,
        ANY_VALUE(state) AS state,
        ANY_VALUE(state_abbr) AS state_abbr,
        ANY_VALUE(census_region) AS census_region,
        ANY_VALUE(fema_region) AS fema_region,
        ANY_VALUE(pr_region) AS pr_region
    FROM workspace.outages.silver_outages
    GROUP BY fips_code
)
SELECT
    CONCAT(e.fips_code, '-', TRANSLATE(SUBSTR(CAST(e.event_start AS STRING), 1, 16), '- :', '')) AS event_id,
    e.fips_code,
    c.county,
    c.state,
    c.state_abbr,
    c.census_region,
    c.fema_region,
    c.pr_region,
    YEAR(e.event_start) AS year,
    e.event_start,
    e.event_end,
    e.duration_hours,
    e.peak_customers_out,
    e.customer_hours_lost,
    e.customer_hours_lost_raw,
    e.county_customers,
    ROUND(
        CAST(LEAST(e.peak_customers_out, e.county_customers) AS DOUBLE) * 1000 / e.county_customers, 3
    ) AS peak_out_per_1000,
    ROUND(e.customer_hours_lost * 1000 / e.county_customers, 3) AS customer_hours_per_1000,
    COALESCE(e.county_customers >= ${ranking_min_customers}, FALSE) AND c.pr_region IS NULL AS ranking_eligible,
    e.spans_feed_gap,
    e.spans_dropout,
    e.implausible_readings,
    CAST(f.flat_slots * ${interval_minutes} / 60.0 AS DOUBLE) AS flat_reading_hours,
    e.empty_hours,
    e.event_threshold
FROM events AS e
INNER JOIN counties AS c
    ON e.fips_code = c.fips_code
INNER JOIN longest_flat AS f
    ON e.fips_code = f.fips_code AND e.event_number = f.event_number;

COMMENT ON TABLE workspace.outages.gold_outage_events IS
    'County outage events (D-040 to D-044, D-104). Times are UTC, event_end is exclusive. Customer-hours count valid qualifying readings only, capped at the county denominator. empty_hours counts the bridged empty slots inside the event, which add no customer-hours.';

-- D-131: T90, the hours from an event's peak until 90% of the peak is back. Each county row
-- belongs to the latest event that started in its county, so the search for the restored point
-- stops at the county's next event. A valid reading at or below the remaining share of the peak
-- counts anywhere after the peak. A collected slot with no row counts as zero customers out, but
-- only once the event has ended, because inside an event a missing slot is a gap (D-040).
-- Flagged readings, empty slots and feed gaps never count.
CREATE OR REPLACE TABLE workspace.outages.gold_event_restoration AS
WITH collected AS (
    SELECT slot_time, slot_number, run_index
    FROM workspace.outages.gold_collection_runs
    WHERE NOT is_feed_gap
),
data_end AS (
    SELECT MAX(slot_time) + INTERVAL '${interval_minutes}' MINUTE AS last_end
    FROM workspace.outages.gold_collection_runs
),
county_rows AS (
    SELECT
        fips_code,
        reading_time,
        customers_out,
        NOT is_dropout AND NOT is_spike AND NOT is_implausible AND NOT is_plateau AS is_valid
    FROM workspace.outages.silver_outages
    UNION ALL
    SELECT fips_code, reading_time, CAST(NULL AS INT), FALSE
    FROM workspace.outages.silver_empty_slots
),
stream AS (
    SELECT
        c.fips_code,
        c.reading_time,
        c.customers_out,
        c.is_valid,
        r.slot_number,
        r.run_index,
        LEAD(r.run_index) OVER (PARTITION BY c.fips_code ORDER BY c.reading_time) AS next_run_index
    FROM county_rows AS c
    INNER JOIN collected AS r
        ON c.reading_time = r.slot_time
),
events AS (
    SELECT
        event_id,
        fips_code,
        year,
        event_start,
        event_end,
        peak_customers_out,
        LEAD(event_start) OVER (PARTITION BY fips_code ORDER BY event_start) AS next_event_start
    FROM workspace.outages.gold_outage_events
),
-- An event start sorts before a row at the same time, so that row belongs to the new event.
marked AS (
    SELECT
        fips_code,
        reading_time,
        customers_out,
        is_valid,
        slot_number,
        run_index,
        next_run_index,
        CAST(NULL AS TIMESTAMP) AS started,
        1 AS row_kind
    FROM stream
    UNION ALL
    SELECT
        fips_code,
        event_start AS reading_time,
        CAST(NULL AS INT),
        FALSE,
        CAST(NULL AS BIGINT),
        CAST(NULL AS BIGINT),
        CAST(NULL AS BIGINT),
        event_start AS started,
        0
    FROM events
),
assigned AS (
    SELECT
        *,
        MAX(started) OVER (
            PARTITION BY fips_code ORDER BY reading_time, row_kind ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
        ) AS event_start
    FROM marked
),
event_rows AS (
    SELECT
        e.event_id,
        e.event_end,
        e.peak_customers_out,
        a.reading_time,
        a.customers_out,
        a.is_valid,
        a.slot_number,
        a.run_index,
        a.next_run_index
    FROM assigned AS a
    INNER JOIN events AS e
        ON a.fips_code = e.fips_code AND a.event_start = e.event_start
    WHERE a.row_kind = 1
),
peaks AS (
    SELECT event_id, MIN(slot_number) AS peak_slot
    FROM event_rows
    WHERE is_valid AND customers_out = peak_customers_out AND reading_time < event_end
    GROUP BY event_id
),
restored AS (
    SELECT event_id, slot_number, 'low_reading' AS restored_by
    FROM event_rows
    WHERE is_valid AND customers_out <= ${t90_remaining_share} * peak_customers_out
    UNION ALL
    SELECT i.event_id, r.slot_number, 'no_reading'
    FROM event_rows AS i
    INNER JOIN collected AS r
        ON i.run_index + 1 = r.run_index
    WHERE (i.next_run_index IS NULL OR i.next_run_index > i.run_index + 1)
      AND r.slot_time >= i.event_end
),
first_restored AS (
    SELECT
        p.event_id,
        p.peak_slot,
        c.slot_number AS restored_slot,
        c.restored_by
    FROM peaks AS p
    LEFT JOIN restored AS c
        ON p.event_id = c.event_id AND p.peak_slot < c.slot_number
    QUALIFY ROW_NUMBER() OVER (PARTITION BY p.event_id ORDER BY c.slot_number ASC, c.restored_by ASC) = 1
)
SELECT
    e.event_id,
    e.fips_code,
    e.year,
    p.slot_time AS peak_at,
    r.slot_time AS restored_at,
    CAST((f.restored_slot - f.peak_slot) * ${interval_minutes} / 60.0 AS DOUBLE) AS t90_hours,
    f.restored_slot IS NOT NULL AS t90_reached,
    f.restored_by,
    COALESCE(e.next_event_start, d.last_end) AS search_end
FROM events AS e
INNER JOIN first_restored AS f
    ON e.event_id = f.event_id
INNER JOIN workspace.outages.gold_collection_runs AS p
    ON f.peak_slot = p.slot_number
LEFT JOIN workspace.outages.gold_collection_runs AS r
    ON f.restored_slot = r.slot_number
CROSS JOIN data_end AS d;

COMMENT ON TABLE workspace.outages.gold_event_restoration IS
    'T90 per outage event (D-131). peak_at is the first slot at the peak, restored_at the first later slot where the share in t90_restored_share is back, by a low valid reading or, after the event, a collected slot with no row. search_end is the next event in the county or the end of the data, and t90_reached is false when nothing qualified before it.';
