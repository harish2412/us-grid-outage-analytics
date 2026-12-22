# Data dictionary

These are the tables that the analysis queries and Power BI read, and the gold tables behind
them. The marts in `workspace.outages_marts` come first, then the gold tables in
`workspace.outages`. Every time is UTC. Column types are the Databricks types of the built tables.
`scripts/data_dictionary.py` writes this file from the dbt docs, so the text matches the yml files
in `dbt/` and the comments in Unity Catalog (D-168).

## Marts

dbt builds these as a star schema, facts first and then dimensions. Two are not built by a dbt model. `fct_restoration_predictions` comes from `scripts/forecast_restoration.py` (D-138) and `unverified_events` is a seed (D-141).

### fct_county_year

One row per county and year it reports, from gold_county_reliability. Customer-hours per 1,000 customers come from the outage events (D-072).

| Column | Type | Description |
|---|---|---|
| year | integer | Year. |
| fips_code | string | County. |
| state_abbr | string | State of the county. |
| customers | bigint | The county's denominator, the same every year (D-021). Empty when it has none. |
| events | bigint | Outage events that started in the county that year. |
| customer_hours_lost | double | Customer-hours lost in those events, capped (D-024). |
| customer_hours_per_1000 | double | Customer-hours lost per 1,000 customers. Empty without a denominator. |
| ranking_eligible | boolean | True when the county can be ranked that year. It needs at least 1,000 customers, must not be a Puerto Rico region and must not be a Connecticut row of 2025 (D-023, D-105). |
| rank_in_year | integer | Rank among eligible counties that year by customer-hours per 1,000. Rank 1 lost the most. |
| geography_change | string | superseded for Connecticut's old counties in 2025 and replacement for its planning regions. Empty otherwise (D-105). |
| in_fixed_cohort | boolean | True when the county is in the fixed cohort of comparable counties (D-108). |

### fct_event_storm

One row per outage event with the NOAA storm that best explains it, from gold_event_storm_match. A storm matches from its begin time to one hour after its end in the same county, and the most severe type wins (D-068 to D-071).

| Column | Type | Description |
|---|---|---|
| event_id | string | The outage event. One row per event. |
| fips_code | string | County of the event. |
| state_abbr | string | State of the event. |
| year | integer | UTC year of the event start. |
| event_start_date | date | UTC day of the event start. |
| storm_event_type | string | NOAA type of the winning storm, or unmatched. |
| is_matched | boolean | True when a storm explains the event. |
| storm_event_id | bigint | NOAA event id of the winning storm. Empty when unmatched. |
| storm_episode_id | bigint | NOAA episode id of the winning storm. Empty when unmatched. |
| storm_begin_utc | timestamp | Storm begin time in UTC, converted from NOAA's local time (D-061). |
| storm_end_utc | timestamp | Storm end time in UTC. |
| overlap_hours | double | Hours the storm window overlaps the event. |
| candidate_storms | bigint | How many storms matched the event before the severity order picked one. |
| match_approximate | boolean | True when the storm's county had to be estimated, like a 2025 storm on an old Connecticut county that reaches the planning regions it overlaps (D-062, D-105). |

### fct_oe417_incident

One row per DOE-417 incident and state it names, from silver_oe417. Utilities file these reports themselves. customers_affected and demand_loss_mw belong to the whole incident and repeat on each of its state rows, so never add them across the rows of one incident (D-064).

| Column | Type | Description |
|---|---|---|
| incident_id | string | Incident number from the DOE-417 summary, like 2025-0013. |
| state_abbr | string | A state the incident names. Empty when the area names no state and no single-state utility (D-080, D-083). |
| year | integer | Year of the DOE-417 summary the incident comes from. |
| start_date | date | UTC day the incident started. Empty when the summary gives no start. |
| start_utc | timestamp | Start time in UTC, converted from local time in an assumed zone (D-064). |
| restore_utc | timestamp | Restore time in UTC. Empty when the summary gives none or it came before the start (D-109). |
| restore_known | boolean | True when the restore time is known. |
| times_approximate | boolean | True when the incident names states in more than one time zone, so its UTC times may be off by an hour or more. |
| assumed_time_zone | string | Time zone the local times were read in. |
| state_count | bigint | How many states the incident names. |
| area_affected | string | Area as the utility wrote it. |
| nerc_region | string | NERC region as the utility wrote it. |
| alert_criteria | string | The reporting criteria the utility ticked. |
| event_type | string | Event type as the utility wrote it. |
| cause_category | string | One cause per incident, from the crosswalk in data/reference/oe417_event_types.csv (D-065). |
| is_weather | boolean | True when the cause is weather or a natural disaster. |
| is_major | boolean | True when the utility filed under the criterion of losing service to more than 50,000 customers (D-075). |
| demand_loss_mw | double | Demand lost in megawatts, for the whole incident. |
| customers_affected | bigint | Customers affected, for the whole incident, as the utility reported it. |

