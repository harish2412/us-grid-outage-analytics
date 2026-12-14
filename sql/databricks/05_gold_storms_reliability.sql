-- Gold storm matches, reliability rankings, the OE-417 check and quality results (D-068 to D-076).
--
-- Placeholders written as a dollar sign and a name in braces are filled from config/pipeline.yml
-- by scripts/sql_params.py before the file runs. The same rendered SQL runs on Databricks and,
-- for testing, in DuckDB (scripts/test_gold_storms_reliability_duckdb.py).
--
-- The runner splits files on semicolons, so none appears in this file.

SET TIME ZONE 'UTC';

-- D-068 to D-071: each outage event gets the storm that best explains it. A storm matches when
-- its window, from begin minus the lead to end plus the lag, overlaps the event in the same
-- county. The most severe type wins, then the larger overlap, then the lower NOAA event id.
CREATE OR REPLACE TABLE workspace.outages.gold_event_storm_match AS
WITH storm_types AS (
    ${storm_event_types}
),
-- In 2022 a San Juan region storm may have hit Carolina, which EAGLE-I reported apart that
-- year, so it reaches both (D-062).
storm_rows AS (
    SELECT event_id, episode_id, event_type, begin_utc, end_utc, eaglei_fips AS fips_code,
           eaglei_match_approximate
    FROM workspace.outages.silver_storm_events
    WHERE eaglei_covered
    UNION ALL
    SELECT event_id, episode_id, event_type, begin_utc, end_utc, eaglei_fips_alt,
           eaglei_match_approximate
    FROM workspace.outages.silver_storm_events
    WHERE eaglei_covered AND eaglei_fips_alt IS NOT NULL
),
-- A storm reaches a county through several zone or municipio rows at times, so each storm and
-- county pair is kept once.
storms AS (
    SELECT
        r.event_id AS storm_event_id,
        r.episode_id AS storm_episode_id,
        r.event_type AS storm_event_type,
        t.severity_rank,
        r.begin_utc,
        r.end_utc,
        r.fips_code,
        r.begin_utc - INTERVAL '${storm_lead_hours}' HOUR AS window_start,
        r.end_utc + INTERVAL '${storm_lag_hours}' HOUR AS window_end,
        BOOL_OR(r.eaglei_match_approximate) AS match_approximate
    FROM storm_rows AS r
    INNER JOIN storm_types AS t
        ON t.event_type = r.event_type
    WHERE t.match_rule = 'match'
    GROUP BY r.event_id, r.episode_id, r.event_type, t.severity_rank, r.begin_utc, r.end_utc, r.fips_code
),
candidates AS (
    SELECT
        e.event_id,
        s.storm_event_id,
        s.storm_episode_id,
        s.storm_event_type,
        s.severity_rank,
        s.begin_utc,
        s.end_utc,
        s.match_approximate,
        unix_seconds(LEAST(e.event_end, s.window_end))
            - unix_seconds(GREATEST(e.event_start, s.window_start)) AS overlap_seconds
    FROM workspace.outages.gold_outage_events AS e
    INNER JOIN storms AS s
        ON s.fips_code = e.fips_code
       AND s.window_start < e.event_end
       AND s.window_end > e.event_start
),
best AS (
    SELECT *, COUNT(*) OVER (PARTITION BY event_id) AS candidate_storms
    FROM candidates
    QUALIFY ROW_NUMBER() OVER (
        PARTITION BY event_id ORDER BY severity_rank, overlap_seconds DESC, storm_event_id
    ) = 1
)
SELECT
    e.event_id,
    e.fips_code,
    e.state_abbr,
    e.year,
    COALESCE(b.storm_event_type, 'unmatched') AS storm_event_type,
    b.severity_rank,
    b.storm_event_id,
    b.storm_episode_id,
    b.begin_utc AS storm_begin_utc,
    b.end_utc AS storm_end_utc,
    CAST(b.overlap_seconds AS DOUBLE) / 3600 AS overlap_hours,
    COALESCE(b.candidate_storms, 0) AS candidate_storms,
    COALESCE(b.match_approximate, FALSE) AS match_approximate
FROM workspace.outages.gold_outage_events AS e
LEFT JOIN best AS b
    ON b.event_id = e.event_id;

COMMENT ON TABLE workspace.outages.gold_event_storm_match IS
    'One row per outage event with the NOAA storm that best explains it, or unmatched (D-068 to D-071). overlap_hours is the overlap of the event with the storm window, which runs from begin to end plus the lag.';

