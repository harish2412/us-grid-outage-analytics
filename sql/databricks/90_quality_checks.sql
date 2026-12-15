-- Quality checks after each layer (D-085).
--
-- scripts/run_databricks.py runs the setup section once, then builds one layer at a time and
-- runs that layer's checks before the next layer starts. The gold layer also runs the footnotes
-- section. A failed check stops the run. scripts/quality.py runs the same sections on the DuckDB
-- test database. A line "-- section <name>" starts each section, and the runners split the file
-- there.
--
-- Every check writes one row to gold_quality_results, stamped with the run time. value is a
-- count, and the check passes when it lies between min_value and max_value. A missing bound means
-- no limit on that side. Rows without bounds are counts for the footnotes (D-076), and they never
-- pass or fail.
--
-- Placeholders written as a dollar sign and a name in braces are filled from config/pipeline.yml
-- by scripts/sql_params.py. run_started_at comes from the runner as a timestamp expression. The
-- Python runners pass a TIMESTAMP literal and the Databricks job passes its start time as a
-- parameter (D-098). The runner splits files on semicolons, so none appears in this file.

-- section setup

CREATE TABLE IF NOT EXISTS workspace.outages.gold_quality_results (
    run_started_at TIMESTAMP,
    layer STRING,
    check_type STRING,
    check_name STRING,
    table_name STRING,
    year INT,
    value BIGINT,
    min_value BIGINT,
    max_value BIGINT,
    passed BOOLEAN,
    description STRING
);

COMMENT ON TABLE workspace.outages.gold_quality_results IS
    'Quality check results, one row per check, table and year in each run (D-076, D-085). passed is NULL for counts that only feed footnotes. Filter on the latest run_started_at for the current state.';

-- section bronze

-- Bronze keeps the files as published, so the checks only look for a broken load. A file that
-- lost rows misses its count, and a header that shifts the columns leaves key columns empty.
INSERT INTO workspace.outages.gold_quality_results
WITH row_counts AS (
    ${bronze_row_counts}
),
null_keys AS (
    SELECT 'bronze_eaglei_2022' AS table_name, 'fips_code, run_start_time, customers_out' AS key_columns,
           COALESCE(COUNT_IF(fips_code IS NULL OR run_start_time IS NULL OR customers_out IS NULL), 0) AS value
    FROM workspace.outages.bronze_eaglei_2022
    UNION ALL
    SELECT 'bronze_eaglei_2023', 'fips_code, run_start_time, sum',
           COALESCE(COUNT_IF(fips_code IS NULL OR run_start_time IS NULL OR sum IS NULL), 0)
    FROM workspace.outages.bronze_eaglei_2023
    UNION ALL
    SELECT 'bronze_eaglei_2024', 'fips_code, run_start_time, customers_out',
           COALESCE(COUNT_IF(fips_code IS NULL OR run_start_time IS NULL OR customers_out IS NULL), 0)
    FROM workspace.outages.bronze_eaglei_2024
    UNION ALL
    -- D-103: from 2025 on, customers_out may be empty as published.
    SELECT 'bronze_eaglei_2025', 'fips_code, run_start_time',
           COALESCE(COUNT_IF(fips_code IS NULL OR run_start_time IS NULL), 0)
    FROM workspace.outages.bronze_eaglei_2025
    UNION ALL
    SELECT 'bronze_mcc', 'county_fips, customers', COALESCE(COUNT_IF(county_fips IS NULL OR customers IS NULL), 0)
    FROM workspace.outages.bronze_mcc
    UNION ALL
    SELECT 'bronze_state_regions', 'state_fips, state_abbr',
           COALESCE(COUNT_IF(state_fips IS NULL OR state_abbr IS NULL), 0)
    FROM workspace.outages.bronze_state_regions
    UNION ALL
    SELECT 'bronze_noaa_storm_events', 'event_id, begin_yearmonth, cz_fips',
           COALESCE(COUNT_IF(event_id IS NULL OR begin_yearmonth IS NULL OR cz_fips IS NULL), 0)
    FROM workspace.outages.bronze_noaa_storm_events
    UNION ALL
    SELECT 'bronze_nws_zone_counties', 'state_zone, fips', COALESCE(COUNT_IF(state_zone IS NULL OR fips IS NULL), 0)
    FROM workspace.outages.bronze_nws_zone_counties
    UNION ALL
    SELECT 'bronze_eia861_reliability', 'data_year, utility_number, state',
           COALESCE(COUNT_IF(data_year IS NULL OR utility_number IS NULL OR state IS NULL), 0)
    FROM workspace.outages.bronze_eia861_reliability
    UNION ALL
    SELECT 'bronze_eia861_sales', 'data_year, utility_number, state',
           COALESCE(COUNT_IF(data_year IS NULL OR utility_number IS NULL OR state IS NULL), 0)
    FROM workspace.outages.bronze_eia861_sales
    UNION ALL
    SELECT 'bronze_oe417_2022', 'source_row', COALESCE(COUNT_IF(source_row IS NULL), 0)
    FROM workspace.outages.bronze_oe417_2022
    UNION ALL
    SELECT 'bronze_oe417_2023', 'source_row', COALESCE(COUNT_IF(source_row IS NULL), 0)
    FROM workspace.outages.bronze_oe417_2023
    UNION ALL
    SELECT 'bronze_oe417_2024', 'source_row', COALESCE(COUNT_IF(source_row IS NULL), 0)
    FROM workspace.outages.bronze_oe417_2024
    UNION ALL
    SELECT 'bronze_oe417_2025', 'source_row', COALESCE(COUNT_IF(source_row IS NULL), 0)
    FROM workspace.outages.bronze_oe417_2025
    UNION ALL
    SELECT 'bronze_pr_municipio_regions', 'municipio_fips, region_fips',
           COALESCE(COUNT_IF(municipio_fips IS NULL OR region_fips IS NULL), 0)
    FROM workspace.outages.bronze_pr_municipio_regions
    UNION ALL
    SELECT 'bronze_oe417_event_types', 'label, category', COALESCE(COUNT_IF(label IS NULL OR category IS NULL), 0)
    FROM workspace.outages.bronze_oe417_event_types
    UNION ALL
    SELECT 'bronze_oe417_utility_states', 'utility, state_abbr',
           COALESCE(COUNT_IF(utility IS NULL OR state_abbr IS NULL), 0)
    FROM workspace.outages.bronze_oe417_utility_states
    UNION ALL
    SELECT 'bronze_ct_planning_regions', 'old_county_fips, region_fips, old_county_share',
           COALESCE(COUNT_IF(old_county_fips IS NULL OR region_fips IS NULL OR old_county_share IS NULL), 0)
    FROM workspace.outages.bronze_ct_planning_regions
    UNION ALL
    SELECT 'bronze_county_svi', 'fips_code, svi_edition',
           COALESCE(COUNT_IF(fips_code IS NULL OR svi_edition IS NULL), 0)
    FROM workspace.outages.bronze_county_svi
),
-- D-107: an incremental load reads one year table and rewrites silver from shortly before that
-- year, so a year table must hold readings of its own year only.
file_years AS (
    SELECT 'bronze_eaglei_2022' AS table_name, COALESCE(COUNT_IF(LEFT(run_start_time, 4) <> '2022'), 0) AS value
    FROM workspace.outages.bronze_eaglei_2022
    UNION ALL
    SELECT 'bronze_eaglei_2023', COALESCE(COUNT_IF(LEFT(run_start_time, 4) <> '2023'), 0)
    FROM workspace.outages.bronze_eaglei_2023
    UNION ALL
    SELECT 'bronze_eaglei_2024', COALESCE(COUNT_IF(LEFT(run_start_time, 4) <> '2024'), 0)
    FROM workspace.outages.bronze_eaglei_2024
    UNION ALL
    SELECT 'bronze_eaglei_2025', COALESCE(COUNT_IF(LEFT(run_start_time, 4) <> '2025'), 0)
    FROM workspace.outages.bronze_eaglei_2025
),
checks AS (
    SELECT 'row_count' AS check_type, 'rows' AS check_name, table_name, value, min_value, max_value,
           'Rows within the tolerance of the expected count in config' AS description
    FROM row_counts
    UNION ALL
    SELECT 'not_null', 'null_keys', table_name, value, CAST(NULL AS BIGINT), 0,
           CONCAT('Rows with an empty ', key_columns)
    FROM null_keys
    UNION ALL
    SELECT 'valid_range', 'outside_file_year', table_name, value, CAST(NULL AS BIGINT), 0,
           'Readings whose run_start_time is not in the year of their file (D-107)'
    FROM file_years
)
SELECT
    ${run_started_at} AS run_started_at,
    'bronze' AS layer,
    check_type,
    check_name,
    table_name,
    CAST(NULL AS INT) AS year,
    value,
    min_value,
    max_value,
    CASE
        WHEN min_value IS NULL AND max_value IS NULL THEN NULL
        ELSE COALESCE(value BETWEEN COALESCE(min_value, value) AND COALESCE(max_value, value), FALSE)
    END AS passed,
    description
