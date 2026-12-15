-- Q2. Outage hours per 1,000 customers. The five states and the five counties that lost the most
-- each year, and the year totals over every county and over the fixed cohort (D-108, D-123).
--
-- Ranks compare places within one year. Years are compared only on the fixed cohort, the same
-- 3,001 counties and customers every year, so growth in EAGLE-I coverage never reads as more
-- outages. part says which table a row belongs to.
WITH states AS (
    SELECT
        'state' AS part,
        f.year,
        f.rank_in_year AS place,
        f.state_abbr AS code,
        d.state AS name,
        f.counties_with_denominator AS counties,
        f.customers,
        f.events,
        CAST(f.customer_hours_lost AS DECIMAL(18, 0)) AS customer_hours,
        CAST(f.customer_hours_per_1000 AS DECIMAL(18, 1)) AS hours_per_1000,
        CAST(NULL AS DECIMAL(10, 2)) AS times_2022,
        CAST(NULL AS STRING) AS customers_from
    FROM workspace.outages_marts.fct_state_year AS f
    INNER JOIN workspace.outages_marts.dim_state AS d
        ON f.state_abbr = d.state_abbr
    WHERE f.rank_in_year <= 5
),

counties AS (
    SELECT
        'county' AS part,
        f.year,
        f.rank_in_year AS place,
        f.fips_code AS code,
        CONCAT(c.county, ', ', f.state_abbr) AS name,
        CAST(NULL AS BIGINT) AS counties,
        f.customers,
        f.events,
        CAST(f.customer_hours_lost AS DECIMAL(18, 0)) AS customer_hours,
        CAST(f.customer_hours_per_1000 AS DECIMAL(18, 1)) AS hours_per_1000,
        CAST(NULL AS DECIMAL(10, 2)) AS times_2022,
        c.denominator_source AS customers_from
    FROM workspace.outages_marts.fct_county_year AS f
    INNER JOIN workspace.outages_marts.dim_county AS c
        ON f.fips_code = c.fips_code
    WHERE f.rank_in_year <= 5
),

first_year AS (
    SELECT county_set, customer_hours_per_1000 AS first_per_1000
    FROM workspace.outages_marts.fct_year_totals
    WHERE year = 2022
),

year_totals AS (
    SELECT
        'year' AS part,
        t.year,
        CAST(NULL AS BIGINT) AS place,
        t.county_set AS code,
        CAST(NULL AS STRING) AS name,
        t.counties_with_denominator AS counties,
        t.customers,
        t.events,
        CAST(t.customer_hours_lost AS DECIMAL(18, 0)) AS customer_hours,
        CAST(t.customer_hours_per_1000 AS DECIMAL(18, 1)) AS hours_per_1000,
        CAST(t.customer_hours_per_1000 / NULLIF(f.first_per_1000, 0) AS DECIMAL(10, 2)) AS times_2022,
        CAST(NULL AS STRING) AS customers_from
    FROM workspace.outages_marts.fct_year_totals AS t
    INNER JOIN first_year AS f
        ON t.county_set = f.county_set
)

SELECT * FROM states
UNION ALL
SELECT * FROM counties
UNION ALL
SELECT * FROM year_totals
ORDER BY part, year, place, code
