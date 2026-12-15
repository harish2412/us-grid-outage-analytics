-- Q6. Do counties with higher social vulnerability wait longer for power after comparable storms?
-- One row per outage event that a storm explains, in a county with an SVI rank (D-121, D-127).
-- scripts/run_analysis.py compares each event with the median event of its stratum, the same
-- storm type and size band, then compares the SVI quartiles with a county bootstrap. SQL cannot
-- resample, so this query only picks the events.
--
-- Left out are Puerto Rico regions and counties under 1,000 customers (D-042), counties without an
-- SVI rank (Connecticut's old counties), possible frozen feeds and events holding empty slots.
-- size_band is the peak in customers out. share_band is the peak as a share of the county's
-- customers, the second view the findings use to test the result.
SELECT
    e.event_id,
    e.fips_code,
    c.svi_quartile,
    s.storm_event_type AS storm_type,
    e.duration_hours,
    CASE
        WHEN e.peak_customers_out >= 10000 THEN '10,000 or more'
        WHEN e.peak_customers_out >= 1000 THEN '1,000 to 9,999'
        ELSE '100 to 999'
    END AS size_band,
    CASE
        WHEN e.peak_out_per_1000 >= 200 THEN '20% or more'
        WHEN e.peak_out_per_1000 >= 50 THEN '5% to 20%'
        ELSE 'under 5%'
    END AS share_band
FROM workspace.outages_marts.fct_outage_events AS e
INNER JOIN workspace.outages_marts.fct_event_storm AS s
    ON e.event_id = s.event_id
INNER JOIN workspace.outages_marts.dim_county AS c
    ON e.fips_code = c.fips_code
WHERE
    s.is_matched
    AND c.ranking_eligible
    AND c.svi_quartile IS NOT NULL
    AND NOT e.possible_frozen_feed
    AND e.empty_hours = 0
ORDER BY e.event_id
