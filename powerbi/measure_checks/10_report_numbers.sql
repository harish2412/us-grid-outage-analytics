-- Expected values for 10_report_numbers.dax, computed with DuckDB from the gold exports, not from the model.
-- Run it from the repo root as described in docs/runbook.md. It covers the numbers the redesign put on
-- screen that no other check holds (D-151), and those of the How long and Seasons pages, the similar
-- outages card and the Utilities chart (D-156, D-161 to D-163).
WITH events AS (
    SELECT * FROM 'data/gold_exports/fct_outage_events.parquet'
),

predictions AS (
    SELECT * FROM 'data/gold_exports/fct_restoration_predictions.parquet'
),

counties AS (
    SELECT fips_code, county FROM read_csv('data/gold_exports/summary/dim_county.csv', all_varchar = TRUE)
),

cohort AS (
    SELECT
        year,
        SUM(customer_hours_lost) AS hours,
        SUM(events) AS events,
        SUM(customer_hours_lost) / SUM(customers) * 1000 AS per_1k
    FROM 'data/gold_exports/fct_county_year.parquet'
    WHERE in_fixed_cohort
    GROUP BY year
),

matched AS (
    SELECT
        YEAR(event_start_date) AS year,
        SUM(CASE WHEN is_matched THEN customer_hours_lost ELSE 0 END) / SUM(customer_hours_lost) AS share
    FROM events
    GROUP BY YEAR(event_start_date)
),

changes AS (
    SELECT
        cur.year,
        (cur.per_1k / prev.per_1k - 1) * 100 AS per_1k_change,
        (cur.hours / prev.hours - 1) * 100 AS hours_change,
        (cur.events / prev.events - 1) * 100 AS events_change,
        (m_cur.share - m_prev.share) * 100 AS matched_points
    FROM cohort AS cur
    INNER JOIN cohort AS prev ON cur.year - 1 = prev.year
    INNER JOIN matched AS m_cur ON cur.year = m_cur.year
    INNER JOIN matched AS m_prev ON prev.year = m_prev.year
),

stops AS (
    SELECT * FROM (
        VALUES
        (1, 'TX', DATE '2024-07-08', DATE '2024-07-09'),
        (2, 'FL', DATE '2024-08-05', DATE '2024-08-09'),
        (2, 'GA', DATE '2024-08-05', DATE '2024-08-09'),
        (3, 'LA', DATE '2024-09-11', DATE '2024-09-12'),
        (4, 'SC', DATE '2024-09-26', DATE '2024-09-28'),
        (4, 'GA', DATE '2024-09-26', DATE '2024-09-28'),
        (4, 'NC', DATE '2024-09-26', DATE '2024-09-28'),
        (4, 'FL', DATE '2024-09-26', DATE '2024-09-28'),
        (5, 'FL', DATE '2024-10-09', DATE '2024-10-11'),
        (6, NULL, DATE '2024-01-01', DATE '2024-12-31')
    ) AS t (stop_order, state_abbr, start_date, end_date)
),

stop_events AS (
    SELECT
        s.stop_order,
        e.event_id,
        e.fips_code,
        e.state_abbr,
        e.customer_hours_lost,
        e.is_matched
    FROM stops AS s
    INNER JOIN events AS e
        ON
            e.event_start_date BETWEEN s.start_date AND s.end_date
            AND (s.state_abbr IS NULL OR e.state_abbr = s.state_abbr)
),

stop_totals AS (
    SELECT
        stop_order,
        SUM(customer_hours_lost) AS hours,
        COUNT(*) AS events,
        SUM(CASE WHEN is_matched THEN customer_hours_lost ELSE 0 END) / SUM(customer_hours_lost) * 100 AS matched_pct
    FROM stop_events
    GROUP BY stop_order
),

stop_largest AS (
    SELECT
        se.stop_order,
        c.county || ', ' || se.state_abbr AS county,
        se.customer_hours_lost,
        ROW_NUMBER() OVER (PARTITION BY se.stop_order ORDER BY se.customer_hours_lost DESC, se.event_id ASC) AS place
    FROM stop_events AS se
    INNER JOIN counties AS c ON se.fips_code = c.fips_code
),

