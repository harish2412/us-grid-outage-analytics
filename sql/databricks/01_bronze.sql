-- Bronze layer: raw files loaded as-is, every source column as STRING,
-- plus source_file and loaded_at for lineage.
--
-- Files are uploaded to the volume with the same layout as data/raw/ and data/reference/:
--   /Volumes/workspace/outages/raw/eaglei_parquet/<year>/eaglei_outages_<year>.parquet
--   /Volumes/workspace/outages/raw/eaglei/metadata/MCC.csv
--   /Volumes/workspace/outages/raw/reference/state_regions.csv
-- The yearly Parquet files are text-only copies of the raw CSVs with the original column
-- names (D-045). The schema and volume come from 00_setup.sql (D-047).
--
-- Each read_files call names its schema explicitly. With header => true the header line is
-- skipped and the names below are applied by position, so the BOM at the start of MCC.csv
-- cannot leak into a column name (D-019). The column names match each file's own header.
-- Each schema is one string literal, so those lines stay long (D-093).
-- noqa: disable=LT05
--
-- The storm, zone, reliability and disturbance sources follow the EAGLE-I tables (D-060).
-- NOAA and NWS files are read as published. The EIA-861 and OE-417 workbooks are read from
-- text-only Parquet copies made by scripts/convert_sources.py, because SQL cannot read Excel.

CREATE OR REPLACE TABLE workspace.outages.bronze_eaglei_2022 AS
SELECT
    fips_code,
    county,
    state,
    customers_out,
    run_start_time,
    _metadata.file_name AS source_file,
    CURRENT_TIMESTAMP() AS loaded_at
FROM READ_FILES(
    '/Volumes/workspace/outages/raw/eaglei_parquet/2022/eaglei_outages_2022.parquet',
    format => 'parquet',
    schema => 'fips_code STRING, county STRING, state STRING, customers_out STRING, run_start_time STRING'
);

-- 2023 names the customers-out column "sum" (D-018). Bronze keeps the original name.
CREATE OR REPLACE TABLE workspace.outages.bronze_eaglei_2023 AS
SELECT
    fips_code,
    county,
    state,
    sum,
    run_start_time,
    _metadata.file_name AS source_file,
    CURRENT_TIMESTAMP() AS loaded_at
FROM READ_FILES(
    '/Volumes/workspace/outages/raw/eaglei_parquet/2023/eaglei_outages_2023.parquet',
    format => 'parquet',
    schema => 'fips_code STRING, county STRING, state STRING, sum STRING, run_start_time STRING'
);

CREATE OR REPLACE TABLE workspace.outages.bronze_eaglei_2024 AS
SELECT
    fips_code,
    county,
    state,
    customers_out,
    run_start_time,
    total_customers,
    _metadata.file_name AS source_file,
    CURRENT_TIMESTAMP() AS loaded_at
FROM READ_FILES(
    '/Volumes/workspace/outages/raw/eaglei_parquet/2024/eaglei_outages_2024.parquet',
    format => 'parquet',
    schema => 'fips_code STRING, county STRING, state STRING, customers_out STRING, run_start_time STRING, total_customers STRING'
);

-- Kept exactly as published, including the short FIPS codes and the Grand Total row.
CREATE OR REPLACE TABLE workspace.outages.bronze_mcc AS
SELECT
    county_fips,
    customers,
    _metadata.file_name AS source_file,
    CURRENT_TIMESTAMP() AS loaded_at
FROM READ_FILES(
    '/Volumes/workspace/outages/raw/eaglei/metadata/MCC.csv',
    format => 'csv',
    header => true,
    schema => 'county_fips STRING, customers STRING'
);

CREATE OR REPLACE TABLE workspace.outages.bronze_state_regions AS
SELECT
    state_fips,
    state,
    state_abbr,
    census_region,
    census_division,
    fema_region,
    _metadata.file_name AS source_file,
    CURRENT_TIMESTAMP() AS loaded_at
FROM READ_FILES(
    '/Volumes/workspace/outages/raw/reference/state_regions.csv',
    format => 'csv',
    header => true,
    schema => 'state_fips STRING, state STRING, state_abbr STRING, census_region STRING, census_division STRING, fema_region STRING'
);

-- NOAA Storm Events details, all years. Column names are the file header in lower case.
CREATE OR REPLACE TABLE workspace.outages.bronze_noaa_storm_events AS
SELECT
    begin_yearmonth, begin_day, begin_time, end_yearmonth, end_day, end_time,
    episode_id, event_id, state, state_fips, year, month_name, event_type,
    cz_type, cz_fips, cz_name, wfo, begin_date_time, cz_timezone, end_date_time,
    injuries_direct, injuries_indirect, deaths_direct, deaths_indirect,
    damage_property, damage_crops, source, magnitude, magnitude_type, flood_cause,
    category, tor_f_scale, tor_length, tor_width, tor_other_wfo, tor_other_cz_state,
    tor_other_cz_fips, tor_other_cz_name, begin_range, begin_azimuth, begin_location,
    end_range, end_azimuth, end_location, begin_lat, begin_lon, end_lat, end_lon,
    episode_narrative, event_narrative, data_source,
    _metadata.file_name AS source_file,
    CURRENT_TIMESTAMP() AS loaded_at
