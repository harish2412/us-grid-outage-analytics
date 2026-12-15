-- Q3. Four regional outage patterns side by side (D-124). Each scenario is a set of outage
-- events picked by place and by the storm type that explains them.
--   Northeast winter storms   Northeast census region, winter storm types
--   Gulf Coast hurricanes     TX, LA, MS, AL and FL, tropical storm types
--   Texas cold snaps          TX, cold, ice and snow types
--   SoCal wind and fires      six Southern California counties, events starting 2025-01-07 to
--                             2025-01-31, whatever storm explains them. NOAA files the Santa Ana
--                             winds as High Wind and leaves Wildfire out of matching (D-069), so
--                             place and dates pick these events.
-- level scenario has one row per scenario. level county has one row per Southern California
-- county, to check its EAGLE-I readings against OE-417 and the utilities' own reports.
-- Durations leave out possible frozen feeds and events with empty slots (D-125).
WITH events AS (
    SELECT
        e.event_id,
        e.fips_code,
        e.state_abbr,
        e.event_start,
        e.event_end,
        e.duration_hours,
        e.peak_customers_out,
        e.peak_out_per_1000,
        e.customer_hours_lost,
        e.county_customers,
        e.possible_frozen_feed OR e.empty_hours > 0 AS suspect_duration,
        s.storm_event_type,
        c.county,
        c.census_region
    FROM workspace.outages_marts.fct_outage_events AS e
    INNER JOIN workspace.outages_marts.fct_event_storm AS s
        ON e.event_id = s.event_id
    INNER JOIN workspace.outages_marts.dim_county AS c
        ON e.fips_code = c.fips_code
),

scenario_events AS (
    SELECT 1 AS scenario_order, 'Northeast winter storms' AS scenario, events.*
    FROM events
    WHERE
        events.census_region = 'Northeast'
        AND events.storm_event_type IN (
            'Ice Storm', 'Blizzard', 'Winter Storm', 'Heavy Snow', 'Lake-Effect Snow', 'Winter Weather'
        )
    UNION ALL
    SELECT 2, 'Gulf Coast hurricanes', events.*
    FROM events
    WHERE
        events.state_abbr IN ('TX', 'LA', 'MS', 'AL', 'FL')
        AND events.storm_event_type IN (
            'Hurricane (Typhoon)', 'Tropical Storm', 'Tropical Depression', 'Storm Surge/Tide'
        )
    UNION ALL
    SELECT 3, 'Texas cold snaps', events.*
    FROM events
    WHERE
        events.state_abbr = 'TX'
        AND events.storm_event_type IN (
            'Ice Storm', 'Blizzard', 'Winter Storm', 'Heavy Snow', 'Winter Weather',
            'Extreme Cold/Wind Chill', 'Cold/Wind Chill'
        )
    UNION ALL
    SELECT 4, 'SoCal wind and fires, January 2025', events.*
    FROM events
    WHERE
        fips_code IN ('06037', '06059', '06065', '06071', '06073', '06111')
        AND event_start >= TIMESTAMP '2025-01-07 00:00:00'
        AND event_start < TIMESTAMP '2025-02-01 00:00:00'
),

weather_incidents AS (
    SELECT incident_id, state_abbr, start_utc, is_major, area_affected, customers_affected
    FROM workspace.outages_marts.fct_oe417_incident
    WHERE is_weather
),

-- An OE-417 weather incident counts for a scenario when it names the state of one of the
-- scenario's events and starts within a day of that event.
scenario_incidents AS (
    SELECT DISTINCT
        e.scenario_order,
        i.incident_id,
        i.is_major
    FROM scenario_events AS e
    INNER JOIN weather_incidents AS i
        ON
            e.state_abbr = i.state_abbr
            AND i.start_utc >= e.event_start - INTERVAL 1 DAY
            AND i.start_utc < e.event_end + INTERVAL 1 DAY
),

incident_counts AS (
    SELECT
        scenario_order,
        COUNT(*) AS oe417_incidents,
        SUM(CASE WHEN is_major THEN 1 ELSE 0 END) AS oe417_major
    FROM scenario_incidents
    GROUP BY scenario_order
),

scenarios AS (
    SELECT
        scenario_order,
        scenario,
        COUNT(*) AS events,
        COUNT(DISTINCT fips_code) AS counties,
        SUM(customer_hours_lost) AS customer_hours,
        MAX(peak_customers_out) AS peak_out,
        MAX(duration_hours) AS longest_hours,
        SUM(CASE WHEN suspect_duration THEN 1 ELSE 0 END) AS suspect_events
    FROM scenario_events
    GROUP BY scenario_order, scenario
),