months AS (
    SELECT
        DATE_TRUNC('month', event_start_date) AS month_start,
        SUM(customer_hours_lost) AS hours
    FROM events
    GROUP BY DATE_TRUNC('month', event_start_date)
),

month_worst AS (
    SELECT
        DATE_TRUNC('month', e.event_start_date) AS month_start,
        c.county || ', ' || e.state_abbr AS county,
        ROW_NUMBER() OVER (
            PARTITION BY DATE_TRUNC('month', e.event_start_date) ORDER BY e.customer_hours_lost DESC, e.event_id ASC
        ) AS place
    FROM events AS e
    INNER JOIN counties AS c ON e.fips_code = c.fips_code
),

storm_names AS (
    SELECT * FROM (
        VALUES
        (DATE '2022-09-01', 'Fiona and Ian'),
        (DATE '2022-12-01', 'Elliott'),
        (DATE '2023-02-01', 'Michigan ice'),
        (DATE '2024-07-01', 'Beryl'),
        (DATE '2024-09-01', 'Helene'),
        (DATE '2024-10-01', 'Milton')
    ) AS t (month_start, storm)
),

marked_months AS (
    SELECT
        m.month_start,
        m.hours,
        n.storm,
        w.county
    FROM months AS m
    INNER JOIN month_worst AS w ON m.month_start = w.month_start AND w.place = 1
    LEFT JOIN storm_names AS n ON m.month_start = n.month_start
    WHERE m.hours >= 125000000 OR m.month_start = DATE '2022-12-01'
),

-- A county name gives way to a larger marked month next to it, so the labels do not collide
crowded_months AS (
    SELECT DISTINCT m.month_start
    FROM marked_months AS m
    INNER JOIN marked_months AS n
        ON
            n.month_start IN (m.month_start - INTERVAL 1 MONTH, m.month_start + INTERVAL 1 MONTH)
            AND n.hours > m.hours
),

labelled_months AS (
    SELECT
        m.month_start,
        m.hours,
        COALESCE(m.storm, m.county) AS label
    FROM marked_months AS m
    LEFT JOIN crowded_months AS c ON m.month_start = c.month_start
    WHERE m.storm IS NOT NULL OR c.month_start IS NULL
),

default_event AS (
    SELECT e.*
    FROM events AS e
    WHERE
        YEAR(e.event_start_date) = 2025
        AND NOT e.is_unverified
        AND EXISTS (SELECT 1 FROM predictions AS p WHERE p.event_id = e.event_id AND NOT p.is_suspect)
    ORDER BY e.customer_hours_lost DESC, e.event_id ASC
    LIMIT 1
),

families AS (
    SELECT
        storm_event_type,
        CASE
            WHEN storm_event_type IN ('Hurricane (Typhoon)', 'Tropical Storm', 'Tropical Depression', 'Storm Surge/Tide')
                THEN 'Tropical'
            WHEN storm_event_type IN ('Thunderstorm Wind', 'Hail', 'Lightning') THEN 'Thunderstorm'
            WHEN storm_event_type IN ('High Wind', 'Strong Wind', 'Dust Storm') THEN 'Wind'
            WHEN
                storm_event_type IN (
                    'Winter Storm', 'Heavy Snow', 'Blizzard', 'Winter Weather', 'Lake-Effect Snow',
                    'Extreme Cold/Wind Chill', 'Cold/Wind Chill', 'Avalanche'
                )
                THEN 'Snow and cold'
            WHEN storm_event_type = 'Ice Storm' THEN 'Ice'
            WHEN
                storm_event_type IN ('Flash Flood', 'Flood', 'Coastal Flood', 'Lakeshore Flood', 'Heavy Rain', 'Debris Flow')
                THEN 'Flood and rain'
            WHEN storm_event_type = 'Tornado' THEN 'Tornado'
            WHEN storm_event_type = 'unmatched' THEN 'Unmatched'
            ELSE 'Other'
        END AS family
    FROM read_csv('data/gold_exports/summary/dim_event_type.csv', all_varchar = TRUE)
),