### fct_outage_events

One row per county outage event from gold_outage_events. An event runs from its first qualifying reading to its last, and short gaps inside it do not split it (D-039 to D-041). The flags stay on every row, so a dashboard can footnote or filter them.

| Column | Type | Description |
|---|---|---|
| event_id | string | County FIPS code, a dash and the start time in UTC as year, month, day, hour and minute (D-042). |
| fips_code | string | County of the event. |
| state_abbr | string | State of the event. |
| year | integer | UTC year of the event start. An event that crosses New Year counts in the year it started (D-107). |
| event_start_date | date | UTC day of the event start. |
| event_end_date | date | UTC day of the event end. |
| event_start | timestamp | Slot of the first qualifying reading, in UTC. |
| event_end | timestamp | Slot of the last qualifying reading plus 15 minutes, in UTC. The end is exclusive (D-041). |
| duration_hours | double | Hours from event_start to event_end. Bridged gaps inside the event add time. |
| peak_customers_out | integer | Highest qualifying reading in the event, before the cap. |
| customer_hours_lost | double | Customer-hours lost. Each qualifying reading counts 15 minutes, capped at the county's customer count (D-024, D-041). Gaps, dropouts and empty slots inside the event add none. |
| customer_hours_lost_raw | double | Customer-hours lost before the cap. |
| county_customers | bigint | The county's denominator (D-021). Empty when it has none. |
| peak_out_per_1000 | double | Peak customers out per 1,000 customers. Empty without a denominator. |
| customer_hours_per_1000 | double | Customer-hours lost per 1,000 customers. Empty without a denominator. |
| event_threshold | integer | Customers out a reading needs to qualify, the larger of 100 and 0.20% of the county's customers rounded up (D-039). |
| ranking_eligible | boolean | True when the county has at least 1,000 customers and is not a Puerto Rico region (D-042). |
| spans_feed_gap | boolean | True when a nationwide feed gap or a short county gap sits inside the event (D-025, D-038). |
| spans_dropout | boolean | True when a feed dropout sits inside the event and was skipped (D-026, D-078). |
| implausible_readings | boolean | True when the event holds a reading above twice the customer count, left out of its figures (D-028). |
| flat_reading_hours | double | Longest run of identical readings in the event, in hours (D-044). |
| possible_frozen_feed | boolean | True when flat_reading_hours is above 24, the frozen feed limit in config (D-044). These events stay in the data. Duration analyses leave them out or footnote them. |
| empty_hours | double | Hours of empty 2025 slots inside the event, which add no customer-hours (D-103, D-104). |
| peak_at | timestamp | First slot at the event's peak, in UTC (D-131). |
| restored_at | timestamp | First slot after the peak where 90% of the peak is back, by a valid reading at or below a tenth of the peak or, once the event has ended, a collected slot with no reading. Empty when that never happens before t90_search_end (D-131). |
| t90_hours | double | Hours from peak_at to restored_at. Unlike duration_hours it leaves out the long tail, the hours when the last few customers above the county threshold wait for crews (D-131). |
| t90_reached | boolean | True when restored_at falls before t90_search_end. |
| t90_search_end | timestamp | The start of the county's next event or the end of the data, where the search for restored_at stops. |
| is_unverified | boolean | True when the event is listed in the unverified_events seed. Its numbers stay in every total, and dashboards mark it (D-141). |
| unverified_reason | string | Why the event is unverified, from the seed. Empty for every other event. |

### fct_restoration_features

One row per outage event with the restoration forecast features, each as it stood at the prediction moment, two hours after the event started (D-133, D-134). Only data stamped before that moment is read, and tests/test_forecast_features.py proves it. The forecast uses the events that last longer than two hours, but every event has a row, so the rows never depend on how an event turned out.