-- D-072: outage hours per 1,000 customers per county and year, from the outage events. A county
-- has a row for every year it reports, with zero when it had no event. Rank 1 has the most.
CREATE OR REPLACE TABLE workspace.outages.gold_county_reliability AS
WITH county_years AS (
    SELECT
        year,
        fips_code,
        ANY_VALUE(county) AS county,
        ANY_VALUE(state) AS state,
        ANY_VALUE(state_abbr) AS state_abbr,
        ANY_VALUE(census_region) AS census_region,
        ANY_VALUE(fema_region) AS fema_region,
        ANY_VALUE(pr_region) AS pr_region
    FROM workspace.outages.silver_outages
    GROUP BY year, fips_code
),
county_events AS (
    SELECT year, fips_code, COUNT(*) AS events, SUM(customer_hours_lost) AS customer_hours_lost
    FROM workspace.outages.gold_outage_events
    GROUP BY year, fips_code
),
measured AS (
    SELECT
        c.year,
        c.fips_code,
        c.county,
        c.state,
        c.state_abbr,
        c.census_region,
        c.fema_region,
        c.pr_region,
        d.customers,
        d.denominator_source,
        COALESCE(e.events, 0) AS events,
        COALESCE(e.customer_hours_lost, 0) AS customer_hours_lost,
        ROUND(COALESCE(e.customer_hours_lost, 0) * 1000 / d.customers, 3) AS customer_hours_per_1000,
        COALESCE(d.customers >= ${ranking_min_customers}, FALSE) AND c.pr_region IS NULL AS ranking_eligible
    FROM county_years AS c
    LEFT JOIN workspace.outages.dim_county_customers AS d
        ON d.fips_code = c.fips_code
    LEFT JOIN county_events AS e
        ON e.year = c.year AND e.fips_code = c.fips_code
)
SELECT
    *,
    CASE
        WHEN ranking_eligible
        THEN RANK() OVER (PARTITION BY year, ranking_eligible ORDER BY customer_hours_per_1000 DESC)
    END AS rank_in_year
FROM measured;

COMMENT ON TABLE workspace.outages.gold_county_reliability IS
    'Customer-hours lost per 1,000 customers per county and year, from the outage events (D-072). rank_in_year covers ranking_eligible counties only, and rank 1 lost the most.';

-- D-073: a state adds up its counties with a denominator that report that year. Puerto Rico
-- rows are LUMA regions, and region caps do not add up to an island cap. So Puerto Rico adds its
-- raw qualifying region readings in each slot and caps the sum at the island total (D-033,
-- D-042). Each reading counts in the year its event started, as everywhere else in gold.
CREATE OR REPLACE TABLE workspace.outages.gold_state_reliability AS
WITH pr_island AS (
    SELECT customers
    FROM workspace.outages.dim_county_customers
    WHERE fips_code = '72000'
),
pr_slots AS (
    SELECT e.year, s.reading_time, SUM(s.customers_out) AS customers_out
    FROM workspace.outages.silver_outages AS s
    INNER JOIN workspace.outages.gold_event_thresholds AS t
        ON t.fips_code = s.fips_code
    INNER JOIN workspace.outages.gold_outage_events AS e
        ON e.fips_code = s.fips_code
       AND s.reading_time >= e.event_start
       AND s.reading_time < e.event_end
    WHERE s.state_abbr = 'PR'
      AND NOT (s.is_dropout OR s.is_spike OR s.is_implausible)
      AND s.customers_out >= t.event_threshold
    GROUP BY e.year, s.reading_time
),
pr_hours AS (
    SELECT
        p.year,
        CAST(
            SUM(LEAST(p.customers_out, COALESCE(i.customers, p.customers_out))) * ${interval_minutes} / 60.0
            AS DOUBLE
        ) AS customer_hours_lost
    FROM pr_slots AS p
    CROSS JOIN pr_island AS i
    GROUP BY p.year
),
states AS (
    SELECT
        year,
        state_abbr,
        ANY_VALUE(state) AS state,
        ANY_VALUE(census_region) AS census_region,
        ANY_VALUE(fema_region) AS fema_region,
        COUNT(*) AS counties_reporting,
        COUNT(customers) AS counties_with_denominator,
        SUM(events) AS events,
        SUM(customers) AS customers,
        SUM(CASE WHEN customers IS NOT NULL THEN customer_hours_lost END) AS customer_hours_lost
    FROM workspace.outages.gold_county_reliability
    GROUP BY year, state_abbr
),
measured AS (
    SELECT
        s.year,
        s.state_abbr,
        s.state,
        s.census_region,
        s.fema_region,
        s.counties_reporting,
        s.counties_with_denominator,
        s.events,
        CASE WHEN s.state_abbr = 'PR' THEN i.customers ELSE s.customers END AS customers,
        CASE
            WHEN s.state_abbr = 'PR' THEN COALESCE(h.customer_hours_lost, 0)
            ELSE s.customer_hours_lost
        END AS customer_hours_lost
    FROM states AS s
    LEFT JOIN pr_island AS i
        ON s.state_abbr = 'PR'
    LEFT JOIN pr_hours AS h
        ON h.year = s.year AND s.state_abbr = 'PR'
),
per_1000 AS (
    SELECT *, ROUND(customer_hours_lost * 1000 / customers, 3) AS customer_hours_per_1000
    FROM measured
)
SELECT
    *,
    RANK() OVER (PARTITION BY year ORDER BY customer_hours_per_1000 DESC NULLS LAST) AS rank_in_year