states AS (
    SELECT state_abbr, census_region FROM read_csv('data/gold_exports/summary/dim_state.csv', all_varchar = TRUE)
),

-- Usable outages leave out possible frozen feeds and events with empty 2025 slots (D-044, D-103)
event_facts AS (
    SELECT
        e.event_id,
        e.event_start_date,
        e.duration_hours,
        e.t90_hours,
        e.customer_hours_lost,
        e.peak_customers_out,
        f.family,
        s.census_region,
        NOT e.possible_frozen_feed AND COALESCE(e.empty_hours, 0) = 0 AS is_usable,
        CASE
            WHEN e.peak_customers_out < 1000 THEN 'Under 1,000'
            WHEN e.peak_customers_out < 10000 THEN '1,000 to 10,000'
            WHEN e.peak_customers_out < 100000 THEN '10,000 to 100,000'
            ELSE '100,000 or more'
        END AS outage_size,
        CASE
            WHEN e.duration_hours < 1 THEN 1
            WHEN e.duration_hours < 3 THEN 2
            WHEN e.duration_hours < 6 THEN 3
            WHEN e.duration_hours < 12 THEN 4
            WHEN e.duration_hours < 24 THEN 5
            WHEN e.duration_hours < 48 THEN 6
            WHEN e.duration_hours < 96 THEN 7
            ELSE 8
        END AS duration_band
    FROM events AS e
    INNER JOIN families AS f ON e.storm_event_type = f.storm_event_type
    LEFT JOIN states AS s ON e.state_abbr = s.state_abbr
),

usable AS (
    SELECT * FROM event_facts WHERE is_usable
),

usable_all AS (
    SELECT
        COUNT(*) AS outages,
        QUANTILE_CONT(duration_hours, 0.1) AS p10,
        QUANTILE_CONT(duration_hours, 0.5) AS p50,
        QUANTILE_CONT(duration_hours, 0.9) AS p90,
        QUANTILE_CONT(t90_hours, 0.5) AS t90
    FROM usable
),

bands AS (
    SELECT
        duration_band,
        COUNT(*) / (SELECT outages FROM usable_all) * 100 AS pct
    FROM usable
    GROUP BY duration_band
),

longest AS (
    SELECT
        event_id,
        duration_hours,
        ROW_NUMBER() OVER (ORDER BY duration_hours DESC, event_id ASC) AS place
    FROM usable
    QUALIFY place <= 15
),

pick_list AS (
    SELECT * FROM (
        VALUES
        ('thunderstorm 10k-100k midwest', 'Thunderstorm', '10,000 to 100,000', 'Midwest'),
        ('tropical 100k+ south', 'Tropical', '100,000 or more', 'South'),
        ('ice south', 'Ice', NULL, 'South'),
        ('unmatched 100k+', 'Unmatched', '100,000 or more', NULL)
    ) AS t (pick, family, outage_size, census_region)
),

picks AS (
    SELECT
        p.pick,
        COUNT(u.event_id) AS outages,
        QUANTILE_CONT(u.duration_hours, 0.1) AS p10,
        QUANTILE_CONT(u.duration_hours, 0.5) AS p50,
        QUANTILE_CONT(u.duration_hours, 0.9) AS p90
    FROM pick_list AS p
    LEFT JOIN usable AS u
        ON
            u.family = p.family
            AND (p.outage_size IS NULL OR u.outage_size = p.outage_size)
            AND (p.census_region IS NULL OR u.census_region = p.census_region)
    GROUP BY p.pick
),

-- The same words the How long cards show, with no range under 30 past outages (D-161)
pick_texts AS (
    SELECT
        pick,
        outages,
        measure,
        CASE
            WHEN outages < 30 THEN 'Too few past outages to estimate'
            ELSE
                PRINTF('%.2f hours', ROUND(hours, 2))
                || CASE WHEN hours >= 48 THEN PRINTF(', %.1f days', ROUND(hours / 24, 1)) ELSE '' END
        END AS words
    FROM picks
    UNPIVOT (hours FOR measure IN (p10, p50, p90))
),

