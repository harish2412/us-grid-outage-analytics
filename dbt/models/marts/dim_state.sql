SELECT
    state_abbr,
    state_fips,
    state,
    census_region,
    census_division,
    CAST(fema_region AS INT) AS fema_region
FROM {{ source('outages', 'bronze_state_regions') }}