FROM per_1000;

COMMENT ON TABLE workspace.outages.gold_state_reliability IS
    'Customer-hours lost per 1,000 customers per state and year (D-073). Puerto Rico is capped at the island total, not per region. Rank 1 lost the most.';

-- D-074: utilities ranked within their size band and reporting standard, with and without major
-- event days. Rank 1 is the highest value, the least reliable utility.
CREATE OR REPLACE TABLE workspace.outages.gold_utility_reliability AS
SELECT
    year,
    utility_number,
    utility_name,
    state_abbr,
    ownership,
    reporting_standard,
    customers,
    size_band,
    size_band_rank,
    saidi_with_med,
    saifi_with_med,
    saidi_without_med,
    saifi_without_med,
    CASE
        WHEN size_band IS NOT NULL AND saidi_with_med IS NOT NULL
        THEN RANK() OVER (PARTITION BY year, reporting_standard, size_band ORDER BY saidi_with_med DESC NULLS LAST)
    END AS saidi_with_med_rank,
    CASE
        WHEN size_band IS NOT NULL AND saifi_with_med IS NOT NULL
        THEN RANK() OVER (PARTITION BY year, reporting_standard, size_band ORDER BY saifi_with_med DESC NULLS LAST)
    END AS saifi_with_med_rank,
    CASE
        WHEN size_band IS NOT NULL AND saidi_without_med IS NOT NULL
        THEN RANK() OVER (PARTITION BY year, reporting_standard, size_band ORDER BY saidi_without_med DESC NULLS LAST)
    END AS saidi_without_med_rank,
    CASE
        WHEN size_band IS NOT NULL AND saifi_without_med IS NOT NULL
        THEN RANK() OVER (PARTITION BY year, reporting_standard, size_band ORDER BY saifi_without_med DESC NULLS LAST)
    END AS saifi_without_med_rank
FROM workspace.outages.silver_utility_reliability;

COMMENT ON TABLE workspace.outages.gold_utility_reliability IS
    'EIA-861 SAIDI and SAIFI per utility, state and year, ranked within year, reporting standard and size band (D-074). Rank 1 is the highest value, the least reliable utility.';

