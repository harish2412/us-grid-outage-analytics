-- Silver tables for the storm, reliability and disturbance sources (D-061 to D-065).
--
-- Placeholders written as a dollar sign and a name in braces are filled from config/pipeline.yml
-- by scripts/sql_params.py before the file runs. The same rendered SQL runs on Databricks and,
-- for testing, in DuckDB (scripts/test_sources_duckdb.py).
--
-- The runner splits files on semicolons, so none appears in this file. Where the data uses a
-- semicolon as a separator, CHR(59) stands for it.

SET TIME ZONE 'UTC';

-- Stage: one row per NOAA event, typed, with UTC times, standard state FIPS and parsed damage.
-- Both storm tables below read it, then it is dropped.
CREATE OR REPLACE TABLE workspace.outages.silver_storm_events_stage AS
WITH typed AS (
    SELECT
        CAST(event_id AS BIGINT) AS event_id,
        CAST(episode_id AS BIGINT) AS episode_id,
        event_type,
        state AS noaa_state,
        state_fips AS noaa_state_fips,
        cz_type,
        LPAD(cz_fips, 3, '0') AS cz_fips,
        cz_name,
        cz_timezone,
        -- BEGIN_DATE_TIME has a two-digit year, so the time is built from the parts.
        MAKE_TIMESTAMP(
            CAST(SUBSTR(begin_yearmonth, 1, 4) AS INT),
            CAST(SUBSTR(begin_yearmonth, 5, 2) AS INT),
            CAST(begin_day AS INT),
            CAST(SUBSTR(LPAD(begin_time, 4, '0'), 1, 2) AS INT),
            CAST(SUBSTR(LPAD(begin_time, 4, '0'), 3, 2) AS INT),
            0
        ) AS begin_local,
        MAKE_TIMESTAMP(
            CAST(SUBSTR(end_yearmonth, 1, 4) AS INT),
            CAST(SUBSTR(end_yearmonth, 5, 2) AS INT),
            CAST(end_day AS INT),
            CAST(SUBSTR(LPAD(end_time, 4, '0'), 1, 2) AS INT),
            CAST(SUBSTR(LPAD(end_time, 4, '0'), 3, 2) AS INT),
            0
        ) AS end_local,
        -- D-061: CZ_TIMEZONE ends in the offset from UTC that the office used, like CST-6.
        CAST(REGEXP_EXTRACT(cz_timezone, '(-?[0-9]+)$$', 1) AS INT) AS utc_offset_hours,
        damage_property,
        damage_crops,
        CASE UPPER(RIGHT(damage_property, 1))
            WHEN 'K' THEN 1000 WHEN 'M' THEN 1000000 WHEN 'B' THEN 1000000000 ELSE 1
        END AS property_unit,
        CASE UPPER(RIGHT(damage_crops, 1))
            WHEN 'K' THEN 1000 WHEN 'M' THEN 1000000 WHEN 'B' THEN 1000000000 ELSE 1
        END AS crops_unit,
        CAST(deaths_direct AS INT) AS deaths_direct,
        CAST(deaths_indirect AS INT) AS deaths_indirect,
        CAST(injuries_direct AS INT) AS injuries_direct,
        CAST(injuries_indirect AS INT) AS injuries_indirect,
        source_file
    FROM workspace.outages.bronze_noaa_storm_events
),
-- NOAA codes Puerto Rico 99 and the Virgin Islands 96. Codes 80 to 95 are marine areas.
mapped AS (
    SELECT
        *,
        CASE noaa_state_fips
            WHEN '99' THEN '72'
            WHEN '96' THEN '78'
            ELSE LPAD(noaa_state_fips, 2, '0')
        END AS state_fips,
        CAST(noaa_state_fips AS INT) BETWEEN 80 AND 95 AS is_marine
    FROM typed
)
SELECT
    t.event_id,
    t.episode_id,
    t.event_type,
    YEAR(t.begin_local - INTERVAL '1' HOUR * t.utc_offset_hours) AS year,
    t.begin_local,
    t.begin_local - INTERVAL '1' HOUR * t.utc_offset_hours AS begin_utc,
    t.end_local - INTERVAL '1' HOUR * t.utc_offset_hours AS end_utc,
    t.cz_timezone,
    t.noaa_state,
    t.noaa_state_fips,
    t.state_fips,
    r.state_abbr,
    t.is_marine,
    t.cz_type,
    t.cz_fips,
    t.cz_name,
    CAST(ROUND(TRY_CAST(
        CASE WHEN t.property_unit > 1 THEN SUBSTR(t.damage_property, 1, LENGTH(t.damage_property) - 1)
             ELSE t.damage_property END
        AS DECIMAL(20, 4)) * t.property_unit) AS BIGINT) AS damage_property_usd,
    CAST(ROUND(TRY_CAST(
        CASE WHEN t.crops_unit > 1 THEN SUBSTR(t.damage_crops, 1, LENGTH(t.damage_crops) - 1)
             ELSE t.damage_crops END
        AS DECIMAL(20, 4)) * t.crops_unit) AS BIGINT) AS damage_crops_usd,
    t.deaths_direct,
    t.deaths_indirect,
    t.injuries_direct,
    t.injuries_indirect,
    t.source_file