| Column | Type | Description |
|---|---|---|
| event_id | string | The outage event. |
| fips_code | string | County of the event. |
| state_abbr | string | State of the event. |
| year | integer | UTC year of the event start, which sets its split (D-136). |
| event_start | timestamp | Slot of the first qualifying reading, in UTC. |
| prediction_at | timestamp | The prediction moment, two hours after event_start. Readings stamped at or after it are not used. |
| census_region | string | Census region of the county, or Territory. |
| geography_type | string | county, pr_region or ct_planning_region. |
| county_customers | bigint | The county's one denominator (D-021). It is fixed across years, so it is known at any moment. |
| event_threshold | integer | The county's event threshold (D-039). |
| prediction_month | integer | UTC month of the prediction moment. |
| prediction_hour_utc | integer | UTC hour of the prediction moment. With the state the model can place the local time. |
| readings_so_far | bigint | Slots before the moment with a usable reading, 1 to 8. |
| slots_above_threshold | bigint | Of those, the slots at or above the county threshold. |
| out_at_start | integer | Customers out in the first slot of the event. |
| out_hour_before | integer | Customers out one hour before the last usable slot, empty when that slot has no reading. |
| out_last_slot | integer | Customers out in the last usable slot, 15 minutes before the moment. Empty when that slot has no reading. |
| peak_so_far | integer | Most customers out in any usable slot so far. |
| peak_share_so_far | double | peak_so_far as a share of the county's customers, capped at 1. |
| last_share_of_peak | double | out_last_slot as a share of peak_so_far. Below 0.1 means 90% of the peak so far is already back. |
| hours_since_peak | decimal(17,6) | Hours from the first slot at peak_so_far to the last usable slot. |
| customer_hours_so_far | decimal(27,6) | Customer-hours lost so far, capped at the county's customers like customer_hours_lost. |
| other_counties_out | bigint | Other counties of the state at or above their own threshold in the last usable slot. |
| storm_type_so_far | string | The most severe matched storm type that began before the moment in the county, or none. NOAA publishes its records months later, so this stands in for the warnings a utility would have at the time (D-134). |
| storms_so_far | bigint | Storms of the match list that began before the moment in the county. |
| past_events | bigint | Earlier events in the same county since the data starts in 2022. |
| past_long_events | bigint | Of those, the events that lasted longer than two hours. |
| past_mean_log_remaining_hours | double | Mean natural log of the remaining hours at two hours of the county's earlier long events. Empty without one. |
| past_mean_log_t90_hours | double | Mean natural log of T90 of the county's earlier events that reached it. Empty without one. |
| hours_since_last_event | decimal(27,6) | Hours from the end of the county's previous event to this event's start. Empty for its first event. |

### fct_restoration_predictions

Restoration forecasts for the test year, one row per event and model, with p10, p50, p90 and the actual hours (D-138). Written by scripts/forecast_restoration.py --final.

| Column | Type | Description |
|---|---|---|
| event_id | string | The outage event. |
| fips_code | string | County of the event. |
| state_abbr | string | State of the event. |
| year | bigint | UTC year of the event start, the test year (D-136). |
| event_start | timestamp | Slot of the first qualifying reading, in UTC. |
| prediction_at | timestamp | The prediction moment, two hours after event_start (D-133). |
| model | string | baseline, ridge, random_forest, lightgbm or xgboost_aft (D-137). |
| is_suspect | boolean | True when the event has a possible frozen feed or an empty slot. The headline results leave these events out (D-136). |
| storm_type_so_far | string | The most severe matched storm type that began before the moment in the county, or none. It also picks the event's conformal shifts (D-134, D-140). |
| census_region | string | Census region of the county, or Territory. |
| peak_so_far | double | Most customers out in any usable slot so far. |
| size_band | string | Band of peak_so_far from config, used to slice the results. |
| actual_remaining_hours | double | Hours from the prediction moment to the event end. A lower bound when remaining_observed is false. |
| remaining_observed | boolean | False when the end of the data cut the event off. |
| t90_in_scope | boolean | False when T90 came at or before the prediction moment. The T90 columns are then empty (D-133). |
| actual_hours_to_t90 | double | Hours from the prediction moment to restored_at. When T90 never came it runs to the end of the search, a lower bound. Empty when T90 is out of scope. |
| t90_observed | boolean | True when T90 came after the prediction moment and before the end of the search. |
| remaining_p10 | double | Calibrated 10th percentile of the remaining hours, with the shifts of the event's storm type (D-140). |
| remaining_p50 | double | Median forecast of the remaining hours. |
| remaining_p90 | double | Calibrated 90th percentile of the remaining hours, with the shifts of the event's storm type (D-140). |
| remaining_p10_raw | double | remaining_p10 before the conformal shift. |
| remaining_p90_raw | double | remaining_p90 before the conformal shift. |
| remaining_p10_single_shift | double | remaining_p10 with one shift for every event, as before D-140. |
| remaining_p90_single_shift | double | remaining_p90 with one shift for every event, as before D-140. |
| t90_p10 | double | Calibrated 10th percentile of the hours to T90, with the shifts of the event's storm type (D-140). |
| t90_p50 | double | Median forecast of the hours to T90. |
| t90_p90 | double | Calibrated 90th percentile of the hours to T90, with the shifts of the event's storm type (D-140). |
| t90_p10_raw | double | t90_p10 before the conformal shift. |
| t90_p90_raw | double | t90_p90 before the conformal shift. |
| t90_p10_single_shift | double | t90_p10 with one shift for every event, as before D-140. |
| t90_p90_single_shift | double | t90_p90 with one shift for every event, as before D-140. |