-- D-075: OE-417 major incidents against large EAGLE-I days, by state and UTC day. A major
-- incident is one filed under the criterion for losing service to more than 50,000 customers.
-- An EAGLE-I day is large when the peaks of the events starting that day, one per county and
-- capped at the denominator, add up to the configured customers. A day agrees when the other
-- source has a record in the same state within the tolerance.
CREATE OR REPLACE TABLE workspace.outages.gold_oe417_check AS
WITH oe417_days AS (
    SELECT
        state_abbr,
        date_trunc('DAY', start_utc) AS day_start,
        COUNT(*) AS oe417_incidents,
        MIN(incident_id) AS oe417_first_incident,
        MAX(customers_affected) AS oe417_max_customers,
        MAX(state_count) AS oe417_states_named
    FROM workspace.outages.silver_oe417
    WHERE LOWER(alert_criteria) LIKE '%loss of electric service to more than 50,000 customers%'
      AND state_abbr IS NOT NULL
      AND start_utc IS NOT NULL
    GROUP BY state_abbr, date_trunc('DAY', start_utc)
),
pr_island AS (
    SELECT customers
    FROM workspace.outages.dim_county_customers
    WHERE fips_code = '72000'
),
event_days AS (
    SELECT
        state_abbr,
        date_trunc('DAY', event_start) AS day_start,
        fips_code,
        event_id,
        LEAST(peak_customers_out, COALESCE(county_customers, peak_customers_out)) AS peak
    FROM workspace.outages.gold_outage_events
),
-- Two events in one county on one day may hit the same customers, so the county counts once.
county_days AS (
    SELECT state_abbr, day_start, fips_code, COUNT(*) AS events, MAX(peak) AS peak
    FROM event_days
    GROUP BY state_abbr, day_start, fips_code
),
state_days AS (
    SELECT state_abbr, day_start, SUM(events) AS events, SUM(peak) AS county_peaks
    FROM county_days
    GROUP BY state_abbr, day_start
),
top_events AS (
    SELECT state_abbr, day_start, event_id
    FROM event_days
    QUALIFY ROW_NUMBER() OVER (PARTITION BY state_abbr, day_start ORDER BY peak DESC, event_id) = 1
),
eaglei_days AS (
    SELECT
        s.state_abbr,
        s.day_start,
        s.events AS eaglei_events,
        LEAST(s.county_peaks, COALESCE(i.customers, s.county_peaks)) AS eaglei_customers,
        t.event_id AS eaglei_top_event_id
    FROM state_days AS s
    INNER JOIN top_events AS t
        ON t.state_abbr = s.state_abbr AND t.day_start = s.day_start
    LEFT JOIN pr_island AS i
        ON s.state_abbr = 'PR'
),
large_days AS (
    SELECT state_abbr, day_start
    FROM eaglei_days
    WHERE eaglei_customers >= ${oe417_min_customers}
),
confirmed AS (
    SELECT DISTINCT o.state_abbr, o.day_start
    FROM oe417_days AS o
    INNER JOIN large_days AS g
        ON g.state_abbr = o.state_abbr
       AND g.day_start BETWEEN o.day_start - INTERVAL '${oe417_tolerance_days}' DAY
                           AND o.day_start + INTERVAL '${oe417_tolerance_days}' DAY
),
reported AS (
    SELECT DISTINCT g.state_abbr, g.day_start
    FROM large_days AS g
    INNER JOIN oe417_days AS o
        ON o.state_abbr = g.state_abbr
       AND o.day_start BETWEEN g.day_start - INTERVAL '${oe417_tolerance_days}' DAY
                           AND g.day_start + INTERVAL '${oe417_tolerance_days}' DAY
),
day_keys AS (
    SELECT state_abbr, day_start FROM oe417_days
    UNION
    SELECT state_abbr, day_start FROM large_days
)
SELECT
    k.state_abbr,
    CAST(k.day_start AS DATE) AS outage_date,
    YEAR(k.day_start) AS year,
    o.oe417_incidents,
    o.oe417_first_incident,
    o.oe417_max_customers,
    o.oe417_states_named,
    g.eaglei_events,
    g.eaglei_customers,
    g.eaglei_top_event_id,
    o.state_abbr IS NOT NULL AS is_oe417_major,
    COALESCE(g.eaglei_customers >= ${oe417_min_customers}, FALSE) AS is_eaglei_large,
    CASE WHEN o.state_abbr IS NOT NULL THEN c.state_abbr IS NOT NULL END AS confirmed_by_eaglei,
    CASE WHEN g.eaglei_customers >= ${oe417_min_customers} THEN r.state_abbr IS NOT NULL END AS reported_in_oe417,
    CASE
        WHEN c.state_abbr IS NOT NULL OR r.state_abbr IS NOT NULL THEN 'both'
        WHEN o.state_abbr IS NOT NULL THEN 'oe417_only'
        ELSE 'eaglei_only'
    END AS agreement
FROM day_keys AS k
LEFT JOIN oe417_days AS o
    ON o.state_abbr = k.state_abbr AND o.day_start = k.day_start
LEFT JOIN eaglei_days AS g
    ON g.state_abbr = k.state_abbr AND g.day_start = k.day_start
LEFT JOIN confirmed AS c
    ON c.state_abbr = k.state_abbr AND c.day_start = k.day_start
LEFT JOIN reported AS r
    ON r.state_abbr = k.state_abbr AND r.day_start = k.day_start;

COMMENT ON TABLE workspace.outages.gold_oe417_check IS
    'OE-417 major incidents and large EAGLE-I days by state and UTC day, with how the two sources agree (D-075). OE-417 customers are per incident, so a multi-state incident repeats its count in each state.';