FROM checks;

-- section silver

-- Each key check counts the rows beyond one per key value, so 0 means the key is unique.
-- GROUP BY keeps a NULL state as one key value, so an OE-417 incident with no state counts once.
INSERT INTO workspace.outages.gold_quality_results
WITH row_counts AS (
    ${silver_row_counts}
),
outage_keys AS (
    SELECT fips_code, reading_time, COUNT(*) AS n
    FROM workspace.outages.silver_outages
    GROUP BY fips_code, reading_time
),
county_keys AS (
    SELECT fips_code, COUNT(*) AS n
    FROM workspace.outages.dim_county_customers
    GROUP BY fips_code
),
-- D-105: an old Connecticut county after the switch has one storm row per region it overlaps.
storm_keys AS (
    SELECT event_id, fips_code, eaglei_fips, COUNT(*) AS n
    FROM workspace.outages.silver_storm_events
    GROUP BY event_id, fips_code, eaglei_fips
),
excluded_keys AS (
    SELECT event_id, COUNT(*) AS n
    FROM workspace.outages.silver_storm_events_excluded
    GROUP BY event_id
),
utility_keys AS (
    SELECT year, utility_number, state_abbr, COUNT(*) AS n
    FROM workspace.outages.silver_utility_reliability
    GROUP BY year, utility_number, state_abbr
),
oe417_keys AS (
    SELECT incident_id, state_abbr, COUNT(*) AS n
    FROM workspace.outages.silver_oe417
    GROUP BY incident_id, state_abbr
),
empty_keys AS (
    SELECT fips_code, reading_time, COUNT(*) AS n
    FROM workspace.outages.silver_empty_slots
    GROUP BY fips_code, reading_time
),
duplicate_keys AS (
    SELECT 'silver_outages' AS table_name, 'fips_code, reading_time' AS key_columns,
           COALESCE(SUM(n - 1), 0) AS value
    FROM outage_keys
    UNION ALL
    SELECT 'dim_county_customers', 'fips_code', COALESCE(SUM(n - 1), 0) FROM county_keys
    UNION ALL
    SELECT 'silver_storm_events', 'event_id, fips_code, eaglei_fips', COALESCE(SUM(n - 1), 0) FROM storm_keys
    UNION ALL
    SELECT 'silver_storm_events_excluded', 'event_id', COALESCE(SUM(n - 1), 0) FROM excluded_keys
    UNION ALL
    SELECT 'silver_utility_reliability', 'year, utility_number, state_abbr', COALESCE(SUM(n - 1), 0)
    FROM utility_keys
    UNION ALL
    SELECT 'silver_oe417', 'incident_id, state_abbr', COALESCE(SUM(n - 1), 0) FROM oe417_keys
    UNION ALL
    SELECT 'silver_empty_slots', 'fips_code, reading_time', COALESCE(SUM(n - 1), 0) FROM empty_keys
),
outage_stats AS (
    SELECT
        COALESCE(COUNT_IF(fips_code IS NULL OR reading_time IS NULL OR year IS NULL OR state_abbr IS NULL
                 OR customers_out IS NULL), 0) AS null_keys,
        COALESCE(COUNT_IF(customers_out < 0), 0) AS negative_readings,
        COALESCE(COUNT_IF(MINUTE(reading_time) % ${interval_minutes} <> 0 OR SECOND(reading_time) <> 0), 0) AS off_slot,
        COALESCE(COUNT_IF(year NOT IN (${study_years})), 0) AS outside_years,
        -- D-035: each reading gets at most one flag.
        COALESCE(COUNT_IF(CAST(is_dropout AS INT) + CAST(is_spike AS INT) + CAST(is_implausible AS INT)
                 + CAST(is_plateau AS INT) + CAST(is_overcount AS INT) > 1), 0) AS several_flags
    FROM workspace.outages.silver_outages
),
county_stats AS (
    SELECT
        COALESCE(COUNT_IF(fips_code IS NULL OR denominator_source IS NULL), 0) AS null_keys,
        COALESCE(COUNT_IF(customers <= 0 OR has_denominator <> (customers IS NOT NULL)), 0) AS bad_denominators
    FROM workspace.outages.dim_county_customers
),
storm_stats AS (
    SELECT
        COALESCE(COUNT_IF(event_id IS NULL OR event_type IS NULL OR year IS NULL OR fips_code IS NULL
                 OR begin_utc IS NULL OR end_utc IS NULL), 0) AS null_keys,
        COALESCE(COUNT_IF(end_utc < begin_utc), 0) AS end_before_begin
    FROM workspace.outages.silver_storm_events
),
excluded_stats AS (
    SELECT COALESCE(COUNT_IF(event_id IS NULL OR reason IS NULL), 0) AS null_keys
    FROM workspace.outages.silver_storm_events_excluded
),
utility_stats AS (
    SELECT
        COALESCE(COUNT_IF(year IS NULL OR utility_number IS NULL OR state_abbr IS NULL), 0) AS null_keys,
        COALESCE(COUNT_IF(saidi_with_med < 0 OR saifi_with_med < 0 OR saidi_without_med < 0
                 OR saifi_without_med < 0 OR customers < 0), 0) AS negative_values
    FROM workspace.outages.silver_utility_reliability
),
oe417_stats AS (
    SELECT
        COALESCE(COUNT_IF(incident_id IS NULL OR year IS NULL), 0) AS null_keys,
        COALESCE(COUNT_IF(restore_utc < start_utc), 0) AS restore_before_start,
        COALESCE(COUNT_IF(customers_affected < 0 OR demand_loss_mw < 0), 0) AS negative_values
    FROM workspace.outages.silver_oe417
),
outage_counties AS (
    SELECT DISTINCT fips_code
    FROM workspace.outages.silver_outages
),
missing_counties AS (
    SELECT COUNT(*) AS value
    FROM outage_counties AS o
    LEFT JOIN workspace.outages.dim_county_customers AS d
        ON o.fips_code = d.fips_code
    WHERE d.fips_code IS NULL
),
oe417_states AS (
    SELECT COALESCE(COUNT_IF(o.state_abbr IS NOT NULL AND r.state_abbr IS NULL), 0) AS value
    FROM workspace.outages.silver_oe417 AS o
    LEFT JOIN workspace.outages.bronze_state_regions AS r
        ON o.state_abbr = r.state_abbr
),
empty_stats AS (
    SELECT
        COALESCE(COUNT_IF(e.fips_code IS NULL OR e.reading_time IS NULL OR e.year IS NULL
                 OR e.state_abbr IS NULL), 0) AS null_keys,
        -- D-103: a slot is empty only when no row of it had a value.
        COALESCE(COUNT_IF(s.fips_code IS NOT NULL), 0) AS has_reading
    FROM workspace.outages.silver_empty_slots AS e
    LEFT JOIN workspace.outages.silver_outages AS s
        ON e.fips_code = s.fips_code AND e.reading_time = s.reading_time
),
-- D-105: the region denominators split the old county denominators, so both add up to the same
-- customers, up to one per region from rounding.
ct_regions AS (
    SELECT
        COALESCE(SUM(d.customers), 0) AS region_customers,
        COUNT(*) AS regions
    FROM workspace.outages.dim_county_customers AS d
    WHERE d.denominator_source = 'ct_crosswalk'
),
ct_old_fips AS (
    SELECT DISTINCT old_county_fips
    FROM workspace.outages.bronze_ct_planning_regions
),
ct_old_counties AS (
    SELECT COALESCE(SUM(d.customers), 0) AS old_customers
    FROM workspace.outages.dim_county_customers AS d
    INNER JOIN ct_old_fips AS p
        ON d.fips_code = p.old_county_fips
),
ct_totals AS (
    SELECT
        CASE WHEN r.regions = 0 THEN 0 ELSE ABS(r.region_customers - o.old_customers) END AS value,
        r.regions AS max_value
    FROM ct_regions AS r
    CROSS JOIN ct_old_counties AS o
),
checks AS (
    SELECT 'row_count' AS check_type, 'rows' AS check_name, table_name, value, min_value, max_value,
           'Rows within the tolerance of the expected count in config' AS description
    FROM row_counts
    UNION ALL
    SELECT 'unique_key', 'duplicate_keys', table_name, value, CAST(NULL AS BIGINT), 0,
           CONCAT('Rows beyond one per ', key_columns)
    FROM duplicate_keys
    UNION ALL
    SELECT 'not_null', 'null_keys', 'silver_outages', null_keys, NULL, 0,
           'Readings with an empty fips_code, reading_time, year, state_abbr or customers_out'
    FROM outage_stats
    UNION ALL
    SELECT 'not_null', 'null_keys', 'dim_county_customers', null_keys, NULL, 0,
           'Counties with an empty fips_code or denominator_source'
    FROM county_stats
    UNION ALL
    SELECT 'not_null', 'null_keys', 'silver_storm_events', null_keys, NULL, 0,
           'Storm rows with an empty event_id, event_type, year, fips_code, begin_utc or end_utc'
    FROM storm_stats
    UNION ALL
    SELECT 'not_null', 'null_keys', 'silver_storm_events_excluded', null_keys, NULL, 0,
           'Excluded storms with an empty event_id or reason'
    FROM excluded_stats
    UNION ALL
    SELECT 'not_null', 'null_keys', 'silver_utility_reliability', null_keys, NULL, 0,
           'Utility rows with an empty year, utility_number or state_abbr'
    FROM utility_stats
    UNION ALL
    SELECT 'not_null', 'null_keys', 'silver_oe417', null_keys, NULL, 0,
           'Incident rows with an empty incident_id or year'
    FROM oe417_stats
    UNION ALL
    SELECT 'valid_range', 'negative_readings', 'silver_outages', negative_readings, NULL, 0,
           'Readings with customers_out below 0'
    FROM outage_stats
    UNION ALL
    SELECT 'valid_range', 'off_slot', 'silver_outages', off_slot, NULL, 0,
           'Readings whose time is not on a collection slot (D-020)'
    FROM outage_stats
    UNION ALL
    SELECT 'valid_range', 'outside_study_years', 'silver_outages', outside_years, NULL, 0,
           'Readings in a year that is not in eaglei.years in config'
    FROM outage_stats
    UNION ALL
    SELECT 'valid_range', 'several_flags', 'silver_outages', several_flags, NULL, 0,
           'Readings with more than one cleaning flag (D-035)'
    FROM outage_stats
    UNION ALL
    SELECT 'valid_range', 'bad_denominators', 'dim_county_customers', bad_denominators, NULL, 0,
           'Counties with customers of 0 or less, or has_denominator that disagrees with customers'
    FROM county_stats
    UNION ALL
    SELECT 'valid_range', 'end_before_begin', 'silver_storm_events', end_before_begin, NULL, 0,
           'Storm rows that end before they begin'
    FROM storm_stats
    UNION ALL
    SELECT 'valid_range', 'negative_values', 'silver_utility_reliability', negative_values, NULL, 0,
           'Utility rows with SAIDI, SAIFI or customers below 0'
    FROM utility_stats
    UNION ALL
    SELECT 'valid_range', 'restore_before_start', 'silver_oe417', restore_before_start, NULL, 0,
           'Incidents restored before they started'
    FROM oe417_stats
    UNION ALL
    SELECT 'valid_range', 'negative_values', 'silver_oe417', negative_values, NULL, 0,
           'Incidents with customers or demand loss below 0'
    FROM oe417_stats
    UNION ALL
    SELECT 'integrity', 'county_not_in_dim', 'silver_outages', value, NULL, 0,
           'Counties with readings but no row in dim_county_customers'
    FROM missing_counties
    UNION ALL
    SELECT 'integrity', 'state_not_in_regions', 'silver_oe417', value, NULL, 0,
           'Incident rows whose state is not in bronze_state_regions'
    FROM oe417_states
    UNION ALL
    SELECT 'not_null', 'null_keys', 'silver_empty_slots', null_keys, NULL, 0,
           'Empty slots with an empty fips_code, reading_time, year or state_abbr'
    FROM empty_stats
    UNION ALL
    SELECT 'integrity', 'empty_slot_has_reading', 'silver_empty_slots', has_reading, NULL, 0,
           'Empty slots that also hold a reading in silver_outages (D-103)'
    FROM empty_stats
    UNION ALL
    SELECT 'integrity', 'ct_region_total', 'dim_county_customers', value, NULL, max_value,
           'Customers between the Connecticut region and old county denominators, at most one per region (D-105)'
    FROM ct_totals
)
SELECT
    ${run_started_at} AS run_started_at,
    'silver' AS layer,
    check_type,
    check_name,
    table_name,
    CAST(NULL AS INT) AS year,
    value,
    min_value,
    max_value,
    CASE
        WHEN min_value IS NULL AND max_value IS NULL THEN NULL
        ELSE COALESCE(value BETWEEN COALESCE(min_value, value) AND COALESCE(max_value, value), FALSE)
    END AS passed,
    description