### fct_state_year

One row per state and year, from gold_state_reliability. Use it for state figures instead of adding up counties. Puerto Rico is capped at the island total (D-073) and Connecticut's 2025 customers count once (D-105).

| Column | Type | Description |
|---|---|---|
| year | integer | Year. |
| state_abbr | string | State. |
| counties_reporting | bigint | Counties of the state that report that year. |
| counties_with_denominator | bigint | Of those, the counties with a denominator. Only they count in the state figures. |
| customers | bigint | Customers of the counties with a denominator, or the island total for Puerto Rico. |
| events | bigint | Outage events in those counties that year. |
| customer_hours_lost | double | Customer-hours lost in those events, capped. |
| customer_hours_per_1000 | double | Customer-hours lost per 1,000 customers. |
| rank_in_year | integer | Rank among states that year by customer-hours per 1,000. Rank 1 lost the most. |

### fct_utility_reliability

One row per utility, state and year from EIA-861, from gold_utility_reliability. SAIDI and SAIFI are ranked within the same size band and reporting standard (D-063, D-074). EAGLE-I is county-level, so utility comparisons come only from here.

| Column | Type | Description |
|---|---|---|
| year | integer | Year of the EIA-861 file. |
| utility_number | integer | EIA utility number. |
| state_abbr | string | State the row reports for. |
| reporting_standard | string | IEEE or Other. Ranks compare only rows with the same standard. |
| customers | bigint | Customers the utility reports for the state. |
| size_band | string | Size band by customers, from config (D-063). Empty when the utility reports no customers. |
| size_band_rank | integer | Order of the size band, 1 for the smallest. |
| saidi_with_med | double | Minutes without power per customer in the year, major event days included. |
| saifi_with_med | double | Interruptions per customer in the year, major event days included. |
| saidi_without_med | double | Minutes without power per customer in the year, major event days left out. |
| saifi_without_med | double | Interruptions per customer in the year, major event days left out. |
| saidi_with_med_rank | integer | Rank by saidi_with_med within year, band and standard. Rank 1 has the highest value, the least reliable in its group. |
| saifi_with_med_rank | integer | Rank by saifi_with_med within year, band and standard. Rank 1 has the highest value, the least reliable in its group. |
| saidi_without_med_rank | integer | Rank by saidi_without_med within year, band and standard. Rank 1 has the highest value, the least reliable in its group. |
| saifi_without_med_rank | integer | Rank by saifi_without_med within year, band and standard. Rank 1 has the highest value, the least reliable in its group. |

### fct_year_totals

Two rows per year from gold_year_totals. all_counties covers every county outside Puerto Rico that reports. fixed_cohort covers only the counties that report in every year, so a change in its total is a change in outages and not in coverage (D-108).

| Column | Type | Description |
|---|---|---|
| year | integer | Year. |
| county_set | string | all_counties or fixed_cohort. |
| counties_reporting | bigint | Counties in the set that report that year. |
| counties_with_denominator | bigint | Of those, the counties with a denominator. |
| customers | bigint | Customers of the counties with a denominator. |
| events | bigint | Outage events in the set that year. |
| customer_hours_lost | double | Customer-hours lost in the counties with a denominator, capped. |
| customer_hours_per_1000 | double | Customer-hours lost per 1,000 customers. |

### dim_county

One row per county code that reports outages in any year. That covers counties, the Puerto Rico LUMA regions and Connecticut's planning regions. The Puerto Rico island total under 72000 is a state denominator, not a county, so it stays out (D-033).

