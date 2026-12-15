WITH county_years AS (
    SELECT year, fips_code, county, state_abbr, pr_region, in_fixed_cohort
    FROM {{ source('outages', 'gold_county_reliability') }}
),

latest AS (
    SELECT
        fips_code,
        county,
        state_abbr,
        pr_region,
        ROW_NUMBER() OVER (PARTITION BY fips_code ORDER BY year DESC) AS position
    FROM county_years
),

years AS (
    SELECT
        fips_code,
        MIN(year) AS first_year,
        MAX(year) AS last_year,
        {{ dbt.bool_or('in_fixed_cohort') }} AS in_fixed_cohort
    FROM county_years
    GROUP BY fips_code
),

ct_pieces AS (
    SELECT DISTINCT old_county_fips, region_fips
    FROM {{ source('outages', 'bronze_ct_planning_regions') }}
),

-- D-105: each old Connecticut county lists the planning regions it overlaps, and each region
-- lists the old counties.
ct_links AS (
    SELECT old_county_fips AS fips_code, region_fips AS linked_fips
    FROM ct_pieces
    UNION ALL
    SELECT region_fips, old_county_fips
    FROM ct_pieces
),

ct_linked AS (
    SELECT fips_code, {{ sorted_list('linked_fips') }} AS ct_linked_fips
    FROM ct_links
    GROUP BY fips_code
),

ct_regions AS (
    SELECT DISTINCT region_fips
    FROM ct_pieces
),

svi AS (
    SELECT
        fips_code,
        CAST(svi_edition AS INT) AS svi_edition,
        CAST(rpl_themes AS DOUBLE) AS svi_percentile
    FROM {{ source('outages', 'bronze_county_svi') }}
)

SELECT
    c.fips_code,
    c.county,
    c.state_abbr,
    s.state,
    s.census_region,
    s.census_division,
    s.fema_region,
    c.pr_region,
    CASE
        WHEN c.pr_region IS NOT NULL THEN 'pr_region'
        WHEN r.region_fips IS NOT NULL THEN 'ct_planning_region'
        ELSE 'county'
    END AS geography_type,
    l.ct_linked_fips,
    CAST(d.customers AS BIGINT) AS customers,
    d.denominator_source,
    d.has_denominator,
    -- The static half of D-042. The county year fact also leaves out the Connecticut rows of
    -- the switch year (D-105).
    COALESCE(d.customers >= {{ var('ranking_min_customers') }}, FALSE)
    AND c.pr_region IS NULL AS ranking_eligible,
    y.in_fixed_cohort,
    y.first_year,
    y.last_year,
    v.svi_edition,
    v.svi_percentile,
    -- D-121: national quartiles of the CDC percentile rank. 4 is the most vulnerable.
    CASE
        WHEN v.svi_percentile < 0.25 THEN 1
        WHEN v.svi_percentile < 0.5 THEN 2
        WHEN v.svi_percentile < 0.75 THEN 3
        WHEN v.svi_percentile IS NOT NULL THEN 4
    END AS svi_quartile
FROM latest AS c
INNER JOIN years AS y
    ON c.fips_code = y.fips_code
LEFT JOIN {{ source('outages', 'dim_county_customers') }} AS d
    ON c.fips_code = d.fips_code
LEFT JOIN {{ ref('dim_state') }} AS s
    ON c.state_abbr = s.state_abbr
LEFT JOIN ct_linked AS l
    ON c.fips_code = l.fips_code
LEFT JOIN ct_regions AS r
    ON c.fips_code = r.region_fips
LEFT JOIN svi AS v
    ON c.fips_code = v.fips_code
WHERE c.position = 1