FROM READ_FILES(
    '/Volumes/workspace/outages/raw/noaa_storms/*/StormEvents_details-*.csv.gz',
    format => 'csv',
    header => true,
    escape => '"',
    schema => 'begin_yearmonth STRING, begin_day STRING, begin_time STRING, end_yearmonth STRING, end_day STRING, end_time STRING, episode_id STRING, event_id STRING, state STRING, state_fips STRING, year STRING, month_name STRING, event_type STRING, cz_type STRING, cz_fips STRING, cz_name STRING, wfo STRING, begin_date_time STRING, cz_timezone STRING, end_date_time STRING, injuries_direct STRING, injuries_indirect STRING, deaths_direct STRING, deaths_indirect STRING, damage_property STRING, damage_crops STRING, source STRING, magnitude STRING, magnitude_type STRING, flood_cause STRING, category STRING, tor_f_scale STRING, tor_length STRING, tor_width STRING, tor_other_wfo STRING, tor_other_cz_state STRING, tor_other_cz_fips STRING, tor_other_cz_name STRING, begin_range STRING, begin_azimuth STRING, begin_location STRING, end_range STRING, end_azimuth STRING, end_location STRING, begin_lat STRING, begin_lon STRING, end_lat STRING, end_lon STRING, episode_narrative STRING, event_narrative STRING, data_source STRING'
);

-- NWS zone-county correlation files, every version. The files have no header and no quotes.
-- source_file names the version (bp08se21.dbx and so on).
CREATE OR REPLACE TABLE workspace.outages.bronze_nws_zone_counties AS
SELECT
    state, zone, cwa, name, state_zone, county, fips, time_zone, fe_area, lat, lon,
    _metadata.file_name AS source_file,
    CURRENT_TIMESTAMP() AS loaded_at
FROM READ_FILES(
    '/Volumes/workspace/outages/raw/nws_zones/*/*.dbx',
    format => 'csv',
    sep => '|',
    header => false,
    schema => 'state STRING, zone STRING, cwa STRING, name STRING, state_zone STRING, county STRING, fips STRING, time_zone STRING, fe_area STRING, lat STRING, lon STRING'
);

-- EIA-861 reliability, all years, States and Territories sheets. sheet and source_row point
-- back to the workbook row.
CREATE OR REPLACE TABLE workspace.outages.bronze_eia861_reliability AS
SELECT
    data_year, utility_number, utility_name, state, ownership,
    ieee_saidi_with_med, ieee_saifi_with_med, ieee_caidi_with_med,
    ieee_saidi_without_med, ieee_saifi_without_med, ieee_caidi_without_med,
    ieee_saidi_los_removed, ieee_saifi_los_removed, ieee_caidi_los_removed,
    ieee_customers, ieee_highest_voltage, ieee_recorded_automatically,
    other_saidi_with_med, other_saifi_with_med, other_caidi_with_med,
    other_saidi_without_med, other_saifi_without_med, other_caidi_without_med,
    other_customers, other_inactive_accounts, other_momentary_interruptions,
    other_highest_voltage, other_recorded_automatically,
    sheet, source_row,
    _metadata.file_name AS source_file,
    CURRENT_TIMESTAMP() AS loaded_at
FROM READ_FILES(
    '/Volumes/workspace/outages/raw/eia861_parquet/*/Reliability_*.parquet',
    format => 'parquet',
    schema => 'data_year STRING, utility_number STRING, utility_name STRING, state STRING, ownership STRING, ieee_saidi_with_med STRING, ieee_saifi_with_med STRING, ieee_caidi_with_med STRING, ieee_saidi_without_med STRING, ieee_saifi_without_med STRING, ieee_caidi_without_med STRING, ieee_saidi_los_removed STRING, ieee_saifi_los_removed STRING, ieee_caidi_los_removed STRING, ieee_customers STRING, ieee_highest_voltage STRING, ieee_recorded_automatically STRING, other_saidi_with_med STRING, other_saifi_with_med STRING, other_caidi_with_med STRING, other_saidi_without_med STRING, other_saifi_without_med STRING, other_caidi_without_med STRING, other_customers STRING, other_inactive_accounts STRING, other_momentary_interruptions STRING, other_highest_voltage STRING, other_recorded_automatically STRING, sheet STRING, source_row STRING'
);

-- EIA-861 retail sales and customers, all years, States and Territories sheets.
CREATE OR REPLACE TABLE workspace.outages.bronze_eia861_sales AS
SELECT
    data_year, utility_number, utility_name, part, service_type, data_type, state,
    ownership, ba_code,
    residential_revenue, residential_sales_mwh, residential_customers,
    commercial_revenue, commercial_sales_mwh, commercial_customers,
    industrial_revenue, industrial_sales_mwh, industrial_customers,
    transportation_revenue, transportation_sales_mwh, transportation_customers,
    total_revenue, total_sales_mwh, total_customers,
    sheet, source_row,
    _metadata.file_name AS source_file,
    CURRENT_TIMESTAMP() AS loaded_at