FROM checks;

-- section gold

INSERT INTO workspace.outages.gold_quality_results
WITH row_counts AS (
    ${gold_row_counts}
),
slot_keys AS (
    SELECT slot_time, COUNT(*) AS n
    FROM workspace.outages.gold_collection_runs
    GROUP BY slot_time
),
threshold_keys AS (
    SELECT fips_code, COUNT(*) AS n
    FROM workspace.outages.gold_event_thresholds
    GROUP BY fips_code
),
event_keys AS (
    SELECT event_id, COUNT(*) AS n
    FROM workspace.outages.gold_outage_events
    GROUP BY event_id
),
match_keys AS (
    SELECT event_id, COUNT(*) AS n
    FROM workspace.outages.gold_event_storm_match
    GROUP BY event_id
),
restoration_keys AS (
    SELECT event_id, COUNT(*) AS n
    FROM workspace.outages.gold_event_restoration
    GROUP BY event_id
),
county_year_keys AS (
    SELECT year, fips_code, COUNT(*) AS n
    FROM workspace.outages.gold_county_reliability
    GROUP BY year, fips_code
),
state_year_keys AS (
    SELECT year, state_abbr, COUNT(*) AS n
    FROM workspace.outages.gold_state_reliability
    GROUP BY year, state_abbr
),
utility_keys AS (
    SELECT year, utility_number, state_abbr, COUNT(*) AS n
    FROM workspace.outages.gold_utility_reliability
    GROUP BY year, utility_number, state_abbr
),
check_day_keys AS (
    SELECT state_abbr, outage_date, COUNT(*) AS n
    FROM workspace.outages.gold_oe417_check
    GROUP BY state_abbr, outage_date
),
year_total_keys AS (
    SELECT year, county_set, COUNT(*) AS n
    FROM workspace.outages.gold_year_totals
    GROUP BY year, county_set
),
duplicate_keys AS (
    SELECT 'gold_collection_runs' AS table_name, 'slot_time' AS key_columns,
           COALESCE(SUM(n - 1), 0) AS value
    FROM slot_keys
    UNION ALL
    SELECT 'gold_event_thresholds', 'fips_code', COALESCE(SUM(n - 1), 0) FROM threshold_keys
    UNION ALL
    SELECT 'gold_outage_events', 'event_id', COALESCE(SUM(n - 1), 0) FROM event_keys
    UNION ALL
    SELECT 'gold_event_storm_match', 'event_id', COALESCE(SUM(n - 1), 0) FROM match_keys
    UNION ALL
    SELECT 'gold_event_restoration', 'event_id', COALESCE(SUM(n - 1), 0) FROM restoration_keys
    UNION ALL
    SELECT 'gold_county_reliability', 'year, fips_code', COALESCE(SUM(n - 1), 0) FROM county_year_keys
    UNION ALL
    SELECT 'gold_state_reliability', 'year, state_abbr', COALESCE(SUM(n - 1), 0) FROM state_year_keys
    UNION ALL
    SELECT 'gold_utility_reliability', 'year, utility_number, state_abbr', COALESCE(SUM(n - 1), 0)
    FROM utility_keys
    UNION ALL
    SELECT 'gold_oe417_check', 'state_abbr, outage_date', COALESCE(SUM(n - 1), 0) FROM check_day_keys
    UNION ALL
    SELECT 'gold_year_totals', 'year, county_set', COALESCE(SUM(n - 1), 0) FROM year_total_keys
),
slot_stats AS (
    SELECT
        COALESCE(COUNT_IF(slot_time IS NULL OR year IS NULL), 0) AS null_keys,
        COALESCE(COUNT_IF(year NOT IN (${study_years})), 0) AS outside_years
    FROM workspace.outages.gold_collection_runs
),
threshold_stats AS (
    SELECT
        COALESCE(COUNT_IF(fips_code IS NULL OR event_threshold IS NULL), 0) AS null_keys,
        COALESCE(COUNT_IF(event_threshold < ${event_min_customers}), 0) AS below_floor
    FROM workspace.outages.gold_event_thresholds
),
event_stats AS (
    SELECT
        COALESCE(COUNT_IF(event_id IS NULL OR fips_code IS NULL OR state_abbr IS NULL OR year IS NULL
                 OR event_start IS NULL OR event_end IS NULL), 0) AS null_keys,
        COALESCE(COUNT_IF(event_end <= event_start OR duration_hours <= 0), 0) AS not_after_start,
        COALESCE(COUNT_IF(customer_hours_lost < 0 OR customer_hours_lost > customer_hours_lost_raw), 0)
            AS hours_outside_raw,
        COALESCE(COUNT_IF(peak_customers_out < event_threshold), 0) AS peak_below_threshold,
        COALESCE(COUNT_IF(year NOT IN (${study_years})), 0) AS outside_years,
        COALESCE(COUNT_IF(empty_hours < 0 OR empty_hours >= duration_hours), 0) AS empty_hours_outside
    FROM workspace.outages.gold_outage_events
),
-- D-131: the peak sits inside its event, and the restored point comes after the peak and before
-- the search stopped.
restoration_stats AS (
    SELECT
        COALESCE(COUNT_IF(r.event_id IS NULL OR r.peak_at IS NULL OR r.search_end IS NULL), 0) AS null_keys,
        COALESCE(COUNT_IF(r.peak_at < e.event_start OR r.peak_at >= e.event_end), 0) AS peak_outside_event,
        COALESCE(COUNT_IF(r.restored_at <= r.peak_at OR r.t90_hours <= 0), 0) AS not_after_peak,
        COALESCE(COUNT_IF(r.restored_at >= r.search_end), 0) AS after_search_end
    FROM workspace.outages.gold_event_restoration AS r
    INNER JOIN workspace.outages.gold_outage_events AS e
        ON r.event_id = e.event_id
),
match_stats AS (
    SELECT
        COALESCE(COUNT_IF(event_id IS NULL OR storm_event_type IS NULL), 0) AS null_keys,
        COALESCE(COUNT_IF(storm_event_type <> 'unmatched' AND (overlap_hours <= 0 OR candidate_storms < 1)), 0)
            AS empty_matches
    FROM workspace.outages.gold_event_storm_match
),
county_stats AS (
    SELECT
        COALESCE(COUNT_IF(year IS NULL OR fips_code IS NULL), 0) AS null_keys,
        COALESCE(COUNT_IF(customer_hours_per_1000 < 0), 0) AS negative_rates,
        COALESCE(COUNT_IF(rank_in_year IS NOT NULL AND NOT ranking_eligible), 0) AS ranked_not_eligible,
        COALESCE(COUNT_IF(in_fixed_cohort AND (customers IS NULL OR pr_region IS NOT NULL
                 OR geography_change IS NOT NULL)), 0) AS cohort_not_comparable
    FROM workspace.outages.gold_county_reliability
),
-- D-108: the fixed cohort is the same counties every year, so it has one size.
cohort_sizes AS (
    SELECT COUNT(DISTINCT counties_reporting) AS value
    FROM workspace.outages.gold_year_totals
    WHERE county_set = 'fixed_cohort'
),
state_stats AS (
    SELECT
        COALESCE(COUNT_IF(year IS NULL OR state_abbr IS NULL), 0) AS null_keys,
        COALESCE(COUNT_IF(customer_hours_per_1000 < 0), 0) AS negative_rates
    FROM workspace.outages.gold_state_reliability
),
utility_stats AS (
    SELECT COALESCE(COUNT_IF(year IS NULL OR utility_number IS NULL OR state_abbr IS NULL), 0) AS null_keys
    FROM workspace.outages.gold_utility_reliability
),
check_day_stats AS (
    SELECT
        COALESCE(COUNT_IF(state_abbr IS NULL OR outage_date IS NULL), 0) AS null_keys,
        COALESCE(COUNT_IF(NOT is_oe417_major AND NOT is_eaglei_large), 0) AS from_neither_side
    FROM workspace.outages.gold_oe417_check
),
storm_ids AS (
    SELECT DISTINCT event_id
    FROM workspace.outages.silver_storm_events
),
incident_ids AS (
    SELECT DISTINCT incident_id
    FROM workspace.outages.silver_oe417
),
-- Facts to dimensions: every county, state, event, storm and incident a gold row names must
-- exist in the table it comes from.
orphans AS (
    SELECT 'gold_outage_events' AS table_name, 'county_not_in_dim' AS check_name,
           'Events whose county has no row in dim_county_customers' AS description, COUNT(*) AS value
    FROM workspace.outages.gold_outage_events AS e
    LEFT JOIN workspace.outages.dim_county_customers AS d
        ON e.fips_code = d.fips_code
    WHERE d.fips_code IS NULL
    UNION ALL
    SELECT 'gold_outage_events', 'state_not_in_regions',
           'Events whose state is not in bronze_state_regions', COUNT(*)
    FROM workspace.outages.gold_outage_events AS e
    LEFT JOIN workspace.outages.bronze_state_regions AS r
        ON e.state_abbr = r.state_abbr
    WHERE r.state_abbr IS NULL
    UNION ALL
    SELECT 'gold_event_storm_match', 'event_not_in_events',
           'Storm match rows whose event is not in gold_outage_events', COUNT(*)
    FROM workspace.outages.gold_event_storm_match AS m
    LEFT JOIN workspace.outages.gold_outage_events AS e
        ON m.event_id = e.event_id
    WHERE e.event_id IS NULL
    UNION ALL
    SELECT 'gold_event_restoration', 'event_not_in_events',
           'Restoration rows whose event is not in gold_outage_events', COUNT(*)
    FROM workspace.outages.gold_event_restoration AS r
    LEFT JOIN workspace.outages.gold_outage_events AS e
        ON r.event_id = e.event_id
    WHERE e.event_id IS NULL
    UNION ALL
    SELECT 'gold_event_storm_match', 'storm_not_in_storms',
           'Matched storms that are not in silver_storm_events', COUNT(*)
    FROM workspace.outages.gold_event_storm_match AS m
    LEFT JOIN storm_ids AS s
        ON m.storm_event_id = s.event_id
    WHERE m.storm_event_id IS NOT NULL
      AND s.event_id IS NULL
    UNION ALL
    SELECT 'gold_county_reliability', 'county_not_in_dim',
           'County rows with no row in dim_county_customers', COUNT(*)
    FROM workspace.outages.gold_county_reliability AS c
    LEFT JOIN workspace.outages.dim_county_customers AS d
        ON c.fips_code = d.fips_code
    WHERE d.fips_code IS NULL
    UNION ALL
    SELECT 'gold_state_reliability', 'state_not_in_regions',
           'State rows whose state is not in bronze_state_regions', COUNT(*)
    FROM workspace.outages.gold_state_reliability AS s
    LEFT JOIN workspace.outages.bronze_state_regions AS r
        ON s.state_abbr = r.state_abbr
    WHERE r.state_abbr IS NULL
    UNION ALL
    SELECT 'gold_utility_reliability', 'state_not_in_regions',
           'Utility rows whose state is not in bronze_state_regions', COUNT(*)
    FROM workspace.outages.gold_utility_reliability AS u
    LEFT JOIN workspace.outages.bronze_state_regions AS r
        ON u.state_abbr = r.state_abbr
    WHERE r.state_abbr IS NULL
    UNION ALL
    SELECT 'gold_oe417_check', 'event_not_in_events',
           'Check days whose top EAGLE-I event is not in gold_outage_events', COUNT(*)
    FROM workspace.outages.gold_oe417_check AS k
    LEFT JOIN workspace.outages.gold_outage_events AS e
        ON k.eaglei_top_event_id = e.event_id
    WHERE k.eaglei_top_event_id IS NOT NULL
      AND e.event_id IS NULL
    UNION ALL
    SELECT 'gold_oe417_check', 'incident_not_in_oe417',
           'Check days whose first incident is not in silver_oe417', COUNT(*)
    FROM workspace.outages.gold_oe417_check AS k
    LEFT JOIN incident_ids AS i
        ON k.oe417_first_incident = i.incident_id
    WHERE k.oe417_first_incident IS NOT NULL
      AND i.incident_id IS NULL
),
checks AS (
    SELECT 'row_count' AS check_type, 'rows' AS check_name, table_name, value, min_value, max_value,
           'Rows within the tolerance of the expected count in config' AS description
    FROM row_counts
    UNION ALL
    SELECT 'unique_key', 'duplicate_keys', table_name, value, CAST(NULL AS BIGINT), 0,
           CONCAT('Rows beyond one per ', key_columns)
    FROM duplicate_keys
    UNION ALL
    SELECT 'not_null', 'null_keys', 'gold_collection_runs', null_keys, NULL, 0,
           'Slots with an empty slot_time or year'
    FROM slot_stats
    UNION ALL
    SELECT 'not_null', 'null_keys', 'gold_event_thresholds', null_keys, NULL, 0,
           'Counties with an empty fips_code or event_threshold'
    FROM threshold_stats
    UNION ALL
    SELECT 'not_null', 'null_keys', 'gold_outage_events', null_keys, NULL, 0,
           'Events with an empty event_id, fips_code, state_abbr, year, event_start or event_end'
    FROM event_stats
    UNION ALL
    SELECT 'not_null', 'null_keys', 'gold_event_restoration', null_keys, NULL, 0,
           'Restoration rows with an empty event_id, peak_at or search_end'
    FROM restoration_stats
    UNION ALL
    SELECT 'not_null', 'null_keys', 'gold_event_storm_match', null_keys, NULL, 0,
           'Match rows with an empty event_id or storm_event_type'
    FROM match_stats
    UNION ALL
    SELECT 'not_null', 'null_keys', 'gold_county_reliability', null_keys, NULL, 0,
           'County rows with an empty year or fips_code'
    FROM county_stats
    UNION ALL
    SELECT 'not_null', 'null_keys', 'gold_state_reliability', null_keys, NULL, 0,
           'State rows with an empty year or state_abbr'
    FROM state_stats
    UNION ALL
    SELECT 'not_null', 'null_keys', 'gold_utility_reliability', null_keys, NULL, 0,
           'Utility rows with an empty year, utility_number or state_abbr'
    FROM utility_stats
    UNION ALL
    SELECT 'not_null', 'null_keys', 'gold_oe417_check', null_keys, NULL, 0,
           'Check days with an empty state_abbr or outage_date'
    FROM check_day_stats
    UNION ALL
    SELECT 'valid_range', 'outside_study_years', 'gold_collection_runs', outside_years, NULL, 0,
           'Slots in a year that is not in eaglei.years in config'
    FROM slot_stats
    UNION ALL
    SELECT 'valid_range', 'below_floor', 'gold_event_thresholds', below_floor, NULL, 0,
           'Thresholds below eaglei.events.min_customers in config (D-039)'
    FROM threshold_stats
    UNION ALL
    SELECT 'valid_range', 'not_after_start', 'gold_outage_events', not_after_start, NULL, 0,
           'Events that end at or before their start, or last 0 hours or less'
    FROM event_stats
    UNION ALL
    SELECT 'valid_range', 'hours_outside_raw', 'gold_outage_events', hours_outside_raw, NULL, 0,
           'Events whose capped customer-hours are below 0 or above the raw customer-hours (D-041)'
    FROM event_stats
    UNION ALL
    SELECT 'valid_range', 'peak_below_threshold', 'gold_outage_events', peak_below_threshold, NULL, 0,
           'Events that never reach their county threshold'
    FROM event_stats
    UNION ALL
    SELECT 'valid_range', 'outside_study_years', 'gold_outage_events', outside_years, NULL, 0,
           'Events that start in a year that is not in eaglei.years in config'
    FROM event_stats
    UNION ALL
    SELECT 'valid_range', 'empty_hours_outside_event', 'gold_outage_events', empty_hours_outside, NULL, 0,
           'Events whose empty hours are below 0 or not below their duration (D-104)'
    FROM event_stats
    UNION ALL
    SELECT 'valid_range', 'peak_outside_event', 'gold_event_restoration', peak_outside_event, NULL, 0,
           'Restoration rows whose peak is not inside the event (D-131)'
    FROM restoration_stats
    UNION ALL
    SELECT 'valid_range', 'not_after_peak', 'gold_event_restoration', not_after_peak, NULL, 0,
           'Restoration rows restored at or before the peak (D-131)'
    FROM restoration_stats
    UNION ALL
    SELECT 'valid_range', 'after_search_end', 'gold_event_restoration', after_search_end, NULL, 0,
           'Restoration rows restored at or after the next event or the end of the data (D-131)'
    FROM restoration_stats
    UNION ALL
    SELECT 'valid_range', 'empty_matches', 'gold_event_storm_match', empty_matches, NULL, 0,
           'Matched events with no overlap hours or no candidate storm'
    FROM match_stats
    UNION ALL
    SELECT 'valid_range', 'negative_rates', 'gold_county_reliability', negative_rates, NULL, 0,
           'County rows with customer-hours per 1,000 below 0'
    FROM county_stats
    UNION ALL
    SELECT 'valid_range', 'ranked_not_eligible', 'gold_county_reliability', ranked_not_eligible, NULL, 0,
           'County rows with a rank that are not ranking eligible (D-023)'
    FROM county_stats
    UNION ALL
    SELECT 'valid_range', 'cohort_not_comparable', 'gold_county_reliability', cohort_not_comparable, NULL, 0,
           'Fixed cohort rows without a denominator, in Puerto Rico or with a code change (D-108)'
    FROM county_stats
    UNION ALL
    SELECT 'valid_range', 'cohort_sizes', 'gold_year_totals', value, 1, 1,
           'Distinct fixed cohort sizes across the years, expected 1 (D-108)'
    FROM cohort_sizes
    UNION ALL
    SELECT 'valid_range', 'negative_rates', 'gold_state_reliability', negative_rates, NULL, 0,
           'State rows with customer-hours per 1,000 below 0'
    FROM state_stats
    UNION ALL
    SELECT 'valid_range', 'from_neither_side', 'gold_oe417_check', from_neither_side, NULL, 0,
           'Check days that neither OE-417 nor EAGLE-I marks (D-075)'
    FROM check_day_stats
    UNION ALL
    SELECT 'integrity', check_name, table_name, value, NULL, 0, description
    FROM orphans
)
SELECT
    ${run_started_at} AS run_started_at,
    'gold' AS layer,
    check_type,
    check_name,
    table_name,
    CAST(NULL AS INT) AS year,
    value,
    min_value,
    max_value,
    CASE
        WHEN min_value IS NULL AND max_value IS NULL THEN NULL
        ELSE COALESCE(value BETWEEN COALESCE(min_value, value) AND COALESCE(max_value, value), FALSE)
    END AS passed,
    description
