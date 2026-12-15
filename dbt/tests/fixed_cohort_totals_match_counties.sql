-- The fixed cohort row of each year must add up from the cohort's county rows, so the two facts
-- tell the same story in a dashboard.
WITH counties AS (
    SELECT
        year,
        COUNT(*) AS counties_reporting,
        SUM(customers) AS customers,
        SUM(events) AS events,
        SUM(customer_hours_lost) AS customer_hours_lost
    FROM {{ ref('fct_county_year') }}
    WHERE in_fixed_cohort
    GROUP BY year
),

totals AS (
    SELECT year, counties_reporting, customers, events, customer_hours_lost
    FROM {{ ref('fct_year_totals') }}
    WHERE county_set = 'fixed_cohort'
)

SELECT
    COALESCE(t.year, c.year) AS year,
    t.counties_reporting AS totals_counties,
    c.counties_reporting AS county_rows,
    t.customer_hours_lost AS totals_customer_hours,
    c.customer_hours_lost AS county_customer_hours
FROM totals AS t
FULL OUTER JOIN counties AS c
    ON t.year = c.year
WHERE t.year IS NULL
   OR c.year IS NULL
   OR t.counties_reporting <> c.counties_reporting
   OR t.customers <> c.customers
   OR t.events <> c.events
   OR ABS(t.customer_hours_lost - c.customer_hours_lost) > 0.001
