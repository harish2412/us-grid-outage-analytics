SELECT
    year,
    fips_code,
    state_abbr,
    CAST(customers AS BIGINT) AS customers,
    CAST(events AS BIGINT) AS events,
    customer_hours_lost,
    customer_hours_per_1000,
    ranking_eligible,
    rank_in_year,
    geography_change,
    in_fixed_cohort
FROM {{ source('outages', 'gold_county_reliability') }}