| Column | Type | Description |
|---|---|---|
| fips_code | string | Five-digit county FIPS code as text. Every join in the project uses it. |
| county | string | County name as EAGLE-I spells it in the latest year the county reports. |
| state_abbr | string | Two-letter state code. |
| state | string | State name. |
| census_region | string | Census region, or Territory for Puerto Rico and the US Virgin Islands (D-029). |
| census_division | string | Census division, or Territory for Puerto Rico and the US Virgin Islands. |
| fema_region | integer | FEMA region number from 1 to 10. Puerto Rico and the US Virgin Islands are in Region 2. |
| pr_region | string | LUMA region for Puerto Rico rows. Empty everywhere else. |
| geography_type | string | county for a county or county equivalent, pr_region for a Puerto Rico LUMA region and ct_planning_region for one of Connecticut's nine planning regions (D-105). |
| ct_linked_fips | string | For an old Connecticut county, the planning regions it overlaps. For a planning region, the old counties it overlaps. Codes are sorted and separated by commas. Empty outside Connecticut. |
| customers | bigint | The county's one denominator for every year, in customers (D-021). Empty when the county has none (D-022). |
| denominator_source | string | Which rule chose the denominator (D-021, D-058, D-105, D-106). |
| has_denominator | boolean | True when the county has a denominator. Per-1,000 figures need one. |
| ranking_eligible | boolean | True when the county has at least 1,000 customers and is not a Puerto Rico region (D-023, D-042). The county year fact also leaves out Connecticut's rows of 2025. |
| in_fixed_cohort | boolean | True when the county reports in every study year and is comparable across them (D-108). |
| first_year | integer | First year the county reports. |
| last_year | integer | Last year the county reports. |
| svi_edition | integer | Edition year of the CDC/ATSDR Social Vulnerability Index the SVI columns come from (D-121). |
| svi_percentile | double | Overall SVI percentile rank among US counties, from 0 for the least vulnerable to 1 for the most (RPL_THEMES). Empty for Puerto Rico regions and Connecticut's old counties, which the edition does not cover. |
| svi_quartile | integer | National quartile of svi_percentile, from 1 for the least vulnerable to 4 for the most. |

### dim_date

One row per UTC day, in whole calendar years from the first event start to the last event end. Event dates in the facts are UTC days too.

| Column | Type | Description |
|---|---|---|
| date_day | date | The day. |
| year | integer | Calendar year. |
| quarter | integer | Quarter from 1 to 4. |
| month | integer | Month from 1 to 12. |
| month_name | string | Month name, like January. |
| day_of_month | integer | Day of the month from 1 to 31. |
| iso_day_of_week | integer | Day of the week from 1 for Monday to 7 for Sunday. |
| day_name | string | Day name, like Monday. |
| is_weekend | boolean | True on Saturday and Sunday. |

### dim_event_type

The NOAA storm types that explain at least one outage event, in their severity order, plus unmatched for events no storm explains (D-068 to D-070).

| Column | Type | Description |
|---|---|---|
| storm_event_type | string | NOAA event type, like Thunderstorm Wind, or unmatched. |
| severity_rank | integer | Place in the severity order in config. 1 is the most severe and wins when several storms match one event. Empty for unmatched. |
| is_storm | boolean | False only for unmatched. |

### dim_state

The 50 states, DC, Puerto Rico and the US Virgin Islands, with their census and FEMA regions.

| Column | Type | Description |
|---|---|---|
| state_abbr | string | Two-letter state code. |
| state_fips | string | Two-digit state FIPS code as text, the first two digits of each county code. |
| state | string | State name. |
| census_region | string | Census region, or Territory for Puerto Rico and the US Virgin Islands (D-029). |
| census_division | string | Census division, or Territory for Puerto Rico and the US Virgin Islands. |
| fema_region | integer | FEMA region number from 1 to 10. |

### dim_utility

One row per EIA utility number that reports reliability in any year (D-063).

| Column | Type | Description |
|---|---|---|
| utility_number | integer | EIA utility number. |
| utility_name | string | Utility name in the latest year it reports. |
| ownership | string | EIA ownership type, like Cooperative or Investor Owned. |
| states_reported | integer | How many states the utility reports reliability for, over all years. |
| first_year | integer | First year the utility reports. |
| last_year | integer | Last year the utility reports. |

### unverified_events

Events whose readings I do not trust but keep in the data, with the reason. A dashboard marks them instead of hiding them (D-141).

| Column | Type | Description |
|---|---|---|
| event_id | string | The event, as in fct_outage_events. |
| unverified_reason | string | Why the event's numbers cannot be trusted, in a few plain sentences. |
| decision | string | The decisions in docs/decisions.md that explain it. |

## Gold tables

The pipeline SQL in `sql/databricks/` builds these. dbt reads them as sources.

### gold_collection_runs

Every 15-minute slot (UTC) with nationwide feed gaps marked. run_index numbers the collected slots (D-038).

| Column | Type | Description |
|---|---|---|
| slot_time | timestamp | Start of the 15-minute slot, in UTC. |
| year | integer | UTC year of the slot. |
| slot_number | integer | Order of the slot from the first slot of the data, feed gaps included. |
| counties_reporting | bigint | Counties with a reading in the slot. 0 in a feed gap. |
| is_feed_gap | boolean | True when no county reports in the slot. A nationwide gap like this never splits an event (D-038). |
| run_index | bigint | Order of the slot among the collected slots only, so feed gaps do not count. Empty in a feed gap (D-038). |