FROM mapped AS t
LEFT JOIN workspace.outages.bronze_state_regions AS r
    ON t.state_fips = r.state_fips;

-- One row per NOAA event per county (D-061, D-062). Marine areas, Samoa and Guam have no row
-- in state_regions, so they stop here and go to silver_storm_events_excluded.
CREATE OR REPLACE TABLE workspace.outages.silver_storm_events
CLUSTER BY (year, state_abbr)
AS
WITH zone_versions AS (
    ${zone_versions}
),
version_ranges AS (
    SELECT zone_version, valid_from, LEAD(valid_from) OVER (ORDER BY valid_from) AS valid_to
    FROM zone_versions
),
-- A zone that covers a county in two pieces has two lines, so keep distinct pairs.
zone_counties AS (
    SELECT DISTINCT
        REPLACE(source_file, '.dbx', '') AS zone_version,
        state_zone AS zone_code,
        LPAD(fips, 5, '0') AS fips_code
    FROM workspace.outages.bronze_nws_zone_counties
),
zone_events AS (
    SELECT event_id, CAST(begin_local AS DATE) AS begin_date, state_abbr || cz_fips AS zone_code
    FROM workspace.outages.silver_storm_events_stage
    WHERE cz_type = 'Z'
      AND state_abbr IS NOT NULL
),
-- The zone file in force on the local event date comes first.
dated_matches AS (
    SELECT z.event_id, z.zone_code, v.zone_version, c.fips_code
    FROM zone_events AS z
    INNER JOIN version_ranges AS v
        ON z.begin_date >= v.valid_from
       AND (v.valid_to IS NULL OR z.begin_date < v.valid_to)
    INNER JOIN zone_counties AS c
        ON v.zone_version = c.zone_version AND z.zone_code = c.zone_code
),
dated_events AS (
    SELECT DISTINCT event_id
    FROM dated_matches
),
-- A zone missing from that file falls back to the newest file that has it.
newest_zone_versions AS (
    SELECT c.zone_code, MAX_BY(c.zone_version, v.valid_from) AS zone_version
    FROM zone_counties AS c
    INNER JOIN zone_versions AS v
        ON c.zone_version = v.zone_version
    GROUP BY c.zone_code
),
fallback_matches AS (
    SELECT z.event_id, z.zone_code, n.zone_version, c.fips_code
    FROM zone_events AS z
    LEFT JOIN dated_events AS d
        ON z.event_id = d.event_id
    INNER JOIN newest_zone_versions AS n
        ON z.zone_code = n.zone_code
    INNER JOIN zone_counties AS c
        ON n.zone_version = c.zone_version AND z.zone_code = c.zone_code
    WHERE d.event_id IS NULL
),
event_counties AS (
    SELECT
        event_id,
        state_fips || cz_fips AS fips_code,
        'county' AS location_source,
        CAST(NULL AS STRING) AS zone_code,
        CAST(NULL AS STRING) AS zone_version
    FROM workspace.outages.silver_storm_events_stage
    WHERE cz_type = 'C'
      AND state_abbr IS NOT NULL
    UNION ALL
    SELECT event_id, fips_code, 'zone_dated', zone_code, zone_version
    FROM dated_matches
    UNION ALL
    SELECT event_id, fips_code, 'zone_fallback', zone_code, zone_version
    FROM fallback_matches
),
eaglei_counties AS (
    SELECT fips_code
    FROM workspace.outages.dim_county_customers
    WHERE fips_code <> '72000'
),
-- D-105: NOAA and the NWS zone files keep Connecticut's old counties after EAGLE-I moves to the
-- planning regions. From the first region reading on, a storm in an old county reaches every
-- region the county overlaps, flagged approximate. The filter on state_abbr keeps the scan on
-- the Connecticut files of silver.
ct_pieces AS (
    SELECT DISTINCT old_county_fips, region_fips
    FROM workspace.outages.bronze_ct_planning_regions
),
ct_regions AS (
    SELECT DISTINCT region_fips
    FROM ct_pieces
),
ct_switch AS (
    SELECT MIN(s.reading_time) AS switch_time
    FROM workspace.outages.silver_outages AS s
    INNER JOIN ct_regions AS r
        ON s.fips_code = r.region_fips
    WHERE s.state_abbr = 'CT'
)
-- D-062: NOAA codes Puerto Rico by municipio and EAGLE-I by LUMA region. In 2022 EAGLE-I also
-- reports Carolina (72031) apart from the San Juan region (72127), so San Juan region storms
-- that year match both, flagged approximate.
SELECT
    s.event_id,
    s.episode_id,
    s.event_type,
    s.year,
    s.begin_utc,
    s.end_utc,
    s.cz_timezone,
    s.cz_type,
    s.cz_name,
    c.fips_code,
    s.state_fips,
    s.state_abbr,
    c.location_source,
    c.zone_code,
    c.zone_version,
    COALESCE(x.region_fips, p.region_fips, c.fips_code) AS eaglei_fips,
    CASE WHEN p.region_fips = '72127' AND s.year = 2022 THEN '72031' END AS eaglei_fips_alt,
    COALESCE(p.region_fips = '72127' AND s.year = 2022, FALSE) OR x.region_fips IS NOT NULL AS eaglei_match_approximate,
    k.fips_code IS NOT NULL AS eaglei_covered,
    COUNT(*) OVER (PARTITION BY s.event_id) AS event_county_count,
    s.damage_property_usd,
    s.damage_crops_usd,
    s.deaths_direct,
    s.deaths_indirect,
    s.injuries_direct,
    s.injuries_indirect,
    s.source_file
