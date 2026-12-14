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

CREATE OR REPLACE TABLE workspace.outages.bronze_eaglei_2022 AS
SELECT
    fips_code,
    county,
    state,
    customers_out,
    run_start_time,
    _metadata.file_name AS source_file,
    current_timestamp() AS loaded_at
FROM read_files(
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
    current_timestamp() AS loaded_at
FROM read_files(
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
    current_timestamp() AS loaded_at
FROM read_files(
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
    current_timestamp() AS loaded_at
FROM read_files(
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
    current_timestamp() AS loaded_at
FROM read_files(
    '/Volumes/workspace/outages/raw/reference/state_regions.csv',
    format => 'csv',
    header => true,
    schema => 'state_fips STRING, state STRING, state_abbr STRING, census_region STRING, census_division STRING, fema_region STRING'
);