### gold_county_reliability

Customer-hours lost per 1,000 customers per county and year, from the outage events (D-072). rank_in_year covers ranking_eligible counties only, and rank 1 lost the most. geography_change marks the Connecticut rows of the switch year (D-105). in_fixed_cohort marks the counties that report in every year (D-108).

| Column | Type | Description |
|---|---|---|
| year | integer | Year. |
| fips_code | string | County. |
| county | string | County name as EAGLE-I spells it. |
| state | string | State name. |
| state_abbr | string | State of the county. |
| census_region | string | Census region, or Territory for Puerto Rico and the US Virgin Islands (D-029). |
| fema_region | integer | FEMA region number from 1 to 10. Puerto Rico and the US Virgin Islands are in Region 2. |
| pr_region | string | LUMA region for Puerto Rico rows. Empty everywhere else. |
| customers | bigint | The county's denominator, the same every year (D-021). Empty when it has none. |
| denominator_source | string | Which rule chose the denominator (D-021, D-058, D-105, D-106). |
| geography_change | string | superseded for Connecticut's old counties in 2025 and replacement for its planning regions. Empty otherwise (D-105). |
| events | bigint | Outage events that started in the county that year. |
| customer_hours_lost | double | Customer-hours lost in those events, capped (D-024). |
| customer_hours_per_1000 | double | Customer-hours lost per 1,000 customers. Empty without a denominator. |
| ranking_eligible | boolean | True when the county can be ranked that year. It needs at least 1,000 customers, must not be a Puerto Rico region and must not be a Connecticut row of 2025 (D-023, D-105). |
| in_fixed_cohort | boolean | True when the county is in the fixed cohort of comparable counties (D-108). |
| rank_in_year | integer | Rank among eligible counties that year by customer-hours per 1,000. Rank 1 lost the most. |

### gold_event_restoration

T90 per outage event (D-131). peak_at is the first slot at the peak, restored_at the first later slot where the share in t90_restored_share is back, by a low valid reading or, after the event, a collected slot with no row. search_end is the next event in the county or the end of the data, and t90_reached is false when nothing qualified before it.

| Column | Type | Description |
|---|---|---|
| event_id | string | The outage event. One row per event. |
| fips_code | string | County of the event. |
| year | integer | UTC year of the event start. |
| peak_at | timestamp | First slot at the event's peak, in UTC (D-131). |
| restored_at | timestamp | First slot after the peak where 90% of the peak is back, by a valid reading at or below a tenth of the peak or, once the event has ended, a collected slot with no reading. Empty when that never happens before search_end (D-131). |
| t90_hours | double | Hours from peak_at to restored_at. Unlike duration_hours it leaves out the long tail, the hours when the last few customers above the county threshold wait for crews (D-131). |
| t90_reached | boolean | True when restored_at falls before search_end. |
| restored_by | string | low_reading when a valid reading showed the restore, no_reading when a collected slot with no row after the event did. Empty when T90 was not reached. |
| search_end | timestamp | The start of the county's next event or the end of the data, where the search for restored_at stops. |

### gold_event_storm_match

One row per outage event with the NOAA storm that best explains it, or unmatched (D-068 to D-071). overlap_hours is the overlap of the event with the storm window, which runs from begin to end plus the lag.

| Column | Type | Description |
|---|---|---|
| event_id | string | The outage event. One row per event. |
| fips_code | string | County of the event. |
| state_abbr | string | State of the event. |
| year | integer | UTC year of the event start. |
| storm_event_type | string | NOAA type of the winning storm, or unmatched. |
| severity_rank | integer | Place of the storm type in the severity order in config. 1 is the most severe and wins when several storms match one event. Empty for unmatched. |
| storm_event_id | bigint | NOAA event id of the winning storm. Empty when unmatched. |
| storm_episode_id | bigint | NOAA episode id of the winning storm. Empty when unmatched. |
| storm_begin_utc | timestamp | Storm begin time in UTC, converted from NOAA's local time (D-061). |
| storm_end_utc | timestamp | Storm end time in UTC. |
| overlap_hours | double | Hours the storm window overlaps the event. |
| candidate_storms | bigint | How many storms matched the event before the severity order picked one. |
| match_approximate | boolean | True when the storm's county had to be estimated, like a 2025 storm on an old Connecticut county that reaches the planning regions it overlaps (D-062, D-105). |

### gold_event_thresholds