FROM event_counties AS c
INNER JOIN workspace.outages.silver_storm_events_stage AS s
    ON c.event_id = s.event_id
CROSS JOIN ct_switch AS w
LEFT JOIN ct_pieces AS x
    ON c.fips_code = x.old_county_fips
   AND s.begin_utc >= w.switch_time
LEFT JOIN workspace.outages.bronze_pr_municipio_regions AS p
    ON c.fips_code = p.municipio_fips
LEFT JOIN eaglei_counties AS k
    ON k.fips_code = COALESCE(x.region_fips, p.region_fips, c.fips_code);

COMMENT ON TABLE workspace.outages.silver_storm_events IS
    'NOAA storm events, one row per event per county, times in UTC (D-061). Damage, deaths and injuries are per event and repeat on each county row, so divide by event_county_count before adding across counties. Only rows with eaglei_covered can match an outage (D-062). A Connecticut county after the switch to planning regions has one row per region it overlaps (D-105).';

-- Every NOAA event that has no county row, with the reason.
CREATE OR REPLACE TABLE workspace.outages.silver_storm_events_excluded AS
WITH placed AS (
    SELECT DISTINCT event_id
    FROM workspace.outages.silver_storm_events
)
SELECT
    s.event_id,
    s.episode_id,
    s.event_type,
    s.year,
    s.noaa_state,
    s.noaa_state_fips,
    s.cz_type,
    s.cz_fips,
    s.cz_name,
    CASE
        WHEN s.is_marine THEN 'marine_zone'
        WHEN s.state_abbr IS NULL THEN 'outside_eaglei_area'
        ELSE 'zone_not_found'
    END AS reason,
    s.source_file
FROM workspace.outages.silver_storm_events_stage AS s
LEFT JOIN placed AS p
    ON s.event_id = p.event_id
WHERE p.event_id IS NULL;

