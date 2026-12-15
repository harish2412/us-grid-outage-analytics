-- Mirrors cohort_not_comparable in the gold gate. A cohort county needs a denominator, must not be
-- a Puerto Rico region and must keep its code (D-108).
SELECT f.year, f.fips_code
FROM {{ ref('fct_county_year') }} AS f
INNER JOIN {{ ref('dim_county') }} AS d
    ON f.fips_code = d.fips_code
WHERE f.in_fixed_cohort
  AND (f.customers IS NULL OR d.pr_region IS NOT NULL OR f.geography_change IS NOT NULL)