Event threshold per county, the larger of the floor and the share times the customers, rounded up (D-039).

| Column | Type | Description |
|---|---|---|
| fips_code | string | County. |
| customers | bigint | The county's denominator (D-021). Empty when it has none. |
| has_denominator | boolean | True when the county has a denominator. Per-1,000 figures need one. |
| threshold_share | double | Share of the county's customers a reading needs to qualify, from config (D-039). |
| event_threshold | integer | Customers out a reading needs to qualify, the larger of 100 and 0.20% of the county's customers rounded up (D-039). |

### gold_oe417_check

OE-417 major incidents and large EAGLE-I days by state and UTC day, with how the two sources agree (D-075). OE-417 customers are per incident, so a multi-state incident repeats its count in each state.

| Column | Type | Description |
|---|---|---|
| state_abbr | string | State. |
| outage_date | date | UTC day. |
| year | integer | UTC year of the day. |
| oe417_incidents | bigint | OE-417 major incidents that started in the state that day. Empty when there is none. |
| oe417_first_incident | string | Lowest incident number among them. |
| oe417_max_customers | bigint | Most customers any of them reports. The count belongs to the whole incident and repeats in each state it names. |
| oe417_states_named | bigint | Most states any of them names. |
| eaglei_events | bigint | Outage events that started in the state that day. Empty when there is none. |
| eaglei_customers | bigint | Sum of the event peaks that day, one per county and capped at its denominator. Puerto Rico is capped at the island total. |
| eaglei_top_event_id | string | The event with the largest capped peak that day. |
| is_oe417_major | boolean | True when an OE-417 major incident started in the state that day. |
| is_eaglei_large | boolean | True when eaglei_customers reaches the large day size in config. |
| confirmed_by_eaglei | boolean | On an OE-417 day, true when a large EAGLE-I day falls within the tolerance in config. Empty on other days. |
| reported_in_oe417 | boolean | On a large EAGLE-I day, true when an OE-417 major incident falls within the tolerance. Empty on other days. |
| agreement | string | both, oe417_only or eaglei_only. |

### gold_outage_events

County outage events (D-040 to D-044, D-104). Times are UTC, event_end is exclusive. Customer-hours count valid qualifying readings only, capped at the county denominator. empty_hours counts the bridged empty slots inside the event, which add no customer-hours.

| Column | Type | Description |
|---|---|---|
| event_id | string | County FIPS code, a dash and the start time in UTC as year, month, day, hour and minute (D-042). |
| fips_code | string | County of the event. |
| county | string | County name as EAGLE-I spells it. |
| state | string | State name. |
| state_abbr | string | State of the event. |
| census_region | string | Census region, or Territory for Puerto Rico and the US Virgin Islands (D-029). |
| fema_region | integer | FEMA region number from 1 to 10. Puerto Rico and the US Virgin Islands are in Region 2. |
| pr_region | string | LUMA region for Puerto Rico rows. Empty everywhere else. |
| year | integer | UTC year of the event start. An event that crosses New Year counts in the year it started (D-107). |
| event_start | timestamp | Slot of the first qualifying reading, in UTC. |
| event_end | timestamp | Slot of the last qualifying reading plus 15 minutes, in UTC. The end is exclusive (D-041). |
| duration_hours | double | Hours from event_start to event_end. Bridged gaps inside the event add time. |
| peak_customers_out | integer | Highest qualifying reading in the event, before the cap. |
| customer_hours_lost | double | Customer-hours lost. Each qualifying reading counts 15 minutes, capped at the county's customer count (D-024, D-041). Gaps, dropouts and empty slots inside the event add none. |
| customer_hours_lost_raw | double | Customer-hours lost before the cap. |
| county_customers | bigint | The county's denominator (D-021). Empty when it has none. |
| peak_out_per_1000 | double | Peak customers out per 1,000 customers. Empty without a denominator. |
| customer_hours_per_1000 | double | Customer-hours lost per 1,000 customers. Empty without a denominator. |
| ranking_eligible | boolean | True when the county has at least 1,000 customers and is not a Puerto Rico region (D-042). |
| spans_feed_gap | boolean | True when a nationwide feed gap or a short county gap sits inside the event (D-025, D-038). |
| spans_dropout | boolean | True when a feed dropout sits inside the event and was skipped (D-026, D-078). |
| implausible_readings | boolean | True when the event holds a reading above twice the customer count, left out of its figures (D-028). |
| flat_reading_hours | double | Longest run of identical readings in the event, in hours (D-044). |
| empty_hours | double | Hours of empty 2025 slots inside the event, which add no customer-hours (D-103, D-104). |
| event_threshold | integer | Customers out a reading needs to qualify, the larger of 100 and 0.20% of the county's customers rounded up (D-039). |