durations AS (
    SELECT
        scenario_order,
        PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY duration_hours) AS median_hours,
        PERCENTILE_CONT(0.9) WITHIN GROUP (ORDER BY duration_hours) AS p90_hours,
        PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY peak_out_per_1000) AS median_peak_per_1000
    FROM scenario_events
    WHERE NOT suspect_duration
    GROUP BY scenario_order
),

scenario_rows AS (
    SELECT
        'scenario' AS level,
        s.scenario_order AS row_order,
        s.scenario AS name,
        s.events,
        s.counties,
        CAST(NULL AS BIGINT) AS customers,
        s.peak_out,
        CAST(NULL AS DECIMAL(10, 1)) AS peak_share_pct,
        CAST(s.customer_hours AS DECIMAL(18, 0)) AS customer_hours,
        CAST(d.median_hours AS DECIMAL(10, 2)) AS median_hours,
        CAST(d.p90_hours AS DECIMAL(10, 2)) AS p90_hours,
        CAST(s.longest_hours AS DECIMAL(10, 2)) AS longest_hours,
        CAST(d.median_peak_per_1000 / 10 AS DECIMAL(10, 1)) AS median_peak_share_pct,
        s.suspect_events,
        COALESCE(i.oe417_incidents, 0) AS oe417_incidents,
        COALESCE(i.oe417_major, 0) AS oe417_major,
        CAST(NULL AS BIGINT) AS oe417_customers
    FROM scenarios AS s
    LEFT JOIN durations AS d
        ON s.scenario_order = d.scenario_order
    LEFT JOIN incident_counts AS i
        ON s.scenario_order = i.scenario_order
),

socal_events AS (
    SELECT *
    FROM scenario_events
    WHERE scenario_order = 4
),

-- OE-417 names counties only in its free-text area, so a county's incidents are the
-- California weather incidents of the window whose area names the county.
socal_incidents AS (
    SELECT
        c.fips_code,
        COUNT(i.incident_id) AS oe417_incidents,
        SUM(CASE WHEN i.is_major THEN 1 ELSE 0 END) AS oe417_major,
        MAX(i.customers_affected) AS oe417_customers
    FROM (SELECT DISTINCT fips_code, county FROM socal_events) AS c
    LEFT JOIN weather_incidents AS i
        ON
            i.state_abbr = 'CA'
            AND i.start_utc >= TIMESTAMP '2025-01-06 00:00:00'
            AND i.start_utc < TIMESTAMP '2025-02-01 00:00:00'
            AND LOWER(i.area_affected) LIKE CONCAT('%', LOWER(c.county), ' county%')
    GROUP BY c.fips_code
),

county_rows AS (
    SELECT
        'county' AS level,
        ROW_NUMBER() OVER (ORDER BY MAX(e.peak_customers_out) DESC, e.fips_code) AS row_order,
        CONCAT(e.county, ', ', e.state_abbr) AS name,
        COUNT(*) AS events,
        CAST(NULL AS BIGINT) AS counties,
        CAST(MAX(e.county_customers) AS BIGINT) AS customers,
        MAX(e.peak_customers_out) AS peak_out,
        CAST(
            100.0 * MAX(e.peak_customers_out) / NULLIF(MAX(e.county_customers), 0) AS DECIMAL(10, 1)
        ) AS peak_share_pct,
        CAST(SUM(e.customer_hours_lost) AS DECIMAL(18, 0)) AS customer_hours,
        CAST(NULL AS DECIMAL(10, 2)) AS median_hours,
        CAST(NULL AS DECIMAL(10, 2)) AS p90_hours,
        CAST(MAX(e.duration_hours) AS DECIMAL(10, 2)) AS longest_hours,
        CAST(NULL AS DECIMAL(10, 1)) AS median_peak_share_pct,
        SUM(CASE WHEN e.suspect_duration THEN 1 ELSE 0 END) AS suspect_events,
        MAX(i.oe417_incidents) AS oe417_incidents,
        MAX(i.oe417_major) AS oe417_major,
        MAX(i.oe417_customers) AS oe417_customers
    FROM socal_events AS e
    INNER JOIN socal_incidents AS i
        ON e.fips_code = i.fips_code
    GROUP BY e.fips_code, e.county, e.state_abbr
)

SELECT * FROM scenario_rows
UNION ALL
SELECT * FROM county_rows
ORDER BY level DESC, row_order ASC