COMMENT ON TABLE workspace.outages.silver_storm_events_excluded IS
    'NOAA events left out of silver_storm_events, with the reason. These are marine zones, places outside the EAGLE-I area and zones found in no NWS file (D-061).';

-- EIA-861 reliability, one row per utility, state and year (D-063).
CREATE OR REPLACE TABLE workspace.outages.silver_utility_reliability
CLUSTER BY (year, state_abbr)
AS
WITH typed AS (
    SELECT
        CAST(data_year AS INT) AS year,
        CAST(utility_number AS INT) AS utility_number,
        utility_name,
        state AS state_abbr,
        ownership,
        -- "." is EIA's missing value and becomes NULL here. Some utilities report an average
        -- customer count like 12928.4. Databricks will not cast that text straight to BIGINT,
        -- so it goes through DOUBLE and is rounded to whole customers.
        TRY_CAST(ieee_saidi_with_med AS DOUBLE) AS ieee_saidi_with_med,
        TRY_CAST(ieee_saifi_with_med AS DOUBLE) AS ieee_saifi_with_med,
        TRY_CAST(ieee_saidi_without_med AS DOUBLE) AS ieee_saidi_without_med,
        TRY_CAST(ieee_saifi_without_med AS DOUBLE) AS ieee_saifi_without_med,
        CAST(ROUND(TRY_CAST(ieee_customers AS DOUBLE)) AS BIGINT) AS ieee_customers,
        TRY_CAST(other_saidi_with_med AS DOUBLE) AS other_saidi_with_med,
        TRY_CAST(other_saifi_with_med AS DOUBLE) AS other_saifi_with_med,
        TRY_CAST(other_saidi_without_med AS DOUBLE) AS other_saidi_without_med,
        TRY_CAST(other_saifi_without_med AS DOUBLE) AS other_saifi_without_med,
        CAST(ROUND(TRY_CAST(other_customers AS DOUBLE)) AS BIGINT) AS other_customers,
        source_file
    FROM workspace.outages.bronze_eia861_reliability
),
-- No row reports both standards, so each row takes the one it reports.
standards AS (
    SELECT
        *,
        CASE
            WHEN COALESCE(ieee_saidi_with_med, ieee_saifi_with_med, ieee_saidi_without_med,
                          ieee_saifi_without_med, ieee_customers) IS NOT NULL THEN 'IEEE'
            WHEN COALESCE(other_saidi_with_med, other_saifi_with_med, other_saidi_without_med,
                          other_saifi_without_med, other_customers) IS NOT NULL THEN 'Other'
        END AS reporting_standard
    FROM typed
),
picked AS (
    SELECT
        year,
        utility_number,
        utility_name,
        state_abbr,
        ownership,
        reporting_standard,
        CASE reporting_standard
            WHEN 'IEEE' THEN ieee_saidi_with_med ELSE other_saidi_with_med
        END AS saidi_with_med,
        CASE reporting_standard
            WHEN 'IEEE' THEN ieee_saifi_with_med ELSE other_saifi_with_med
        END AS saifi_with_med,
        CASE reporting_standard
            WHEN 'IEEE' THEN ieee_saidi_without_med ELSE other_saidi_without_med
        END AS saidi_without_med,
        CASE reporting_standard
            WHEN 'IEEE' THEN ieee_saifi_without_med ELSE other_saifi_without_med
        END AS saifi_without_med,
        CASE reporting_standard
            WHEN 'IEEE' THEN ieee_customers ELSE other_customers
        END AS customers,
        source_file
    FROM standards
),
size_bands AS (
    ${size_bands}
)
-- American Samoa, Guam and the Northern Mariana Islands are outside the EAGLE-I area, and the
-- join to state_regions leaves them out.
SELECT
    p.year,
    p.utility_number,
    p.utility_name,
    p.state_abbr,
    r.state_fips,
    p.ownership,
    p.reporting_standard,
    p.saidi_with_med,
    p.saifi_with_med,
    p.saidi_without_med,
    p.saifi_without_med,
    p.customers,
    b.size_band,
    b.size_band_rank,
    p.source_file
FROM picked AS p
INNER JOIN workspace.outages.bronze_state_regions AS r
    ON p.state_abbr = r.state_abbr