FROM checks;

-- D-040 to D-042: every valid reading at or above its county threshold must sit in exactly one
-- event of its county, and each event's customer-hours must equal the capped sum of its readings.
-- The second check catches an event that lost or gained readings even when the first holds.
INSERT INTO workspace.outages.gold_quality_results
WITH qualifying AS (
    SELECT
        s.fips_code,
        s.reading_time,
        LEAST(s.customers_out, COALESCE(t.customers, s.customers_out)) AS capped
    FROM workspace.outages.silver_outages AS s
    INNER JOIN workspace.outages.gold_event_thresholds AS t
        ON s.fips_code = t.fips_code
    WHERE NOT (s.is_dropout OR s.is_spike OR s.is_implausible OR s.is_plateau)
      AND s.customers_out >= t.event_threshold
),
covered AS (
    SELECT q.fips_code, q.reading_time, q.capped, e.event_id
    FROM qualifying AS q
    LEFT JOIN workspace.outages.gold_outage_events AS e
        ON q.fips_code = e.fips_code
       AND q.reading_time >= e.event_start
       AND q.reading_time < e.event_end
),
reading_events AS (
    SELECT fips_code, reading_time, COUNT(event_id) AS events
    FROM covered
    GROUP BY fips_code, reading_time
),
event_readings AS (
    SELECT event_id, SUM(capped) * ${interval_minutes} / 60.0 AS customer_hours
    FROM covered
    WHERE event_id IS NOT NULL
    GROUP BY event_id
),
event_totals AS (
    SELECT COALESCE(COUNT_IF(r.event_id IS NULL OR ABS(e.customer_hours_lost - r.customer_hours) > 0.001), 0) AS value
    FROM workspace.outages.gold_outage_events AS e
    LEFT JOIN event_readings AS r
        ON e.event_id = r.event_id
),
checks AS (
    SELECT 'reading_not_in_one_event' AS check_name, 'silver_outages' AS table_name,
           COALESCE(COUNT_IF(events <> 1), 0) AS value,
           'Qualifying readings that sit in no event or in more than one (D-040)' AS description
    FROM reading_events
    UNION ALL
    SELECT 'hours_not_reconciled', 'gold_outage_events', value,
           'Events whose customer-hours differ from the capped sum of their readings (D-041)'
    FROM event_totals
)
SELECT
    ${run_started_at} AS run_started_at,
    'gold' AS layer,
    'event_coverage' AS check_type,
    check_name,
    table_name,
    CAST(NULL AS INT) AS year,
    value,
    CAST(NULL AS BIGINT) AS min_value,
    CAST(0 AS BIGINT) AS max_value,
    COALESCE(value = 0, FALSE) AS passed,
    description
