# Changelog

This file records each release of the project. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow [Semantic Versioning](https://semver.org/spec/v2.0.0.html). The decision IDs point to `docs/decisions.md`.

## [1.0.0] - 2026-12-22

The first release. It covers four years of US county outage data, 2022 to 2025, from download to findings, a forecast and a Power BI report.

### Pipeline

- Download scripts for EAGLE-I, NOAA Storm Events, the NWS zone files, EIA-861, OE-417, the Census Connecticut crosswalk and the CDC/ATSDR Social Vulnerability Index. Every file is recorded with its hash and skipped when it is already there, and EAGLE-I and NOAA are pinned to one published version (D-006, D-007, D-051 to D-055, D-105, D-121).
- Bronze tables that keep every source column as text, with the source file and load time (D-036, D-060).
- Silver cleaning rules for UTC timestamps, off-grid readings, duplicates, feed dropouts, spikes, implausible readings and overcounts (D-017 to D-031).
- A gated dropout rule that lets a large, flat drop stay low for up to 8 hours (D-078).
- A plateau rule that skips runs several counties share in exactly the same slots, with a placebo test on storm onsets (D-148).
- One customer count per county for all years, with an EIA-861 referee in states where the 2024 counts run high (D-021, D-058, D-106).
- Outage events with a threshold that scales with county size, set by a sensitivity test (D-039 to D-044).
- Storm matches to NOAA records by county and forecast zone (D-061, D-068 to D-071), and county, state and utility reliability tables (D-072 to D-074).
- A check of OE-417 incidents against large EAGLE-I days (D-075), restoration time to 90% of the peak (D-131) and year totals over a fixed cohort of 3,001 counties (D-108).
- Incremental loads that write only the newest year in bronze and silver and prove with hashes that earlier years did not change (D-107).
- Two Databricks jobs, full and incremental, from an Asset Bundle with a paused daily schedule (D-097, D-110).

### Quality gates

- A gate after bronze, silver and gold that checks row counts, keys, ranges, references and event totals, and stops the run on any failure (D-085, D-088, D-098).
- A history of every gate result in `gold_quality_results`, which also holds the counts behind the findings footnotes (D-076, D-085).
- A compare step that checks the rows, flags and sums of every Databricks table against DuckDB (D-049, D-066).
- The latest run passes 42 bronze, 34 silver and 118 gold checks (D-148).

### dbt

- A star schema in `workspace.outages_marts` with eight facts and five dimensions on natural keys (D-113, D-114, D-122, D-134).
- dbt tests that mirror the gold gate, and a reconciliation of every mart with its gold table after each build (D-116, D-117).
- A seed of unverified events with the reason for each flag (D-141).
- A docs site with the lineage graph, and a data dictionary written from the same yml (D-119, D-168).
- The latest build passes all 149 models, seeds and tests (D-148).

### Analysis

- Six analysis queries on the marts and a findings check that fails when a published table or number changes (D-123).
- Findings on the largest events, hours per 1,000 customers, regional patterns, restoration time by storm type, utility reliability against same-size peers and social vulnerability (D-124 to D-127, D-130, D-132).
- A one-page case study for a utility operations manager and six charts.

### Forecast

- A restoration forecast two hours into an outage for the remaining hours and the hours to T90, with five models (D-133, D-137).
- Features built only from what was known at that moment, and a test that replays dbt's compiled SQL to prove it (D-134, D-135).
- A time split that scores 2025 once, and a predictions mart with every model's range (D-136, D-138).
- Conformal shifts per storm type and a 95% interval for coverage per storm type (D-140, D-147).
- An ONNX export of the LightGBM models and a model card (D-139).

### Power BI

- A semantic model on the exports, with an export manifest of rows and SHA-256 hashes (D-142, D-143).
- Measures and ten DAX measure checks that run from one command (D-144, D-164).
- 11 report pages written by a Node.js script, with a light theme, a hex map of the states and county maps (D-150, D-151, D-153 to D-155).
- Fixes from an independent review, and the new How long and Seasons pages (D-156 to D-165).

### Databricks features

- Delta time travel to show what each rule changed, with captures of versions that can no longer be read and a restore demo on a scratch copy (D-166, D-167).
- Unity Catalog comments and rule tags from the dbt yml, and a lineage check against the repo (D-168, D-169).
- A Genie space on the marts with a benchmark, a held-out run and a log of every failure (D-170 to D-177).
- A pipeline health dashboard whose numbers are checked against the decisions and findings (D-172).

### Tests and CI

- A pytest suite that runs the real SQL in DuckDB on synthetic cases and on a small cut of the real data (D-090, D-091).
- Tests for incremental loads, the dbt build on dbt-duckdb, the analysis queries and forecast leakage (D-107, D-118, D-123, D-135).
- Slow tests that rebuild the full test database from the downloads (D-091).
- ruff lint and format checks and sqlfluff for the SQL (D-092, D-093, D-096).
- A rule test that fails on decimal flags in any SQL file or dbt model (D-149).
- GitHub Actions that runs the lint and the fast tests on every push, with no secrets and no Databricks calls (D-094).

[1.0.0]: https://github.com/harish2412/us-grid-outage-analytics/releases/tag/v1.0.0
