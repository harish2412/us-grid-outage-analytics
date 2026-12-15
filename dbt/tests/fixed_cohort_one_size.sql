-- Mirrors cohort_sizes in the gold gate. The fixed cohort holds the same counties every year, so
-- it has one size (D-108). An empty cohort fails too.
SELECT COUNT(DISTINCT counties_reporting) AS cohort_sizes
FROM {{ ref('fct_year_totals') }}
WHERE county_set = 'fixed_cohort'
HAVING COUNT(DISTINCT counties_reporting) <> 1