### gold_quality_results

Quality check results, one row per check, table and year in each run (D-076, D-085). passed is NULL for counts that only feed footnotes. Filter on the latest run_started_at for the current state.

| Column | Type | Description |
|---|---|---|
| run_started_at | timestamp | When the run started, in UTC. Every check of one run shares it (D-098). |
| layer | string | bronze, silver or gold, the quality gate that ran the check. |
| check_type | string | Kind of check, like row_count, not_null, unique_key, valid_range, integrity, event_coverage or footnote. |
| check_name | string | Name of the check. |
| table_name | string | Table the check reads. |
| year | integer | Year the check covers. Empty when it covers every year. |
| value | bigint | What the check counted. |
| min_value | bigint | Lowest value that passes. Empty when there is no lower limit. |
| max_value | bigint | Highest value that passes. Empty when there is no upper limit. |
| passed | boolean | True when value lies within the limits. Empty for counts that only feed footnotes (D-076). |
| description | string | What the check looks for. |

### gold_state_reliability

Customer-hours lost per 1,000 customers per state and year (D-073). Puerto Rico is capped at the island total, not per region. Rank 1 lost the most.

| Column | Type | Description |
|---|---|---|
| year | integer | Year. |
| state_abbr | string | State. |
| state | string | State name. |
| census_region | string | Census region, or Territory for Puerto Rico and the US Virgin Islands (D-029). |
| fema_region | integer | FEMA region number from 1 to 10. Puerto Rico and the US Virgin Islands are in Region 2. |
| counties_reporting | bigint | Counties of the state that report that year. |
| counties_with_denominator | bigint | Of those, the counties with a denominator. Only they count in the state figures. |
| events | bigint | Outage events in those counties that year. |
| customers | bigint | Customers of the counties with a denominator, or the island total for Puerto Rico. |
| customer_hours_lost | double | Customer-hours lost in those events, capped. |
| customer_hours_per_1000 | double | Customer-hours lost per 1,000 customers. |
| rank_in_year | integer | Rank among states that year by customer-hours per 1,000. Rank 1 lost the most. |

### gold_utility_reliability

EIA-861 SAIDI and SAIFI per utility, state and year, ranked within year, reporting standard and size band (D-074). Rank 1 is the highest value, the least reliable utility.

| Column | Type | Description |
|---|---|---|
| year | integer | Year of the EIA-861 file. |
| utility_number | integer | EIA utility number. |
| utility_name | string | Utility name as EIA-861 gives it that year. |
| state_abbr | string | State the row reports for. |
| ownership | string | EIA ownership type, like Cooperative or Investor Owned. |
| reporting_standard | string | IEEE or Other. Ranks compare only rows with the same standard. |
| customers | bigint | Customers the utility reports for the state. |
| size_band | string | Size band by customers, from config (D-063). Empty when the utility reports no customers. |
| size_band_rank | integer | Order of the size band, 1 for the smallest. |
| saidi_with_med | double | Minutes without power per customer in the year, major event days included. |
| saifi_with_med | double | Interruptions per customer in the year, major event days included. |
| saidi_without_med | double | Minutes without power per customer in the year, major event days left out. |
| saifi_without_med | double | Interruptions per customer in the year, major event days left out. |
| saidi_with_med_rank | integer | Rank by saidi_with_med within year, band and standard. Rank 1 has the highest value, the least reliable in its group. |
| saifi_with_med_rank | integer | Rank by saifi_with_med within year, band and standard. Rank 1 has the highest value, the least reliable in its group. |
| saidi_without_med_rank | integer | Rank by saidi_without_med within year, band and standard. Rank 1 has the highest value, the least reliable in its group. |
| saifi_without_med_rank | integer | Rank by saifi_without_med within year, band and standard. Rank 1 has the highest value, the least reliable in its group. |

### gold_year_totals

Outage totals per year over every reporting county and over the fixed cohort of counties that report in every year (D-108). Compare years on the county_set fixed_cohort rows, so coverage growth is not read as outage growth.

| Column | Type | Description |
|---|---|---|
| year | integer | Year. |
| county_set | string | all_counties or fixed_cohort. |
| counties_reporting | bigint | Counties in the set that report that year. |
| counties_with_denominator | bigint | Of those, the counties with a denominator. |
| customers | bigint | Customers of the counties with a denominator. |
| events | bigint | Outage events in the set that year. |
| customer_hours_lost | double | Customer-hours lost in the counties with a denominator, capped. |
| customer_hours_per_1000 | double | Customer-hours lost per 1,000 customers. |