region_family AS (
    SELECT
        census_region,
        family,
        SUM(customer_hours_lost) / SUM(SUM(customer_hours_lost)) OVER (PARTITION BY census_region) * 100 AS pct
    FROM event_facts
    WHERE peak_customers_out >= 10000 AND census_region IS NOT NULL
    GROUP BY census_region, family
),

region_top AS (
    SELECT
        census_region,
        family,
        pct
    FROM region_family
    QUALIFY ROW_NUMBER() OVER (PARTITION BY census_region ORDER BY pct DESC, family ASC) = 1
),

region_month AS (
    SELECT
        census_region,
        MONTH(event_start_date) AS month_number,
        MONTHNAME(event_start_date) AS month_name,
        SUM(customer_hours_lost) / SUM(SUM(customer_hours_lost)) OVER (PARTITION BY census_region) * 100 AS pct,
        SUM(customer_hours_lost) AS hours
    FROM event_facts
    WHERE census_region IS NOT NULL
    GROUP BY census_region, MONTH(event_start_date), MONTHNAME(event_start_date)
),

region_peak AS (
    SELECT
        census_region,
        month_name,
        pct
    FROM region_month
    QUALIFY ROW_NUMBER() OVER (PARTITION BY census_region ORDER BY hours DESC, month_number ASC) = 1
),

-- Hurricane Fiona's days in Puerto Rico, where NOAA filed its outages as Thunderstorm Wind
fiona AS (
    SELECT
        SUM(CASE WHEN fiona_day AND large AND family = 'Thunderstorm' THEN customer_hours_lost ELSE 0 END)
        / SUM(CASE WHEN large AND family = 'Thunderstorm' THEN customer_hours_lost ELSE 0 END) * 100 AS thunderstorm_pct,
        SUM(CASE WHEN fiona_day AND MONTH(event_start_date) = 9 THEN customer_hours_lost ELSE 0 END)
        / SUM(CASE WHEN MONTH(event_start_date) = 9 THEN customer_hours_lost ELSE 0 END) * 100 AS september_pct
    FROM (
        SELECT
            *,
            event_start_date BETWEEN DATE '2022-09-17' AND DATE '2022-09-30' AS fiona_day,
            peak_customers_out >= 10000 AS large
        FROM event_facts
        WHERE census_region = 'Territory'
    )
),

worst_days AS (
    SELECT
        YEAR(event_start_date) AS year,
        event_start_date,
        SUM(customer_hours_lost) AS hours
    FROM events
    GROUP BY event_start_date
    QUALIFY ROW_NUMBER() OVER (PARTITION BY YEAR(event_start_date) ORDER BY SUM(customer_hours_lost) DESC, event_start_date ASC) = 1
),

similar_list AS (
    SELECT * FROM (VALUES ('42003-202504292015'), ('12071-202209280630'), ('06037-202501071930')) AS t (event_id)
),

-- Similar outages share the storm family and size. Under 30 family peers the size alone counts (D-163)
similar_outages AS (
    SELECT
        l.event_id,
        e.is_usable,
        (SELECT COUNT(*) FROM usable AS u WHERE u.family = e.family AND u.outage_size = e.outage_size) AS family_peers,
        (SELECT COUNT(*) FROM usable AS u WHERE u.outage_size = e.outage_size) AS size_peers,
        (
            SELECT COUNT(*) FROM usable AS u
            WHERE u.family = e.family AND u.outage_size = e.outage_size AND u.duration_hours < e.duration_hours
        ) AS family_sooner,
        (
            SELECT COUNT(*) FROM usable AS u
            WHERE u.outage_size = e.outage_size AND u.duration_hours < e.duration_hours
        ) AS size_sooner
    FROM similar_list AS l
    INNER JOIN event_facts AS e ON l.event_id = e.event_id
),

