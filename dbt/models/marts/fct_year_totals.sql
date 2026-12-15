SELECT
    year,
    county_set,
    CAST(counties_reporting AS BIGINT) AS counties_reporting,
    CAST(counties_with_denominator AS BIGINT) AS counties_with_denominator,
    CAST(customers AS BIGINT) AS customers,
    CAST(events AS BIGINT) AS events,
    customer_hours_lost,
    customer_hours_per_1000
FROM {{ source('outages', 'gold_year_totals') }}