LEFT JOIN size_bands AS b
    ON p.customers >= b.min_customers
   AND (b.max_customers IS NULL OR p.customers < b.max_customers);

COMMENT ON TABLE workspace.outages.silver_utility_reliability IS
    'EIA-861 SAIDI and SAIFI per utility, state and year, from the standard each row reports, with customer size bands (D-063). Compare utilities only within a size band and a standard.';

-- DOE-417 incidents, one row per incident and state named in the area (D-064, D-065), or the
-- state of the utility it names (D-080). An incident with neither keeps one row with a NULL state.
CREATE OR REPLACE TABLE workspace.outages.silver_oe417
CLUSTER BY (year, state_abbr)
AS
WITH zone_versions AS (
    ${zone_versions}
),
incidents AS (
    SELECT 2022 AS year, date_began, time_began, date_restored, time_restored, area_affected,
           nerc_region, alert_criteria, event_type, demand_loss_mw, customers_affected,
           source_row, source_file
    FROM workspace.outages.bronze_oe417_2022
    UNION ALL
    SELECT 2023, date_began, time_began, date_restored, time_restored, area_affected,
           nerc_region, alert_criteria, event_type, demand_loss_mw, customers_affected,
           source_row, source_file
    FROM workspace.outages.bronze_oe417_2023
    UNION ALL
    SELECT 2024, date_began, time_began, date_restored, time_restored, area_affected,
           CAST(NULL AS STRING), alert_criteria, event_type, demand_loss_mw, customers_affected,
           source_row, source_file
    FROM workspace.outages.bronze_oe417_2024
    UNION ALL
    SELECT 2025, date_began, time_began, date_restored, time_restored, area_affected,
           CAST(NULL AS STRING), alert_criteria, event_type, demand_loss_mw, customers_affected,
           source_row, source_file
    FROM workspace.outages.bronze_oe417_2025
),
keyed AS (
    SELECT CONCAT(CAST(year AS STRING), '-', LPAD(source_row, 4, '0')) AS incident_id, *
    FROM incidents
),
-- Dates are mm/dd/yyyy text or Excel serial numbers. Times are fractions of a day before 2024
-- and hh:mm AM/PM after. Anything else, like Unknown or N/A, becomes NULL.
stamps AS (
    SELECT incident_id, 'began' AS stamp, TRIM(date_began) AS date_text, TRIM(time_began) AS time_text
    FROM keyed
    UNION ALL
    SELECT incident_id, 'restored', TRIM(date_restored), TRIM(time_restored)
    FROM keyed
),
parsed_stamps AS (
    SELECT
        incident_id,
        stamp,
        CASE
            WHEN date_text LIKE '%/%/%' THEN TRY_CAST(CONCAT(
                SPLIT_PART(date_text, '/', 3), '-',
                LPAD(SPLIT_PART(date_text, '/', 1), 2, '0'), '-',
                LPAD(SPLIT_PART(date_text, '/', 2), 2, '0')) AS DATE)
            WHEN TRY_CAST(date_text AS INT) IS NOT NULL THEN DATE '1899-12-30' + TRY_CAST(date_text AS INT)
        END AS stamp_date,
        CASE
            WHEN time_text LIKE '%:%' THEN
                CASE
                    WHEN UPPER(time_text) LIKE '%PM' THEN TRY_CAST(SPLIT_PART(time_text, ':', 1) AS INT) % 12 + 12
                    WHEN UPPER(time_text) LIKE '%AM' THEN TRY_CAST(SPLIT_PART(time_text, ':', 1) AS INT) % 12
                    ELSE TRY_CAST(SPLIT_PART(time_text, ':', 1) AS INT)
                END * 60 + TRY_CAST(SUBSTR(SPLIT_PART(time_text, ':', 2), 1, 2) AS INT)
            WHEN TRY_CAST(time_text AS DOUBLE) IS NOT NULL THEN CAST(ROUND(TRY_CAST(time_text AS DOUBLE) * 1440) AS INT)
        END AS stamp_minutes
    FROM stamps
),
local_times AS (
    SELECT
        incident_id,
        MAX(
            CASE WHEN stamp = 'began' THEN CAST(stamp_date AS TIMESTAMP) + INTERVAL '1' MINUTE * stamp_minutes END
        ) AS start_local,
        MAX(
            CASE WHEN stamp = 'restored' THEN CAST(stamp_date AS TIMESTAMP) + INTERVAL '1' MINUTE * stamp_minutes END
        ) AS restore_local
    FROM parsed_stamps
    GROUP BY incident_id
),
-- D-109: a restore time before the start is a filing error, so the restore is unknown.
checked_times AS (
    SELECT
        incident_id,
        start_local,
        CASE WHEN start_local IS NULL OR restore_local >= start_local THEN restore_local END AS restore_local
    FROM local_times
),
-- States are found by name between separators, so Kansas never matches inside Arkansas and
-- Virginia never inside West Virginia. 2024 writes names without spaces, like NewMexico.
area_keys AS (
    SELECT
        incident_id,
        CONCAT('|', REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(LOWER(REPLACE(area_affected, CHR(160), ' ')),
            ' ', ''), '.', ''), CHR(59), '|'), ':', '|'), ',', '|'), '|') AS area_key
    FROM keyed
),
state_keys AS (
    SELECT state_fips, state_abbr, REPLACE(REPLACE(LOWER(state), ' ', ''), '.', '') AS state_key
    FROM workspace.outages.bronze_state_regions
),
state_matches AS (
    SELECT a.incident_id, s.state_fips, s.state_abbr, INSTR(a.area_key, CONCAT('|', s.state_key, '|')) AS position
    FROM area_keys AS a
    INNER JOIN state_keys AS s
        ON INSTR(a.area_key, CONCAT('|', s.state_key, '|')) > 0
),
named_incidents AS (
    SELECT DISTINCT incident_id
    FROM state_matches
),
-- D-080, D-083: an area that names no state but names a utility that works in only one state,
-- like LUMA Energy, takes that state from data/reference/oe417_utility_states.csv. Two utilities
-- of one state in the same area still give that state once.
utility_keys AS (
    SELECT REPLACE(REPLACE(LOWER(u.utility), ' ', ''), '.', '') AS utility_key, s.state_fips, s.state_abbr
    FROM workspace.outages.bronze_oe417_utility_states AS u
    INNER JOIN workspace.outages.bronze_state_regions AS s
        ON u.state_abbr = s.state_abbr
),
utility_matches AS (
    SELECT
        a.incident_id,
        u.state_fips,
        u.state_abbr,
        MIN(INSTR(a.area_key, CONCAT('|', u.utility_key, '|'))) AS position
    FROM area_keys AS a
    INNER JOIN utility_keys AS u
        ON INSTR(a.area_key, CONCAT('|', u.utility_key, '|')) > 0
    LEFT JOIN named_incidents AS n
        ON a.incident_id = n.incident_id
    WHERE n.incident_id IS NULL
    GROUP BY a.incident_id, u.state_fips, u.state_abbr
),
incident_states AS (
    SELECT incident_id, state_fips, state_abbr, position
    FROM state_matches
    UNION ALL
    SELECT incident_id, state_fips, state_abbr, position
    FROM utility_matches
),
first_states AS (
    SELECT incident_id, MIN_BY(state_abbr, position) AS first_state_abbr, COUNT(*) AS state_count
    FROM incident_states
    GROUP BY incident_id
),
-- D-064: the summaries drop the time zone the filer ticked, so times are read in the main
-- zone of the first state named. The newest NWS zone file gives each county's zone. Lower-case
-- m is Arizona time without daylight saving, lower-case h the Aleutian zone.
newest_zone_file AS (
    SELECT CONCAT(MAX_BY(zone_version, valid_from), '.dbx') AS source_file
    FROM zone_versions
),
zone_lines AS (
    SELECT
        z.state AS state_abbr,
        CASE SUBSTR(z.time_zone, 1, 1)
            WHEN 'E' THEN 'America/New_York'
            WHEN 'C' THEN 'America/Chicago'
            WHEN 'M' THEN 'America/Denver'
            WHEN 'm' THEN 'America/Phoenix'
            WHEN 'P' THEN 'America/Los_Angeles'
            WHEN 'A' THEN 'America/Anchorage'
            WHEN 'h' THEN 'America/Adak'
            WHEN 'H' THEN 'Pacific/Honolulu'
            WHEN 'V' THEN 'America/Puerto_Rico'
        END AS time_zone
    FROM workspace.outages.bronze_nws_zone_counties AS z
    INNER JOIN newest_zone_file AS f
        ON z.source_file = f.source_file
),
state_time_zones AS (
    SELECT state_abbr, time_zone, COUNT(*) AS lines
    FROM zone_lines
    WHERE time_zone IS NOT NULL
    GROUP BY state_abbr, time_zone
),
main_time_zones AS (
    SELECT state_abbr, time_zone
    FROM state_time_zones
    QUALIFY ROW_NUMBER() OVER (PARTITION BY state_abbr ORDER BY lines DESC, time_zone ASC) = 1
),
-- Times count as approximate when the states named span more than one zone.
incident_zones AS (
    SELECT s.incident_id, COUNT(DISTINCT t.time_zone) AS zone_count
    FROM incident_states AS s
    INNER JOIN state_time_zones AS t
        ON s.state_abbr = t.state_abbr
    GROUP BY s.incident_id
),
-- D-065: event types become one cause through data/reference/oe417_event_types.csv. A report
-- that ticks several takes the cause with the lowest rank, so weather comes first.
event_type_keys AS (
    SELECT LOWER(REPLACE(label, ' ', '')) AS label_key, category, CAST(category_rank AS INT) AS category_rank
    FROM workspace.outages.bronze_oe417_event_types
),
event_keys AS (
    SELECT
        incident_id,
        REPLACE(CONCAT('|', REPLACE(REPLACE(REPLACE(REPLACE(LOWER(REPLACE(event_type, CHR(160), ' ')),
            CHR(59), '|'), ' - ', '|'), '/', '|'), ' ', ''), '|'), '|-', '|') AS event_key
    FROM keyed
),
causes AS (
    SELECT e.incident_id, MIN_BY(t.category, t.category_rank) AS cause_category
    FROM event_keys AS e
    INNER JOIN event_type_keys AS t
        ON INSTR(e.event_key, CONCAT('|', t.label_key, '|')) > 0
    GROUP BY e.incident_id
)
SELECT
    k.incident_id,
    k.year,
    t.start_local,
    t.restore_local,
    TO_UTC_TIMESTAMP(t.start_local, z.time_zone) AS start_utc,
    TO_UTC_TIMESTAMP(t.restore_local, z.time_zone) AS restore_utc,
    z.time_zone AS assumed_time_zone,
    CASE WHEN z.time_zone IS NOT NULL THEN iz.zone_count > 1 END AS times_approximate,
    t.restore_local IS NOT NULL AS restore_known,
    s.state_fips,
    s.state_abbr,
    COALESCE(f.state_count, 0) AS state_count,
    k.area_affected,
    k.nerc_region,
    k.alert_criteria,
    k.event_type,
    COALESCE(c.cause_category, 'Unknown') AS cause_category,
    COALESCE(c.cause_category = 'Weather or natural disaster', FALSE) AS is_weather,
    TRY_CAST(REPLACE(k.demand_loss_mw, ',', '') AS DOUBLE) AS demand_loss_mw,
    TRY_CAST(REPLACE(k.customers_affected, ',', '') AS BIGINT) AS customers_affected,
    k.source_file
FROM keyed AS k
LEFT JOIN checked_times AS t
    ON k.incident_id = t.incident_id
LEFT JOIN incident_states AS s
    ON k.incident_id = s.incident_id
LEFT JOIN first_states AS f
    ON k.incident_id = f.incident_id
LEFT JOIN main_time_zones AS z
    ON f.first_state_abbr = z.state_abbr
LEFT JOIN incident_zones AS iz
    ON k.incident_id = iz.incident_id
LEFT JOIN causes AS c
    ON k.incident_id = c.incident_id;

COMMENT ON TABLE workspace.outages.silver_oe417 IS
    'DOE-417 incidents, one row per incident and state (D-064). customers_affected and demand_loss_mw are per incident and repeat on each state row, so never add them across rows of one incident. UTC times assume the main zone of the first state named.';

OPTIMIZE workspace.outages.silver_storm_events;

OPTIMIZE workspace.outages.silver_utility_reliability;

OPTIMIZE workspace.outages.silver_oe417;

DROP TABLE IF EXISTS workspace.outages.silver_storm_events_stage;