utility_rows AS (
    SELECT
        r.year,
        r.state_abbr,
        r.reporting_standard,
        r.size_band,
        r.customers,
        r.saidi_with_med,
        CASE
            WHEN LENGTH(d.utility_name) > 7 AND SUBSTR(d.utility_name, -7, 4) = ' - (' AND RIGHT(d.utility_name, 1) = ')'
                THEN LEFT(d.utility_name, LENGTH(d.utility_name) - 7)
            ELSE d.utility_name
        END || ' (' || r.state_abbr || ')' AS label
    FROM read_csv('data/gold_exports/summary/fct_utility_reliability.csv') AS r
    INNER JOIN read_csv('data/gold_exports/summary/dim_utility.csv') AS d ON r.utility_number = d.utility_number
),

peer_medians AS (
    SELECT
        year,
        reporting_standard,
        size_band,
        MEDIAN(saidi_with_med) AS peer_median,
        COUNT(*) AS peers
    FROM utility_rows
    WHERE saidi_with_med IS NOT NULL AND reporting_standard IS NOT NULL AND size_band IS NOT NULL
    GROUP BY year, reporting_standard, size_band
),

-- The Utilities chart, 2025, 100,000 or more customers and more than twice the peer median (D-156)
utility_worst AS (
    SELECT
        u.label,
        u.saidi_with_med / NULLIF(p.peer_median, 0) AS ratio,
        ROW_NUMBER() OVER (ORDER BY u.saidi_with_med / NULLIF(p.peer_median, 0) DESC, u.label ASC) AS place
    FROM utility_rows AS u
    INNER JOIN peer_medians AS p
        ON u.year = p.year AND u.reporting_standard = p.reporting_standard AND u.size_band = p.size_band
    WHERE u.year = 2025 AND u.customers >= 100000 AND p.peers >= 5 AND u.saidi_with_med / NULLIF(p.peer_median, 0) > 2
    QUALIFY place <= 12
),