FROM checks;

-- section footnotes

-- D-076: counts behind the quality footnotes. NOAA counts use the year of the NOAA file, OE-417
-- counts the year of the summary and match counts the year the outage event started. Only the
-- storm types in no config list must be 0, and that row is a gate.
INSERT INTO workspace.outages.gold_quality_results
WITH storm_types AS (
    ${storm_event_types}
),
storm_rows AS (
    SELECT
        CAST(REGEXP_EXTRACT(s.source_file, '_d([0-9]{4})_c', 1) AS INT) AS year,
        s.eaglei_covered,
        t.match_rule
    FROM workspace.outages.silver_storm_events AS s
    LEFT JOIN storm_types AS t
        ON s.event_type = t.event_type
),
storm_counts AS (
    SELECT
        year,
        COALESCE(COUNT_IF(NOT eaglei_covered), 0) AS not_covered,
        COALESCE(COUNT_IF(eaglei_covered AND match_rule = 'no_timing_signal'), 0) AS no_timing_signal,
        COALESCE(COUNT_IF(eaglei_covered AND match_rule = 'no_grid_damage'), 0) AS no_grid_damage,
        COALESCE(COUNT_IF(eaglei_covered AND match_rule IS NULL), 0) AS type_not_listed
    FROM storm_rows
    GROUP BY year
),
excluded_rows AS (
    SELECT CAST(REGEXP_EXTRACT(source_file, '_d([0-9]{4})_c', 1) AS INT) AS year, reason
    FROM workspace.outages.silver_storm_events_excluded
),
excluded_counts AS (
    SELECT
        c.year,
        COALESCE(COUNT_IF(x.reason = 'marine_zone'), 0) AS marine_zone,
        COALESCE(COUNT_IF(x.reason = 'outside_eaglei_area'), 0) AS outside_eaglei_area,
        COALESCE(COUNT_IF(x.reason = 'zone_not_found'), 0) AS zone_not_found
    FROM storm_counts AS c
    LEFT JOIN excluded_rows AS x
        ON c.year = x.year
    GROUP BY c.year
),
match_counts AS (
    SELECT year, COALESCE(COUNT_IF(match_approximate), 0) AS matched_approximate
    FROM workspace.outages.gold_event_storm_match
    GROUP BY year
),
empty_counts AS (
    SELECT year, COALESCE(COUNT_IF(empty_hours > 0), 0) AS events_with_empty_slots
    FROM workspace.outages.gold_outage_events
    GROUP BY year
),
t90_counts AS (
    SELECT year, COALESCE(COUNT_IF(NOT t90_reached), 0) AS not_reached
    FROM workspace.outages.gold_event_restoration
    GROUP BY year
),
county_counts AS (
    SELECT
        year,
        COALESCE(COUNT_IF(geography_change IS NOT NULL), 0) AS geography_change_rows,
        COALESCE(COUNT_IF(in_fixed_cohort), 0) AS cohort_counties
    FROM workspace.outages.gold_county_reliability
    GROUP BY year
),
oe417_incidents AS (
    SELECT
        incident_id,
        MAX(year) AS year,
        BOOL_OR(LOWER(alert_criteria) LIKE '%${oe417_major_criterion}%') AS is_major,
        COUNT(state_abbr) = 0 AS no_state,
        COUNT(start_utc) = 0 AS no_start
    FROM workspace.outages.silver_oe417
    GROUP BY incident_id
),
oe417_counts AS (
    SELECT
        year,
        COALESCE(COUNT_IF(is_major), 0) AS majors,
        COALESCE(COUNT_IF(is_major AND no_state), 0) AS majors_no_state,
        COALESCE(COUNT_IF(is_major AND NOT no_state AND no_start), 0) AS majors_no_start
    FROM oe417_incidents
    GROUP BY year
),
footnotes AS (
    SELECT 'storm_events_marine_zone' AS check_name, 'silver_storm_events_excluded' AS table_name,
           year, marine_zone AS value, CAST(NULL AS BIGINT) AS max_value,
           'NOAA events in marine zones, which have no county' AS description
    FROM excluded_counts
    UNION ALL
    SELECT 'storm_events_outside_eaglei_area', 'silver_storm_events_excluded', year, outside_eaglei_area, NULL,
           'NOAA events outside the EAGLE-I area, like Guam and American Samoa'
    FROM excluded_counts
    UNION ALL
    SELECT 'storm_events_zone_not_found', 'silver_storm_events_excluded', year, zone_not_found, NULL,
           'NOAA zone events whose zone is in no NWS zone file'
    FROM excluded_counts
    UNION ALL
    SELECT 'storm_rows_not_covered', 'silver_storm_events', year, not_covered, NULL,
           'Storm county rows in counties with no EAGLE-I readings'
    FROM storm_counts
    UNION ALL
    SELECT 'storm_rows_no_timing_signal', 'silver_storm_events', year, no_timing_signal, NULL,
           'Covered storm rows of types left out of matching for no timing signal (D-069)'
    FROM storm_counts
    UNION ALL
    SELECT 'storm_rows_no_grid_damage', 'silver_storm_events', year, no_grid_damage, NULL,
           'Covered storm rows of types left out of matching for no grid damage (D-069)'
    FROM storm_counts
    UNION ALL
    SELECT 'storm_rows_type_not_listed', 'silver_storm_events', year, type_not_listed, 0,
           'Covered storm rows of a type in no list in config/pipeline.yml, expected 0'
    FROM storm_counts
    UNION ALL
    SELECT 'outage_events_matched_approximate', 'gold_event_storm_match', year, matched_approximate, NULL,
           'Outage events matched to a storm placed by an approximate county map (D-062, D-105)'
    FROM match_counts
    UNION ALL
    SELECT 'outage_events_with_empty_slots', 'gold_outage_events', year, events_with_empty_slots, NULL,
           'Outage events that bridge empty slots, which add no customer-hours (D-104)'
    FROM empty_counts
    UNION ALL
    SELECT 'outage_events_t90_not_reached', 'gold_event_restoration', year, not_reached, NULL,
           'Outage events that never get 90% of the peak back before the next event or the end of the data (D-131)'
    FROM t90_counts
    UNION ALL
    SELECT 'county_rows_geography_change', 'gold_county_reliability', year, geography_change_rows, NULL,
           'Connecticut county and region rows of the switch year, left out of the ranks (D-105)'
    FROM county_counts
    UNION ALL
    SELECT 'fixed_cohort_counties', 'gold_county_reliability', year, cohort_counties, NULL,
           'Counties in the fixed cohort that report in every year (D-108)'
    FROM county_counts
    UNION ALL
    SELECT 'oe417_major_incidents', 'silver_oe417', year, majors, NULL,
           'OE-417 incidents filed under the loss of service to more than 50,000 customers criterion'
    FROM oe417_counts
    UNION ALL
    SELECT 'oe417_major_no_state', 'silver_oe417', year, majors_no_state, NULL,
           'OE-417 major incidents that name no state, left out of gold_oe417_check'
    FROM oe417_counts
    UNION ALL
    SELECT 'oe417_major_no_start', 'silver_oe417', year, majors_no_start, NULL,
           'OE-417 major incidents with a state but no start time, left out of gold_oe417_check'
    FROM oe417_counts
)
SELECT
    ${run_started_at} AS run_started_at,
    'gold' AS layer,
    'footnote' AS check_type,
    check_name,
    table_name,
    year,
    value,
    CAST(NULL AS BIGINT) AS min_value,
    max_value,
    CASE WHEN max_value IS NOT NULL THEN COALESCE(value <= max_value, FALSE) END AS passed,
    description
FROM footnotes;