-- D-076: counts behind the quality footnotes. NOAA counts use the year of the NOAA file, OE-417
-- counts the year of the summary and match counts the year the outage event started.
CREATE OR REPLACE TABLE workspace.outages.gold_quality_results AS
WITH storm_types AS (
    ${storm_event_types}
),
storm_rows AS (
    SELECT
        CAST(regexp_extract(s.source_file, '_d([0-9]{4})_c', 1) AS INT) AS year,
        s.eaglei_covered,
        t.match_rule
    FROM workspace.outages.silver_storm_events AS s
    LEFT JOIN storm_types AS t
        ON t.event_type = s.event_type
),
storm_counts AS (
    SELECT
        year,
        COUNT_IF(NOT eaglei_covered) AS not_covered,
        COUNT_IF(eaglei_covered AND match_rule = 'no_timing_signal') AS no_timing_signal,
        COUNT_IF(eaglei_covered AND match_rule = 'no_grid_damage') AS no_grid_damage,
        COUNT_IF(eaglei_covered AND match_rule IS NULL) AS type_not_listed
    FROM storm_rows
    GROUP BY year
),
excluded_rows AS (
    SELECT CAST(regexp_extract(source_file, '_d([0-9]{4})_c', 1) AS INT) AS year, reason
    FROM workspace.outages.silver_storm_events_excluded
),
excluded_counts AS (
    SELECT
        c.year,
        COUNT_IF(x.reason = 'marine_zone') AS marine_zone,
        COUNT_IF(x.reason = 'outside_eaglei_area') AS outside_eaglei_area,
        COUNT_IF(x.reason = 'zone_not_found') AS zone_not_found
    FROM storm_counts AS c
    LEFT JOIN excluded_rows AS x
        ON x.year = c.year
    GROUP BY c.year
),
match_counts AS (
    SELECT year, COUNT_IF(match_approximate) AS matched_approximate
    FROM workspace.outages.gold_event_storm_match
    GROUP BY year
),
oe417_incidents AS (
    SELECT
        incident_id,
        MAX(year) AS year,
        BOOL_OR(LOWER(alert_criteria) LIKE '%loss of electric service to more than 50,000 customers%') AS is_major,
        COUNT(state_abbr) = 0 AS no_state,
        COUNT(start_utc) = 0 AS no_start
    FROM workspace.outages.silver_oe417
    GROUP BY incident_id
),
oe417_counts AS (
    SELECT
        year,
        COUNT_IF(is_major) AS majors,
        COUNT_IF(is_major AND no_state) AS majors_no_state,
        COUNT_IF(is_major AND NOT no_state AND no_start) AS majors_no_start
    FROM oe417_incidents
    GROUP BY year
)
SELECT 'storm_events_marine_zone' AS check_name, year, marine_zone AS value,
       'NOAA events in marine zones, which have no county' AS description
FROM excluded_counts
UNION ALL
SELECT 'storm_events_outside_eaglei_area', year, outside_eaglei_area,
       'NOAA events outside the EAGLE-I area, like Guam and American Samoa'
FROM excluded_counts
UNION ALL
SELECT 'storm_events_zone_not_found', year, zone_not_found,
       'NOAA zone events whose zone is in no NWS zone file'
FROM excluded_counts
UNION ALL
SELECT 'storm_rows_not_covered', year, not_covered,
       'Storm county rows in counties with no EAGLE-I readings'
FROM storm_counts
UNION ALL
SELECT 'storm_rows_no_timing_signal', year, no_timing_signal,
       'Covered storm rows of types left out of matching for no timing signal (D-069)'
FROM storm_counts
UNION ALL
SELECT 'storm_rows_no_grid_damage', year, no_grid_damage,
       'Covered storm rows of types left out of matching for no grid damage (D-069)'
FROM storm_counts
UNION ALL
SELECT 'storm_rows_type_not_listed', year, type_not_listed,
       'Covered storm rows of a type in no list in config/pipeline.yml, expected 0'
FROM storm_counts
UNION ALL
SELECT 'outage_events_matched_approximate', year, matched_approximate,
       'Outage events matched to a 2022 San Juan region storm that may have hit Carolina (D-062)'
FROM match_counts
UNION ALL
SELECT 'oe417_major_incidents', year, majors,
       'OE-417 incidents filed under the loss of service to more than 50,000 customers criterion'
FROM oe417_counts
UNION ALL
SELECT 'oe417_major_no_state', year, majors_no_state,
       'OE-417 major incidents that name no state, left out of gold_oe417_check'
FROM oe417_counts
UNION ALL
SELECT 'oe417_major_no_start', year, majors_no_start,
       'OE-417 major incidents with a state but no start time, left out of gold_oe417_check'
FROM oe417_counts;

COMMENT ON TABLE workspace.outages.gold_quality_results IS
    'Counts behind the quality footnotes, one row per check and year (D-076). NOAA rows use the NOAA file year, OE-417 rows the summary year and match rows the outage event year.';