rows AS (
    SELECT 'change ' || year || ' cohort hours per 1k pct' AS item, PRINTF('%.1f', ROUND(per_1k_change, 1)) AS value
    FROM changes
    UNION ALL
    SELECT 'change ' || year || ' cohort customer-hours pct', PRINTF('%.1f', ROUND(hours_change, 1)) FROM changes
    UNION ALL
    SELECT 'change ' || year || ' cohort events pct', PRINTF('%.1f', ROUND(events_change, 1)) FROM changes
    UNION ALL
    SELECT 'change ' || year || ' matched points', PRINTF('%.1f', ROUND(matched_points, 1)) FROM changes
    UNION ALL
    SELECT 'story ' || stop_order || ' customer-hours', PRINTF('%.0f', ROUND(hours, 0)) FROM stop_totals
    UNION ALL
    SELECT 'story ' || stop_order || ' events', CAST(events AS VARCHAR) FROM stop_totals
    UNION ALL
    SELECT 'story ' || stop_order || ' matched pct', PRINTF('%.1f', ROUND(matched_pct, 1)) FROM stop_totals
    UNION ALL
    SELECT 'story ' || stop_order || ' largest event', county FROM stop_largest WHERE place = 1
    UNION ALL
    SELECT 'story ' || stop_order || ' largest customer-hours', PRINTF('%.0f', ROUND(customer_hours_lost, 0))
    FROM stop_largest WHERE place = 1
    UNION ALL
    SELECT 'month ' || STRFTIME(month_start, '%Y-%m') || ' customer-hours', PRINTF('%.0f', ROUND(hours, 0))
    FROM labelled_months
    UNION ALL
    SELECT 'month ' || STRFTIME(month_start, '%Y-%m') || ' label', label FROM labelled_months
    UNION ALL
    SELECT 'event default id', event_id FROM default_event
    UNION ALL
    SELECT 'event default start', STRFTIME(event_start, '%Y-%m-%d %H:%M') FROM default_event
    UNION ALL
    SELECT 'event default hours', PRINTF('%.2f', duration_hours) FROM default_event
    UNION ALL
    SELECT 'event default peak', CAST(peak_customers_out AS VARCHAR) FROM default_event
    UNION ALL
    SELECT 'event default customer-hours', PRINTF('%.0f', ROUND(customer_hours_lost, 0)) FROM default_event
    UNION ALL
    SELECT 'event default storm type', storm_event_type FROM default_event
    UNION ALL
    SELECT 'event default spans dropout', CAST(spans_dropout AS VARCHAR) FROM default_event
    UNION ALL
    SELECT 'howlong all usable', CAST(outages AS VARCHAR) FROM usable_all
    UNION ALL
    SELECT 'howlong all p10', PRINTF('%.2f', ROUND(p10, 2)) FROM usable_all
    UNION ALL
    SELECT 'howlong all p50', PRINTF('%.2f', ROUND(p50, 2)) FROM usable_all
    UNION ALL
    SELECT 'howlong all p90', PRINTF('%.2f', ROUND(p90, 2)) FROM usable_all
    UNION ALL
    SELECT 'howlong all t90', PRINTF('%.2f', ROUND(t90, 2)) FROM usable_all
    UNION ALL
    SELECT 'howlong band ' || duration_band || ' pct', PRINTF('%.1f', ROUND(pct, 1)) FROM bands
    UNION ALL
    SELECT 'howlong longest ' || LPAD(CAST(place AS VARCHAR), 2, '0') || ' event', event_id FROM longest
    UNION ALL
    SELECT 'howlong longest ' || LPAD(CAST(place AS VARCHAR), 2, '0') || ' hours', PRINTF('%.2f', duration_hours) FROM longest
    UNION ALL
    SELECT 'howlong pick ' || pick || ' usable', CAST(outages AS VARCHAR) FROM picks
    UNION ALL
    SELECT 'howlong pick ' || pick || ' ' || measure || ' text', words FROM pick_texts
    UNION ALL
    SELECT 'region ' || census_region || ' top family', family FROM region_top
    UNION ALL
    SELECT 'region ' || census_region || ' top family pct', PRINTF('%.1f', ROUND(pct, 1)) FROM region_top
    UNION ALL
    SELECT 'season ' || census_region || ' peak month', month_name FROM region_peak
    UNION ALL
    SELECT 'season ' || census_region || ' peak month pct', PRINTF('%.1f', ROUND(pct, 1)) FROM region_peak
    UNION ALL
    SELECT 'fiona territory large thunderstorm pct', PRINTF('%.1f', ROUND(thunderstorm_pct, 1)) FROM fiona
    UNION ALL
    SELECT 'fiona territory september pct', PRINTF('%.1f', ROUND(september_pct, 1)) FROM fiona
    UNION ALL
    SELECT 'calendar ' || year || ' worst day', STRFTIME(event_start_date, '%Y-%m-%d') FROM worst_days
    UNION ALL
    SELECT 'calendar ' || year || ' worst day millions', PRINTF('%.1f', ROUND(hours / 1000000, 1)) FROM worst_days
    UNION ALL
    SELECT 'similar ' || event_id || ' family peers', CAST(family_peers AS VARCHAR) FROM similar_outages
    UNION ALL
    SELECT 'similar ' || event_id || ' size peers', CAST(size_peers AS VARCHAR) FROM similar_outages
    UNION ALL
    SELECT
        'similar ' || event_id || ' sooner pct',
        CASE
            WHEN NOT is_usable THEN 'not compared'
            WHEN family_peers >= 30 THEN PRINTF('%.1f', ROUND(family_sooner / family_peers * 100, 1))
            WHEN size_peers >= 30 THEN PRINTF('%.1f', ROUND(size_sooner / size_peers * 100, 1))
            ELSE 'not compared'
        END
    FROM similar_outages
    UNION ALL
    SELECT 'utility worst ' || LPAD(CAST(place AS VARCHAR), 2, '0') || ' label', label FROM utility_worst
    UNION ALL
    SELECT 'utility worst ' || LPAD(CAST(place AS VARCHAR), 2, '0') || ' ratio', PRINTF('%.2f', ROUND(ratio, 2))
    FROM utility_worst
)

SELECT
    item AS "Item",
    value AS "Value"
FROM rows
ORDER BY item
