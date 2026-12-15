-- Gold storm matches, reliability rankings and the OE-417 check (D-068 to D-075). The quality
-- footnote counts of D-076 are in 90_quality_checks.sql (D-085).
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
        ON r.event_type = t.event_type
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
        UNIX_SECONDS(LEAST(e.event_end, s.window_end))
            - UNIX_SECONDS(GREATEST(e.event_start, s.window_start)) AS overlap_seconds
    FROM workspace.outages.gold_outage_events AS e
    INNER JOIN storms AS s
        ON e.fips_code = s.fips_code
       AND e.event_end > s.window_start
       AND e.event_start < s.window_end
),
best AS (
    SELECT *, COUNT(*) OVER (PARTITION BY event_id) AS candidate_storms
    FROM candidates
    QUALIFY ROW_NUMBER() OVER (
        PARTITION BY event_id ORDER BY severity_rank ASC, overlap_seconds DESC, storm_event_id ASC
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
    ON e.event_id = b.event_id;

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
-- D-105: in the year Connecticut moved to planning regions, each old county reports part of the
-- year and its regions the rest. Neither row covers a whole year, so both stay out of the ranks.
ct_pieces AS (
    SELECT DISTINCT old_county_fips, region_fips
    FROM workspace.outages.bronze_ct_planning_regions
),
geography_changes AS (
    SELECT o.year, o.fips_code, 'superseded' AS geography_change
    FROM county_years AS o
    INNER JOIN ct_pieces AS x
        ON o.fips_code = x.old_county_fips
    INNER JOIN county_years AS r
        ON x.region_fips = r.fips_code AND o.year = r.year
    UNION DISTINCT
    SELECT r.year, r.fips_code, 'replacement'
    FROM county_years AS r
    INNER JOIN ct_pieces AS x
        ON r.fips_code = x.region_fips
    INNER JOIN county_years AS o
        ON x.old_county_fips = o.fips_code AND r.year = o.year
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
        g.geography_change,
        COALESCE(e.events, 0) AS events,
        COALESCE(e.customer_hours_lost, 0) AS customer_hours_lost,
        ROUND(COALESCE(e.customer_hours_lost, 0) * 1000 / d.customers, 3) AS customer_hours_per_1000,
        COALESCE(d.customers >= ${ranking_min_customers}, FALSE)
        AND c.pr_region IS NULL
        AND g.geography_change IS NULL AS ranking_eligible
    FROM county_years AS c
    LEFT JOIN workspace.outages.dim_county_customers AS d
        ON c.fips_code = d.fips_code
    LEFT JOIN county_events AS e
        ON c.year = e.year AND c.fips_code = e.fips_code
    LEFT JOIN geography_changes AS g
        ON c.year = g.year AND c.fips_code = g.fips_code
),
-- D-108: the fixed cohort holds the counties that report in every study year with a
-- denominator and keep their code. Comparing years on it keeps coverage growth out of the
-- trend. Puerto Rico regions are compared through the state table instead (D-033).
study_years AS (
    SELECT COUNT(DISTINCT year) AS year_count
    FROM county_years
),
cohort AS (
    SELECT m.fips_code
    FROM measured AS m
    CROSS JOIN study_years AS y
    GROUP BY m.fips_code, y.year_count
    HAVING COUNT(*) = y.year_count
       AND COUNT(m.customers) = y.year_count
       AND COUNT(m.pr_region) = 0
       AND COUNT(m.geography_change) = 0
)
SELECT
    m.*,
    k.fips_code IS NOT NULL AS in_fixed_cohort,
    CASE
        WHEN m.ranking_eligible
        THEN RANK() OVER (PARTITION BY m.year, m.ranking_eligible ORDER BY m.customer_hours_per_1000 DESC)
    END AS rank_in_year
FROM measured AS m
LEFT JOIN cohort AS k
    ON m.fips_code = k.fips_code;

COMMENT ON TABLE workspace.outages.gold_county_reliability IS
    'Customer-hours lost per 1,000 customers per county and year, from the outage events (D-072). rank_in_year covers ranking_eligible counties only, and rank 1 lost the most. geography_change marks the Connecticut rows of the switch year (D-105). in_fixed_cohort marks the counties that report in every year (D-108).';

-- D-073: a state adds up its counties with a denominator that report that year. Puerto Rico
-- rows are LUMA regions, and region caps do not add up to an island cap. So Puerto Rico adds its
-- raw qualifying region readings in each slot and caps the sum at the island total (D-033,
-- D-042). Each reading counts in the year its event started, as everywhere else in gold.
-- D-105: in Connecticut's switch year the old counties and the regions both report, so the
-- customers of the old counties are left out and the state's customers count once.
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
        ON s.fips_code = t.fips_code
    INNER JOIN workspace.outages.gold_outage_events AS e
        ON s.fips_code = e.fips_code
       AND s.reading_time >= e.event_start
       AND s.reading_time < e.event_end
    WHERE s.state_abbr = 'PR'
      AND NOT (s.is_dropout OR s.is_spike OR s.is_implausible OR s.is_plateau)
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
        SUM(CASE WHEN COALESCE(geography_change, '') <> 'superseded' THEN customers END) AS customers,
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
        ON s.year = h.year AND s.state_abbr = 'PR'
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

-- D-108: yearly totals over every county that reports that year and over the fixed cohort.
-- The cohort row of a year shows how outages changed with coverage held still. Puerto Rico
-- regions stay out of both, as in the county ranks. Counties without a denominator add their
-- events but no customer-hours, as in the state table.
CREATE OR REPLACE TABLE workspace.outages.gold_year_totals AS
WITH scoped AS (
    SELECT 'all_counties' AS county_set, *
    FROM workspace.outages.gold_county_reliability
    WHERE pr_region IS NULL
    UNION ALL
    SELECT 'fixed_cohort', *
    FROM workspace.outages.gold_county_reliability
    WHERE in_fixed_cohort
),
totals AS (
    SELECT
        year,
        county_set,
        COUNT(*) AS counties_reporting,
        COUNT(customers) AS counties_with_denominator,
        SUM(CASE WHEN COALESCE(geography_change, '') <> 'superseded' THEN customers END) AS customers,
        SUM(events) AS events,
        SUM(CASE WHEN customers IS NOT NULL THEN customer_hours_lost END) AS customer_hours_lost
    FROM scoped
    GROUP BY year, county_set
)
SELECT *, ROUND(customer_hours_lost * 1000 / customers, 3) AS customer_hours_per_1000
FROM totals;

COMMENT ON TABLE workspace.outages.gold_year_totals IS
    'Outage totals per year over every reporting county and over the fixed cohort of counties that report in every year (D-108). Compare years on the county_set fixed_cohort rows, so coverage growth is not read as outage growth.';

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
        DATE_TRUNC('DAY', start_utc) AS day_start,
        COUNT(*) AS oe417_incidents,
        MIN(incident_id) AS oe417_first_incident,
        MAX(customers_affected) AS oe417_max_customers,
        MAX(state_count) AS oe417_states_named
    FROM workspace.outages.silver_oe417
    WHERE LOWER(alert_criteria) LIKE '%${oe417_major_criterion}%'
      AND state_abbr IS NOT NULL
      AND start_utc IS NOT NULL
    GROUP BY state_abbr, DATE_TRUNC('DAY', start_utc)
),
pr_island AS (
    SELECT customers
    FROM workspace.outages.dim_county_customers
    WHERE fips_code = '72000'
),
event_days AS (
    SELECT
        state_abbr,
        DATE_TRUNC('DAY', event_start) AS day_start,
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
    QUALIFY ROW_NUMBER() OVER (PARTITION BY state_abbr, day_start ORDER BY peak DESC, event_id ASC) = 1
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
        ON s.state_abbr = t.state_abbr AND s.day_start = t.day_start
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
        ON o.state_abbr = g.state_abbr
       AND g.day_start BETWEEN o.day_start - INTERVAL '${oe417_tolerance_days}' DAY
                           AND o.day_start + INTERVAL '${oe417_tolerance_days}' DAY
),
reported AS (
    SELECT DISTINCT g.state_abbr, g.day_start
    FROM large_days AS g
    INNER JOIN oe417_days AS o
        ON g.state_abbr = o.state_abbr
       AND o.day_start BETWEEN g.day_start - INTERVAL '${oe417_tolerance_days}' DAY
                           AND g.day_start + INTERVAL '${oe417_tolerance_days}' DAY
),
day_keys AS (
    SELECT state_abbr, day_start FROM oe417_days
    UNION DISTINCT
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
    ON k.state_abbr = o.state_abbr AND k.day_start = o.day_start
LEFT JOIN eaglei_days AS g
    ON k.state_abbr = g.state_abbr AND k.day_start = g.day_start
LEFT JOIN confirmed AS c
    ON k.state_abbr = c.state_abbr AND k.day_start = c.day_start
LEFT JOIN reported AS r
    ON k.state_abbr = r.state_abbr AND k.day_start = r.day_start;

COMMENT ON TABLE workspace.outages.gold_oe417_check IS
    'OE-417 major incidents and large EAGLE-I days by state and UTC day, with how the two sources agree (D-075). OE-417 customers are per incident, so a multi-state incident repeats its count in each state.';
