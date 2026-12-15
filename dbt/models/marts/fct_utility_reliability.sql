SELECT
    year,
    utility_number,
    state_abbr,
    reporting_standard,
    customers,
    size_band,
    size_band_rank,
    saidi_with_med,
    saifi_with_med,
    saidi_without_med,
    saifi_without_med,
    saidi_with_med_rank,
    saifi_with_med_rank,
    saidi_without_med_rank,
    saifi_without_med_rank
FROM {{ source('outages', 'gold_utility_reliability') }}