FROM READ_FILES(
    '/Volumes/workspace/outages/raw/eia861_parquet/*/Sales_Ult_Cust_*.parquet',
    format => 'parquet',
    schema => 'data_year STRING, utility_number STRING, utility_name STRING, part STRING, service_type STRING, data_type STRING, state STRING, ownership STRING, ba_code STRING, residential_revenue STRING, residential_sales_mwh STRING, residential_customers STRING, commercial_revenue STRING, commercial_sales_mwh STRING, commercial_customers STRING, industrial_revenue STRING, industrial_sales_mwh STRING, industrial_customers STRING, transportation_revenue STRING, transportation_sales_mwh STRING, transportation_customers STRING, total_revenue STRING, total_sales_mwh STRING, total_customers STRING, sheet STRING, source_row STRING'
);

-- DOE-417 annual summaries, one table per year like EAGLE-I, because the layout changes.
-- 2024 has no NERC Region column.
CREATE OR REPLACE TABLE workspace.outages.bronze_oe417_2022 AS
SELECT
    event_month, date_began, time_began, date_restored, time_restored, area_affected,
    nerc_region, alert_criteria, event_type, demand_loss_mw, customers_affected, source_row,
    _metadata.file_name AS source_file,
    CURRENT_TIMESTAMP() AS loaded_at
FROM READ_FILES(
    '/Volumes/workspace/outages/raw/oe417_parquet/2022/2022_Annual_Summary.parquet',
    format => 'parquet',
    schema => 'event_month STRING, date_began STRING, time_began STRING, date_restored STRING, time_restored STRING, area_affected STRING, nerc_region STRING, alert_criteria STRING, event_type STRING, demand_loss_mw STRING, customers_affected STRING, source_row STRING'
);

CREATE OR REPLACE TABLE workspace.outages.bronze_oe417_2023 AS
SELECT
    event_month, date_began, time_began, date_restored, time_restored, area_affected,
    nerc_region, alert_criteria, event_type, demand_loss_mw, customers_affected, source_row,
    _metadata.file_name AS source_file,
    CURRENT_TIMESTAMP() AS loaded_at
FROM READ_FILES(
    '/Volumes/workspace/outages/raw/oe417_parquet/2023/2023_Annual_Summary.parquet',
    format => 'parquet',
    schema => 'event_month STRING, date_began STRING, time_began STRING, date_restored STRING, time_restored STRING, area_affected STRING, nerc_region STRING, alert_criteria STRING, event_type STRING, demand_loss_mw STRING, customers_affected STRING, source_row STRING'
);

CREATE OR REPLACE TABLE workspace.outages.bronze_oe417_2024 AS
SELECT
    event_month, date_began, time_began, date_restored, time_restored, area_affected,
    alert_criteria, event_type, demand_loss_mw, customers_affected, source_row,
    _metadata.file_name AS source_file,
    CURRENT_TIMESTAMP() AS loaded_at
FROM READ_FILES(
    '/Volumes/workspace/outages/raw/oe417_parquet/2024/2024_Annual_Summary.parquet',
    format => 'parquet',
    schema => 'event_month STRING, date_began STRING, time_began STRING, date_restored STRING, time_restored STRING, area_affected STRING, alert_criteria STRING, event_type STRING, demand_loss_mw STRING, customers_affected STRING, source_row STRING'
);

-- Puerto Rico municipios to LUMA regions, built by scripts/pr_regions.py (D-062).
CREATE OR REPLACE TABLE workspace.outages.bronze_pr_municipio_regions AS
SELECT
    municipio_fips,
    municipio,
    luma_region,
    region_fips,
    luma_customers,
    _metadata.file_name AS source_file,
    CURRENT_TIMESTAMP() AS loaded_at
FROM READ_FILES(
    '/Volumes/workspace/outages/raw/reference/pr_municipio_regions.csv',
    format => 'csv',
    header => true,
    schema => 'municipio_fips STRING, municipio STRING, luma_region STRING, region_fips STRING, luma_customers STRING'
);

-- OE-417 event type labels of every year mapped to one cause list (D-065).
CREATE OR REPLACE TABLE workspace.outages.bronze_oe417_event_types AS
SELECT
    label,
    category,
    category_rank,
    _metadata.file_name AS source_file,
    CURRENT_TIMESTAMP() AS loaded_at
FROM READ_FILES(
    '/Volumes/workspace/outages/raw/reference/oe417_event_types.csv',
    format => 'csv',
    header => true,
    schema => 'label STRING, category STRING, category_rank STRING'
);

-- Utilities that work in one state, for OE-417 areas that name a utility but no state (D-080).
CREATE OR REPLACE TABLE workspace.outages.bronze_oe417_utility_states AS
SELECT
    utility,
    state_abbr,
    _metadata.file_name AS source_file,
    CURRENT_TIMESTAMP() AS loaded_at
FROM READ_FILES(
    '/Volumes/workspace/outages/raw/reference/oe417_utility_states.csv',
    format => 'csv',
    header => true,
    schema => 'utility STRING, state_abbr STRING'
);
