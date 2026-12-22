# Decisions Log

Every design and cleaning decision in this project, numbered in order. Each entry records what was decided, why, and how many rows it affects.

---

## D-001: Repository folder layout

- **What:** Created `data/reference/`, `data/gold_exports/`, `scripts/`, `sql/databricks/`, `dbt/`, `tests/`, `docs/`, `powerbi/` and `config/`, with a `.gitkeep` file in each empty folder. I did not create `data/raw/` or put a `.gitkeep` in it.
- **Why:** Git does not track empty folders, so `.gitkeep` keeps the layout visible in the repository from the first commit. `data/raw/` is ignored by git, so a `.gitkeep` there would never be committed. Each download script creates its own `data/raw/<source>/<year>/` folders instead. In Phase 6 I removed the `.gitkeep` files from `sql/databricks/` and `data/reference/`, because both folders now hold real files.
- **Rows affected:** n/a (no data loaded yet).

## D-002: Line endings and binary files

- **What:** `.gitattributes` sets `* text=auto eol=lf` and marks `*.pbix`, `*.png` and `*.parquet` as `binary`.
- **Why:** I develop on Windows (CRLF line endings) and CI runs on Linux (LF). Storing every text file with LF avoids diffs that only change line endings, and avoids broken shell or SQL files on Linux. Marking binary formats explicitly stops git from converting or text-diffing them, which could corrupt the files.
- **Rows affected:** n/a.

## D-003: Python 3.12, managed by uv, with a committed lock file

- **What:** I created the project with `uv init --bare --python 3.12`, pinned the interpreter with `uv python pin 3.12` (`.python-version`), and set `requires-python = ">=3.12"`. `uv.lock` is committed.
- **Why:** Python 3.12 has mature wheels for every dependency, including the Databricks connector and SDK. Newer versions can lag behind. `--bare` creates only `pyproject.toml`, with no sample `main.py`, console script or build backend, because this is an analytics project, not an installable package. The lock file records exact versions and hashes for all 58 installed packages (59 entries, counting the project itself), so local Windows and Linux CI install identical environments.
- **Rows affected:** n/a.

## D-004: Dependencies

- **What:** The runtime dependencies are `duckdb`, `pandas`, `pyarrow`, `requests`, `python-dotenv`, `openpyxl`, `pyyaml`, `matplotlib`, `databricks-sql-connector` and `databricks-sdk`. The dev group has `pytest`, `ruff` and `sqlfluff`.
- **Why:** DuckDB is the local query engine for exploring and testing data. pandas and pyarrow handle small frames and Parquet I/O. requests downloads the source files. python-dotenv reads credentials from `.env`. openpyxl reads the Excel files (EIA-861). pyyaml reads `config/pipeline.yml`. matplotlib draws profiling charts. The connector and the SDK run SQL and manage objects on Databricks. The dev tools cover testing (pytest), Python linting and formatting (ruff), and SQL linting (sqlfluff). Dev tools stay out of the runtime dependencies so a production install stays small.
- **Rows affected:** n/a.
- **Later changes:** D-056 added `xlrd` for the old `.xls` files of the DOE-417 summaries.

## D-005: Additional .gitignore entries

- **What:** Besides `data/raw/`, `.env`, `.venv/`, `__pycache__/`, `*.pyc`, `.DS_Store`, `logs/` and `Thumbs.db`, `.gitignore` also excludes `.pytest_cache/`, `.ruff_cache/`, `dbt/target/` and `dbt/dbt_packages/`. `data/reference/` and `data/gold_exports/` are not ignored.
- **Why:** The extra paths are caches and build output from pytest, ruff and dbt. They can always be rebuilt and only add noise to diffs. `data/reference/` and `data/gold_exports/` hold small lookup tables and the Power BI exports, which must be committed so the dashboards can be rebuilt from the repository.
- **Rows affected:** n/a.

## D-006: EAGLE-I source pinned to Figshare article 24237376, version 4

- **What:** `scripts/download_eaglei.py` reads its file list from `https://api.figshare.com/v2/articles/24237376/versions/4` (DOI `10.6084/m9.figshare.24237376.v4`, CC BY 4.0, published 2026-02-25), not from the unversioned "latest" endpoint. Files keep their original names, `data/raw/eaglei/<year>/eaglei_outages_<year>.csv` and `data/raw/eaglei/metadata/<file>`. The initial years are 2022 (1,187.6 MB), 2023 (1,199.8 MB) and 2024 (1,444.8 MB). `data/raw/eaglei/_manifest.json` records the article, version, DOI and each file's Figshare ID, size, MD5 and download time.
- **Why:** Version 4 covers 2014-2025 in 17 files. If ORNL publishes a new version with corrected or extra files, an unpinned download would silently change the inputs, and results would no longer be reproducible. Pinning makes reruns fetch identical bytes, and moving to a new version becomes a deliberate, logged change. The manifest provides lineage. Anyone can see exactly which source version a result was built from.
- **Rows affected:** n/a. No rows are loaded yet, and raw files are stored unchanged.

## D-007: Download integrity: MD5 check, .part files, resume and retries

- **What:** Each file downloads to `<name>.part` and is renamed to its final name only after its MD5 matches the checksum Figshare publishes. Existing final files are re-hashed and skipped when they match. Interrupted downloads resume with an HTTP `Range` request, and restart from zero if the server ignores it. Each file gets up to 5 attempts with increasing waits. After two checksum failures, or when a file is not in the pinned version, the script stops with exit code 1 and prints the file name, URL, target path, size and MD5 for a manual download. It also checks free disk space before starting.
- **Why:** The yearly files are 1.2-1.4 GB, so network interruptions are likely, and restarting from zero wastes time. The rename-after-verify pattern guarantees that any file under its final name is complete and byte-identical to the source, so later steps never read a truncated CSV. Failing loudly with exact instructions is safer than continuing with a missing year.
- **Rows affected:** n/a.

## D-008: Tunable settings in config/pipeline.yml

- **What:** Source settings (Figshare API base, article ID, pinned version, default years, file name pattern, metadata file list, raw folder) and download settings (chunk size, attempts, backoff, timeout, disk margin) live in `config/pipeline.yml`. Scripts read them instead of hard-coding values.
- **Why:** One place to change behaviour without editing code. For example, adding 2025 to the default years or moving to a new Figshare version is a one-line, reviewable config change. The same file will hold later settings such as the event threshold share, so the sensitivity tests and the pipeline use the same values.
- **Rows affected:** n/a.

## D-009: EAGLE-I R scripts saved for reference

- **What:** `DQI_processing.R` and `Uri_Map.R` from the same Figshare version are downloaded to `data/raw/eaglei/metadata/` with the metadata CSVs. Like everything under `data/raw/`, they are not committed.
- **Why:** They document how ORNL built the Data Quality Index and one of its published maps, which is useful when I validate DQI.csv and coverage. They are not part of the pipeline, and the pipeline does not run R.
- **Rows affected:** n/a.

## D-010: Keep pandas 3.x

- **What:** The environment uses pandas 3.1.1, the version uv resolved, with no upper cap.
- **Why:** pandas is a secondary tool here. DuckDB and SQL do the heavy processing, and pandas mainly handles small result frames and exports. Starting on the current major version avoids a forced migration later and matches what current documentation teaches. The main behaviour change to keep in mind is copy-on-write. Chained assignment such as `df[df.x > 0]["y"] = 1` no longer modifies `df`, so code must use `df.loc[mask, "y"] = 1`.
- **Rows affected:** n/a.

## D-011: Profiling method: text first, one typed load per year, DuckDB limits in config

- **What:** `scripts/profile_eaglei.py` reads each yearly CSV with `all_varchar = true`, counts nulls in one scan, then loads the year once into an in-memory DuckDB table with typed columns (`TRY_CAST`) and a padded 5-digit FIPS. It keeps the raw text only where a value fails to parse, runs every check on that table, and drops it before the next year. DuckDB settings live in a new `duckdb:` section of `config/pipeline.yml`. They are `memory_limit 8GB`, `threads 8`, `temp_directory data/raw/_duckdb_tmp` and `TimeZone UTC`. The 2023 `sum` column is read through `eaglei.column_aliases` and is not renamed in any file.
- **Why:** Letting DuckDB guess types would hide the problems I was measuring, such as lost FIPS leading zeros or bad timestamps. One load per year is far faster than rescanning a 1.2-1.4 GB CSV for every check. Peak DuckDB memory was 2.6 GB (2024) and a full run takes about 1-1.5 minutes. Pinning the session to UTC stops DuckDB from shifting naive timestamps into the laptop's local time.
- **Rows affected:** none modified. Raw files are read only. I profiled 25,796,465 (2022), 26,101,051 (2023) and 27,701,334 (2024) rows.

## D-012: data_profile.md is split between refreshed tables and my written findings

- **What:** The script rewrites only the content between `<!-- profile:start -->` and `<!-- profile:end -->` in `docs/data_profile.md`. The introduction and "Key findings" above the markers are written by me and are never overwritten.
- **Why:** The numbers must always come from the code, so rerunning after adding 2025 refreshes them. The interpretation needs a human and must survive reruns.
- **Rows affected:** n/a.

## D-013: Light profile of coverage_history.csv and DQI.csv

- **What:** The profile records row counts, year range and number of groups for both files. `coverage_history.csv` has 280 rows by state, and `DQI.csv` has 50 rows by FEMA region. Both cover 2018-2022 only.
- **Why:** Both files are cheap to check, and the year range is itself a finding. ORNL publishes no coverage or DQI figures for 2023 and 2024 in v4, so I cannot quantify coverage changes for my study years from ORNL metadata. That matters for the rule never to report coverage growth as outage growth.
- **Rows affected:** n/a.

## D-014: Known findings that this data cannot test are marked deferred

- **What:** Findings that need later steps or other sources are marked "deferred" in D-015, with the step that will test them. They are the UTC interpretation (needs a check against known event times), the event-threshold sensitivity test (event building), NOAA zone and time zone handling (NOAA step) and PR/VI region assignment (reference tables).
- **Why:** Marking them confirmed without evidence would break the rule to verify with real counts, and leaving them out would lose track of them.
- **Rows affected:** n/a.

## D-015: Verification of the known data findings (profile of 2022-2024)

Counts come from `docs/data_profile.md`, refreshed on 2026-11-25. No cleaning has been applied yet. Each rule below is applied and logged in the silver or gold step.

| # | Known finding | Result | Evidence (real counts) |
|---|---|---|---|
| 1 | Timestamps are UTC and mark the start of each 15-minute run | Partly confirmed, UTC deferred | The column is `run_start_time`. Every year starts at 00:00 and ends at 23:45 on a 15-minute grid. The data alone cannot prove the time zone, so UTC rests on the data descriptor until I check it against known event times. |
| 2 | Customers-out column named differently, and 2024 adds total_customers | Confirmed | `customers_out` (2022), `sum` (2023), `customers_out` + `total_customers` (2024). |
| 3a | Rows exist only when customers are out | **Not confirmed** | Zero readings: 1,280,476 (2022, 4.96%), 1,306,670 (2023, 5.01%), 1,085,214 (2024, 3.92%). In 2024, 35,554 follow a positive reading and 793,350 follow another zero. A missing row is still ambiguous, but explicit zeros are real zeros. |
| 3b | Timestamps missing nationwide are collection gaps | Confirmed | Missing slots: 3 / 16 / 41 in 2022 / 2023 / 2024, in 2 / 11 / 5 separate gaps. Longest: 2024-05-24 00:15-09:15 UTC (36 slots, 9 hours). |
| 4 | Readings exceed the county's customer count (Harris during Beryl) | Confirmed, plus a new case | Against 2024 `total_customers`: 8,441 rows in 68 counties. Harris peak 1,660,703 vs 1,344,930 (1.23x) on 2024-07-08 19:15 UTC. New: Cochise AZ one-reading spike of 718,642 vs 81,291 (8.84x) on 2024-07-03 22:30 UTC, between readings of 16 and 347. Against MCC: 18,933 / 12,240 / 42,798 rows, mostly caused by MCC undercounts. |
| 5 | MCC lost leading zeros and has a Grand Total row | Confirmed | 312 of 3,233 FIPS codes have 4 digits. "Grand Total" = 154,451,840, equal to the sum of the county rows. Also new: the file starts with a UTF-8 BOM. The outage files have no short FIPS codes. |
| 6 | MCC badly undercounts some counties (Henderson NC) | Confirmed | Henderson 37089: MCC 24 vs 2024 total 69,102. 372 of 3,051 shared counties differ by more than 2x (357 MCC smaller, 15 MCC larger). Under the rule: 2 outage counties have no denominator (02063 Chugach AK, 51720 Norton VA). |
| 7 | Exclude counties under 1,000 denominator customers from rankings | Measured | 71 counties fall below 1,000 under the denominator rule (125 if MCC alone were used). Applied in gold. |
| 8 | One off-grid timestamp (20:31): floor to 15 minutes | Confirmed | 2023-03-22 20:31:00 is the only off-grid timestamp in the three years (819 rows). No 20:30 row exists for that run, so flooring creates 0 duplicate rows. |
| 9 | Feed dropouts exist (Harris 2024-07-10 00:45-01:45 UTC) | Confirmed, rule wording to settle | 1,095,633 at 00:30 → 2,323 at 00:45 (−99.8%), five low readings to 01:45, then 1,050,184 at 02:00 (95.9% of the pre-drop value). The first low reading and the last are 60 minutes apart, but the recovery reading comes 75 minutes after the drop, so "recovering within an hour" catches this case only if the window is measured across the low readings. To decide when I build silver. |
| 10 | Event threshold GREATEST(100, share × customers). Re-run the sensitivity test | Done in gold (D-039) | Re-run with `scripts/sensitivity_event_threshold.py`. The earlier 0.25% left only a 1.05x margin before a 10,000+ outage stops counting, so I chose 0.20%. |
| 11 | NOAA zones (CZ_TYPE 'Z') and local times (CZ_TIMEZONE) | Confirmed in Phase 9a, zone rule to decide (D-057) | Zone-coded rows are 36,960 / 33,078 / 30,083 in 2022 / 2023 / 2024. Times are local standard time, and local time minus the `CZ_TIMEZONE` offset matches the documented UTC times of Hurricane Ian's landfall and the Rolling Fork tornado to the minute. The NWS file in force on the event date holds the zone for 99.95 / 99.90 / 99.72% of land zone events. See `docs/data_profile_sources.md`. |
| 12 | Puerto Rico and USVI included (FEMA Region II, census region 'Territory') | Partly confirmed, mapping deferred | Present in every year: PR 7 / 6 / 6 counties, USVI 3 / 3 / 3. MCC lists 78 PR municipios, so PR coverage is thin. Region assignment is done in the reference tables step. |

Additional checks found no issues. There are 0 duplicate (fips, timestamp) pairs, 0 unparseable timestamps or counts and 0 negative counts. Nulls appear only in 73 rows of 2024 `total_customers` (Chugach AK and Norton VA, null on every row). Each FIPS has one county and state name, and `total_customers` is constant per county through 2024.

---

## Cleaning rules (Phase 4)

Counts below come from read-only DuckDB queries on the raw 2022-2024 files (Figshare v4), run one year at a time with the limits in `config/pipeline.yml`. "Outage counties" means the 3,063 distinct FIPS codes that appear in at least one study year. D-021, D-025, D-028 and D-029 were first proposed and then decided after I reviewed their effect on results. All entries below are decided.

## D-016: Ignore .vscode/

- **What:** `.vscode/` is added to `.gitignore`.
- **Why:** It holds personal editor settings, not project code. Anyone cloning the repo should get the code and data rules, not my editor layout.
- **Rows affected:** n/a.

## D-017: Timestamps are UTC, stored as UTC, and never shifted

- **What:** `run_start_time` is treated as UTC and as the start of a 15-minute collection run. Every engine session is pinned to UTC (DuckDB `TimeZone = 'UTC'`, with Databricks sessions likewise). NOAA local times are converted to UTC before any join. This settles D-015 row 1, which was deferred.
- **Why:** The data descriptor says UTC, and the data agrees on a known event. On 2022-12-24 Duke Energy began rolling blackouts early in the morning. Mecklenburg NC goes from 4,627 out at 11:00 UTC to 28,394 at 12:00 and 96,779 at 13:00 UTC (7-8 a.m. EST). Read as local time, the blackouts would start at noon. Wake and Guilford rise at the same hour. In Lee FL, outages climb from 43,634 (14:00 UTC) to 397,135 (19:00 UTC) as Hurricane Ian approaches, consistent with its 19:05 UTC landfall. Harris TX during Beryl could not be used. It reads 0-98 customers out until 14:00 UTC on 2024-07-08, which looks like a feed outage, not a real zero.
- **Rows affected:** all 79,598,850 rows (25,796,465 + 26,101,051 + 27,701,334) are interpreted as UTC. No values change.

## D-018: Standard column names across years

- **What:** Silver uses one schema for every year. Its columns are `fips_code` → `fips`, `county`, `state` (full name, kept for display only), `customers_out` (from `customers_out` in 2022 and 2024, and from `sum` in 2023), `run_start_time` → `interval_start_utc`, and `total_customers` (2024 only, NULL for earlier years). Bronze keeps the original names as strings. The name variants live in `config/pipeline.yml` (`eaglei.column_aliases`). D-034 changes two silver names. `fips` is `fips_code` and `interval_start_utc` is `reading_time`.
- **Why:** One schema lets every downstream query treat all years the same and makes 2025 a config-only addition. The `_utc` suffix records the time zone in the column name, so nobody has to guess.
- **Rows affected:** 26,101,051 rows (2023) get the `sum` → `customers_out` rename. 51,897,516 rows (2022 + 2023) have NULL `total_customers`.

## D-019: FIPS is a 5-digit string, and MCC is padded and read by position

- **What:** Every join uses `fips` as a 5-character string, never a number and never a county name. MCC FIPS codes are left-padded with zeros to 5 digits, and the `Grand Total` row is dropped. MCC is read with the header skipped and columns named by position, so its UTF-8 BOM (an invisible marker at the start of the file) cannot corrupt the first column name.
- **Why:** Numeric FIPS loses leading zeros (`01001` becomes `1001`) and then fails to join. County names repeat across states (there are many Washington counties). The BOM would make the first column `﻿County_FIPS`, which breaks column lookups in some engines.
- **Rows affected:** 312 of 3,233 MCC county rows are padded. 1 MCC row (`Grand Total` = 154,451,840) is dropped, and 1 header row is read positionally. The outage files need no padding (0 short codes in 79.6M rows).

## D-020: Floor off-grid timestamps to the 15-minute mark

- **What:** A timestamp not on minute 00, 15, 30 or 45 is floored to its 15-minute slot, and the raw value is kept in bronze.
- **Why:** The only case in 2022-2024 is 2023-03-22 20:31:00, a run that started a minute late and replaced the 20:30 run (no 20:30 rows exist that day). Flooring puts it in its slot, so it does not look like a missing interval.
- **Rows affected:** 819 rows (2023). Flooring creates 0 duplicates.

## D-021: One denominator per county, 2024 first, MCC only with evidence (**Decided**)

- **What:** Each county gets one denominator for all years, chosen in this order.
  1. Its 2024 `total_customers`.
  2. MCC instead, only when MCC is larger **and** at least one clean reading in 2022-2024 exceeds the 2024 value. The readings then prove the 2024 value is too small.
  3. MCC when there is no 2024 value.
  4. Otherwise `has_denominator = false` (D-022).
- **Safeguard:** A bad reading must not be able to switch a county to MCC. So before the denominator is chosen, the dropout, spike and implausible rules (D-026 to D-028) run once against the 2024 value, which is the denominator before any switch. Only readings with none of those flags count as evidence. Silver then flags every reading again against the final denominator (D-031).
- **Why:** This replaces the larger-of rule from my original project brief. The 2x larger-of clause only changed the result in 15 counties. Where MCC undercounts (357 counties), "2024 value" and "larger of the two" are the same number. In 13 of those 15 no reading ever exceeds the 2024 value, so MCC was likely the overcount there. Fort Bend TX peaks at 236,443 out against 293,844 (2024) and 694,780 (MCC). Taking MCC would have more than halved its per-1,000 figures during Beryl. The new rule uses the outage readings themselves as evidence, because a county cannot have more customers out than customers.
- **Final list.** 8 counties switch to MCC. There is no 2x condition, so small gaps between MCC and the 2024 value also count.

  | FIPS | County | 2024 total_customers | MCC | Peak clean reading | Peak time (UTC) | Clean readings above 2024 value | Flagged readings above 2024 value |
  |---|---|---|---|---|---|---|---|
  | 13107 | Emanuel, GA | 12,649 | 12,876 | 13,774 | 2024-09-30 15:00 | 57 | 0 |
  | 13155 | Irwin, GA | 5,616 | 5,703 | 7,511 | 2024-09-28 11:45 | 136 | 0 |
  | 48373 | Polk, TX | 10,383 | 11,122 | 20,096 | 2024-07-10 20:45 | 110 | 187 implausible |
  | 13029 | Bryan, GA | 24,218 | 26,792 | 26,661 | 2024-09-28 14:15 | 117 | 0 |
  | 48201 | Harris, TX | 1,344,930 | 1,827,686 | 1,660,703 | 2024-07-08 19:15 | 81 | 0 |
  | 51640 | Galax, VA | 3,803 | 5,393 | 3,815 | 2024-09-27 18:15 | 65 | 0 |
  | 48151 | Fisher, TX | 1,046 | 2,246 | 1,512 | 2023-06-22 07:45 | 39 | 0 |
  | 53003 | Asotin, WA | 4,043 | 20,797 | 7,043 | 2024-09-12 12:00 | 7 | 0 |

  The safeguard did not change the list. Polk TX is the only county with flagged readings above its 2024 value. Its 187 readings above 20,766 (twice the 2024 value) are implausible and no longer count, but 110 clean readings still exceed 10,383. Asotin has the thinnest evidence. Its 7 readings are one outage on 2024-09-12, rising from 1,076 to 7,043, holding near 6,530 until 13:30 UTC and falling to 245. That is a sustained event, not a one-reading glitch. The list is also the same when spike neighbours are taken by row order instead of adjacent slots.

  Harris is the important case. Its Beryl peak of 1,660,703 proves the 2024 value of 1,344,930 is too small. Its denominator becomes 1,827,686 and the Beryl peak reads 91% out instead of 123%. Polk TX still has readings above twice its MCC value, and D-028 handles them. 686 counties have an MCC value larger than their 2024 value. The other 678 keep the 2024 value because none of their readings exceeds it, clean or flagged.
- **How many counties each branch affects (3,063 outage counties):**

  | Branch | Counties | Rows 2022 | Rows 2023 | Rows 2024 |
  |---|---|---|---|---|
  | 2024 `total_customers` | 3,051 | 25,681,563 | 26,006,535 | 27,589,653 |
  | MCC (larger, and readings exceed the 2024 value) | 8 | 82,133 | 94,344 | 111,608 |
  | MCC fallback (no 2024 value) | 2 | 32,735 | 137 | 0 |
  | No denominator | 2 | 34 | 35 | 73 |

  The 3,051 include the 357 counties where MCC undercounts the 2024 value by more than 2x.
- **10 largest MCC vs 2024 mismatches (all resolved to the 2024 value):**

  | FIPS | County | MCC | 2024 total_customers | Ratio |
  |---|---|---|---|---|
  | 51530 | Buena Vista, VA | 1 | 3,365 | 3,365.0 |
  | 37089 | Henderson, NC | 24 | 69,102 | 2,879.3 |
  | 51820 | Waynesboro, VA | 6 | 11,820 | 1,970.0 |
  | 51678 | Lexington, VA | 16 | 2,991 | 186.9 |
  | 37001 | Alamance, NC | 925 | 90,017 | 97.3 |
  | 37129 | New Hanover, NC | 2,544 | 148,021 | 58.2 |
  | 48243 | Jeff Davis, TX | 44 | 1,835 | 41.7 |
  | 37063 | Durham, NC | 6,008 | 174,306 | 29.0 |
  | 37181 | Vance, NC | 863 | 23,635 | 27.4 |
  | 48019 | Bandera, TX | 1,495 | 33,685 | 22.5 |

- **MCC fallback counties:** 02261 Valdez-Cordova AK and 72031 Carolina PR (see D-029). Valdez-Cordova has an MCC value of 5,469, with 114 rows in 2022 and 137 in 2023. It was split in 2019 into Chugach and Copper River.
- **Later changes:** D-058 added an EIA referee for states where the 2024 values run high. The rule above still applies in every other state. The rule is now locked. D-106 keeps the evidence to 2022-2024, so 2025 changes no denominator. D-105 splits Connecticut's old counties across its planning regions.

## D-022: Counties without any denominator

- **What:** Chugach AK (02063) and Norton VA (51720) get `has_denominator = false`. Their readings stay in silver and count in absolute totals (customers out, customer-hours, top events), but they are excluded from every per-1,000 metric and ranking, with a footnote. No denominator is borrowed from a neighbour.
- **Why:** Neither has a 2024 `total_customers` (NULL on every row) or an MCC value. Chugach was split from Valdez-Cordova (02261), whose MCC of 5,469 covers two areas, so borrowing it would invent a number. Norton is an independent city whose customers MCC probably counts inside Wise County (51195). The impact is tiny, so excluding them is safer than imputing.
- **Rows affected:** 142 rows. Chugach has 66 (2024), and Norton has 34 (2022), 35 (2023) and 7 (2024).

## D-023: 1,000-customer floor for per-1,000 rankings

- **What:** Counties whose denominator is under 1,000 customers are excluded from per-1,000 rankings and listed in a footnote. Their data stays in silver, gold events and absolute totals.
- **Why:** In a county with 300 customers, one feeder outage is 333 per 1,000 and would top every ranking. The floor keeps rankings about places, not small-number noise.
- **Rows affected:** 40 outage counties, with 41,271 (2022), 44,374 (2023) and 81,350 (2024) rows. (The 71 in D-015 also counted MCC-only counties that never appear in the outage files.)

## D-024: Overcount flag and cap

- **What:** Silver adds `is_overcount = customers_out > denominator`. Raw `customers_out` is never changed. Per-1,000 metrics and percentages use `LEAST(customers_out, denominator)`.
- **Why:** A county cannot have more customers out than customers. Capping keeps a real event at 100% instead of an impossible share, and the flag keeps the problem visible. Under the final D-021 denominators, Harris TX during Beryl is no longer an overcount (1,660,703 against 1,827,686). Readings above 2x the denominator are handled by D-028 instead of being capped.
- **Rows affected (final D-021 denominators):** 1,820 readings in 22 counties (2022), 365 in 20 (2023) and 8,165 in 64 (2024) are above the denominator. Of these, 118 / 50 / 1,214 are above 2x and flagged implausible (D-028), and 0 / 1 / 2 are spikes (D-027). Because each reading gets only one flag (D-035), `is_overcount` is true for the rest. That is 1,702 readings in 21 counties (2022), 314 in 18 (2023) and 6,949 in 61 (2024), all capped. Counts come from `scripts/test_silver_duckdb.py --all-years`.

## D-025: Explicit zeros end events, short missing stretches are bridged and nationwide gaps never split (**Decided**)

- **What is decided:** An explicit `customers_out = 0` is a real reading and can end an event. A slot missing in every county nationwide (a collection gap) never splits an event. Missing slots never add customer-hours, because nothing is imputed.
- **What the data shows:** Explicit zeros are rare at the end of outages. After a positive reading the next row is an explicit zero only 51,123 / 42,929 / 35,554 times (2022 / 2023 / 2024). Far more often the county's rows simply stop and then restart. The pattern "missing slots, then positive" occurs 1,400,601 / 1,352,518 / 1,449,370 times. Most of those missing stretches are county-level, not nationwide. Only 1,135 / 8,597 / 4,039 are fully covered by nationwide gaps.

  | Missing stretch between two positive readings | 2022 | 2023 | 2024 |
  |---|---|---|---|
  | 1 slot (15 min) | 130,253 | 133,750 | 134,139 |
  | 2-4 slots (up to 1 h) | 244,498 | 237,590 | 245,837 |
  | 5-8 slots (up to 2 h) | 189,711 | 185,356 | 191,832 |
  | 9-96 slots (up to 1 day) | 728,925 | 694,754 | 759,064 |
  | More than 1 day | 107,214 | 101,068 | 118,498 |

- **Decided:** a county-level missing stretch of up to 4 slots (60 minutes) between two positive readings stays inside the same event and adds no customer-hours. A longer missing stretch ends the event. This is the same one-hour window as the dropout rule (D-026). It joins about 375,000 short interruptions a year (374,751 / 371,340 / 379,976 stretches of 1-4 slots) that are more likely missed reports than real restore-and-fail cycles, while restorations of 75 minutes or more stay separate events.
- **Rows affected:** none modified. It changes event boundaries in gold.

## D-026: Feed dropout rule: low period up to one hour, measured first low to last low

- **What:** A reading is a dropout when it falls more than 90% from a previous reading of at least 100 customers (adjacent slots), the low readings last at most 60 minutes from the first low to the last low, and the very next reading recovers to at least 50% of the pre-drop value. Dropout readings are flagged and treated like a feed gap. They never end an event and add no customer-hours. Dropout detection runs before spike detection (D-027).
- **Why:** Harris on 2024-07-10 has five low readings (00:45-01:45 UTC) and recovers at 02:00, 75 minutes after the drop. "Recovery within 60 minutes of the first low" (definition A) misses it, but measuring the low span (B) catches it. Longer windows (C, D) start catching real short restorations. The order matters. Harris on 2024-07-09 flips 1,338,147 → 3,161 → 1,328,310 → 3,161, and a spike rule run first would delete the true high readings.

  | Definition | 2022 dropouts / readings | 2023 | 2024 | Catches Harris |
  |---|---|---|---|---|
  | A: recovery within 60 min of first low | 11,542 / 19,918 | 9,831 / 17,251 | 10,322 / 18,719 | No |
  | **B: low span up to 60 min (chosen)** | **12,344 / 24,668** | **10,580 / 21,606** | **11,153 / 23,437** | **Yes** |
  | C: low span up to 2 h | 15,852 / 49,860 | 13,739 / 44,416 | 14,645 / 48,747 | Yes |
  | D: low span up to 3 h | 18,629 / 80,417 | 16,212 / 71,447 | 17,391 / 78,815 | Yes |

  Of the B dropouts, 2,442 / 1,982 / 2,478 start from 1,000 or more customers out, and 126 / 80 / 340 from 10,000 or more. Falls of more than 90% that do not recover within 3 hours (87,607 / 84,221 / 86,784) are real restorations and are untouched.
- **How the low period is counted:** Only the first low reading must fall more than 90%. The low period then runs until the first reading back at 50% or more of the pre-drop value, so readings between 10% and 50% are low readings too. Missing slots are allowed inside the low period. The recovery reading must come in the slot right after the last low. I confirmed this definition by recounting 2024 and getting exactly 11,153 dropouts and 23,437 low readings.
- **Rows affected:** 24,641 (2022), 21,584 (2023) and 23,417 (2024) distinct readings flagged `is_dropout`. Values are kept. The table counts low readings per dropout, so a reading inside two overlapping dropouts counts twice there (27 / 23 / 20 readings).
- **Year boundaries:** Silver looks for dropouts across all years at once, so a drop at midnight on 1 January can use the last reading of the year before. This adds one dropout to the 2023 count above (21,583 in the per-year recount). St. John the Baptist LA (22095) reads 390 at 2022-12-31 23:45, 2 at 2023-01-01 00:00 and 205 at 00:15 UTC.
- **Later changes:** D-078 keeps this rule for every drop. A drop from 10,000 or more customers may now stay low for up to 8 hours when every low reading stays below 10% of the pre-drop value. Dropout readings are now 24,898 / 21,852 / 23,754.

## D-027: One-reading spike rule (**Decided**, neighbours settled in Phase 5)

- **What:** A reading is a spike when it exceeds the county's denominator *and* is at least 10 times both neighbouring readings. Spikes are flagged `is_spike` and excluded from peaks and customer-hours, like a feed gap. Values are kept.
- **Neighbours:** The neighbours are the readings in the two adjacent 15-minute slots only, never the nearest rows across a gap. If the slot before or after has no reading, or holds a dropout reading (D-026 treats those like a feed gap), the reading has no neighbour on that side and cannot be a spike. Such a reading is still flagged implausible when it is above 2x the denominator (D-028).
- **Why adjacent slots:** Taken by row order, the "neighbour" can be days away. Under the final denominators row order would flag 5 / 3 / 7 readings, among them Platte WY on 2024-01-27, whose previous row is a month earlier, and Gem ID on 2024-11-18, whose next row is four days later. Those are the first and last readings of real outages, not one-reading glitches.
- **Final counts (all years, final denominators):**

  | FIPS | County | Reading time (UTC) | Before | Spike | After | Denominator |
  |---|---|---|---|---|---|---|
  | 06051 | Mono, CA | 2023-05-04 03:45 | 252 | 6,103 | 252 | 5,586 |
  | 48267 | Kimble, TX | 2024-01-09 04:45 | 1 | 3,891 | 18 | 3,772 |
  | 04003 | Cochise, AZ | 2024-07-03 22:30 | 16 | 718,642 | 347 | 81,291 |

  That is 0 spikes in 2022, 1 in 2023 and 2 in 2024. The first count below (1 / 1 / 3) was made with an earlier neighbour definition and earlier denominators. Rich UT (49033) and Sioux NE (31165) are no longer spikes. Their readings above 2x the denominator (1,005 and 660) are flagged implausible, so they stay out of peaks and customer-hours either way.
- **Why:** Cochise AZ reads 16 → 718,642 → 347 on 2024-07-03 (8.84x its 81,291 customers). Capping alone would still count Cochise as 100% out for 15 minutes. Requiring both conditions keeps real short outages. The jump-only rule (S2) flags about 5,000 readings a year, including Harris's true 1,328,310 between two dropouts, and Hurricane Ian readings in Sarasota at 20% of customers.

  | Candidate | 2022 readings (counties) | 2023 | 2024 | Cochise | Real outages hit |
  |---|---|---|---|---|---|
  | **S1: above customers and 10x both neighbours (chosen)** | **1 (1)** | **1 (1)** | **3 (3)** | **Yes** | None seen |
  | S2: 10x both neighbours and ≥ 1,000 | 5,183 (993) | 4,944 (1,006) | 4,976 (995) | Yes | Many (Harris, Ian) |
  | S3: above customers and 2x both neighbours | 2 (2) | 4 (4) | 6 (5) | Yes | Not checked |
  | S4: above 2x customers, any reading | 115 (2) | 46 (3) | 1,201 (12) | Yes | See D-028 |

- **Rows affected:** 3 readings, 06051 Mono (2023), 48267 Kimble and 04003 Cochise (2024). The candidate table above is the Phase 4 comparison and is kept as it was measured.

## D-028: Readings above twice the customer count are implausible (**Decided**)

- **What the data shows:** Besides single spikes, some counties report more than twice their customers for hours. In 2024 Austin TX has 523 such readings (max 126,963 vs 10,181 customers), Waller TX 258 (121,248 vs 19,624), Polk TX 187, Rutherford NC 123 and more. Most are in Texas during Beryl, which suggests customers misattributed between neighbouring counties.
- **Decided:**
  - Silver flags every reading above 2x the county's denominator as `is_implausible`. Its value is kept for audit.
  - Implausible readings are excluded from peaks, customer-hours and per-1,000 metrics, like spikes.
  - Events that contain them stay in the gold events table, with an `implausible_readings` flag (true when at least one reading was excluded), so the event list stays complete and the affected events are visible.
  - Readings between 1x and 2x the denominator are not implausible. They are capped (D-024).
- **Why:** Capping would report Austin County as 100% out for over 130 hours with numbers that cannot be checked. Dropping the events would hide that something happened. Flagging keeps both the event and the warning.
- **Rows affected (final D-021 denominators, adjacent-slot spikes):** 118 readings in 3 counties (2022), 50 in 3 (2023), 1,214 in 12 (2024). The earlier 1,215 in 13 counted Cochise here too. Cochise is now a spike only (D-035).

## D-029: Territories: FEMA Region II, census region 'Territory', and Puerto Rico regions (**Decided**)

- **What is decided:** Puerto Rico (72) and the US Virgin Islands (78) get FEMA Region II and census region 'Territory' in the reference tables.
- **Correction to D-015 row 12 and the profile:** Puerto Rico is not partially covered. Its 6-7 "counties" are LUMA's operating regions (Arecibo, Bayamón, Caguas, Carolina, Mayagüez, Ponce, San Juan), each filed under the FIPS of the municipio it is named after. Their 2024 `total_customers` sum to 1,485,249, against an MCC island total of 1,485,262 (a difference of 13), and the largest simultaneous outage (1,490,018, Hurricane Fiona 2022) is the whole island. Carolina appears only in 2022 (7 regions). 2023-2024 have 6, still summing to the island total. USVI is complete at county level. St. Croix, St. Thomas and St. John all appear, with 2024 totals equal to MCC (56,307).
- **Decided:**
  - Puerto Rico is included in national and state totals and in state-level rankings.
  - Its state denominator is the island total of 1,485,249, the sum of the 2024 region `total_customers`. This follows D-021's "2024 first" rule. The MCC island total of 1,485,262 is the fallback.
  - Its region rows are excluded from county-level rankings and county maps, with the footnote "Puerto Rico is reported by utility region, not municipio."
  - Silver keeps a `pr_region` column (the region name, e.g. "San Juan") on Puerto Rico rows and NULL elsewhere. It was called `luma_region` here before D-034.
- **Why:** A municipio map would paint the whole San Juan region's outages onto one municipio and divide them by that municipio's customers, inflating per-1,000 figures several times. At island level the regions add up to the full customer base, so state-level numbers are sound.
- **Note:** Carolina (72031) appears only in 2022, when it uses the MCC fallback denominator (D-021). That value is municipio-level, which is one more reason Puerto Rico regions never enter county-level metrics.
- **Rows affected:** 236,421 (2022), 205,455 (2023), 207,967 (2024) Puerto Rico rows. USVI rows are treated like any county.

## D-030: Coverage claims for 2023 and 2024

- **What:** ORNL coverage (`coverage_history.csv`) and DQI end in 2022. For 2023-2024 I report no coverage percentage. I cite the 2022 figure (92.2% of customers covered nationally, maximum) as the latest official number. Year-over-year comparisons use only the 3,055 counties present in all three years and are worded as "in reporting counties". I never describe a national change in outages as a trend without that caveat.
- **Why:** Without coverage figures, an increase in reported outages could be a coverage increase. County counts are stable (3,057 / 3,058 / 3,061), which supports comparisons on a fixed county panel, but they do not show whether coverage within each county changed.
- **Rows affected:** none modified. 8 county-years fall outside the fixed panel.

## D-031: Order of the cleaning rules

- **What:** Silver applies the reading-level rules in this fixed order. Each step sees the result of the one before.
  1. **Normalize.** Rename columns (D-018), pad FIPS (D-019), floor off-grid timestamps (D-020) and attach the denominator (D-021, D-022). Choosing the denominator needs one pass of steps 2 to 4 against the 2024 value first (the D-021 safeguard). The later steps then run against the final denominator.
  2. **Dropouts** (D-026). Flag `is_dropout`.
  3. **Spikes** (D-027). Flag `is_spike`, looking only at readings not already flagged as dropouts.
  4. **Implausible readings** (D-028). Flag `is_implausible` for readings above 2x the denominator that are not already dropouts or spikes.
  5. **Shared-slot plateaus** (D-148). Flag `is_plateau` for readings in a run that several counties of one state share, when they are not already dropouts, spikes or implausible.
  6. **Overcount flag and cap** (D-024). Flag `is_overcount` and use `LEAST(customers_out, denominator)` in metrics, for the remaining valid readings. So each reading carries at most one flag (D-035).

  Gold then builds events from valid readings and applies the ranking floor (D-023) and territory rules (D-029). Under D-025, zeros end events, gaps up to 1 hour are bridged and nationwide gaps never split.
- **Why:** The order changes results. Harris TX on 2024-07-09 flips 1,338,147 → 3,161 → 1,328,310 → 3,161. Dropout detection first removes the false lows. A spike rule run first would see 1,328,310 as a one-reading jump between two low values and delete the true reading. Implausible readings come after spikes so one-reading errors such as Cochise keep the more specific spike label, and capping comes last because a cap would hide a value that later rules need to see.
- **Rows affected:** n/a. This entry only sets the order, and the counts are in each rule's entry.

---

## Bronze and silver build (Phase 5)

Counts below come from `scripts/test_silver_duckdb.py --all-years`, which runs `sql/databricks/02_silver.sql` in DuckDB on the raw 2022-2024 files.

## D-032: Duplicate readings keep the later collection run

- **What:** If two rows share a county and a 15-minute slot after flooring (D-020), silver keeps one. It keeps the row with the later raw timestamp, then the larger `customers_out`, then the later source file, so the choice is always the same on every rerun. Exact duplicate rows collapse to one.
- **Why:** A later run in the same slot replaced the earlier one, as the 20:31 run did on 2023-03-22. Keeping both would double the customer-hours for that slot.
- **Rows affected:** 0 in 2022-2024. The rule protects later years such as 2025, and the synthetic tests cover it.
- **Later changes:** 2025 has 121 collisions, all in Los Angeles in September (D-103). D-111 now lets the on-grid reading win, then the later raw timestamp as before. No event changed.

## D-033: Layout of dim_county_customers

- **What:** The table has one row per county that appears in the outage files (3,063), plus one row for the Puerto Rico island total under FIPS `72000`. Columns are `fips_code`, `customers`, `denominator_source` and `has_denominator`. `denominator_source` is `eaglei_2024`, `mcc_evidence`, `mcc_fallback` or `none` for counties, and `pr_island_2024` (or `pr_island_mcc` as the fallback) for the island row. Counties that appear only in MCC are left out.
- **Why:** A county missing from EAGLE-I is not covered, so giving it a denominator would invite a misleading zero in per-1,000 rankings. `XX000` is the usual FIPS code for a state-level total, so the island row sits in the same table with the same join key. Gold must use the `72000` row for Puerto Rico state metrics and must not sum the region rows, because the 2022 Carolina row (MCC fallback, municipio-level) overlaps the other regions.
- **Puerto Rico note for gold:** Region rows are flagged against their own region denominator. Carolina has 128 readings in 2022 above its MCC value of 68,476 (peak 99,136), and in 2024 Bayamón (37), Ponce (18) and Mayagüez (2) read above their region totals. These are overcounts (capped), not implausible, so no reading is excluded. For island totals, gold should add the raw valid readings across regions and cap against the island total instead of capping each region.
- **Rows affected:** 3,064 dimension rows. Branch counts match D-021 exactly. 3,051 counties use the 2024 value, 8 use MCC on evidence, 2 use the MCC fallback and 2 have none. The island row is 1,485,249.
- **Later changes:** D-058 added two `denominator_source` values, `mcc_referee` and `eaglei_evidence`. Puerto Rico is outside the referee, so the island row is unchanged.

## D-034: Silver column names, region columns and partitioning

- **What:** `silver_outages` has `fips_code`, `county`, `state`, `state_abbr`, `census_region`, `census_division`, `fema_region`, `pr_region`, `reading_time`, `customers_out`, `total_customers`, `year`, `source_file` and the four flags. The names `fips_code`, `reading_time` and `pr_region` replace `fips`, `interval_start_utc` (D-018) and `luma_region` (D-029). `reading_time` is UTC and carries a column comment saying so. Region columns come from `data/reference/state_regions.csv`, built by `scripts/census_regions.py` (53 rows covering 50 states, DC, PR and VI). They are joined on the first two digits of `fips_code`, never on the state name. Puerto Rico and the US Virgin Islands get census division 'Territory' as well as census region 'Territory', so no group-by on division returns NULL. The table is partitioned by `year` and `state_abbr`.
- **Why:** The new names were set in the Phase 5 plan and match the rest of the model. The two-letter code makes a short partition value without spaces. A filter on year and state then reads only the matching folders, which keeps Free Edition queries small.
- **Rows affected:** none modified. 0 rows lack a region match. 649,843 Puerto Rico rows carry `pr_region` (7 regions across the three years).
- **Later changes:** D-050 replaced the partitions with liquid clustering on the same two columns.

## D-035: Each reading gets at most one flag

- **What:** The five flags are mutually exclusive. A dropout is never also checked as a spike, a spike is never also implausible, a plateau reading is none of those three (D-148), and `is_overcount` is set only for valid readings between 1x and 2x the denominator. A reading with no flag is valid.
- **Why:** D-031 says each rule looks only at readings not flagged by an earlier rule. One flag per reading also lets gold use `NOT (is_dropout OR is_spike OR is_implausible OR is_plateau)` as the single test for a valid reading, and the counts per flag add up without overlap.
- **Rows affected:** see D-024. 0 readings carry two flags.

## D-036: Bronze tables read with explicit all-text schemas

- **What:** `sql/databricks/01_bronze.sql` creates schema `workspace.outages` and volume `workspace.outages.raw` if missing. It then builds `bronze_eaglei_2022`, `bronze_eaglei_2023`, `bronze_eaglei_2024`, `bronze_mcc` and `bronze_state_regions` with `read_files`. Each call names its columns as STRING, so nothing is inferred. `source_file` is the file name from `_metadata.file_name`, and `loaded_at` is the load time. Each table is rebuilt with `CREATE OR REPLACE`. The volume keeps the local folder layout (`eaglei/<year>/`, `eaglei/metadata/`, `reference/`).
- **Why:** An explicit schema keeps every value as the original text and applies names by position after the header line. That makes the MCC BOM harmless (D-019) and stops type inference from dropping FIPS leading zeros. The file name is stable across machines, unlike a full path. Rebuilding is safe because the raw files never change (D-006).
- **Rows affected:** none modified. Bronze holds every raw row, including the MCC `Grand Total` row and the short MCC FIPS codes.
- **Later changes:** D-045 switched the yearly files to Parquet copies, and D-047 moved the schema and volume into `00_setup.sql`.

## D-037: One silver SQL file for Databricks and DuckDB, thresholds from config

- **What:** `02_silver.sql` is written for Databricks and runs in DuckDB with one change, removing `PARTITIONED BY`, which DuckDB tables do not support. Thresholds are `${name}` placeholders filled from `config/pipeline.yml` by `scripts/sql_params.py`. A stage table holds the normalized readings with `is_dropout` and the denominator-free half of the spike rule, and it is dropped at the end of the file. `scripts/test_silver_duckdb.py` runs synthetic tests, then one month, then all years with `--all-years`.
- **Why:** Testing the exact SQL that will run on Databricks is the point of the local test. A translated copy could drift. Keeping thresholds in config means the sensitivity tests and the pipeline read the same values. The stage table lets the D-021 pre-pass and the final flags reuse one pass of window functions instead of three.
- **Rows affected:** none. All years run in about 2.5 minutes in DuckDB with the 8 GB memory limit. The synthetic tests check 68 readings and 10 denominators.
- **Later changes:** D-050 swapped `PARTITIONED BY` for `CLUSTER BY` and added an `OPTIMIZE` statement. The DuckDB test drops both. D-079 split the stage table into three, and the file drops all three at the end.

---

## Gold outage events (Phase 6)

Counts below come from `scripts/test_gold_events_duckdb.py --real` and `scripts/sensitivity_event_threshold.py`. Both run `sql/databricks/03_gold_events.sql` in DuckDB on the silver tables from `scripts/test_silver_duckdb.py --all-years`. Times are UTC.

## D-038: Collection runs number the slots the feed actually collected

- **What:** `gold_collection_runs` has one row for every 15-minute slot from the first reading to the last. A slot with no reading from any county is a nationwide feed gap (`is_feed_gap`). Collected slots get a `run_index` of 1, 2, 3 in time order, and feed gap slots get NULL. `slot_number` numbers every slot, feed gaps included.
- **Why:** Event building needs to know how many collection runs passed between two readings of a county. Counting in `run_index` skips feed gaps by design, so a gap in the whole feed can never split an event (D-025). `slot_number` measures clock time, which is what duration needs.
- **Rows affected:** 105,216 slots (35,040 / 35,040 / 35,136 in 2022 / 2023 / 2024). Feed gap slots are 3 / 16 / 41, the same as the profile in D-015.

## D-039: Event threshold share is 0.20% (**Decided**)

- **What:** A valid reading qualifies for an event when `customers_out >= GREATEST(100, CEIL(0.002 x customers))`, with customers from `dim_county_customers`. Counties without a denominator get the floor of 100. `gold_event_thresholds` keeps one threshold per county. I compared a flat 100 and shares of 0.10%, 0.15%, 0.20%, 0.25%, 0.50% and 1% with `scripts/sensitivity_event_threshold.py`. I added 0.20% to the list in config so the chosen share sits in the same comparison.
- **Why:** A flat 100 chains separate storms in big counties. It joins Helene and Milton in Pinellas FL into one 1,302-hour event and builds a 1,372.8-hour event in Los Angeles from 2022-11-13 to 2023-01-09. A share fixes that, but a share that is too high stops counting real outages. The script finds the exact share where each check flips, then compares margins. The safe range is above 0.1400% and up to 0.2632%. Its middle on a ratio scale is 0.192%, and 0.20% is the round share nearest to it. At 0.20% the margins are 1.43x to the Pinellas split, 3.17x to the Beryl split and 1.32x to losing a 10,000+ outage. The earlier build used 0.25%, which leaves only 1.05x before a 10,000+ outage stops counting. At 0.15% the Pinellas margin is only 1.07x.
- **Rows affected:** 2,381 of 3,063 counties sit at the floor of 100 (50,000 customers or fewer). The largest threshold is 7,600 in Los Angeles.

| Check | Flips above | Where |
|---|---|---|
| Pinellas FL splits Helene from Milton | 0.1400% | Quietest point 798 out on 2024-10-08 21:15, 570,020 customers |
| Harris TX splits Beryl | 0.6343% | Quietest point 11,593 out on 2024-07-18 19:45, 1,827,686 customers |
| First 10,000+ outage stops counting | 0.2632% | Los Angeles on 2022-08-08 02:00, peak 10,001, 3,799,750 customers |

| Share | Events 2022 / 2023 / 2024 | Pinellas splits | Beryl one event | 10,000+ outages lost |
|---|---|---|---|---|
| flat 100 | 223,883 / 215,801 / 223,578 | no | yes | 0 |
| 0.10% | 184,122 / 177,493 / 184,888 | no | yes | 0 |
| 0.15% | 168,608 / 162,565 / 169,592 | yes | yes | 0 |
| 0.20% | 156,469 / 151,148 / 157,879 | yes | yes | 0 |
| 0.25% | 146,817 / 141,914 / 148,670 | yes | yes | 0 |
| 0.50% | 115,048 / 111,362 / 116,792 | yes | yes | 131 |
| 1.00% | 81,551 / 79,128 / 83,491 | yes | no, 2 events | 277 |

A reference run with a flat threshold of 10,000 finds 5,938 outages that peak at 10,000 or more. Every share must keep each of them inside an event.

**Later changes:** D-058 changed 468 denominators, so I reran the sensitivity test. 0.20% still holds with the same margins (1.43x, 3.17x and 1.32x) and the same safe range. Events at 0.20% are now 158,565 / 153,123 / 159,986, and 2,401 counties sit at the floor. D-078 changed the dropout flags, and a second rerun gives the same flip points, margins and recommendation. Events at 0.20% are then 158,546 / 153,106 / 159,970.

## D-040: Event boundaries, with flagged readings skipped like feed gaps (**Decided**)

- **What:** Events are built per county from qualifying readings (D-039). A reading is valid when it has no dropout, spike, implausible or plateau flag (D-035, D-148). Each qualifying reading is compared with the previous one in the same county with LAG. The counted gap between them is the collected slots in between minus the flagged readings in between. A new event starts when the counted gap is more than 4 slots or when a valid zero sits in between. A running SUM of those starts numbers the events. Valid readings below the threshold count like missing slots.
- **Why:** This applies D-025 in SQL. Up to one hour of missing readings stays inside the event, an explicit zero ends it, and feed gaps never count because they have no `run_index` (D-038). A flagged reading is a bad reading, not a sign that the outage ended, so I skip it the same way as a feed gap. The other option was to skip only dropouts and count spikes and implausible readings as missing. At 0.25% the two options differ in 8 counties and give the same customer-hours. Skipping all flags gives 437,401 events, 11 with implausible readings inside. Skipping only dropouts gives 437,411 events, 3 with implausible readings inside. Austin County TX shows the difference in the May 2024 derecho. Skipping all flags keeps one 168-hour event, and the other option splits it into a 1-hour and a 33-hour event.
- **Rows affected:** 156,469 / 151,148 / 157,879 events (465,496 in total). 47 / 759 / 253 events span a feed gap, 5,875 / 5,077 / 5,221 span a dropout and 2 / 1 / 8 contain implausible readings.

## D-041: Event start, end, duration and customer-hours

- **What:** `event_start` is the first qualifying reading. `event_end` is the last qualifying reading plus 15 minutes, so the end is exclusive. `duration_hours` counts the slots from start to end, so bridged gaps and feed gaps inside an event add time. `customer_hours_lost` adds the qualifying readings only, each capped at the county denominator, times 0.25 hours. `customer_hours_lost_raw` is the same sum without the cap. `peak_customers_out` is the raw maximum. `peak_out_per_1000` caps the peak at the denominator and `customer_hours_per_1000` uses the capped customer-hours.
- **Why:** EAGLE-I timestamps mark the start of each run (D-015), so a reading at 10:00 covers 10:00 to 10:15. Durations come from slot numbers, so the SQL needs no timestamp difference function and runs the same on Databricks and DuckDB. Missing slots add no customer-hours because nothing is imputed (D-025). Valid readings below the threshold inside an event add none either. There are 75,209 of them, worth 4,171,258 customer-hours or 0.11% of the event total, so leaving them out keeps the rule simple at little cost. The raw peak stays visible for checks, and every per-1,000 value is capped (D-024).
- **Beryl note:** The top event, Harris TX in Beryl, ends at 2024-07-19 05:30. Valid zeros at 05:45 and 06:45 end it under D-025. The dropout rule does not catch them, because the slot after each zero is missing and no recovery reading follows within the hour. That morning was also the global CrowdStrike IT outage, so the zeros may be a feed problem. The cost is small. Harris had about 5,300 out at 05:15, so the Beryl event keeps 137,447,054 customer-hours and the small events after it hold under 0.1% of that.
- **Rows affected:** customer-hours are 1,084,674,859 / 891,485,147 / 1,701,246,376. The cap removes 863,490 / 54,395 / 4,408,807. The median event lasts 1.5 hours in every year, and the 95th percentile is 10.5 / 11.25 / 11.75 hours.

## D-042: Ranking eligibility, event IDs and no partitioning

- **What:** `ranking_eligible` is true only for counties with a denominator of at least 1,000 customers that are not Puerto Rico regions. Counties without a denominator are never eligible, and their per-1,000 values are NULL. `event_id` is the FIPS code, a dash and the start time as year, month, day, hour and minute, for example `48201-202407081415`. The gold event tables are not partitioned, and `gold_outage_events` carries a `year` column for filters.
- **Why:** The 1,000 floor is D-023, the no-denominator rule is D-022 and the territory rule is D-029. Puerto Rico region rows use region denominators, and the 2022 Carolina row overlaps the other regions (D-033), so they stay out of county rankings. Island totals for Puerto Rico belong to the state metrics step, which must add the raw valid region readings and cap against the `72000` row. A county cannot have two events starting in the same slot, so the ID is unique and stays the same on every rerun of the same data. The event table has 465,496 rows. Partitioning a table that small by year and state would split it into thousands of tiny files, which slows reads instead of speeding them up.
- **Rows affected:** 3,364 / 3,366 / 3,547 events are not rankable.

## D-043: DuckDB stand-ins for SEQUENCE and EXPLODE

- **What:** `03_gold_events.sql` lists every slot with the Databricks functions `SEQUENCE` and `EXPLODE`. DuckDB calls them `generate_series` and `unnest`, so `scripts/test_gold_events_duckdb.py` creates two temporary DuckDB macros with the Databricks names before it runs the file. A few other choices keep the SQL portable. The event ID is built with `TRANSLATE` and `SUBSTR` on the start time cast to text, durations come from slot numbers and computed measures are cast to DOUBLE.
- **Why:** This extends D-037. The local test should run the exact file that goes to Databricks. Two macros in the test script are smaller and safer than a second copy of the SQL.
- **Rows affected:** none. The synthetic test checks 20 counties, 23 events, 7 thresholds, 6 flat runs and the collection runs. Gold builds in about 9 seconds in DuckDB for three years.
- **Later changes:** D-079 needs the same two functions in `02_silver.sql`. The macros now live in `scripts/test_silver_duckdb.py`, and the gold test imports them from there.

## D-044: Frozen feeds are flagged, not removed (**Decided**)

- **What:** `flat_reading_hours` is the longest stretch inside an event where the qualifying readings keep exactly the same value, from the first reading of the stretch to the last. Missing slots and skipped flagged readings do not break a stretch. `config/pipeline.yml` sets `flat_reading_flag_hours` to 24. Events above it are possible frozen feeds. They stay in gold, and duration analyses must leave them out or footnote them.
- **Why:** Wilkinson MS (28157) has a 962.5-hour event from 2023-03-31 where the reading sits at 147 most of each day and 148 in the evening. A frozen feed like that inflates duration and customer-hours. I tested two removal rules at 0.20%. Treating exact repeats after the first 24 hours as missing cut customer-hours by 0.16%. It also cut 9 outages that peaked at 10,000 or more by over 1%, including Maui on 2023-08-08 by 31.7% and Fort Bend TX in the May 2024 derecho by 14.3%. A looser rule that treated values within 1% or 2 customers as repeats cut 0.60% and hit 21 large outages, including Lee FL in Ian, which fell from 560 to 341 hours. Feeds also hold one value in real storms while nothing gets restored, so removal would cut real outages along with stale ones. I chose to flag them.
- **Limits:** The measure catches exact repeats only. Wilkinson is flagged with a 39.25-hour stretch, which understates how long it was stuck. A feed that moves by a customer or two every few hours stays below the flag.
- **Rows affected:** none removed. 246 events are above 24 hours (72 / 80 / 94) in 178 counties, with 96,215,967 customer-hours or 2.6% of the event total. 33 are above 72 hours and 9 above 168 hours. The longest is Morris NJ from 2024-08-20, with one value held for 530.3 hours. McKean, Potter and Bradford PA and Wood and Hancock WV all froze within a few hours on 2024-05-08 and held for about 196 hours, which points to one upstream feed. 11 flagged events peaked at 10,000 or more, most of them in known storms such as the Maui fire, Elliott in Belknap NH and the May 2024 Houston derecho.

---

## Databricks run (Phase 8)

`scripts/run_databricks.py` converts, uploads, runs the SQL files on my Databricks Free Edition SQL warehouse (Serverless Starter Warehouse, 2X-Small) and compares the result with the DuckDB numbers above.

## D-045: Upload Parquet copies of the yearly files, every column kept as text

- **What:** Before the upload, DuckDB converts each yearly CSV to Parquet, one year at a time, into `data/raw/eaglei_parquet/<year>/eaglei_outages_<year>.parquet`. Every column is read and written as text and keeps its original name, including `sum` in 2023. Compression is zstd. Each file is written as `.part` and renamed when complete, like the downloads (D-007). `01_bronze.sql` reads these files with `format => 'parquet'` and the same explicit all-STRING schemas. `MCC.csv` and `state_regions.csv` stay CSV.
- **Why:** The three CSVs are 3,832.2 MB (1,187.6 / 1,199.8 / 1,444.8 MB) and the Parquet copies are 194.4 MB (69.8 / 70.6 / 54.0 MB), about 20 times smaller. That makes the upload faster, and Databricks reads Parquet column by column instead of parsing text. Keeping every column as text means the copy cannot change a value, so bronze still holds the raw values (D-036). Bronze `source_file` now names the Parquet file, for example `eaglei_outages_2022.parquet`, which maps one to one to the source CSV.
- **Rows affected:** none changed. The copies hold 25,796,465 / 26,101,051 / 27,701,334 rows, the same as D-011. An `EXCEPT ALL` check in both directions found 0 rows that differ between each CSV and its copy. Conversion takes 3 to 4 seconds a year.

## D-046: Volume layout and upload rule

- **What:** The runner uploads to `/Volumes/workspace/outages/raw/` with the Databricks SDK, in the same folders as on my machine. The Parquet copies go to `eaglei_parquet/<year>/`, `MCC.csv`, `coverage_history.csv` and `DQI.csv` go to `eaglei/metadata/`, and `state_regions.csv` goes to `reference/`. The two R scripts stay local. A file is skipped when the volume already holds a file of the same size.
- **Why:** The same layout keeps every path predictable (D-036). The R scripts are not part of the pipeline (D-009). The Files API does not return a checksum, so size is the cheap check. The EAGLE-I files are pinned and never change (D-006). Only `state_regions.csv` can change, and an edit that keeps the exact byte size is unlikely.
- **Rows affected:** none. 7 files and 194.4 MB uploaded in about 65 seconds. A rerun skipped all 7.

## D-047: Schema and volume in 00_setup.sql

- **What:** `CREATE SCHEMA` and `CREATE VOLUME` moved from `01_bronze.sql` to a new file, `sql/databricks/00_setup.sql`. The runner runs it right before the upload.
- **Why:** The files need the volume before they can be uploaded, and bronze needs the files. A separate setup file keeps every object in SQL and makes the order plain to see.
- **Rows affected:** n/a.

## D-048: One SQL session in UTC, a statement timeout and a schema guard

- **What:** The runner sends SQL through `databricks-sql-connector` on one session for the whole run. It renders each file with `render_sql` and runs it statement by statement with `split_statements` from `scripts/sql_params.py`. The session starts with `SET TIME ZONE 'UTC'` and `SET STATEMENT_TIMEOUT = 1800` (from config). Before each statement, the runner reads every object name after `TABLE`, `VOLUME`, `SCHEMA` or `COLUMN` and refuses the statement if the name is outside `workspace.outages`. Connection values come from `.env`, and `.env` wins over variables already set in the shell.
- **Why:** The SDK statement API runs every call in a fresh session, so `SET TIME ZONE` would not reach the next statement. `YEAR()`, the 15-minute floor and `event_id` all depend on the session time zone (D-017). The timeout stops a runaway statement before it eats the Free Edition compute quota. The guard enforces the rule that the pipeline only touches its own schema. The `.env` override fixed a real failure. Git Bash rewrites inherited variables that start with a slash, so the HTTP path reached Python as `C:/Program Files/Git/sql/1.0/warehouses/...` and the warehouse answered with HTTP 404. A fresh session on my warehouse already uses `Etc/UTC`, so on this workspace the UTC setting is a safeguard. It matters on any workspace set to another zone.
- **Rows affected:** n/a.
- **Later changes:** The guard now also reads the name after `OPTIMIZE` and `INTO`, so the quality inserts of D-085 are checked too. The runner builds by layer and runs the quality gates between layers (D-085).

## D-049: Databricks results match DuckDB exactly

- **What:** The first full run on Databricks needed no SQL changes. All 20 statements in `01_bronze.sql`, `02_silver.sql` and `03_gold_events.sql` ran as written. That includes the parts I expected to need fixes. These were `COMMENT ON COLUMN`, `PARTITIONED BY` on a create-as-select, `read_files` on Parquet with an explicit schema, `SEQUENCE` and `EXPLODE` on timestamps, `QUALIFY`, named windows, `ANY_VALUE` and the `TRANSLATE` event ID. The warehouse runs with ANSI mode on, where a bad cast or a division by zero fails instead of returning NULL. No statement failed, and the smallest denominator is 5, so no per-1,000 value divides by zero.
- **Run time:** bronze 38 seconds, silver 87 seconds (65 of them for the stage table) and gold 15 seconds, about 2.3 minutes in all. DuckDB on my laptop takes about 127 seconds for silver and 9 seconds for gold.
- **Comparison:** `scripts/run_databricks.py --steps compare` checks every number below against DuckDB, and every check matches exactly.

  | Check | Values (2022 / 2023 / 2024 where split) | Source |
  |---|---|---|
  | Bronze rows | 25,796,465 / 26,101,051 / 27,701,334, MCC 3,234, state regions 53 | D-011, D-019, D-034 |
  | Silver rows | 79,598,850 | D-017 |
  | Dropout readings | 24,641 / 21,584 / 23,417 | D-026 |
  | Spike readings | 0 / 1 / 2 | D-027 |
  | Implausible readings (counties) | 118 (3) / 50 (3) / 1,214 (12) | D-028 |
  | Overcount readings (counties) | 1,702 (21) / 314 (18) / 6,949 (61) | D-024 |
  | Denominator branches | 3,051 on the 2024 value, 8 on MCC evidence, 2 on the MCC fallback, 2 with none, and the island row | D-021, D-033 |
  | Harris TX and Puerto Rico denominators | 1,827,686 and 1,485,249 | D-021, D-029 |
  | Slots (feed gap slots) | 35,040 (3) / 35,040 (16) / 35,136 (41) | D-038 |
  | Thresholds | 3,063 counties, 2,381 at the floor, largest 7,600 | D-039 |
  | Events at 0.20% | 156,469 / 151,148 / 157,879 | D-040 |
  | Customer-hours | 1,084,674,859 / 891,485,147 / 1,701,246,376 | D-041 |
  | Removed by the cap | 863,490 / 54,395 / 4,408,807 | D-041 |
  | Events spanning a feed gap, a dropout, implausible readings | 47 / 759 / 253, 5,875 / 5,077 / 5,221, 2 / 1 / 8 | D-040 |
  | Events not rankable, flat over 24 hours | 3,364 / 3,366 / 3,547, 72 / 80 / 94 | D-042, D-044 |
  | Median and 95th percentile duration (hours) | 1.5 and 10.5 / 11.25 / 11.75 | D-041 |

- **10 largest events by customer-hours lost:** These come from DuckDB and match Databricks row for row. This is the first time the list is recorded here.

  | Event ID | County | Start (UTC) | Hours | Peak out | Customer-hours | Rankable |
  |---|---|---|---|---|---|---|
  | 48201-202407081415 | Harris, TX | 2024-07-08 14:15 | 255.25 | 1,660,703 | 137,447,054 | yes |
  | 72097-202209171230 | Mayagüez, PR | 2022-09-17 12:30 | 786.0 | 219,197 | 69,990,356 | no |
  | 12071-202209280645 | Lee, FL | 2022-09-28 06:45 | 559.75 | 456,573 | 66,586,434 | yes |
  | 72113-202209171915 | Ponce, PR | 2022-09-17 19:15 | 755.25 | 210,593 | 60,311,708 | no |
  | 72025-202209170345 | Caguas, PR | 2022-09-17 03:45 | 620.75 | 243,802 | 51,625,402 | no |
  | 72013-202209170945 | Arecibo, PR | 2022-09-17 09:45 | 592.25 | 191,803 | 39,769,925 | no |
  | 12103-202410091145 | Pinellas, FL | 2024-10-09 11:45 | 238.5 | 449,310 | 39,215,051 | yes |
  | 45045-202409270315 | Greenville, SC | 2024-09-27 03:15 | 310.0 | 270,050 | 33,813,040 | yes |
  | 48201-202405162315 | Harris, TX | 2024-05-16 23:15 | 179.0 | 502,077 | 29,732,815 | yes |
  | 45083-202409270730 | Spartanburg, SC | 2024-09-27 07:30 | 297.0 | 183,816 | 25,640,818 | yes |

  Four of the ten are Puerto Rico regions in Hurricane Fiona. They are LUMA regions, not municipios, so they stay out of county rankings (D-029).
- **Layout on Databricks:** `silver_outages` has 159 partitions (3 years by 53 states and territories) in 159 files, 264 MB in all. `gold_outage_events` has 8 files and 15.3 MB. Silver `source_file` holds the three Parquet file names (D-045).
- **Rows affected:** none changed. This entry records a check.
- **Later changes:** D-050 changed the silver layout to liquid clustering. D-058 changed denominators, so the gold numbers in the table above are out of date. D-066 has the current ones.

---

## Follow-ups (Phase 9a)

## D-050: Liquid clustering on silver instead of partitions

- **What:** `silver_outages` is created with `CLUSTER BY (year, state_abbr)` instead of `PARTITIONED BY (year, state_abbr)`. `02_silver.sql` runs `OPTIMIZE` on the table right after it is built. `scripts/test_silver_duckdb.py` drops both, because DuckDB has neither. The schema guard in `scripts/run_databricks.py` now also checks the table name after `OPTIMIZE`. Queries should still filter on `year` and `state_abbr`, now as clustering columns.
- **Why:** Partitions split the table into 159 small folders. The replaced version held 159 files and 117.2 MB according to the Delta table history. D-049 recorded 264 MB, and the history is the number I can check now. Databricks advises against partitions for tables under 1 TB, because many small files slow reads down. Liquid clustering keeps files at a useful size and still skips files that cannot match a filter. The clustered table has 3 files and 91.2 MB. Each file holds one year with all 53 states and territories, so a filter on one year reads one file instead of 53. A query on `year = 2024 AND state_abbr = 'TX'` passes both filters to the scan. On this run `OPTIMIZE` found nothing to do, because the write had already grouped the rows. I keep it because a later load such as 2025 may be too small to be clustered on write.
- **Incremental loads:** Overwriting one partition no longer applies. Phase 13 adds 2025 with `INSERT INTO ... REPLACE WHERE year = 2025` when it reloads a whole year, or with `MERGE` on `fips_code` and `reading_time` when it adds readings to a year already loaded. Both rewrite only the files that hold matching rows. The dropout rule looks across the turn of the year (D-026), so that load must also read the last readings of 2024.
- **Rows affected:** none changed. I reran bronze, silver and gold on Databricks, and all 43 comparison rows in `scripts/run_databricks.py --steps compare` still match DuckDB. The silver table built in 21 seconds and `OPTIMIZE` took 4 seconds. The 68 synthetic readings in the DuckDB test still pass.

---

## New sources (Phase 9a)

These entries cover the downloads and the profile of NOAA Storm Events, the NWS zone-county files, EIA Form 861 and the DOE-417 summaries for 2022-2024. The profile is in `docs/data_profile_sources.md`. No silver SQL for these sources exists yet.

## D-051: One download pattern for the four new sources

- **What:** `scripts/download_noaa_storms.py`, `download_nws_zones.py`, `download_eia861.py` and `download_oe417.py` share `scripts/download_utils.py`. Each file is written as `.part`, checked for size and content, then renamed. The content check fits the format. NOAA files are read to the end of the gzip and must have the expected header. Every NWS line must have 11 fields. EIA zips must pass a zip test and hold the expected workbooks. OE-417 files must start with the Excel signature and name their year near the top. Each source folder keeps a `_manifest.json` with the URL, size, SHA-256, server Last-Modified and times of every file. A rerun skips a file whose SHA-256 matches the manifest. A file whose bytes changed stops the script. A file I place by hand is accepted only after the same content check. When a download fails or returns the wrong content, the script stops with the URL, the page that lists it and the path to save it to. Retry settings live in `sources.download` in config.
- **Why:** None of these sources publishes a checksum, unlike Figshare for EAGLE-I (D-007). My own SHA-256 proves that later steps read the same bytes. The content check matters because the DOE-417 portal answers a missing file with HTTP 200 and a web page, so a status code alone proves nothing. The size check compares the bytes received on the wire with Content-Length. weather.gov compresses the transfer, so its Content-Length is smaller than the saved file, and my first NWS run failed on exactly that.
- **Rows affected:** n/a. 16 files downloaded (3 NOAA, 7 NWS, 3 EIA zips, 3 OE-417) and 9 workbooks extracted. A rerun skipped all of them.

## D-052: NOAA details files pinned to their creation date

- **What:** The NOAA script downloads `StormEvents_details-ftp_v1.0_d<year>_c<created>.csv.gz` with the creation date pinned in config, `20261119` for all three years. It reads the NCEI listing first. It logs a note when a newer file is listed and stops if the pinned file is gone from the listing and not on disk.
- **Why:** NCEI republishes past years under a new creation date and removes older ones after a while. Without a pin, a rerun could quietly read different rows. I compared the 2022 file created on 2026-06-25 with the one created on 2026-11-19. They differ in one row, a location label on a Marine Thunderstorm Wind event (EVENT_ID 1014015). The newer files are about 30% larger only because of a different gzip level. Uncompressed, the two 2022 files are 66,609,288 and 66,609,272 bytes.
- **Rows affected:** 69,887 / 75,593 / 69,802 rows in 2022 / 2023 / 2024. EVENT_ID is unique in each year.

## D-053: All seven NWS zone files in force during the study years

- **What:** The NWS script downloads the zone-county correlation file of every version in force from January 2022 to December 2024. That is 7 versions, bp08se21 to bp10se24, each listed in config with the date it took effect. Each file is stored under the year it took effect, for example `data/raw/nws_zones/2022/bp22mr22.dbx`.
- **Why:** NWS changes zones about twice a year, and NOAA codes each event with the zones in force on that day. The NWS page links only the two newest files, but older versions are still served at the same path. I found the version names by requesting the file for every day over about five years (1,795 dates). Nine versions exist. The two newest, bp18mr25 and bp16ap26, took effect after 2024, so I left them out. bp08se21 is included because it was in force until 2022-03-21.
- **Rows affected:** 4,623 to 4,831 lines per version. The profile shows the dated lookup finds 1,069 / 396 / 226 land zone events that the newest study file alone misses.

## D-054: EIA-861 zips kept, three workbooks extracted

- **What:** The EIA script downloads `f861<year>.zip` for each year and extracts `Reliability_<year>.xlsx`, `Sales_Ult_Cust_<year>.xlsx` and `Service_Territory_<year>.xlsx` next to it. It tries the archive path first and then the current path, because EIA moves a year to the archive when a newer one comes out. An extracted workbook is rewritten only when its size or CRC differs from the zip member.
- **Why:** EIA publishes the 861 tables only as one zip per year, so the zip is the raw file. Service territory goes beyond the plan. It is the only EIA table that lists counties, so it is how utilities can be tied to counties later.
- **Rows affected:** reliability 964 / 970 / 974 utility-state rows, sales 2,842 / 2,832 / 2,828 rows and service territory 11,872 / 11,872 / 11,866 utility-county rows, states and territories together.

## D-055: OE-417 summaries from the DOE-417 portal

- **What:** The OE-417 script downloads `<year>_Annual_Summary` from `https://doe417.pnnl.gov/summaries/`. 2022 and 2023 exist only as old binary `.xls` files and 2024 as `.xlsx`.
- **Why:** The old host, www.oe.netl.doe.gov, refused every connection from my machine. DOE's reporting portal serves the same annual tables, and I found the file path in the portal's own page code. Because the portal returns a web page with HTTP 200 for a missing file, each file must start with the Excel signature for its format and name its year in the first six rows (D-051).
- **Rows affected:** 390 / 348 / 622 events in 2022 / 2023 / 2024.

## D-056: xlrd for the old .xls files, read without pandas

- **What:** I added `xlrd` 2.0.2 as a dependency. The OE-417 and profile scripts read `.xls` with xlrd and `.xlsx` with openpyxl directly, not through `pandas.read_excel`.
- **Why:** openpyxl cannot read the binary `.xls` format of the 2022 and 2023 summaries. pandas 3.1 warns that its xlrd engine is deprecated, so code that goes through pandas would break on a later upgrade. Plain cell values are what the scripts need anyway, because the sheets have title rows, grouped headers and footers.
- **Rows affected:** n/a.

## D-057: Source profile method

- **What:** `scripts/profile_sources.py` profiles the four sources with DuckDB, using the limits in config, and writes `docs/data_profile_sources.md`. As in D-012, it rewrites only the tables between the markers, and the key findings above them are mine. Every file is read as text, and every ORDER BY has a tiebreaker. The NOAA begin time is built from `BEGIN_YEARMONTH`, `BEGIN_DAY` and `BEGIN_TIME`, and UTC is that time minus the offset in `CZ_TIMEZONE`. NOAA state codes 99 and 96 are read as Puerto Rico (72) and the Virgin Islands (78). Each zone event is looked up in the NWS version in force on its begin date. NOAA counties and NWS counties are matched to EAGLE-I on the 5-digit FIPS. EIA service territories and OE-417 areas name counties only in words, so I match them on the state and a letters-only name with suffixes like "County" and "Parish" removed.
- **Why:** Typed reads would hide the "." and "Unknown" values I need to count. `BEGIN_DATE_TIME` has a two-digit year, while the split columns are unambiguous and agree with it on every row. The UTC rule matches the documented times of Hurricane Ian's landfall and the Rolling Fork tornado to the minute. The project joins only on FIPS codes, so the name matches are measurements. They show how much a FIPS crosswalk would recover, and no pipeline step will join on names. Tiebreakers make two runs give identical tables, which I checked.
- **Rows affected:** none changed. Raw files are read only.

---

## Silver for the new sources (Phase 9b)

The counts below come from `scripts/test_silver_duckdb.py --all-years`, `scripts/test_gold_events_duckdb.py --real`, `scripts/sensitivity_event_threshold.py`, `scripts/denominator_referee.py` and `scripts/test_sources_duckdb.py --real`. D-066 records the Databricks run. Times are UTC.

## D-058: EIA referees the 2024 customer counts in states where they run high (**Decided**)

- **What:** EIA-861 state customer totals now check the D-021 denominators. A state becomes a referee state when its summed 2024 `total_customers` is more than 10% above the EIA count and MCC is closer to EIA than that sum. Puerto Rico stays out, because EAGLE-I reports it by LUMA region (D-029). Inside a referee state each county is decided again.
  1. It keeps its 2024 value when that value is larger than MCC and a clean reading also exceeds MCC (`eaglei_evidence`).
  2. Otherwise it takes MCC (`mcc_referee`).
  3. A county with no MCC value keeps its 2024 value (`eaglei_fallback`). No such county exists in 2022-2024.

  Counties in all other states follow D-021 as before. Clean readings are the ones the D-021 safeguard counts. The EIA count adds `TOTAL / Customers / Count` over Parts A, B and D for 2024. It leaves out 'Behind the Meter' owners and keeps the Adjustment rows (D-059). The 10% margin is `eia_referee_max_excess` in config. This entry locks D-021.
- **Why:** The profile found 2024 values far above EIA in some states (finding 1 in `docs/data_profile_sources.md`). Massachusetts is 2.08 times EIA and South Carolina 1.93 times. A denominator that is too large makes outages per 1,000 customers too small, so those states would look more reliable than they are. EIA is the official count, but it is kept by utility and state, not by county. So EIA decides which states to fix and MCC gives the county split. The second condition keeps a state on its 2024 values when MCC is even further off. North Carolina is that case, with MCC at 0.31 times EIA. The county rule is the D-021 idea turned around. A county cannot have more customers out than customers, so a clean reading above MCC proves MCC is too small there.
- **States checked:** 13 states differ from EIA by more than 10%, and 9 of them switch. NC stays because MCC is further from EIA. DC, NE and AK are below EIA, not above.

  | State | EIA 2024 | EAGLE-I 2024 | / EIA | MCC | / EIA | Denominator before | After | Change | Counties to MCC | Kept on evidence |
  |---|---|---|---|---|---|---|---|---|---|---|
  | MA | 3,273,330 | 6,799,970 | 2.08 | 3,298,434 | 1.01 | 6,799,970 | 3,304,205 | -51.4% | 13 | 1 |
  | SC | 2,991,209 | 5,758,961 | 1.93 | 2,832,284 | 0.95 | 5,758,961 | 3,339,926 | -42.0% | 36 | 10 |
  | HI | 484,669 | 668,078 | 1.38 | 504,268 | 1.04 | 668,078 | 504,268 | -24.5% | 5 | 0 |
  | MO | 3,347,315 | 4,321,653 | 1.29 | 2,892,799 | 0.86 | 4,321,653 | 2,946,233 | -31.8% | 110 | 5 |
  | SD | 516,156 | 658,178 | 1.28 | 471,806 | 0.91 | 658,178 | 480,157 | -27.0% | 60 | 6 |
  | NC | 5,827,707 | 7,115,460 | 1.22 | 1,821,437 | 0.31 | 7,115,460 | 7,115,460 | 0.0% | 0 | 0 |
  | VA | 4,103,962 | 4,915,491 | 1.20 | 3,962,973 | 0.97 | 4,917,081 | 4,046,465 | -17.7% | 109 | 23 |
  | FL | 11,746,863 | 14,032,596 | 1.19 | 11,192,057 | 0.95 | 14,032,596 | 11,627,878 | -17.1% | 58 | 9 |
  | DE | 531,590 | 627,374 | 1.18 | 508,412 | 0.96 | 627,374 | 508,412 | -19.0% | 3 | 0 |
  | OK | 2,197,270 | 2,481,257 | 1.13 | 2,066,485 | 0.94 | 2,481,257 | 2,073,995 | -16.4% | 75 | 2 |
  | DC | 345,680 | 308,844 | 0.89 | 325,122 | 0.94 | 308,844 | 308,844 | 0.0% | 0 | 0 |
  | NE | 1,131,588 | 977,635 | 0.86 | 1,036,741 | 0.92 | 977,635 | 977,635 | 0.0% | 0 | 0 |
  | AK | 356,597 | 267,310 | 0.75 | 335,515 | 0.94 | 272,779 | 272,779 | 0.0% | 0 | 0 |

- **SAIDI check:** I rebuilt a SAIDI for each state from EAGLE-I as valid readings times 15 minutes per year over 2022-2024. I divided it by each customer count and compared it with the customer-weighted EIA SAIDI with major event days. EAGLE-I misses short outages and EIA misses utilities that do not report, so the two should be close but not equal. In the nine switched states the ratio per EIA customer is 0.90 to 1.36. That sits inside the range of the states that do not switch, which is 0.81 to 1.41 apart from DC (2.34) and ND (0.54). Per 2024 customer SC falls to 0.46 and MA to 0.58, far below every other state. In HI, SD and DE the 2024 counts give a ratio near 1.0, so the SAIDI check alone would not switch them. Their customer totals do.

  | State | EIA SAIDI (minutes) | Ratio per EIA customer | Ratio per 2024 customer | Ratio per MCC customer |
  |---|---|---|---|---|
  | HI | 333 | 1.36 | 0.99 | 1.31 |
  | SD | 161 | 1.31 | 1.01 | 1.41 |
  | MA | 173 | 1.21 | 0.58 | 1.20 |
  | DE | 102 | 1.19 | 0.99 | 1.23 |
  | VA | 411 | 1.08 | 0.90 | 1.11 |
  | FL | 877 | 1.08 | 0.89 | 1.11 |
  | MO | 248 | 1.04 | 0.80 | 1.20 |
  | OK | 454 | 0.94 | 0.82 | 0.99 |
  | SC | 1,227 | 0.90 | 0.46 | 0.93 |

- **Rankings before and after:** "Before" has the referee off and "after" has it on. Both use the 0.20% event threshold. The measure is customer-hours lost in events per 1,000 customers per year, averaged over 2022-2024. The same 25 states make the top 25 both times. SC moves from 12th to 5th, and FL stays 6th with a higher value. OK, VA and HI each move up two places. The others move down one to three places only because those states passed them. Their values do not change.

  | Rank | Before | Value | After | Value |
  |---|---|---|---|---|
  | 1 | PR | 101,878 | PR | 101,878 |
  | 2 | VI | 66,925 | VI | 66,925 |
  | 3 | ME | 29,975 | ME | 29,975 |
  | 4 | WV | 16,457 | WV | 16,457 |
  | 5 | MI | 12,684 | SC | 15,618 |
  | 6 | FL | 12,081 | FL | 14,651 |
  | 7 | VT | 10,889 | MI | 12,684 |
  | 8 | GA | 10,623 | VT | 10,889 |
  | 9 | TX | 9,794 | GA | 10,623 |
  | 10 | LA | 9,578 | TX | 9,794 |
  | 11 | NH | 9,385 | LA | 9,578 |
  | 12 | SC | 8,971 | NH | 9,385 |
  | 13 | KY | 8,759 | KY | 8,759 |
  | 14 | AK | 8,419 | AK | 8,419 |
  | 15 | AR | 7,998 | AR | 7,998 |
  | 16 | NC | 7,829 | NC | 7,829 |
  | 17 | TN | 7,006 | TN | 7,006 |
  | 18 | MS | 6,981 | MS | 6,981 |
  | 19 | OH | 6,799 | OH | 6,799 |
  | 20 | OR | 6,032 | OK | 6,618 |
  | 21 | WA | 5,949 | VA | 6,484 |
  | 22 | OK | 5,501 | HI | 6,334 |
  | 23 | VA | 5,322 | OR | 6,032 |
  | 24 | HI | 4,684 | WA | 5,949 |
  | 25 | IN | 4,272 | IN | 4,272 |

  The county top 25 uses ranking-eligible counties only. 24 counties stay in it with the same values. Suwannee FL (`mcc_referee`) comes in at 19th from 68th, and Wilkinson MS drops out from 25th. Wilkinson is the frozen feed in D-044.

  | Rank | Before | Value | After | Value |
  |---|---|---|---|---|
  | 1 | Yancey NC | 168,700 | Yancey NC | 168,700 |
  | 2 | Mitchell NC | 136,431 | Mitchell NC | 136,431 |
  | 3 | Atkinson GA | 131,822 | Atkinson GA | 131,822 |
  | 4 | Jeff Davis GA | 104,832 | Jeff Davis GA | 104,832 |
  | 5 | St. John VI | 98,059 | St. John VI | 98,059 |
  | 6 | Hamilton NY | 90,585 | Hamilton NY | 90,585 |
  | 7 | St. Thomas VI | 87,902 | St. Thomas VI | 87,902 |
  | 8 | Austin TX | 84,804 | Austin TX | 84,804 |
  | 9 | Madison FL | 81,467 | Madison FL | 81,467 |
  | 10 | Taylor FL | 80,376 | Taylor FL | 80,376 |
  | 11 | Waller TX | 80,055 | Waller TX | 80,055 |
  | 12 | Appling GA | 79,438 | Appling GA | 79,438 |
  | 13 | Jefferson GA | 76,288 | Jefferson GA | 76,288 |
  | 14 | Franklin VA | 76,039 | Franklin VA | 76,039 |
  | 15 | Coffee GA | 70,072 | Coffee GA | 70,072 |
  | 16 | Hamilton FL | 68,335 | Hamilton FL | 68,335 |
  | 17 | San Jacinto TX | 67,232 | San Jacinto TX | 67,232 |
  | 18 | Henderson NC | 67,184 | Henderson NC | 67,184 |
  | 19 | Pierce GA | 65,205 | Suwannee FL | 66,301 |
  | 20 | Lowndes GA | 64,993 | Pierce GA | 65,205 |
  | 21 | Jefferson FL | 64,694 | Lowndes GA | 64,993 |
  | 22 | Clay WV | 63,352 | Jefferson FL | 64,694 |
  | 23 | Lincoln GA | 62,329 | Clay WV | 63,352 |
  | 24 | Alcona MI | 61,104 | Lincoln GA | 62,329 |
  | 25 | Wilkinson MS | 60,814 | Alcona MI | 61,104 |

  Madison, Taylor, Hamilton and Jefferson FL and Franklin VA keep their 2024 value on evidence, so their values do not move.
- **National totals:**

  | | Before | After |
  |---|---|---|
  | Ranking-eligible counties | 3,014 | 3,008 |
  | Customers in eligible counties | 177,214,746 | 165,781,137 |
  | Event customer-hours | 3,677,406,382 | 3,685,392,782 |
  | Events | 465,496 | 471,674 |

  Six South Dakota counties fall below the 1,000-customer floor on MCC (D-023). They are Bennett, Buffalo, Campbell, Jackson, Jones and Sully. Events and customer-hours rise a little, because smaller denominators give lower event thresholds in the switched counties (D-039).
- **Known limitations:** MCC gives each county its share inside a state, and that split can be wrong in either direction. Palm Beach FL (12099) falls from 1,125,809 to MCC's 539,728. Its highest clean reading is 78,946, below both counts, so the readings cannot settle it. The Florida total now sits about 1% below EIA, but single counties like Palm Beach may still be off. Fairfax city VA (51600) shows the other side. Its 2024 value of 142,597 is far too large for a small independent city, and MCC's 12,701 is likely right. County per-1,000 values in the nine switched states carry more doubt than state values. Findings should say so for any `mcc_referee` county that ranks high, such as Suwannee FL.
- **Edge fix:** While testing I found that `is_jump` in the silver stage was NULL for each county's first and last reading, because they have no neighbour. `NOT is_jump` then dropped those readings from the clean peak. A synthetic county with a single reading showed it. A missing neighbour now counts as no jump. On the real data the branch counts and flag counts are the same with and without the fix.
- **Rows affected:** 525 counties change branch and 468 of them get a new value. 468 move from the 2024 value to MCC and 56 keep the 2024 value on evidence. Galax VA (51640) moves from `mcc_evidence` to `mcc_referee` with the same MCC value. The flag counts in D-024 to D-028 stay the same. A county moves down to MCC only when no clean reading exceeds MCC, so the smaller denominators add no overcounts. The gold numbers after the change are in D-066.
- **Later changes:** D-078 leaves every denominator as it is. It lowers Yancey NC's three-year average in the county top 25 from 168,700 to 168,600, and the order does not change.

  | Branch | Counties | Rows 2022 | Rows 2023 | Rows 2024 |
  |---|---|---|---|---|
  | 2024 `total_customers` | 2,527 | 21,219,511 | 21,397,314 | 22,823,604 |
  | 2024 value kept on evidence | 56 | 443,997 | 437,516 | 502,320 |
  | MCC on evidence (D-021) | 7 | 78,812 | 91,841 | 107,527 |
  | MCC fallback | 2 | 32,735 | 137 | 0 |
  | MCC by referee | 469 | 4,021,376 | 4,174,208 | 4,267,810 |
  | No denominator | 2 | 34 | 35 | 73 |

## D-059: EIA Adjustment rows belong in the customer count

- **What:** `scripts/profile_sources.py` now keeps EIA's Adjustment rows when it adds customers by state. Those rows have utility number 99999 and a blank owner. The old filter `"Ownership" <> 'Behind the Meter'` dropped them, because a comparison with NULL is never true. The filter is now `COALESCE("Ownership", '') <> 'Behind the Meter'`. I updated finding 1 and the customer coverage in finding 5 of `docs/data_profile_sources.md` to match.
- **Why:** The Adjustment rows stand for the small utilities that file the short form, so they are real customers. Leaving them out made EIA too small, and EAGLE-I looked further above EIA than it is. A NULL comparison drops rows without any error, which made the bug easy to miss.
- **Rows affected:** none in the pipeline. The EIA totals rise from 156,184,824 / 158,260,186 / 159,986,715 to 160,595,614 / 162,017,023 / 163,921,931. EAGLE-I goes from 1.105 to 1.078 times EIA nationally, and the states more than 10% above EIA drop from 15 to 10. The customer coverage of SAIDI reporters falls from 68.85 / 68.67 / 68.92% to 66.96 / 67.08 / 67.26%. The silver referee in D-058 and `scripts/denominator_referee.py` both use the corrected count.

## D-060: Bronze tables for the new sources

- **What:** `01_bronze.sql` now also builds nine bronze tables. Every column is STRING with an explicit schema, plus `source_file` and `loaded_at`, as in D-036.

  | Table | Source | Read as |
  |---|---|---|
  | `bronze_noaa_storm_events` | NOAA details files in `noaa_storms/<year>/` | gzip CSV with a header |
  | `bronze_nws_zone_counties` | NWS zone-county files in `nws_zones/<year>/` | pipe-separated text, no header |
  | `bronze_eia861_reliability` | `Reliability_<year>.xlsx`, states and territories sheets | Parquet copy |
  | `bronze_eia861_sales` | `Sales_Ult_Cust_<year>.xlsx`, states and territories sheets | Parquet copy |
  | `bronze_oe417_2022`, `_2023`, `_2024` | DOE-417 annual summaries | Parquet copy, one table per year |
  | `bronze_pr_municipio_regions` | `data/reference/pr_municipio_regions.csv` (D-062) | CSV |
  | `bronze_oe417_event_types` | `data/reference/oe417_event_types.csv` (D-065) | CSV |

  `scripts/convert_sources.py` writes the Parquet copies. Every cell is written as text and nothing is cleaned. Title, header and footer rows are dropped, each column gets a short name by position and `source_row` keeps the spreadsheet row number. The header labels must match the expected ones exactly, so a layout change stops the run. The runner uploads the new files in the same folders as on my machine (D-046).
- **Why:** Databricks SQL cannot read Excel files, and these workbooks spread their headers over two or three rows. Converting them once in Python gives bronze a plain table. Text cells keep the raw values, like the EAGLE-I Parquet copies (D-045). `source_row` lets every bronze row point back to its cell. OE-417 gets one table per year because its columns change every year (finding 5), and silver unions them. The NOAA and NWS files are already plain text, so bronze reads them as they are.
- **Rows affected:** none changed. Bronze holds 69,887 / 75,593 / 69,802 NOAA rows, 33,222 NWS lines across seven files, 964 / 970 / 974 reliability rows, 2,842 / 2,832 / 2,828 sales rows, 390 / 348 / 622 OE-417 rows, 78 municipios and 28 crosswalk labels.

## D-061: NOAA storm events in silver, one row per event and county (**Decided**)

- **What:** `04_silver_sources.sql` builds `silver_storm_events` with one row per NOAA event per county.
  - Times come from the split begin and end columns (D-057). UTC is the local time minus the offset written in `CZ_TIMEZONE`. So `CST-6` adds 6 hours, and the 231 rows with a daylight label like `PDT-7` use the offset they state.
  - County events (`CZ_TYPE` C) keep their county. Zone events (Z) are looked up in the NWS file in force on the local begin date. A zone missing from that file falls back to the newest of the seven files that has it. `location_source` says which of the three happened, and `zone_version` names the file used.
  - NOAA state code 99 becomes 72 (Puerto Rico) and 96 becomes 78 (Virgin Islands). Codes 80 to 95 are marine areas. Samoa (97) and Guam (98) are outside the EAGLE-I area.
  - Damage text like `2.5K` becomes whole dollars, with K, M and B for thousands, millions and billions.
  - The table keeps `event_id`, `episode_id`, `event_type`, the UTC begin and end, `cz_timezone`, damage, direct and indirect deaths and injuries, `event_county_count` and `source_file`.
  - `year` is the UTC year of the begin time, the same as in `silver_outages`.

  Events that get no county row go to `silver_storm_events_excluded` with the reason `marine_zone`, `outside_eaglei_area` or `zone_not_found`. A stage table holds the typed events for both tables and is dropped at the end.
- **Why:** EAGLE-I is in UTC (D-017), so storms must be in UTC to line up with outages. The offset each NOAA office wrote is the most direct reading of its own times. The UTC rule matches the documented times of Hurricane Ian's landfall and the Rolling Fork tornado to the minute. The NWS file in force on the event date is the one NOAA used, and the newest file alone misses 1,069 / 396 / 226 land zone events (D-053). The fallback catches the few zones the dated file does not list. One row per county is the grain that joins to `silver_outages` on FIPS. Damage, deaths and injuries belong to the whole event, so they repeat on each county row. `event_county_count` lets a sum divide them back, and the table comment says so. Four events in the 2024 file begin after 20:00 EST on 2024-12-31 and fall in 2025 UTC. They stay, so a 2025 load can match them.
- **Rows affected:** every bronze event lands in silver or in the excluded table.

  | File year | Bronze events | In silver | Marine zone | Outside area | Zone not found |
  |---|---|---|---|---|---|
  | 2022 | 69,887 | 66,846 | 2,989 | 47 | 5 |
  | 2023 | 75,593 | 72,534 | 2,994 | 53 | 12 |
  | 2024 | 69,802 | 67,147 | 2,561 | 80 | 14 |

  | File year | County events | Dated zone events | Fallback zone events | Rows |
  |---|---|---|---|---|
  | 2022 | 32,906 | 33,927 | 13 | 76,207 |
  | 2023 | 42,481 | 30,036 | 17 | 80,467 |
  | 2024 | 39,693 | 27,391 | 63 | 75,741 |

  By UTC year the table holds 76,142 / 80,532 / 75,737 rows in 2022 / 2023 / 2024 and 4 in 2025. No damage value fails to parse. Counted once per event, property damage is $49,054,157,920 and crop damage $4,465,783,680.

## D-062: Puerto Rico municipios map to LUMA regions, and storms outside EAGLE-I stay out of matches (**Decided**)

- **What:** `scripts/pr_regions.py` writes `data/reference/pr_municipio_regions.csv`. It gives each of the 78 municipios its LUMA region and the FIPS code EAGLE-I uses for that region. The rows are read off LUMA's map "LUMA Energy Operational Regions, Districts and Customer Counts", dated 2024-02-01 and filed with the Puerto Rico Energy Bureau (https://energia.pr.gov/wp-content/uploads/sites/7/2025/10/LUMA-Energy-Operational-Regions-Districts-and-Costumer-Counts.pdf). The script refuses to write the file unless the municipio counts add up to the six region totals and the island total printed on the map, and the 78 codes match the NWS file. In `silver_storm_events`, `eaglei_fips` is the region FIPS for Puerto Rico and the county FIPS everywhere else. In 2022, storms in the San Juan region also get `eaglei_fips_alt = '72031'` and `eaglei_match_approximate = true`. `eaglei_covered` is true when `eaglei_fips` is a county in `dim_county_customers`. Only covered rows may match an outage. The rest stay in silver and are counted in the quality results.
- **Why:** NOAA codes Puerto Rico by municipio, but EAGLE-I reports it by LUMA region under the FIPS code of the municipio each region is named after (D-029). Without the map no Puerto Rico county event could match. In 2022 EAGLE-I also reports Carolina apart from the San Juan region (D-033), and I cannot tell which part of the region that row covers. So 2022 San Juan region storms match both, flagged approximate. Storms in counties EAGLE-I does not cover have no readings at all, so a match there would always look like a storm with no outage. Keeping them in silver lets the quality results count them.
- **Rows affected:** by UTC year, Puerto Rico has 573 / 598 / 1,916 rows. 131 rows in 2022 carry the Carolina alternative, and all 131 are flagged approximate. 1,616 / 1,829 / 1,522 events have no covered county, and 2,163 / 2,169 / 1,788 rows are not covered.

## D-063: Utility reliability in silver with four size bands (**Decided**)

- **What:** `silver_utility_reliability` has one row per utility, state and year from the EIA-861 reliability sheets. A row reports SAIDI and SAIFI under the IEEE standard or under another standard, never both. `reporting_standard` says which, and the metric columns take that standard's values. These are SAIDI and SAIFI with and without major event days and the customer count. "." becomes NULL. Some utilities report an average customer count like 12928.4, which is rounded to whole customers. `size_band` puts the customer count into four bands set in `sources.eia861.size_bands` in config.

  | Band | Customers |
  |---|---|
  | Under 10k | fewer than 10,000 |
  | 10k to 100k | 10,000 to 99,999 |
  | 100k to 1M | 100,000 to 999,999 |
  | 1M and over | 1,000,000 or more |

  American Samoa, Guam and the Northern Mariana Islands are left out because EAGLE-I does not cover them.
- **Why:** SAIDI depends a lot on size. One long outage at a small co-op can give it a SAIDI no large utility would reach, so utility comparisons stay inside a band. Bands at powers of ten are easy to explain, and the smallest band still holds 41 utility-state rows a year. The IEEE standard and the other standards define major event days differently, so rankings must also stay inside one standard. Rounding the 40 average counts moves none of them across a band edge, and it keeps `customers` a whole number like everywhere else in the project.
- **Rows affected:** 964 / 970 / 974 bronze rows. Dropping AS, GU and MP (3 / 2 / 2) leaves 961 / 968 / 972 rows, with no repeated utility and state. IEEE covers 717 / 735 / 748 rows and other standards 244 / 233 / 224. 13 / 12 / 15 rows have an average customer count.

  | Band | 2022 | 2023 | 2024 |
  |---|---|---|---|
  | Under 10k | 136 | 139 | 138 |
  | 10k to 100k | 630 | 630 | 640 |
  | 100k to 1M | 154 | 156 | 152 |
  | 1M and over | 41 | 41 | 42 |
  | No customer count | 0 | 2 | 0 |

## D-064: OE-417 incidents in silver, with times in an assumed zone (**Decided**)

- **What:** `silver_oe417` unions the three yearly bronze tables. `incident_id` is the year and the row number in the summary, like `2024-0007`. The grain is one row per incident and state named in `Area Affected`. An incident that names no state keeps one row with no state.
  - Dates are `mm/dd/yyyy` text or Excel serial numbers. Times are fractions of a day before 2024 and `hh:mm AM/PM` after. Values like "Unknown" or "N/A" become NULL, and `restore_known` says whether a restore time exists.
  - States are found by name between separators, so Kansas never matches inside Arkansas and Virginia never inside West Virginia.
  - The summaries drop the time zone the filer chose. So times are read in the main zone of the first state named, which is the zone of most of its lines in the newest NWS file. `times_approximate` is true when the states named span more than one zone.
  - `customers_affected` and `demand_loss_mw` are numbers with commas removed. They belong to the incident and repeat on each state row, which the table comment says.
- **Why:** OE-417 can confirm a cause and the states hit, while timing comes from EAGLE-I (finding 5). An approximate UTC time is close enough to line an incident up with EAGLE-I events, and the flag keeps the doubt visible. One row per state lets the table join to state results on the state code.
- **Rows affected:**

  | Year | Incidents | State rows | No state | No start | Start in UTC | Restore known | Approximate | Customers affected |
  |---|---|---|---|---|---|---|---|---|
  | 2022 | 390 | 520 | 0 | 0 | 390 | 335 | 139 | 13,178,009 |
  | 2023 | 348 | 457 | 38 | 32 | 278 | 297 | 147 | 9,761,854 |
  | 2024 | 622 | 766 | 0 | 0 | 622 | 425 | 242 | 63,166,129 |

  The 38 incidents in 2023 with no state name a utility instead, such as "LUMA Energy". The 32 with no start have a blank begin date. The assumed zones are Chicago for 502 incidents, New York 405, Los Angeles 243, Puerto Rico 109, Denver 52 and Phoenix 11, with 38 that have none.
- **Later changes:** D-080 places the 9 LUMA Energy incidents of 2023 in Puerto Rico. 2023 now has 29 incidents with no state and 287 with a start in UTC. D-083 places 16 more incidents of 2023 in a state. 2023 now has 13 incidents with no state, 303 with a start in UTC and 157 with approximate times.

## D-065: One cause per OE-417 incident from a crosswalk (**Decided**)

- **What:** `data/reference/oe417_event_types.csv` maps the 28 event type labels in the 2022-2024 summaries to the 14 categories of the 2024 form. A report can tick several types, and the incident then takes the category with the lowest rank. Labels match without case or spaces, between separators. A report with no known label gets `Unknown`. `is_weather` marks the weather category.

  | Rank | Category | Other labels mapped to it |
  |---|---|---|
  | 1 | Weather or natural disaster | Severe Weather, Sever Weather |
  | 2 | Physical attack | Actual Physical Attack, Sabotage |
  | 3 | Threat of physical attack | |
  | 4 | Vandalism | |
  | 5 | Theft | |
  | 6 | Cyber event | Cyber event (information technology), Cyber event (operational technology) |
  | 7 | Suspicious activity | |
  | 8 | Fuel supply emergency | Fuel Supply Deficiency, the long 2024 fuel label |
  | 9 | Generator loss or failure | Generation Inadequacy, the long 2024 generator label |
  | 10 | Transmission equipment failure | Transmission Interruption, the long 2024 transmission label |
  | 11 | Failure at high voltage substation or switchyard | |
  | 12 | Operator action | System Operations, Operator action(s) |
  | 13 | Other | Distribution Interruption |
  | 14 | Unknown | |

- **Why:** The 2024 form renamed and split the event types (finding 5), so a trend across years needs one list. I used the 2024 categories because they are the current form. Weather ranks first because this project is about storms. A storm that also trips a transmission line is a weather incident for my questions. Deliberate acts come next, then equipment and operations, with Other and Unknown last. Old labels map by meaning. "Sever Weather" is a typo in the 2022 summary. The 2024 summary also uses long forms of three category names, like "Generator loss or failure not due to fuel supply interruption or deficiency or transmission failure." "Distribution Interruption" goes to Other because the 2024 form has no distribution category.
- **Rows affected:** 9 incidents list only "Additional Information/Comments" as their event type and get `Unknown`.

  | Cause | 2022 | 2023 | 2024 | Total |
  |---|---|---|---|---|
  | Weather or natural disaster | 95 | 81 | 133 | 309 |
  | Vandalism | 80 | 80 | 60 | 220 |
  | Suspicious activity | 57 | 61 | 44 | 162 |
  | Physical attack | 26 | 27 | 79 | 132 |
  | Operator action | 87 | 18 | 8 | 113 |
  | Other | 0 | 28 | 73 | 101 |
  | Generator loss or failure | 4 | 9 | 78 | 91 |
  | Unknown | 0 | 9 | 62 | 71 |
  | Transmission equipment failure | 27 | 17 | 8 | 52 |
  | Cyber event | 9 | 4 | 34 | 47 |
  | Fuel supply emergency | 5 | 1 | 14 | 20 |
  | Theft | 0 | 5 | 13 | 18 |
  | Threat of physical attack | 0 | 2 | 12 | 14 |
  | Failure at high voltage substation or switchyard | 0 | 6 | 4 | 10 |

## D-066: Databricks matches DuckDB for the new sources and the referee

- **What:** I ran `scripts/run_databricks.py` with every step. It converted the workbooks, uploaded 21 new files and ran `01_bronze.sql` to `04_silver_sources.sql` on my Free Edition warehouse. The compare step checks the D-049 numbers again with their new values and adds checks for every new table. The expected values are the DuckDB results in D-058 to D-065.
- **Fix:** The first run differed in one check. Reliability rows and standards matched, but 13 / 12 / 15 rows had no customer count on Databricks. Those utilities report an average count like 12928.4. DuckDB's `TRY_CAST` rounds that text to a whole number, while Databricks returns NULL. The rows then lost their size band. `04_silver_sources.sql` now casts the text to DOUBLE, rounds it and casts the result to BIGINT. Both engines give the same answer that way, and the DuckDB numbers did not change. The synthetic test now uses 9999.4 and 9999.6 as customer counts to check the rounding at a band edge. The sales and OE-417 counts hold no decimals, so their casts stay as they are.
- **Why:** The two engines read the same SQL but do not cast text the same way. Row counts alone would have missed this, because no row went missing. The customer sum and the band counts caught it, which is why the compare checks sums and not only rows.
- **Run time:** bronze 52 seconds, silver 116 seconds, gold 14 seconds and the new silver tables 23 seconds. That is about 3.5 minutes for the SQL.
- **Comparison:** all 104 rows of the compare step match DuckDB. The main values follow.

  | Check | Values (2022 / 2023 / 2024 where split) | Source |
  |---|---|---|
  | Denominator branches | 2,527 on the 2024 value, 56 kept on evidence, 7 on MCC evidence, 2 on the MCC fallback, 469 on MCC by referee, 2 with none, and the island row | D-058 |
  | Thresholds | 3,063 counties, 2,401 at the floor, largest 7,600 | D-039 |
  | Events at 0.20% | 158,565 / 153,123 / 159,986 | D-040 |
  | Customer-hours | 1,087,340,422 / 894,244,267 / 1,703,808,093 | D-041 |
  | Removed by the cap | 863,490 / 54,395 / 4,408,807 | D-041 |
  | Events spanning a feed gap, a dropout, implausible readings | 47 / 765 / 255, 5,957 / 5,145 / 5,294, 2 / 1 / 8 | D-040 |
  | Events not rankable, flat over 24 hours | 3,376 / 3,371 / 3,553, 74 / 82 / 95 | D-042, D-044 |
  | Median and 95th percentile duration (hours) | 1.5 and 10.5 / 11.0 / 11.75 | D-041 |
  | NOAA rows by UTC year | 76,142 / 80,532 / 75,737, and 4 in 2025 | D-061 |
  | NOAA events left out | 8,544 marine, 180 outside the area, 31 zone not found | D-061 |
  | NOAA damage, direct deaths and direct injuries | $49,054,157,920 property, $4,465,783,680 crops, 2,657 deaths, 5,982 injuries | D-061 |
  | Puerto Rico rows that also match Carolina | 131 in 2022 | D-062 |
  | Reliability rows and customers | 961 / 968 / 972, 153,094,138 / 154,766,525 / 157,053,752 | D-063 |
  | OE-417 incidents and state rows | 390 / 348 / 622, 520 / 457 / 766 | D-064 |
  | OE-417 causes and UTC times | 14 categories and 16 sample incidents | D-064, D-065 |

  Silver readings, flags, slots, the Harris and Puerto Rico denominators and the top 10 events are the same as in D-049, apart from Lee FL. Lee moved to MCC (668,566 to 628,635), so its threshold fell from 1,338 to 1,258. Its Ian event now starts 15 minutes earlier as `12071-202209280630`, with 560.0 hours and 66,587,415 customer-hours.
- **Rows affected:** 40 reliability rows get their customer count back on Databricks. Nothing else changed.

---

## Gold storm matches and reliability (Phase 9c)

The counts below come from `scripts/test_gold_storms_reliability_duckdb.py --real`, which builds the new gold tables in DuckDB and prints every check. D-067 also uses `scripts/sensitivity_event_threshold.py`. D-077 records the Databricks run. Times are UTC.

## D-067: The sensitivity script puts gold back at the configured share

- **What:** `scripts/sensitivity_event_threshold.py` now rebuilds the gold event tables at the share in config before it closes the test database.
- **Why:** The sweep used to leave `gold_outage_events` at the last share it tried, which is 1.00%. Any script that read the test database next saw the wrong events, unless I remembered to run `scripts/test_gold_events_duckdb.py --real` first. Now the order of the scripts does not matter.
- **Rows affected:** none in the pipeline. The sweep prints the same results as before, with 0.20% recommended and 1.32x as the weakest margin (D-039). Afterwards the test database holds 158,565 / 153,123 / 159,986 events again.

## D-068: A storm matches from its begin time to one hour after its end (**Decided**)

- **What:** A NOAA storm matches an outage event when both are in the same county and the storm window overlaps the event. The window runs from the storm's begin time to one hour after its end. Overlap means the window starts before the event ends and ends after the event starts. The join is on the 5-digit FIPS code. `lead_hours` (0) and `lag_hours` (1) sit in `sources.noaa_storms.match` in config.
- **Why:** The brief started from a window of 12 hours before the storm begins to its end. I tested five windows with a placebo check. It moves every storm 7 days earlier and later and matches again. A storm a week away cannot cause an outage, so whatever still matches after the move is chance. The chance share is the placebo matches divided by the real matches. The table uses the matched types of D-069.

  | Window | Events matched | Placebo | Chance share | Customer-hours matched | Placebo | Best storm begins after the outage ended |
  |---|---|---|---|---|---|---|
  | 12 h before begin to end | 7.87% | 3.33% | 0.42 | 62.49% | 29.56% | 27.76% |
  | 12 h before begin to end + 1 h | 10.04% | 3.48% | 0.35 | 66.67% | 29.68% | 21.09% |
  | 3 h before begin to end + 1 h | 8.70% | 2.35% | 0.27 | 66.28% | 28.12% | 7.27% |
  | Begin to end + 1 h | 8.14% | 1.92% | 0.24 | 66.12% | 27.60% | 0% |
  | Begin to end | 5.88% | 1.76% | 0.30 | 61.87% | 27.48% | 0% |

  The 12-hour lead mostly adds chance. It has the highest chance share, and in 27.76% of its matches the best storm only begins after the outage is over, so it cannot be the cause. Without the lead the chance share falls to 0.24, and the matched customer-hours stay close to the best window. The one-hour lag earns its place. Without it, matches fall from 8.14% to 5.88% of events and the chance share rises to 0.30. A NOAA end time marks the end of the reported weather, and damage near the end of a storm shows up in the next collection runs. I chose begin to end plus one hour.
- **Rows affected:** 38,393 of 471,674 events match (8.14%), and they hold 66.12% of the customer-hours. Most events are small and have no storm record, while most of the hours lost have one.

  | Year | Events | Matched | Events % | Customer-hours % |
  |---|---|---|---|---|
  | 2022 | 158,565 | 13,172 | 8.31 | 66.73 |
  | 2023 | 153,123 | 12,353 | 8.07 | 66.68 |
  | 2024 | 159,986 | 12,868 | 8.04 | 65.45 |

- **Later changes:** After D-078, 38,387 of 471,622 events match (8.14%), and they hold 67.28% of the customer-hours. By year that is 69.26 / 66.69 / 66.32%. The chance share stays 0.24, and the window comparison gives the same choice.

## D-069: Seventeen storm types stay out of matching (**Decided**)

- **What:** Thirteen types are left out because they carry no timing signal. They are Drought, Heat, Excessive Heat, Wildfire, Dense Fog, Frost/Freeze, Rip Current, High Surf, Sleet, Freezing Fog, Dense Smoke, Tsunami and Sneakerwave. Four more are left out because they do not damage the grid. They are Astronomical Low Tide, Funnel Cloud, Seiche and Dust Devil. The other 27 types match. The three lists sit in config, and `scripts/sql_params.py` stops the run if a type appears twice. The test warns when a matched type falls below a lift of 1.25 (`min_lift`), when a left-out type rises above it and when a NOAA type is in no list.
- **Why:** Lift is the number of events a type overlaps divided by the mean number it overlaps after the two 7-day moves of D-068. A type that overlaps as many outages a week away tells me nothing about when outages happen. Most of these records span days or weeks, so they overlap almost any outage in their county. Drought overlaps 38,878 events and still 38,300.5 after the move, a lift of 1.02. Heat is at 1.09, Excessive Heat at 1.17 and Dense Fog at 1.00. Matching every type would reach 17.55% of events instead of 8.14%, but with a chance share of 0.66. High Surf is the closest call at 1.249, just under the line, and it overlaps only 183 events. Every matched type clears the line. The lowest is Avalanche at 1.30, and the highest are Tornado at 16.92 and Thunderstorm Wind at 12.78. The four types without grid damage show high lifts only because they come with thunderstorms. A funnel cloud never reaches the ground, and the storm that brought it has its own record.
- **Wildfire shutoffs:** These cannot be matched through NOAA storm records. Wildfire has a lift of 1.04 (2,550 events real, 2,446.5 after the move), because its records span weeks. A public safety power shutoff is also a utility's choice ahead of fire weather, not storm damage, and NOAA does not record it. For analysis question 3 the planned method is to check OE-417 public safety shutoff events instead. None of the 2022-2024 summaries labels an incident as a public safety shutoff or as fire, and the crosswalk in D-065 has no such label. So that step must first find out how utilities filed their shutoffs.
- **Rows affected:** by NOAA file year, 14,641 / 17,115 / 13,237 covered storm rows have a type without a timing signal, and 262 / 225 / 296 have a type without grid damage (D-076). Every type in the covered rows is in one of the three lists.
- **Later changes:** After D-078, Drought overlaps 38,877 events and 38,299.0 after the move, and Thunderstorm Wind's lift is 12.77. The lists stay the same and the test raises no warning. D-120 reruns the test on 2022 to 2025, gives each lift an interval and locks the lists.

## D-070: The most severe storm type wins, then the larger overlap (**Decided**)

- **What:** When several storms match one event, the storm whose type comes first in `severity_order` wins. A tie goes to the larger overlap and then to the lower NOAA event id, so a rerun picks the same storm. The order runs from large systems down to the local hazards they bring.

  | Group | Types, in order |
  |---|---|
  | Tropical systems | Hurricane (Typhoon), Tropical Storm, Tropical Depression, Storm Surge/Tide |
  | Ice and winter storms | Ice Storm, Blizzard, Winter Storm |
  | Wind | Thunderstorm Wind, High Wind, Tornado |
  | Snow, cold and lesser wind | Heavy Snow, Lake-Effect Snow, Extreme Cold/Wind Chill, Strong Wind, Dust Storm |
  | Water | Flash Flood, Flood, Coastal Flood, Lakeshore Flood, Debris Flow, Heavy Rain |
  | Local and minor | Lightning, Hail, Winter Weather, Cold/Wind Chill, Avalanche, Volcanic Ashfall |

- **Why:** The brief asked for the largest overlap first. But long records with mild effects, like floods, often overlap more of an outage than the short wind report behind it. Under overlap first, Flash Flood would take 12.5% of the matched customer-hours instead of 3.4%, and Thunderstorm Wind would fall from 36.1% to 21.1%. A hurricane record stands for the whole event, while the tornado, flood and wind reports filed during it describe parts of it. So the system comes first. Ice Storm leads the winter group because ice loading brings down lines. Thunderstorm Wind comes before Tornado because wind reports cover the wider storm line, while a tornado track is narrow. Overlap still decides between storms of the same type.
- **Rows affected:** severity first changes the type of 3,073 of the 38,393 matched events, and those events hold 30.0% of the matched customer-hours. The ten types with the most matched customer-hours follow.

  | Type | Events, severity first | Customer-hours % | Events, overlap first | Customer-hours % |
  |---|---|---|---|---|
  | Thunderstorm Wind | 16,202 | 36.1 | 14,044 | 21.1 |
  | Tropical Storm | 775 | 20.4 | 705 | 11.2 |
  | Hurricane (Typhoon) | 85 | 12.2 | 76 | 10.9 |
  | High Wind | 3,111 | 10.1 | 2,926 | 7.9 |
  | Winter Storm | 3,410 | 5.9 | 3,364 | 5.8 |
  | Ice Storm | 429 | 4.6 | 413 | 4.6 |
  | Flash Flood | 2,017 | 3.4 | 2,686 | 12.5 |
  | Heavy Snow | 2,313 | 2.1 | 2,434 | 2.7 |
  | Strong Wind | 1,334 | 1.1 | 1,367 | 1.2 |
  | Tornado | 862 | 1.0 | 1,224 | 3.6 |

- **Later changes:** After D-078, severity first changes the type of 3,072 of the 38,387 matched events, and they hold 29.5% of the matched customer-hours. Tropical Storm now has 772 events and Hurricane (Typhoon) 84, because merged events count once.

## D-071: One storm row per outage event, and the gaps in NOAA

- **What:** `gold_event_storm_match` has one row for every gold event. Storms come from the covered rows of `silver_storm_events` (D-062), joined on `eaglei_fips`. In 2022 the San Juan region rows also join on `eaglei_fips_alt`, which is Carolina (72031). A storm that lists several municipios of one region counts once for that region. Each row keeps the storm type, severity rank, NOAA event and episode ids, the storm's begin and end, the overlap in hours and `candidate_storms`, which counts every storm that matched. `match_approximate` is true when the winning storm came from a flagged Puerto Rico row. An event with no storm gets the type `unmatched`, empty storm columns and 0 candidates.
- **Why:** One row per event keeps the join to `gold_outage_events` one to one, so a sum by storm type never counts an outage twice. The candidate count shows how crowded the choice was. The Harris County event in the May 2024 derecho had 20 candidates.
- **Top 10 events:**

  | Event | County | Customer-hours | Storm type | Overlap (hours) | Candidates |
  |---|---|---|---|---|---|
  | 48201-202407081415 | Harris TX | 137,447,054 | unmatched | | 0 |
  | 72097-202209171230 | Mayagüez PR | 69,990,356 | Thunderstorm Wind | 1.0 | 5 |
  | 12071-202209280630 | Lee FL | 66,587,415 | Hurricane (Typhoon) | 1.0 | 3 |
  | 72113-202209171915 | Ponce PR | 60,311,708 | Thunderstorm Wind | 1.0 | 12 |
  | 72025-202209170345 | Caguas PR | 51,625,402 | Flash Flood | 2.0 | 8 |
  | 72013-202209170945 | Arecibo PR | 39,769,925 | Thunderstorm Wind | 0.13 | 7 |
  | 12103-202410091145 | Pinellas FL | 39,215,051 | Hurricane (Typhoon) | 22.0 | 3 |
  | 45045-202409270315 | Greenville SC | 33,813,040 | Tropical Storm | 8.0 | 6 |
  | 48201-202405162315 | Harris TX | 29,732,815 | Thunderstorm Wind | 1.0 | 20 |
  | 45083-202409270730 | Spartanburg SC | 25,640,818 | Tropical Storm | 8.0 | 4 |

- **Gaps:** The largest event, Beryl in Harris County, is unmatched. No storm of a matched type overlaps it, so it has no candidate at all. The Houston forecast office filed no events for July 2024 in the NOAA file I use (D-052). Fiona's Puerto Rico events match Thunderstorm Wind and Flash Flood, because the 2022 file has no Hurricane record for Puerto Rico. Arecibo matches on only 0.13 hours of overlap. I keep NOAA as it is, so every table can be rebuilt from the source files. The findings will footnote these events instead.
- **Rows affected:** 471,674 rows. 35 matches in 2022 are approximate. All of them go to a 2022 San Juan region storm that may have hit Carolina instead.
- **Later changes:** D-078 merges Hillsborough FL's Milton event into 12057-202410091730. It enters the top 10 at 8th with 36,411,842 customer-hours and matches Hurricane (Typhoon) with 19.5 hours of overlap and 4 candidates. Greenville and Harris in May move to 9th and 10th, and Spartanburg drops out. The table now has 471,622 rows. D-081 checks the Houston gap in the test report.

## D-072: County hours per 1,000 customers come from the events (**Decided**)

- **What:** `gold_county_reliability` has one row per county and year with any reading in `silver_outages`. It adds up the gold events that start in that year. `customer_hours_lost` is their capped customer-hours (D-041). `customer_hours_per_1000` is that times 1,000 divided by the county denominator, rounded to 3 decimals. A county with readings but no event gets 0. `ranking_eligible` follows D-042, so a county needs a denominator of at least 1,000 and cannot be a Puerto Rico region. `rank_in_year` uses RANK over the eligible counties of each year. Rank 1 lost the most hours per 1,000 customers, and ties share a rank.
- **Why:** I chose the events basis over adding up every valid reading. Events already skip feed gaps, dropouts and readings under the county threshold, so a county's hours mean the same as in the event tables. The county table then adds up exactly to the events, and the state table adds up the counties. The cost is that outages under the county threshold add nothing, which D-041 already accepts inside events. RANK gives tied counties the same rank instead of ordering them by an arbitrary key.
- **Rows affected:**

  | Year | County rows | Rankable | No event | No denominator | Events | Customer-hours |
  |---|---|---|---|---|---|---|
  | 2022 | 3,057 | 3,003 | 116 | 1 | 158,565 | 1,087,340,422 |
  | 2023 | 3,058 | 3,005 | 134 | 1 | 153,123 | 894,244,267 |
  | 2024 | 3,061 | 3,007 | 113 | 2 | 159,986 | 1,703,808,093 |

  Events and customer-hours equal the gold event totals exactly. The three-year averages of the top five counties match D-058, from Yancey NC at 168,700 down to St. John VI at 98,059. The top five per year follow.

  | Year | Rank | County | Customers | Events | Customer-hours | Per 1,000 | Denominator |
  |---|---|---|---|---|---|---|---|
  | 2022 | 1 | Charlotte FL | 129,889 | 128 | 16,957,182 | 130,551.3 | mcc_referee |
  | 2022 | 2 | Franklin VA (51620) | 5,533 | 92 | 635,563 | 114,867.6 | eaglei_evidence |
  | 2022 | 3 | Lee FL | 628,635 | 134 | 68,303,540 | 108,653.7 | mcc_referee |
  | 2022 | 4 | DeSoto FL | 21,129 | 73 | 2,015,301 | 95,380.8 | mcc_referee |
  | 2022 | 5 | Alcona MI | 6,071 | 51 | 529,641 | 87,241.1 | eaglei_2024 |
  | 2023 | 1 | Austin TX | 10,181 | 609 | 1,196,317 | 117,504.8 | eaglei_2024 |
  | 2023 | 2 | Marion TX | 7,743 | 56 | 897,842 | 115,955.3 | eaglei_2024 |
  | 2023 | 3 | Mono CA | 5,586 | 68 | 644,830 | 115,436.9 | eaglei_2024 |
  | 2023 | 4 | Del Norte CA | 16,211 | 50 | 1,738,846 | 107,263.4 | eaglei_2024 |
  | 2023 | 5 | Madison FL | 13,727 | 68 | 1,386,518 | 101,006.6 | eaglei_evidence |
  | 2024 | 1 | Yancey NC | 7,907 | 27 | 3,936,914 | 497,902.4 | eaglei_2024 |
  | 2024 | 2 | Mitchell NC | 8,839 | 60 | 3,426,911 | 387,703.4 | eaglei_2024 |
  | 2024 | 3 | Atkinson GA | 4,952 | 44 | 1,745,861 | 352,556.8 | eaglei_2024 |
  | 2024 | 4 | Jeff Davis GA | 8,564 | 45 | 2,612,163 | 305,016.7 | eaglei_2024 |
  | 2024 | 5 | Appling GA | 12,491 | 49 | 2,827,231 | 226,341.4 | eaglei_2024 |

  Three of the 2022 top five are Florida counties on MCC by referee, all hit by Hurricane Ian. Their rank depends on the D-058 denominators, so the findings must footnote them as D-058 says.
- **Later changes:** After D-078, events are 158,546 / 153,106 / 159,970 and customer-hours 1,087,322,287 / 894,239,755 / 1,703,759,688. Three top five values move and no rank changes. Charlotte FL 2022 is 130,540.4, DeSoto FL 2022 is 95,307.8 with 72 events and Yancey NC 2024 is 497,603.9. Yancey's three-year average is 168,600.

## D-073: State hours per 1,000 customers, with Puerto Rico capped at the island total

- **What:** `gold_state_reliability` has one row per state and year. That makes 53 a year with DC, Puerto Rico and the Virgin Islands. A state adds up its counties that report that year and have a denominator. Customers are the sum of their denominators, and customer-hours the sum of their event customer-hours. Puerto Rico works differently. It uses the island row `72000` with 1,485,249 customers. Its customer-hours add the raw readings of all regions in each 15-minute slot, and each slot counts at most the island total. Only readings that an event counts enter the sum. These are valid readings at or above the region threshold inside a region event, and each takes the year its event started. `rank_in_year` ranks all 53 with RANK, and rank 1 lost the most hours per 1,000 customers.
- **Why:** A state ratio needs the same counties on both sides. The two counties without a denominator get the floor threshold (D-039), but they have no events in 2022-2024, so leaving them out loses nothing. Puerto Rico follows D-033 and D-042. Its region counts do not add up cleanly, because the 2022 Carolina row overlaps the other regions and some regions read above their own totals. The island total is the trusted count, so the cap belongs there. Taking the event's year keeps an outage that runs past New Year's Eve in one year, the same as in the county table.
- **Rows affected:** Puerto Rico's hours per 1,000 customers under the two caps follow.

  | Year | Region caps | Island cap (gold) | Rank |
  |---|---|---|---|
  | 2022 | 195,447.4 | 195,893.8 | 1 |
  | 2023 | 31,317.5 | 31,317.5 | 3 |
  | 2024 | 78,870.5 | 78,976.1 | 2 |

  The state totals differ from the county totals only in Puerto Rico. Customers are 165,608,791 / 165,623,886 / 165,707,192, and customer-hours 1,088,003,523 / 894,244,267 / 1,703,964,928. The top five per year follow.

  | Year | Rank | State | Customers | Customer-hours | Per 1,000 |
  |---|---|---|---|---|---|
  | 2022 | 1 | PR | 1,485,249 | 290,951,142 | 195,893.8 |
  | 2022 | 2 | VI | 56,307 | 2,392,709 | 42,494.0 |
  | 2022 | 3 | ME | 886,513 | 17,536,833 | 19,781.8 |
  | 2022 | 4 | FL | 11,627,878 | 221,890,324 | 19,082.6 |
  | 2022 | 5 | WV | 993,116 | 16,741,771 | 16,857.8 |
  | 2023 | 1 | VI | 56,307 | 2,246,598 | 39,899.1 |
  | 2023 | 2 | ME | 886,513 | 31,410,637 | 35,431.7 |
  | 2023 | 3 | PR | 1,485,249 | 46,514,341 | 31,317.5 |
  | 2023 | 4 | MI | 5,307,102 | 121,511,901 | 22,896.1 |
  | 2023 | 5 | KY | 2,445,600 | 32,802,888 | 13,413.0 |
  | 2024 | 1 | VI | 56,307 | 6,665,766 | 118,382.5 |
  | 2024 | 2 | PR | 1,485,249 | 117,299,144 | 78,976.1 |
  | 2024 | 3 | SC | 3,339,926 | 139,922,928 | 41,894.0 |
  | 2024 | 4 | ME | 886,513 | 30,771,150 | 34,710.3 |
  | 2024 | 5 | GA | 5,358,681 | 126,683,963 | 23,640.9 |

- **Later changes:** After D-078, Puerto Rico is 195,891.0 / 31,314.5 / 78,973.0 under the island cap, and Florida 2022 is 19,081.7. State customer-hours are 1,087,985,387 / 894,239,755 / 1,703,916,523. No rank changes.

## D-074: Utility SAIDI and SAIFI ranks within size band and standard

- **What:** `gold_utility_reliability` keeps every row of `silver_utility_reliability`, 2,901 in all, and adds four ranks. They cover SAIDI and SAIFI, each with and without major event days. Each rank runs within one year, reporting standard and size band (D-063), with RANK on the value from high to low. Rank 1 is the highest value, so it marks the least reliable utility in its group. Rows with no size band or no value get no rank.
- **Why:** SAIDI depends on size and on how a standard defines major event days, so a rank should only compare like with like (D-063). Ranking from the top answers the question of who has the longest outages. The two versions tell different stories. With major event days the big storms count, and without them the rank shows everyday reliability. Ties share a rank.
- **Rows affected:** every band has utilities to rank in every year.

  | Standard | Band | 2022 | 2023 | 2024 |
  |---|---|---|---|---|
  | IEEE | Under 10k | 83 | 88 | 87 |
  | IEEE | 10k to 100k | 473 | 483 | 496 |
  | IEEE | 100k to 1M | 125 | 128 | 128 |
  | IEEE | 1M and over | 36 | 36 | 37 |
  | Other | Under 10k | 53 | 51 | 51 |
  | Other | 10k to 100k | 157 | 147 | 144 |
  | Other | 100k to 1M | 29 | 28 | 24 |
  | Other | 1M and over | 5 | 5 | 5 |

  Fewer rows rank without major event days, like 78 of 83 in the 2022 IEEE Under 10k band, because some utilities leave those values blank. The two 2023 rows with no customer count have no band and no rank (D-063). The Puerto Rico Electric Power Authority ranks first on SAIDI with major event days in the IEEE 1M and over band every year, at 11,949 / 1,572 / 4,415 minutes. Other first places follow the big storms. Lee County Electric Coop FL leads the 2022 Other 100k to 1M band at 13,290 minutes in the Ian year. Altamaha EMC GA leads the 2024 IEEE 10k to 100k band at 17,313 minutes in the Helene year.

## D-075: OE-417 major incidents against large EAGLE-I days

- **What:** `gold_oe417_check` has one row per state and UTC day where either source marks a large outage.
  - An OE-417 major incident is one filed under the criterion for losing service to more than 50,000 customers. It counts in each state it names, on the UTC day it starts (D-064).
  - An EAGLE-I day is large when the peaks of the events that start that day add up to at least 50,000 customers in the state. Each peak is capped at the county denominator, and a county with several events that day counts its largest one. Puerto Rico's day is capped at the island total.
  - `confirmed_by_eaglei` says whether an OE-417 day has a large EAGLE-I day in the same state within one day. `reported_in_oe417` says the reverse. `agreement` is `both` when either is true, and otherwise `oe417_only` or `eaglei_only`.
  - The 50,000 customers and the one day sit in `sources.oe417.check` in config.
- **Why:** OE-417 is the official report, but it depends on utilities filing it. EAGLE-I is measured, but it has its own gaps. Checking each against the other at the grain they share shows how far either can be trusted. 50,000 is the OE-417 criterion itself. One day of tolerance covers the assumed time zones (D-064) and outages that build overnight. Adding county peaks overstates the state peak a little, because counties peak at different times. It keeps the rule simple and runs the same in both engines.
- **Results:**

  | Year | OE-417 days | Confirmed | Confirmed % | Large EAGLE-I days | Reported | Reported % |
  |---|---|---|---|---|---|---|
  | 2022 | 125 | 77 | 61.6 | 412 | 92 | 22.3 |
  | 2023 | 104 | 68 | 65.4 | 461 | 79 | 17.1 |
  | 2024 | 170 | 108 | 63.5 | 491 | 128 | 26.1 |
  | All | 399 | 253 | 63.4 | 1,364 | 299 | 21.9 |

  About two in three OE-417 majors show up in EAGLE-I, but only about one in five large EAGLE-I days was reported in OE-417. On the 95 days with a single-state incident and a customer count, EAGLE-I's total is a median 1.65 times the OE-417 count, with 1.16 at the 25th percentile and 2.48 at the 75th. An OE-417 report counts the customers of the entity that filed it, while EAGLE-I counts every utility in the state.
  - The largest OE-417 majors that EAGLE-I misses all name several states. The customer count covers all of them, so each state's share can stay under 50,000. The largest is Rhode Island on 2022-12-23, an incident that names six states with 500,000 customers. EAGLE-I saw 19,466 in Rhode Island that day.
  - The two largest EAGLE-I days missing from OE-417 are both in Puerto Rico. They are 2024-12-31 with 1,447,293 customers and 2022-09-17 in Fiona with 962,576. These are gaps in the summaries. The 2022 summary has no Puerto Rico incident at all, and the 2024 summary ends on December 29, before the island blackout. D-081 checks both facts in the test report. I can check whether the blackout is in the 2025 summary when I load 2025.
  - Florida on 2024-10-12 was Milton in Hillsborough County, and it came from a split event. The feed reads near zero for several hours early that day, which is longer than the one hour the dropout rule in D-026 allowed. So the Milton event ended there, and a new one started when the feed returned. D-078 fixed this, and the day is no longer large.
- **Rows affected:** 1,542 state days. 331 agree, 146 are OE-417 only and 1,065 are EAGLE-I only. 12 major incidents from 2023 are left out (D-076). One names ISO New England instead of a state, and 11 have no start time.
- **Later changes:** D-078 merges split events, and 5 large EAGLE-I days go. These are Florida on 2024-10-12 to 2024-10-15, from the Hillsborough restarts after Milton, and Puerto Rico on 2023-10-06. All five were EAGLE-I only. The table now has 1,537 state days, with 1,060 EAGLE-I only. Large EAGLE-I days are 412 / 460 / 487, 1,359 in all, and 22.0% of them were reported in OE-417. The OE-417 side does not change. D-080 places 9 LUMA Energy incidents in Puerto Rico, but none of them is a major incident, so this table stays the same.

## D-076: Quality results for the footnotes

- **What:** `gold_quality_results` has one row per check and year with a value and a description. The findings and the Power BI quality page will take their footnotes from it. NOAA counts use the year of the NOAA file. OE-417 counts use the year of the summary, and match counts the year the event started.
- **Why:** Counting NOAA rows by file year makes the left-out counts add up to the files, so they match D-061. By UTC time a few events fall in another year, like the four 2024 events that begin in 2025 (D-061). One table with a fixed shape is easy to load and easy to extend.
- **Rows affected:** 33 rows.

  | Check | 2022 | 2023 | 2024 |
  |---|---|---|---|
  | NOAA events in marine zones | 2,989 | 2,994 | 2,561 |
  | NOAA events outside the EAGLE-I area | 47 | 53 | 80 |
  | NOAA zone events whose zone is in no NWS file | 5 | 12 | 14 |
  | Storm rows in counties with no EAGLE-I readings | 2,166 | 2,166 | 1,788 |
  | Covered storm rows of a type without a timing signal | 14,641 | 17,115 | 13,237 |
  | Covered storm rows of a type without grid damage | 262 | 225 | 296 |
  | Covered storm rows of a type in no list | 0 | 0 | 0 |
  | Outage events with an approximate match | 35 | 0 | 0 |
  | OE-417 major incidents | 77 | 67 | 114 |
  | OE-417 majors that name no state | 0 | 1 | 0 |
  | OE-417 majors with no start time | 0 | 11 | 0 |

  The rows not covered differ from D-062 (2,163 / 2,169 / 1,788) only because D-062 counts by UTC year.
- **Later changes:** D-085 moves these counts, unchanged, to the footnotes section of `90_quality_checks.sql`. `gold_quality_results` now keeps every run, and these rows carry the check type `footnote`.

## D-077: Databricks matches DuckDB for the storm matches and reliability tables

- **What:** The runner's SQL step now ends with `05_gold_storms_reliability.sql`, and the compare step has ten new checks. Their expected values come from the same compare queries run on the DuckDB test database, so they are the results in D-068 to D-076. I ran `scripts/run_databricks.py --steps sql compare`, which rebuilt every table from bronze up.
- **Run time:** bronze 62 seconds, silver 92 seconds, gold events 12 seconds, the source silver tables 26 seconds and the new gold tables 22 seconds. That is about 3.6 minutes for the SQL.
- **Comparison:** all 225 rows of the compare step match DuckDB, with no fix needed. The new checks cover the matches per year and per storm type and the storm picked for each top 10 event. They also cover the county and state totals with their top five per year, the utility ranks per band, the OE-417 agreement per year and the quality results.
- **Why:** The two engines differ in small ways, so the checks compare sums, ranks and the storm picked for named events, not only row counts. Three choices keep the SQL portable. Databricks has `unix_seconds` built in, and the DuckDB test defines a macro with that name, as in D-043. Every cap is written as `LEAST(x, COALESCE(cap, x))`. Both engines skip NULLs in `LEAST`, but some engines return NULL, so the explicit form keeps the meaning wherever the SQL runs. Customer-hours are sums of quarter hours, which DOUBLE adds without rounding, so the totals do not depend on the order the rows are added in.
- **Rows affected:** none changed. Databricks now holds the six new gold tables, with 471,674 / 9,176 / 159 / 2,901 / 1,542 / 33 rows.
- **Later changes:** D-082 reran every table after D-078 and D-080. The storm match table now has 471,622 rows and the OE-417 check 1,537.

---

## Long feed dropouts (Phase 9d)

Counts below come from `scripts/sensitivity_dropout_window.py`. It rebuilds silver and gold events in DuckDB once for each rule in `eaglei.cleaning.dropout.sensitivity_rules` and prints every table in D-078. The 11 rules take about 70 minutes. A stretch is a run of dropout readings with no valid reading between them. Times are UTC.

## D-078: Large drops that stay flat may stay low for up to 8 hours (**Decided**)

- **What:** D-026 still applies to every drop. On top of it, a drop from a reading of 10,000 or more customers may stay low for up to 8 hours, from the first low to the last low, when every low reading stays below 10% of the pre-drop value. The recovery rule is the same. The slot right after the last low must reach 50% of the pre-drop value. The size test uses the raw reading, before any cap. `long_min_pre_drop_customers` (10000) and `long_max_low_span_minutes` (480) sit in `eaglei.cleaning.dropout` in config.
- **Why:** Hillsborough FL (12057) reads 210 and then 86 customers out for 4.25 hours on 2024-10-12 during Milton. The readings on either side are 439,960 and 420,870. D-026 allows one hour, so Milton split into 9 events there and the largest ranked 13th. I tested one longer window for every drop, and a longer window only for large drops that stay flat. I judged each stretch by three signs of a feed failure. The recovery comes back near the pre-drop value, at 0.75 to 1.25 times. Another county in the same state starts a stretch in the same slot. Every low reading stays below 10% of the pre-drop value, which I call flat.

  With one window for every drop, the counts follow.

  | Window | Dropout readings 2022 / 2023 / 2024 | Event change 2022 / 2023 / 2024 | Customer-hours change |
  |---|---|---|---|
  | 1 h (D-026) | 24,641 / 21,584 / 23,417 | 0 | 0 |
  | 2 h | 49,722 / 44,310 / 48,614 | -1,491 / -1,275 / -1,507 | -0.01% |
  | 4 h | 112,684 / 101,148 / 110,511 | -3,424 / -2,944 / -3,334 | -0.03% |
  | 6 h | 181,069 / 167,724 / 180,767 | -4,587 / -4,094 / -4,646 | -0.04 to -0.06% |
  | 8 h | 254,403 / 237,502 / 252,017 | -5,492 / -4,942 / -5,516 | -0.06 to -0.08% |
  | 12 h | 409,502 / 382,298 / 403,989 | -6,737 / -6,121 / -6,843 | -0.08 to -0.11% |
  | 24 h | 983,863 / 917,478 / 968,880 | -9,005 / -8,286 / -9,335 | -0.19 to -0.27% |

  The stretches 1 hour catches and the ones a 12 hour window adds follow, by pre-drop size.

  | Stretches | Pre-drop | Count | Recovery 0.75-1.25x | Recovery above 1.5x | Same slot | Flat |
  |---|---|---|---|---|---|---|
  | Caught by 1 h | 10,000+ | 545 | 89.0% | 3.1% | 58.0% | 95.6% |
  | Caught by 1 h | 1,000-9,999 | 6,352 | 63.9% | 10.6% | 27.7% | 89.8% |
  | Caught by 1 h | 100-999 | 27,133 | 56.2% | 20.2% | 21.9% | 86.9% |
  | Added by 12 h | 10,000+ | 128 | 46.1% | 6.3% | 33.6% | 59.4% |
  | Added by 12 h | 1,000-9,999 | 8,841 | 38.6% | 19.4% | 9.5% | 52.2% |
  | Added by 12 h | 100-999 | 46,224 | 28.3% | 32.5% | 7.4% | 40.8% |

  Large drops that 1 hour catches look like feed failures nearly every time. What a longer window adds is mostly small drops, and a third of those come back more than 1.5 times larger. That is a real restoration followed by a new outage. The samples include recoveries at 14.42 times the pre-drop value (4 hours), 11.37 (12 hours), and 18.31 and 6.27 (24 hours). From 4 hours one window also merges Fiona events in Ponce, and from 8 hours in Mayagüez, which changes their event IDs.

  With a longer window only for large drops that stay flat, the counts follow.

  | Rule | Dropout readings 2022 / 2023 / 2024 | Events merged 2022 / 2023 / 2024 | Customer-hours change 2022 / 2023 / 2024 |
  |---|---|---|---|
  | 1 h + 6 h | 24,871 / 21,715 / 23,689 | 18 / 11 / 8 | -18,136 / -362 / -46,496 |
  | **1 h + 8 h (chosen)** | **24,898 / 21,852 / 23,754** | **19 / 16 / 10** | **-18,136 / -4,512 / -48,406** |
  | 1 h + 12 h | 25,148 / 21,937 / 23,830 | 24 / 18 / 12 | -19,676 / -6,823 / -49,705 |
  | 1 h + 24 h | 25,776 / 22,402 / 24,768 | 31 / 23 / 24 | -57,469 / -8,351 / -75,333 |

  What each longer span adds over the one before it follows, for all years.

  | Step | New stretches | Recovery 0.75-1.25x | Below 0.75x | Same slot | Puerto Rico |
  |---|---|---|---|---|---|
  | 1 h to 6 h | 59 | 44 | 7 | 19 | 17 |
  | 6 h to 8 h | 8 | 2 | 6 | 2 | 4 |
  | 8 h to 12 h | 10 | 2 | 7 | 0 | 5 |
  | 12 h to 24 h | 26 | 15 | 8 | 6 | 14 |

  - 6 hours catches every Hillsborough stretch in Milton, which last 4.25 to 6.0 hours. It also catches Sarasota, Pinellas and Charlotte in Ian and Buncombe NC in Helene. The longest Hillsborough stretch is exactly 6.0 hours, so 6 hours leaves no margin.
  - 8 hours adds Hillsborough in Ian on 2022-09-29, stuck at 1,210 to 1,214 for 6.5 hours after 201,756. It also adds Santa Clara and Santa Cruz CA, which drop in the same slot on 2023-01-10, Hunterdon NJ and four Puerto Rico regions that come back at about half.
  - 12 hours adds ten stretches, none in the same slot as another county, and seven come back below 0.75 times. They look more like restoration or Puerto Rico load shedding than a broken feed.
  - 24 hours adds the DTE failure below and 14 more Puerto Rico stretches.

  I chose 8 hours. It covers Milton with two hours to spare and fixes the Ian split in the same county. The steps past it add mostly doubtful cases.
- **Known miss:** DTE in Michigan on 2022-08-30. Wayne, Oakland, Macomb, Washtenaw and Livingston start a low stretch in the same slot at 21:45 and stay low for 17.5 hours. Wayne reads 0 after 231,164 and comes back at 209,957. Only the 24 hour rule catches it. Those events stay split, and the findings will footnote them.
- **Top 20:** The same 20 counties stay in the top 20. Hillsborough's Milton event 12057-202410091730 becomes one 208.5 hour event and moves from 13th to 8th, from 21,489,999 to 36,411,842 customer-hours. Sarasota's two Ian events merge into 12115-202209280600, which ranks 14th with 21.43 million. Spartanburg SC drops from 10th to 11th. The Puerto Rico Fiona events keep their IDs.
- **Rows affected:** Dropout readings rise to 24,898 / 21,852 / 23,754, which is 257 / 268 / 337 more than D-026 alone. Spike, implausible and overcount flags and every denominator stay the same. Events fall to 158,546 / 153,106 / 159,970, 52 fewer in all, and customer-hours to 1,087,322,287 / 894,239,755 / 1,703,759,688. Yancey NC has 7,907 customers but qualifies, because its Helene readings run above its denominator. On 2024-09-30 it holds at 472 for 4.75 hours between two readings of 11,897, which is a stuck feed. The 0.20% event threshold still holds with the same flip points and margins (D-039).
- **Effects on the later tables:**

  | Measure | Before | After |
  |---|---|---|
  | Events matched to a storm (D-068) | 38,393 (8.14%) | 38,387 (8.14%) |
  | Matched customer-hours (D-068) | 66.12% | 67.28% |
  | Types changed by severity first (D-070) | 3,073 (30.0%) | 3,072 (29.5%) |
  | Yancey NC three-year average per 1,000 (D-072) | 168,700 | 168,600 |
  | Puerto Rico per 1,000, island cap (D-073) | 195,893.8 / 31,317.5 / 78,976.1 | 195,891.0 / 31,314.5 / 78,973.0 |
  | Large EAGLE-I days (D-075) | 1,364 | 1,359 |
  | Rows in `gold_oe417_check` (D-075) | 1,542 | 1,537 |

  Matched customer-hours rise because a merged event matches as a whole. Hours that started after a storm record ended now belong to an event that overlaps the storm. No rank in the county or state tables changes.

## D-079: The dropout step looks ahead by time slot, in its own stage table

- **What:** `02_silver.sql` now builds three stage tables. `silver_readings_stage` holds the normalized readings with the reading before and after each one. `silver_dropouts_stage` holds the dropout readings. `silver_outages_stage` adds `is_dropout` and the first half of the spike rule. For each first low reading the dropout step lists every 15-minute slot up to the longest span that drop may use, with `SEQUENCE` and `EXPLODE`, and joins the readings on county and time. The file drops all three stage tables at the end. `scripts/sql_params.py` checks that both spans are whole intervals and that the long span is not below the short one. The silver test defines the two DuckDB macros of D-043.
- **Why:** The old step read the next five readings with `LEAD`, which reaches 75 minutes at most. An 8 hour span would need 33 `LEAD` columns. Joining slots by time also handles missing slots inside the low period without counting rows. The stage split fixes a memory problem in DuckDB. With the dropouts as a CTE, DuckDB guessed their size many times too high. It then built the three joins on the 80 million readings and ran out of memory. As a table its row count is known, and DuckDB builds the joins on the small side.
- **Rows affected:** none by itself. With both spans at 60 minutes the new SQL gives the same flags, denominators and events as the old one. I compared them row for row with `EXCEPT ALL` in both directions. On all years in DuckDB the three stages take about 80, 1 and 12 seconds. The synthetic silver test has six new cases in Brazoria TX, built from the config values. They check a small drop at and just past the short span, a large flat drop at and just past the long span, and a large drop that is not flat at and just past the short span.

## D-080: A utility that works in one state gives an OE-417 incident its state (**Decided**)

- **What:** `data/reference/oe417_utility_states.csv` maps utility names to a state. It holds one row, LUMA Energy to PR. `01_bronze.sql` loads it as `bronze_oe417_utility_states`. In `silver_oe417`, an incident whose area names no state takes the state of a utility it names. Utility names are matched the same way as state names (D-064). An incident that names a state never uses the file.
- **Why:** The 2023 summary files 9 incidents in December under "LUMA Energy" with no state. LUMA operates only in Puerto Rico, so their state is a fact, not a guess. A reference file keeps the mapping visible and easy to extend. Other 2023 areas also name only a utility, like Austin Energy, Oncor, Con Edison, Pacific Gas and Electric and Tampa Electric. I left them out for now.
- **Rows affected:** 9 incidents in 2023 move from no state to Puerto Rico, with times read in Puerto Rico time. 2023 now has 29 incidents with no state instead of 38, and 287 with a start in UTC instead of 278. None of the 9 is a major incident. Seven are filed for firm load shedding of 100 MW or more and two for an uncontrolled loss of 300 MW or more. So the D-075 check and the D-076 quality counts stay the same. Two of them fall on days that EAGLE-I marks large in Puerto Rico, 2023-12-15 and 2023-12-16. Those days stay EAGLE-I only, because the check counts only major incidents. The synthetic test now expects the LUMA case in Puerto Rico and keeps an Austin Energy case with no state.
- **Later changes:** D-083 adds 12 more single-state utilities to the file. The synthetic Austin Energy case now goes to Texas, and Otter Tail Power is the case with no state.

## D-081: The test report checks the NOAA and OE-417 gaps

- **What:** `scripts/test_gold_storms_reliability_duckdb.py --real` prints two more tables and fails when either fact changes. The first counts rows from the Houston forecast office (HGX) in each local begin month of 2024, from `bronze_noaa_storm_events`. The second counts OE-417 incidents per summary year. It shows the Puerto Rico incidents, how many of them get their state from the utility name (D-080), how many begin in September, incidents that name LUMA, PREPA or Puerto Rico but have no state, and the last local start date.
- **Why:** D-071 and D-075 stated these gaps from one-off queries. A claim in the findings should come from a file anyone can rerun.
- **Results:** HGX filed 49, 18, 69, 63, 220 and 43 rows from January to June 2024, none in July and 6 in August. The 2022 summary has no Puerto Rico incident at all. The 2023 summary has none filed under the state, and its 9 LUMA Energy incidents reach Puerto Rico only through D-080. The 2024 summary has 109, 10 of them in September, and its last incident starts on 2024-12-29. This corrects D-075, which said only that the 2022 summary had no Puerto Rico incident in September.
- **Rows affected:** none.

## D-082: Databricks matches DuckDB after the dropout and utility changes

- **What:** I ran `scripts/run_databricks.py --steps upload sql compare`. The upload sent only the new `oe417_utility_states.csv` and skipped the 28 files already in the volume. The SQL step rebuilt every table in `workspace.outages` from bronze up. The expected values in the compare step come from the same queries run on the DuckDB test database after D-078 and D-080.
- **Run time:** bronze 62 seconds, silver 94 seconds, gold events 11 seconds, the source silver tables 27 seconds and the storm and reliability tables 21 seconds. That is about 3.6 minutes, the same as before D-079. The three silver stages take 50, 9 and 6 seconds on Databricks.
- **Comparison:** all 227 rows of the compare step match DuckDB, with no fix needed. The two new rows are the row count of the new bronze table and the first Puerto Rico incident of 2023 in the OE-417 time check. That is 2023-0333, which starts at 2023-12-15 17:53 UTC.
- **Rows affected:** none beyond D-078 and D-080. Databricks now holds 471,622 events and storm matches and 1,537 OE-417 check rows.

---

## Quality gates, config and a task runner (Phase 10)

## D-083: Single-state utilities give OE-417 incidents their state (**Decided**)

- **What:** `data/reference/oe417_utility_states.csv` now has 13 rows. Besides LUMA Energy, it maps 12 utility names to the one state each serves.
  - Austin Energy, Oncor Electric Delivery and the Lower Colorado River Authority go to TX.
  - Consolidated Edison of New York and New York State Electric & Gas go to NY.
  - Pacific Gas and Electric goes to CA. It is listed under both spellings the summary uses.
  - Consumers Energy goes to MI, Seminole Electric Cooperative and Tampa Electric to FL, Tucson Electric Power to AZ and NV Energy to NV.

  The name in the file is the part of the area text before any comma, because names match between separators (D-064). So Con Edison is listed without ", Inc.". `silver_oe417` now also gives an incident one row per state when its area names two utilities of the same state.
- **Why:** These areas name a utility and no state, like LUMA Energy in D-080. Each of these utilities serves customers in one state only, so the state is a fact. I left out the names that work in several states. They are Bonneville Power Administration, PacifiCorp, American Electric Power, FirstEnergy Solutions, ISO New England, Otter Tail Power, WEC Energy Group, the Western Area Power Administration and Orsted. I also left out Apex Generating Station and GenOn New Castle. They are single power plants, and the rule is for utilities. Without the new guard, an area that names Austin Energy and Oncor together would give its incident two Texas rows and a state count of 2. The synthetic test checks that case, Con Edison before the comma, and Otter Tail Power, which keeps no state.
- **Rows affected:** 16 incidents, all from December 2023, move from no state to a state. They are TX 4, FL 3, NY 3, CA 2, MI 2, AZ 1 and NV 1.

  | 2023 | Before | After |
  |---|---|---|
  | Incidents with no state | 29 | 13 |
  | Start in UTC | 287 | 303 |
  | Approximate times | 147 | 157 |
  | State rows | 457 | 457 |
  | Customers affected | 9,761,854 | 9,761,854 |

  The ten new approximate times are in Texas, Florida, Michigan and Arizona, where the NWS file puts counties in two zones. Across all years the assumed zones are now Chicago 506, New York 413, Los Angeles 246, Puerto Rico 118, Denver 52 and Phoenix 12, with 13 that have none.
- **Effect on the OE-417 check:** none. I rebuilt `gold_oe417_check` and the D-076 counts. None of the 16 incidents was filed under the 50,000-customer criterion. They were filed for physical attacks and threats, damage, a cyber incident, lost control center monitoring, an evacuation and a transmission loss. The check still has 1,537 state days, with 399 OE-417 days, 253 confirmed, 1,359 large EAGLE-I days and 299 reported. The one 2023 major incident with no state is still ISO New England.
- **Known difference:** The LUMA Energy load-shedding filings of D-080 fall on 2023-12-15 and 2023-12-16. EAGLE-I marks both days large in Puerto Rico. The check counts only major incidents, so both days stay `eaglei_only`, even though both sources saw an event on them. The findings will footnote these two days.

## D-084: Config audit, with facts kept in the code

- **What:** I went through every SQL file and script for values typed into the code. A value moves to `config/pipeline.yml` when changing it would change results or how a run behaves. Facts and fixed rules stay next to the code that uses them, with their decision number.

  | Value | Where it was | Now |
  |---|---|---|
  | OE-417 major criterion text, "loss of electric service to more than 50,000 customers" | `05_gold_storms_reliability.sql`, twice | `sources.oe417.check.major_criterion` |
  | Checksum failures before a download stops, 2 (D-007) | `download_eaglei.py` | `eaglei.download.max_checksum_failures` |
  | EAGLE-I yearly file name | `test_silver_duckdb.py`, twice | read from `eaglei.outage_file_pattern` |
  | Expected rows per table | constants in `run_databricks.py` | `quality.expected_rows`, shared with the quality gates (D-085) |

  These stay in the code.

  | Value | Why it stays |
  |---|---|
  | 2024 as the denominator year in `02_silver.sql` | Only the 2024 file has `total_customers`, so it is the D-021 rule, not a setting. The `eaglei_2024` labels depend on it. |
  | FIPS 72 and 72000, regions 72127 and 72031 | Facts about Puerto Rico and how EAGLE-I files it (D-029, D-033, D-062) |
  | NOAA state codes 99, 96 and 80 to 95, damage units K, M and B | NOAA's own codes (D-061) |
  | NWS time zone letters and the Excel date origin | Source formats (D-064) |
  | EIA Parts A, B and D without Behind the Meter | The sheet footnote (D-059) |
  | 60 minutes, 3,600 seconds and the per-1,000 scale | Units |
  | Settings pinned by the synthetic tests | Each test pins its own values so tuning config never breaks it |
  | Row limits and ratio bands in the profile scripts, case lists in the sensitivity scripts and the years in `denominator_referee.py` | They describe reports whose results are frozen in decisions, not the pipeline |

  Ten config keys were read by no code at all. They were `rule_order`, the denominator keys `primary`, `mcc_override_requires_reading_above_primary` and `fallback`, `spike.must_exceed_denominator` and five `territories` keys. I turned them into comments next to the settings they explain.
- **Why:** A config file should only hold values that change something. A key that looks like a switch but does nothing is worse than no key, because someone will change it and expect a different result. Facts like the Puerto Rico FIPS code never change, and moving them out of the SQL would only make the queries harder to read.
- **Rows affected:** none. I rendered all six SQL files from config before and after the move, and the text is identical. The four synthetic tests pass.

## D-085: Quality gates after each layer, kept as a history (**Decided**)

- **What:** `sql/databricks/90_quality_checks.sql` checks each layer right after it is built. `scripts/run_databricks.py` now builds in three layers. Bronze is `01_bronze.sql`, silver is `02_silver.sql` and `04_silver_sources.sql`, and gold is `03_gold_events.sql` and `05_gold_storms_reliability.sql`. After each layer it runs that layer's section of the quality file and reads the results back. If any check failed, it prints the failed checks and stops, so no later layer is built on bad data. `scripts/quality.py` runs the same sections in the same order on the DuckDB test database.

  Every check writes one row to `gold_quality_results`. Each row has the UTC start time of the run, the layer, the check type and name, the table, the year if the check has one, the value, a lower and an upper limit, whether it passed and a description. A check passes when its value lies within its limits. A row with no limits is a count for the footnotes and never passes or fails.

  | Check type | What it checks | Bronze | Silver | Gold |
  |---|---|---|---|---|
  | `row_count` | Rows within 1% of `quality.expected_rows` in config | 15 | 6 | 8 |
  | `not_null` | Rows with an empty key column | 15 | 6 | 8 |
  | `unique_key` | Rows beyond one per key value | 0 | 6 | 8 |
  | `valid_range` | Values outside their range, like negative readings, readings off the 15-minute grid, years outside the study, thresholds below the floor, events that end before they start or peak below their threshold, and ranks given to counties that may not be ranked | 0 | 9 | 11 |
  | `integrity` | Fact rows whose county, state, event, storm or incident is missing from the table it comes from | 0 | 2 | 9 |
  | `event_coverage` | Valid readings at or above the county threshold that sit in no event or in more than one, and events whose customer-hours differ from the capped sum of their readings | 0 | 0 | 2 |
  | `footnote` | The D-076 counts | 0 | 0 | 33 |
  | All | | 30 | 29 | 79 |

  Every check has limits except 30 of the 33 footnote counts. The three rows for storm types in no config list must be 0, as before.
- **Why:**
  - A gate right after a layer stops a bad load where it starts. A truncated download fails the bronze row count before silver spends a minute and a half on it.
  - The row count tolerance is 1%. The compare step already expects every count exactly, so the gate only has to catch a broken load, like a missing file or a download cut off early. A source that republishes a file with a few corrected rows still passes the gate and shows up in the compare step.
  - The coverage check proves the core rule of D-040. Every qualifying reading counts toward exactly one outage event. The customer-hours check catches an event that gained or lost readings even when coverage holds.
  - The checks write to the table that already held the D-076 counts, so there is one place to look for data quality. The footnote counts moved out of `05_gold_storms_reliability.sql` into the footnotes section unchanged, with the check type `footnote`. `scripts/test_gold_storms_reliability_duckdb.py` now builds them from that section and reads its own run.
  - The table keeps every run instead of being rebuilt. A count that drifts between runs stays visible. Readers take the latest `run_started_at`, and the compare step does the same.
  - 03 reads only the silver tables of 02, so building it after 04 changes no result.
- **Rows affected:** none in the data tables. `gold_quality_results` changed shape. `CREATE TABLE IF NOT EXISTS` would have kept the old shape, so I dropped the old table once in DuckDB and once in Databricks before the first run. The first DuckDB run on the rebuilt test database wrote 138 rows, and all 108 checks with limits passed. The D-076 counts are unchanged.

## D-086: Each run logs its steps to logs/

- **What:** `scripts/run_log.py` writes every run to `logs/<script>_<UTC start time>.log` and shows the same lines on screen. A step logs one line when it starts and one when it ends, with its duration, its rows and whether it passed. The run ends with a table of every step and the total time. `run_databricks.py` logs one step per table it builds, with the table's row count, plus the conversion, the upload, each quality gate and the compare. `quality.py` and `tasks.py` use the same log, and `tasks.py` also copies the output of every script it runs into its own log.
- **Why:** When a run is slow or fails, the summary shows which step it was and how many rows each table got, without scrolling back. Times in the log are UTC, like every time in the data. `logs/` is git-ignored, so logs stay on my machine.
- **Rows affected:** none.

## D-087: One task runner for every platform

- **What:** `tasks.py` in the repo root runs the project as `uv run python tasks.py <target>`. The targets are setup, download, profile, test, quality, pipeline, export, dbt, all and clean. The README lists what each one does. Targets run in the order given and stop at the first failure. Flags may sit between targets, like `test --real quality`.
  - `test` runs ruff, sqlfluff and the fast pytest suite, the same three checks as CI (D-094). With `--real` it converts the raw files to Parquet first, then runs every pytest test. The slow tests rebuild the DuckDB test database from all years and run each test script on it in build order (D-091). That database is what `quality` checks. Until Phase 11, `test` ran the four test scripts directly.
  - `clean` deletes only build outputs. A plain clean deletes the tool caches and the `__pycache__` folders. The Parquet copies and the DuckDB test database go only with `--raw`, together with the downloads in `data/raw/`, because they take minutes to rebuild. I changed this in Phase 11. Before, a plain clean also deleted them. Paths come from config. Before it deletes a path it asks `git check-ignore`, and it keeps anything git does not ignore. `--dry-run` lists what would go. `logs/` and `.venv/` are never deleted. A plain dry run now lists 0.4 MB of caches, and `--raw` adds `data/raw/` at 8,212 MB. `tests/test_tasks.py` checks both lists.
  - `export` and `dbt` say they are not built yet and do nothing, so `all` already has its final shape.
  - `all` runs setup, download, test, pipeline, export and dbt. It leaves out `profile`, because profiling rewrites tables in `docs/` that my findings quote.
- **Why:** The project runs on Windows locally and Linux in CI. A Makefile needs make, which Windows does not have, and its shell lines differ between the two. A Python runner needs nothing beyond uv. Each target calls the same scripts I run by hand, so the runner adds no logic of its own. Asking git before a delete means a wrong path in config can never remove tracked work.
- **Rows affected:** none.
- **Later changes:** `dbt-build` and `dbt-docs` replaced the `dbt` target, and `setup` also syncs the dbt environment (D-112, D-117). `all` ends with `dbt-build`. `clean` also deletes `dbt/logs`.

## D-088: The gates stop a run that breaks a rule

- **What:** I copied the DuckDB test database to a scratch file and inserted one duplicate reading into `silver_outages`. It was Harris County TX at 2024-07-08 15:00 UTC, during Hurricane Beryl, with 1,424,230 customers out. Then I ran `scripts/quality.py --database` on the copy.
- **Result:** bronze passed all 30 checks. Silver failed 1 of 29, the `duplicate_keys` check on `silver_outages`, with a value of 1 against a limit of 0. The run printed the failed check, said "QUALITY GATE FAILED after the silver layer, so the run stops here", and exited with code 1. Gold never ran. The silver row count still passed, because one extra row is far inside 1%, so only the key check could catch it. I deleted the scratch copy afterwards.
- **Rows affected:** none. The test database itself was never changed.

## D-089: Databricks matches DuckDB with the quality gates

- **What:** I ran `uv run python tasks.py pipeline`, which runs every step of `scripts/run_databricks.py`. The upload sent only the 13-row `oe417_utility_states.csv` of D-083 and skipped the 28 files already in the volume. The SQL step rebuilt every table from bronze up, one layer at a time, with the quality gates between layers. Before the run I checked every expected value of the compare step against the rebuilt DuckDB test database, and all 28 checks and 29 row counts matched there first.
- **Run time:** from the first bronze table to the end of the gold gate took about 4.3 minutes, against about 3.6 minutes before the gates (D-082). The three gates took 6, 8 and 23 seconds. The gold gate is the slowest because the coverage check scans all 79.6 million readings and joins the qualifying ones to the events. The whole run, with the conversion check, the upload and the compare, took 287 seconds.
- **Quality:** all three gates passed. Bronze passed 30 of 30 checks, silver 29 of 29 and gold all 49 checks with limits, with the same 30 footnote counts as DuckDB.
- **Comparison:** all 229 rows of the compare step match DuckDB, with no fix needed. The row count of `gold_quality_results` left the table list, because the table now grows with every run. Three rows came in, one per layer, with the checks of the latest run. The D-083 changes match too, with 13 incidents with no state and 303 with a start in UTC in 2023.
- **Rows affected:** none beyond D-083. `gold_quality_results` on Databricks now starts its history with this run.

## D-090: A small cut of the real data as a test fixture

- **What:** `scripts/build_fixtures.py` cuts `tests/fixtures/` from the downloads, 356 KB in all. It keeps every EAGLE-I reading of a few counties in five windows, so each rule sees the same neighbours as in the full run. The cases are the Harris feed dropout on 2024-07-10 (D-026), the Hillsborough flat dropout after Milton (D-078), the nationwide feed gap at 2024-10-17 18:30 (D-038), Cook's 20:31 reading (D-020), Polk's overcount and implausible readings (D-024, D-028), the Cochise spike (D-027) and the St. John the Baptist dropout at midnight on 1 January (D-026). The MCC rows, NOAA events, NWS zone lines, OE-417 incidents and Florida EIA-861 rows match those counties and days. `tests/fixtures/README.md` describes each case and credits EAGLE-I (CC BY 4.0), NOAA and DOE.
  - Phillips KS reports a few customers in every collected slot and never reaches the event floor. Without this heartbeat county, every slot the sample lacks would look like a nationwide feed gap.
  - The NWS sample keeps one line per time zone of each state the OE-417 sample names, and a second line for the main zone. My first cut had only Texas and Florida lines, so the 2022 and 2023 incidents got no UTC time. Every `restore_utc < start_utc` test was then NULL, and DuckDB's `COUNT_IF` returns NULL when every input is NULL, where Databricks returns 0. The silver gate failed on the sample for that reason alone.
  - The NOAA files are plain CSV so a diff can show them. The tests gzip them and turn the EIA-861 and OE-417 CSVs into Parquet before the bronze loaders read them.
- **Why:** Synthetic readings only test the cases I thought of. Real readings carry the quirks that made the rules necessary. A few counties over a few days keep the tests fast enough for CI.
- **Check against the full run:** every one of the 3,535 silver readings in the six case windows matches the full DuckDB run, value and flags. So does every event outside Hillsborough, every storm row, every OE-417 row and the Florida utility rows. Hillsborough differs by design. The D-058 referee needs every Florida county, so here it keeps its 2024 count of 735,451, not MCC's 998,906. Its threshold is 1,471, not 1,998, so Milton starts at 16:00, not 17:30, and runs 223.25 hours, not 208.5. Cook and St. John the Baptist have no 2024 readings here, so they fall back to MCC.
- **Rows affected:** none in the pipeline. The sample has 6,118 EAGLE-I readings, 8 MCC rows, 6 NOAA events, 18 NWS lines, 9 OE-417 incidents and 35 EIA-861 reliability rows. It builds 20 outage events.
- **Later changes:** For 2025 the fixture adds four windows. They are the Monongalia WV event across New Year, Puerto Rico's April 2025 blackout, Connecticut's switch to planning regions and one 2024 slot that holds every Puerto Rico and Connecticut denominator county. Danville VA (51590) is the 2025 heartbeat. The fixture is now about 550 KB and builds 52 events. Every silver reading, empty slot and event in the new windows matches the full run.

## D-091: A pytest suite over the real SQL files

- **What:** `tests/` holds the pytest suite. It imports the loaders and runners of the four `scripts/test_*_duckdb.py` scripts, so the SQL runs exactly as in those scripts and nothing is copied.
  - `test_synthetic.py` runs each script's synthetic cases.
  - `test_fixture_pipeline.py` builds every layer from the D-090 fixture in the order of `run_databricks.py`, with the bronze, silver and gold gates in between. The gates expect the fixture's exact row counts with no tolerance. It then checks each case, all 20 events, the storm matches, the OE-417 rows and check, the reliability tables and the footnotes with exact values.
  - `test_tasks.py` checks what `tasks.py clean` deletes with and without `--raw` (D-087).
  - `test_full_data.py` is marked `slow`. It runs the four scripts on the real data and `quality.py`, then checks every table against `quality.expected_rows` in config, the top event and the latest quality run. It skips when the downloads are missing.
  - Each test gets its own copy of the config with DuckDB's spill folder in a temporary folder, so the fast tests never write to `data/raw/`.
- **Why:** One command now runs every test and reports each case by name. Exact values catch a change in any rule. The slow tests keep the full rebuild that `tasks.py test --real` did before.
- **Result:** the 26 fast tests take about 2.5 seconds. With the slow tests, all 29 pass in 186 seconds on my laptop. Every table of the rebuilt test database has exactly the row count in config, after the D-093 SQL fixes.
- **Rows affected:** none.

## D-092: ruff for Python

- **What:** `pyproject.toml` sets ruff to a 100 character line and the rule sets E, W, F, I, B, UP and SIM. E501 (long lines) is off, because the long lines are SQL text and expected data rows that read better unwrapped. `tasks.py` may import after `sys.path.insert`, so E402 is off for that file only. The only findings were 8 `zip()` calls without `strict=`. Six now say `strict=True`, because unequal lengths there would be a bug, as in the header and rows of a log table. Two say `strict=False`. One compares query rows with an expected list and reports the difference right after. The other pairs a workbook header with rows that may be shorter.
- **Why:** ruff replaces flake8, isort and pyupgrade in one fast tool. These rule sets catch real bugs and leave style choices alone.
- **Not done:** I do not run `ruff format`. It would reformat 23 files, and the diff would hide real changes. That can be its own commit later. It came in D-096.
- **Rows affected:** none.

## D-093: sqlfluff for the Databricks SQL

- **What:** `.sqlfluff` lints `sql/databricks/` with the Databricks dialect and the placeholder templater, so `${name}` values parse. It lists a stand-in value of the right shape for each placeholder. `scripts/sql_params.py` still fills the real values from config. Keywords and function names must be uppercase. The line limit is 120. The file size limit is off because two files are over 20 KB.
  - Four layout rules are off. LT02 wants its own indentation model and flagged 304 lines. LT08 wants a blank line after every CTE. LT09 wants one select column per line. AL03 wants an alias on every expression, but the `UNION ALL` branches in `90_quality_checks.sql` take their names from the first branch. Fixing them would rewrite almost every line without changing what runs, and I chose to keep my layout.
  - RF04 ignores six data-model names, `year`, `value`, `table_name`, `state`, `position` and `lines`. Databricks treats them as non-reserved words.
  - Table comments may run past 120 characters, and `01_bronze.sql` turns LT05 off for its file. Each `read_files` schema is one string literal, so those lines cannot wrap.
- **Fixes:** 49 lowercase function names became uppercase, like `TO_UTC_TIMESTAMP` and `READ_FILES`. 49 join conditions now name the earlier table first. Three window orders now say `ASC`, one `UNION` became `UNION DISTINCT`, and six long code lines were wrapped. None of these change a result. DuckDB macros ignore case and the runner's schema guard does not look at function names. All four synthetic suites pass, the guard accepts all 69 rendered statements, and the slow tests rebuild the full test database with every row count equal to config (D-091). I did not rerun Databricks.
- **Rows affected:** none.

## D-094: GitHub Actions runs the fast checks

- **What:** `.github/workflows/ci.yml` runs on every push and pull request on `ubuntu-latest`. It installs uv with its cache on, runs `uv sync --locked`, then `ruff check .`, `sqlfluff lint sql/databricks` and `pytest -m "not slow"`. `tasks.py test` runs the same three commands. The README shows the badge.
- **Linux run:** the first run passed every step in 25 seconds, with no fix needed for Linux. GitHub warned that `actions/checkout@v4` and `astral-sh/setup-uv@v6` still target Node.js 20, which runners are retiring, so I moved them to `actions/checkout@v7` and `astral-sh/setup-uv@v10.4.2`. My first try used `setup-uv@v10` and failed in 6 seconds, because setup-uv publishes only full version tags. A full tag also cannot move under me.
- **Why:** CI proves the code works on a clean Linux machine, not only on my Windows laptop. It uses no secrets and never calls Databricks, so it costs nothing and cannot leak credentials. `--locked` fails the build if `uv.lock` is out of date.
- **Rows affected:** none.
- **Later changes:** CI also syncs the dbt environment, and the fast tests build the dbt marts on the fixture with dbt-duckdb (D-118).

## D-095: Every COUNT_IF in the quality checks defaults to 0

- **What:** all 63 `COUNT_IF` calls in `90_quality_checks.sql` are now `COALESCE(COUNT_IF(...), 0)`. A fast test in `tests/test_sql_rules.py` fails if a bare `COUNT_IF` comes back.
- **Why:** DuckDB returns NULL from `COUNT_IF` when every input is NULL, and also when there are no rows at all. Databricks returns 0 in both cases. D-090 hit the first case on the fixture. The second case can reach any check, because any table can be empty. So I wrapped every call, not only the ones with a nullable test. With the default, a check gives the same value on both engines and a NULL can no longer fail a gate on DuckDB only.
- **Check:** `scripts/quality.py` on the full DuckDB test database passed 30, 29 and 79 checks. All 138 result rows equal the run before the change, value and pass flag. The fixture gates in the fast tests pass too.
- **Rows affected:** none.

## D-096: ruff format for every Python file

- **What:** I ran `ruff format .` once, as its own commit, with no other change in it. It reformatted 27 of 35 files with the line length of 100 from D-092. CI and `tasks.py test` now also run `ruff format --check .`, which fails when a file is not formatted.
- **Why:** One formatter means no style choices in review, and a diff only shows real changes. The format commit stands alone so it is easy to skip in `git blame`.
- **Check:** `ruff check .` and all 27 fast tests pass after the format.
- **Rows affected:** none.

## D-097: The pipeline runs as a Databricks job from an Asset Bundle

- **What:** `databricks.yml` defines a Databricks Asset Bundle with one job, `us-grid-outage-pipeline`. It has seven SQL tasks on the Serverless Starter Warehouse, each waiting for the one before. They are bronze, the bronze gate, silver (02 and 04), the silver gate, gold events (03), gold storms and reliability (05) and the gold gate. `docs/runbook.md` explains how to deploy it, run it and repair a run.
  - **Rendered SQL.** The SQL files hold `${name}` placeholders, so the job cannot run them as they are. `scripts/build_job_sql.py` renders them from config into `build/databricks/`, which git ignores, and the bundle uploads only that folder. Each file holds the same statements the local runner sends, and the script refuses a statement on any object outside `workspace.outages`, with the same check as `run_databricks.py`.
  - **Config stays the one source.** Retries, timeout and schedule live in `config/pipeline.yml` under `databricks.job`. The build script writes them into `.databricks/bundle/dev/variable-overrides.json`, which the CLI reads on deploy, so `databricks.yml` repeats no value. The warehouse is looked up by name, so no ID is committed.
  - **Sign-in.** The bundle uses my existing CLI profile, named in config, which signs in with OAuth. It needs no token from `.env`. `databricks.yml` names no host either, because the repo is public.
  - **Settings.** Each task retries once after 60 seconds and fails after 3,600 seconds. Only one run may go at a time. The schedule is daily at 06:00 UTC and starts paused. The dev target runs in development mode, which puts my user name in front of the job name and keeps schedules paused.
  - **Targets.** `tasks.py job-deploy` builds, validates with `--strict` and deploys. `tasks.py job-run` starts one run through `scripts/run_job.py`, prints each task with its result, attempt and duration, then runs the compare step.
- **Why:** A job gives me retries, a run history, a schedule and a repair button on the platform, without my laptop staying on. SQL tasks on the warehouse match how the pipeline already runs, and the bundle keeps the job definition in git next to the SQL.
- **Free Edition:** it allowed the bundle, the job and SQL tasks with no change. `tasks.py pipeline` stays as the local runner and does the upload, which the job does not.
- **Rows affected:** none.

## D-098: How the job's quality gates stop a run

- **What:** each gate task runs one rendered file. It holds the setup section of `90_quality_checks.sql` for bronze only, a delete of this run's rows for the layer, that layer's checks, and a last statement from `91_job_gate.sql`. That statement calls `RAISE_ERROR` when the layer has no results or any failed check. The error fails the task, so the job stops before the next layer.
  - Every job task runs in its own session, so the three gates cannot share a time from Python as the local runner does. Each gate task gets the parameter `run_started_at` with the value `{{job.start_time.iso_datetime}}`, the job's start time in UTC. It reaches the SQL as the named marker `:run_started_at`.
  - A marker cannot sit inside a quoted literal, so `${run_started_at}` in `90_quality_checks.sql` now stands for a whole timestamp expression. `quality.sections()` fills `TIMESTAMP '<time>'` for the local runners, and the build script fills `CAST(:run_started_at AS TIMESTAMP)`. The local rendered SQL is the same as before.
  - A retried or repaired gate writes its checks again. The delete first removes this run's rows for that layer, so each check keeps one row.
- **Why:** a gate must fail the task itself, or the job would carry on past bad data. One time stamp for the whole run keeps the compare step and `tests/test_full_data.py` working, since both read the latest run as one set of rows.
- **Later changes:** D-101 found that a repair gets a new start time. Readers now take the latest run of each layer.
- **Check:** with a run time that has no rows, the check statement failed with `USER_RAISED_EXCEPTION` and the message "No quality results were written for the silver layer". Running the whole silver gate a second time for the first job run left 29 silver rows, not 58. The start time carries milliseconds, like 00:29:21.430. My first try of that test passed the time without them and wrote 29 silver rows under a separate time stamp. I deleted exactly those rows by their time stamp and layer.
- **Rows affected:** none in the pipeline tables.

## D-099: Databricks matches DuckDB after the SQL lint fixes

- **What:** I ran `uv run python tasks.py pipeline` after the D-093 lint fixes and the D-095 defaults, which had not run on Databricks before.
- **Result:** all three gates passed, with 30, 29 and 79 checks (49 with limits) and none failed. All 229 rows of the compare step match DuckDB. The whole run took 316 seconds, against 287 in D-089.
- **Rows affected:** none.

## D-100: The first job run

- **What:** I deployed the job with `tasks.py job-deploy` and started one run with `tasks.py job-run`. Run 672795030911924 finished with SUCCESS in 233 seconds. Every task passed on its first attempt, so no retry was needed.

| Task | Seconds |
|---|---|
| bronze | 54.5 |
| bronze_gate | 9.3 |
| silver | 111.0 |
| silver_gate | 9.0 |
| gold_events | 11.9 |
| gold_storms_reliability | 16.6 |
| gold_gate | 19.0 |

- **Comparison:** the compare step after the run matched all 229 rows. The latest run in `gold_quality_results` has 30 bronze, 29 silver and 79 gold rows under one time stamp, so all three gates shared the job's start time.
- **Speed:** the job took 233 seconds. In the D-099 run, the SQL step of the local runner took 282 seconds, from the first bronze table to the end of the gold gate. I think most of the gap is the runner's extra work, with one round trip per statement and a row count after every table.
- **Rows affected:** none beyond the new history rows in `gold_quality_results`.

## D-101: A repaired run gets a new time stamp

- **What:** I tested the repair path on Databricks. I set the expected row count of `silver_oe417` to 17430 in config, deployed and started the job. Run 47975936922856 failed after 311 seconds. Bronze, the bronze gate and silver passed. The silver gate failed on its first attempt and on its retry, and the three gold tasks were skipped. I put the config back to 1743, deployed again and ran `databricks jobs repair-run 47975936922856 --rerun-all-failed-tasks`. The repair finished with SUCCESS in 72 seconds.
- **Result:**
  - The retry kept the job's start time. The silver gate deleted its first attempt's rows and wrote 29 again.
  - The repair got a new start time. `{{job.start_time.iso_datetime}}` held 00:56:54.707, the time the repair started, while the run started at 00:50:45.358. The repaired silver gate wrote 29 rows and the gold gate 79 rows under the new time. Bronze kept its 30 rows under the first time.
  - The failed silver rows stay under the first time, since the history is append-only.
- **Change:** the latest time stamp no longer holds all three layers after a repair. The compare step in `scripts/run_databricks.py` and `tests/test_full_data.py` now take the latest run of each layer. A repair never rebuilds the layers before the failed task, so each layer's latest checks still describe the tables as they are. `docs/runbook.md` explains the repair and shows the query.
- **Check:** the next normal run, 862132583426743, passed every task in 283 seconds, and the compare step matched all 229 rows.
- **Rows affected:** none in the pipeline tables. `gold_quality_results` keeps the 30 + 29 failed-run rows and the repair's 29 + 79 rows as history.

## D-102: 2025 sources and what happens when a year is missing

- **What:** I downloaded 2025 for every source on 2026-12-15. All of them had published it, so no source is missing for 2025.

| source | file | publisher date | bronze rows |
|---|---|---|---|
| EAGLE-I | `eaglei_outages_2025.csv` in Figshare v4 (file 62164877) | in v4 | 30,482,141 |
| NOAA Storm Events | `StormEvents_details-ftp_v1.0_d2025_c20261119.csv.gz` | 2026-11-19 | 73,505 |
| NWS zones | `bp18mr25.dbx`, in force from 2025-03-18 | 2025-02-06 | 4,836 |
| EIA-861 | `f8612025.zip` | 2026-10-07 | 979 reliability, 2,880 sales |
| OE-417 | `2025_Annual_Summary.xlsx` | 2026-12-08 | 426 |
| Census | `ct_cou_to_cousub_crosswalk.txt` and `sub-est2024_9.csv` for Connecticut (D-105) | 2023-09-11 and 2025-05-15 | 19 lookup rows |

  - NOAA 2025 has rows in every month. Its UTC begin times run from 2025-01-01 05:00 to 2026-01-01 04:40. The creation date is pinned in config like the earlier years.
  - NWS zone lines for 2025 come from bp10se24 until 2025-03-17 and from bp18mr25 after.
  - The OE-417 2025 summary runs from 2025-01-01 17:09 to 2025-12-30 20:03 UTC. The 2024 summary ends on 2024-12-29, so the Puerto Rico blackout of 2024-12-31 is in neither file.
- **Missing year:** each source lists its own years in `config/pipeline.yml`. A year that is not out yet stays off that list.
  - The download scripts stop with the reason and the next step when a file is not there. NOAA needs a pinned creation date and NWS a version in config. EAGLE-I stops when the file is not in the pinned Figshare version, EIA-861 on a 404, and OE-417 when the portal sends a web page instead of the workbook. A file only gets its final name once it is complete (D-007).
  - An incremental load skips the bronze section of a source that does not list the year (`bronze_sections` in `scripts/sql_params.py`). Silver and gold still run. That year's outage events are then unmatched in `gold_event_storm_match`, it has no utility rows, and its large EAGLE-I days are all `eaglei_only` in `gold_oe417_check`.
  - When the file comes out, I add the year to the source's list. If that year is still the newest, an incremental load writes it through the REPLACE WHERE sections of `01_bronze.sql`. If a newer year is already loaded, a full load picks it up.
- **Why:** EIA-861 and the final NOAA file come out months after the year ends. The outage tables should not wait for them, and a late source should only lower that year's match share.
- **Rows affected:** none. This records the sources.

## D-103: The 2025 EAGLE-I file has empty values

- **What:** The 2025 file has the same five columns as 2022 (`fips_code`, `county`, `state`, `customers_out`, `run_start_time`). It has no `total_customers`. 1,972,650 rows (6.5%) have an empty `customers_out`, in 3,027 counties. 2022 to 2024 had none. No slot is empty in every county, so these are not collection gaps.
  - Bronze keeps the rows as published.
  - Silver leaves them out of `silver_outages` and writes them to a new table, `silver_empty_slots`, with `fips_code`, `state_abbr`, `reading_time`, `year` and `source_file`. Gold reads it to keep short empty runs inside events (D-104).
  - Most empties come in runs. 174,689 runs are one slot, 65,693 last up to an hour, 51,604 last up to 24 hours and 2,724 are longer (710,229 slots).
- **Why:** An empty value is not a zero. Treating it as zero would end real outages, and carrying the last value forward would invent customer-hours. Leaving it out treats it like any other missing slot under D-025.
- **Other changes in the file:**
  - Connecticut's nine planning regions start on 2025-05-29 (D-105). Clark, Ford, Kiowa and Meade KS, Johnson TN and Sabine TX are new counties (D-106). Klickitat WA has 732 rows, all empty, so it never reaches silver. Bristol VA (51520) has no 2025 rows.
  - Los Angeles (06037) has 121 off-grid rows from 2025-09-06 21:00:44 to 2025-09-09 16:00:55. Each reads 10 customers out and each falls in a slot that already has an on-grid reading between 7 and 2,766. D-032 first kept the later raw time, so silver kept the 10 in those 121 slots. D-111 now keeps the on-grid reading. Los Angeles's event threshold is 7,600, so no event changes either way.
  - One nationwide gap of 12 slots, from 2025-03-20 20:30 to 23:30.
- **Check:** the silver gate checks that `silver_empty_slots` has no empty keys and that no empty slot also holds a reading (D-109).
- **Rows affected:** 1,972,650 rows go to `silver_empty_slots`. 121 rows collapse under D-032. Silver 2025 has 28,509,370 readings, which is 30,482,141 minus both.

## D-104: Empty runs up to 24 hours do not split events

- **What:** Gold skips a county's run of empty slots of up to 24 hours (`max_bridged_empty_hours`) like a feed gap, so an outage on both sides stays one event. The empty slots still add no customer-hours. A new column, `empty_hours`, gives the hours of empty slots inside each event. Longer runs count as missing slots, as before.
- **Why:** With empties left out, Puerto Rico's island-wide blackout of 2025-04-16 split in two in every region. All six regions are empty from 2025-04-17 00:00 to 14:45 UTC, 15 hours, and 1,157,939 customers were out at 23:45 UTC on 2025-04-16. A region that stays dark across the gap should be one event. I chose this rule after seeing the split.
- **Puerto Rico blackout (footnote for the findings):**

| event | region | start (UTC) | end (UTC) | hours | empty hours | peak | customer-hours |
|---|---|---|---|---|---|---|---|
| 72013-202504161445 | Arecibo | 2025-04-16 14:45 | 2025-04-18 09:15 | 42.5 | 15.0 | 139,095 | 2,454,656 |
| 72021-202504161645 | Bayamón | 2025-04-16 16:45 | 2025-04-18 16:45 | 48.0 | 15.0 | 185,758 | 2,307,430 |
| 72025-202504151100 | Caguas | 2025-04-15 11:00 | 2025-04-18 16:45 | 77.75 | 15.0 | 270,889 | 2,099,312 |
| 72097-202504161300 | Mayagüez | 2025-04-16 13:00 | 2025-04-18 09:15 | 44.25 | 15.0 | 168,251 | 3,157,675 |
| 72113-202504161515 | Ponce | 2025-04-16 15:15 | 2025-04-18 16:45 | 49.5 | 15.0 | 194,353 | 4,060,494 |
| 72127-202504161645 | San Juan | 2025-04-16 16:45 | 2025-04-18 09:15 | 40.5 | 15.0 | 282,355 | 2,621,865 |

  - Without the skip each region splits into two events at the empty window, 12 in all. The first parts end at 2025-04-17 00:00 and run 7.25 to 11.0 hours, except Caguas, whose outage started a day earlier. The second parts start at 15:00 and run 18.25 to 25.75 hours. Customer-hours are the same both ways, because empty slots add none.
  - The six events hold 16,701,432 customer-hours. Caguas's event starts on 2025-04-15 with an outage that was still going when the island went dark.
  - OE-417 has 91 Puerto Rico incidents in 2025, but none starts on 2025-04-16. The closest is 2025-0105, firm load shedding from 2025-04-17 20:52 to 2025-04-18 06:15 UTC with no customer count. `gold_oe417_check` lists Puerto Rico on 2025-04-15 and 2025-04-16 as `eaglei_only`.
  - Ponce's event is the 5th largest of 2025 by customer-hours. Puerto Rico is second in the 2025 state ranking.
- **Check:** `empty_hours_outside_event` in the gold gate. `test_puerto_rico_blackout` covers the blackout in the fixture.
- **Rows affected:** 1,091 events hold empty slots, 6 starting in 2024 that run into 2025 and 1,085 in 2025. The largest holds 34.5 empty hours, and they hold 1,308.75 hours in all.

## D-105: Connecticut's planning regions

- **What:** EAGLE-I switched Connecticut from its 8 old counties (09001 to 09015) to its 9 planning regions (09110 to 09190) on 2025-05-29. The regions start at 17:00 UTC (09130 at 19:45) and the old counties stop after 18:30. `scripts/ct_regions.py` builds `data/reference/ct_planning_regions.csv` from the Census crosswalk of old counties to towns and the 2024 town population estimates. It has 19 rows, one per old county and region that share towns.
  - Denominators. Each region gets the population share of every old county it overlaps, times that county's D-021 value. The 9 regions add up to 1,699,641, the same as the 8 old counties. Their `denominator_source` is `ct_crosswalk`.
  - Storms. A NOAA event on an old county after the switch goes to every region that county overlaps, flagged `eaglei_match_approximate`. That gives 409 approximate storm rows for 156 NOAA events in 2025. One NOAA row can now reach several regions, so the storm key in silver is (`event_id`, `eaglei_fips`).
  - State totals. Connecticut's 2025 state row counts its customers once, at 1,699,641.
  - Ranks. Connecticut's 2025 county rows carry `geography_change`, `superseded` for the 8 old counties and `replacement` for the 9 regions. They stay out of the 2025 county ranks and out of the fixed cohort (D-108). 2022 to 2024 are unchanged.
- **Why:** The regions do not nest inside the old counties, so no old county can stand in for a region. Population shares are how the Census splits county figures across the new areas. Half a year in each geography cannot be ranked against full years elsewhere.
- **Overlap:** both geographies report from 17:00 to 18:30 on 2025-05-29. One outage shows up in both, 09011 and 09180 at 18:00, with 355.5 customer-hours each. It counts twice in Connecticut's 2025 state customer-hours. I kept it, since a rule for one slot would cost more than the 355.5 customer-hours it fixes.
- **Check:** `ct_region_total` in the silver gate checks that the regions add up to the old counties' total within one customer per region.
- **Rows affected:** 9 dimension rows added. 17 county rows in 2025 carry `geography_change`. 409 storm rows are approximate. 48 matched outage events in 2025 are approximate, against 35 in 2022.

## D-106: 2025 does not change any earlier denominator

- **What:** D-021 and D-058 stay locked to 2022 to 2024 (`evidence_last_year: 2024`). A 2025 reading never moves a county's denominator. A 2025 reading above its denominator is flagged `is_overcount` and capped like any other year. A county new in 2025 has no 2024 value, so it takes MCC (`mcc_fallback`).
- **Why:** D-021 gives each county one denominator for every year. If 2025 could raise it, the per-1,000 figures for 2022 to 2024 would move each time a year is added, and a year comparison would mix two bases. A rough count showed about 13 counties would change if 2025 counted as evidence, among them Moffat CO and Idaho ID. I kept the lock.
- **New counties:**

| fips | county | MCC customers |
|---|---|---|
| 20025 | Clark KS | 688 |
| 20057 | Ford KS | 20,786 |
| 20097 | Kiowa KS | 1,086 |
| 20119 | Meade KS | 1,376 |
| 47091 | Johnson TN | 9,654 |
| 48403 | Sabine TX | 5,026 |

  Clark KS is below 1,000 customers, so it is footnoted and left out of per-1,000 ranks (D-023).
- **Check:** the incremental proof compares every earlier county's denominator before and after the load (D-107). On DuckDB and on Databricks 0 of the 3,064 earlier rows changed and 15 were added, these 6 and the 9 Connecticut regions.
- **Rows affected:** 0 earlier denominators. 6 `mcc_fallback` rows added, so that branch now has 8. 2025 has 3,446 overcount readings.

## D-107: Bronze and silver load only the newest year

- **What:** `run_databricks.py --load incremental` and the incremental job build bronze and silver for the newest year in `eaglei.years` and leave the earlier years alone. `04_silver_sources.sql` and gold still rebuild in full. They read every year and take about a minute on Databricks.
  - Bronze. `01_bronze.sql` is split into sections. The incremental load runs `reference` (small lookup tables), `eaglei_2025` and `oe417_2025` (one table per year, so they are new), and `noaa_year`, `nws_year` and `eia861_year`. Those three write `INSERT INTO ... REPLACE WHERE source_file IN (...)`, so only the new year's files change in the shared tables.
  - Silver. `02_silver.sql` builds its stage tables for the new year only, adds new counties to `dim_county_customers` with `MERGE ... WHEN NOT MATCHED THEN INSERT`, and writes `silver_outages` and `silver_empty_slots` with `INSERT INTO ... REPLACE WHERE reading_time >= <rewrite start>`.
  - Lookback. Silver rewrites from 12 hours before the year starts (2024-12-31 12:00) and reads 12 more hours of older silver rows as context (from 2024-12-31 00:00) that it does not write. A reading's dropout flag can depend on the readings up to 8 hours after it (D-078), so a 2024 reading late on 31 December can change once 2025 arrives. The window has to cover the 480-minute long dropout span plus a recovery slot and a spike neighbour, at least 510 minutes. `sql_params` refuses a shorter window. Both values are in config (`incremental.lookback_hours` and `context_hours`).
  - A bronze check, `outside_file_year`, makes sure no reading sits outside its file's year, so the year predicates cannot miss rows.
- **Why REPLACE WHERE and not MERGE:** silver is liquid clustered, so there are no partitions to overwrite. REPLACE WHERE deletes and inserts in one commit, and Delta rejects any inserted row outside the predicate, so a mistake cannot touch older rows. A MERGE would match 28 million rows on a key just to replace them all. I use MERGE only for the dimension, where an existing row must never change.
- **Events across New Year:** gold rebuilds events over all years, so an event that starts on 2024-12-31 and runs into 2025 stays one event under its 2024 start.
  - 67 events cross into 2025 (46 crossed into 2023 and 18 into 2024).
  - They add 3,599,897 customer-hours to 2024, from 1,703,759,688 to 1,707,359,585, and one more event span over a dropout. The 2024 event count stays 159,970.
  - `test_event_across_new_year_2025` checks Monongalia WV's event 54061-202412311930 in the fixture. It runs to 2025-01-02 03:30, 32.0 hours, and matches NOAA event 1222634.
  - `tests/test_incremental.py` builds three synthetic counties both ways, full and incremental. The silver rows, empty slots, denominators and events must be identical. An 8-hour low on the afternoon of 31 December only becomes a dropout once 2025 shows the recovery, so the test also proves the rewrite window does its job. A lookback of 8 hours must fail.
- **Proof:** before the load I record each earlier part's row count and a hash sum of all its columns (`SUM(XXHASH64(*))` on Databricks), and again after.

| part | rows | DuckDB | Databricks |
|---|---|---|---|
| silver 2022 | 25,796,465 | same | same |
| silver 2023 | 26,101,051 | same | same |
| silver 2024 before the window | 27,657,755 | same | same |
| silver 2024 rewrite window | 43,579 | same | same |
| earlier denominators | 3,064 | 0 changed | 0 changed |
| bronze EAGLE-I 2022 to 2024 | 25,796,465 / 26,101,051 / 27,701,334 | not loaded by SQL | same |
| bronze NOAA, NWS, EIA-861 and OE-417 earlier files | 19 files | not loaded by SQL | same |

- **Time:** on DuckDB the incremental silver took 44.5 seconds against 255.0 for a full silver. Databricks times are in D-110.
- **Rows affected:** none in 2022 to 2024 silver. 28,509,370 readings and 1,972,650 empty slots added for 2025.

## D-108: Year totals over a fixed cohort of counties

- **What:** `gold_county_reliability` has a new flag, `in_fixed_cohort`. A county is in the cohort when it reports in every study year, has a denominator, is outside Puerto Rico and has no geography change. 3,001 counties qualify. A new table, `gold_year_totals`, has two rows per year. `all_counties` covers every county row outside Puerto Rico, and `fixed_cohort` only the cohort. Each row has the counties, customers, events, customer-hours and customer-hours per 1,000.

| year | county set | counties | customers | events | customer-hours | per 1,000 |
|---|---|---|---|---|---|---|
| 2022 | all_counties | 3,050 | 164,123,542 | 155,325 | 797,038,455 | 4,856.33 |
| 2022 | fixed_cohort | 3,001 | 162,105,680 | 154,507 | 793,724,729 | 4,896.34 |
| 2023 | all_counties | 3,052 | 164,138,637 | 149,910 | 847,729,925 | 5,164.72 |
| 2023 | fixed_cohort | 3,001 | 162,105,680 | 149,108 | 844,677,209 | 5,210.66 |
| 2024 | all_counties | 3,055 | 164,221,943 | 156,613 | 1,586,818,712 | 9,662.65 |
| 2024 | fixed_cohort | 3,001 | 162,105,680 | 155,712 | 1,583,787,281 | 9,770.09 |
| 2025 | all_counties | 3,029 | 163,921,879 | 160,652 | 639,769,505 | 3,902.89 |
| 2025 | fixed_cohort | 3,001 | 162,105,680 | 159,584 | 635,986,878 | 3,923.29 |

  - Customer-hours count only counties with a denominator. Connecticut's old counties add their 2025 customer-hours but not their customers, so the state's customers count once.
  - Puerto Rico is left out of both sets, because it reports by region and has its own island cap (D-073).
- **Why:** EAGLE-I coverage changes over time (D-001). A total over every reporting county mixes more counties with more outages. The cohort keeps the same counties and customers every year, so a change in its total is a change in outages. 2024's jump holds in the cohort too, so it is not coverage growth.
- **Check:** `cohort_sizes` and `cohort_not_comparable` in the gold gate. The footnote `fixed_cohort_counties` records 3,001 for each year.
- **Rows affected:** 8 rows in the new table. 3,001 county rows per year are in the cohort.
- **Later changes:** D-148 skips the shared-slot plateaus of January 2025, which lowers the 2025 customer-hours of both county sets by 6,916,972. `docs/findings.md` has the current values.

## D-109: New quality checks and restore times before the start

- **What:** the gates now have 40 bronze, 34 silver and 107 gold checks, up from 30, 29 and 79. Besides row counts and empty keys for the new tables, the new checks are below.

| layer | check | catches |
|---|---|---|
| bronze | `outside_file_year` | readings outside their file's year (D-107) |
| silver | `null_keys` on `silver_empty_slots` | empty slots without a key |
| silver | `empty_slot_has_reading` | a slot that is both empty and read (D-103) |
| silver | `ct_region_total` | Connecticut regions that do not add up to the old counties (D-105) |
| gold | `empty_hours_outside_event` | events with more empty hours than hours (D-104) |
| gold | `cohort_not_comparable` | cohort rows without a denominator, in Puerto Rico or with a code change (D-108) |
| gold | `cohort_sizes` | a cohort whose size changes between years (D-108) |
| footnote | `outage_events_with_empty_slots` | 0 / 0 / 6 / 1,085 |
| footnote | `county_rows_geography_change` | 0 / 0 / 0 / 17 |
| footnote | `fixed_cohort_counties` | 3,001 each year |

- **Restore before start:** OE-417 incident 2025-0405 in Arizona was filed as starting at 6:42 PM and restored at 6:41 PM on 2025-11-20. The silver check `restore_before_start` allows none, so the gate failed. A restore a minute early is a filing error, so silver now keeps the start and makes the restore unknown (`restore_known` false). Every other incident keeps its times.
- **Why:** each new table and rule needs a check that fails when it breaks. The restore rule keeps one bad filing from failing the whole silver layer.
- **Rows affected:** 1 OE-417 row loses its restore time.

## D-110: 2025 on Databricks and through both jobs

- **What:** I loaded 2025 on Databricks three ways, one after the other, and compared every table with DuckDB after each.
  1. `run_databricks.py --load incremental` from my laptop. It converted and uploaded the 2025 files, loaded bronze and silver for 2025 only, rebuilt gold, passed the gates (40, 34 and 107 checks) and proved the earlier years unchanged. It took 334.8 seconds, 46 of them for the convert and upload steps.
  2. The incremental job, run 994482643607514, on top of the loaded 2025. It rewrote 2025 with the same rows. No earlier county changed and none was added, since the 15 new ones were already there. It took 263 seconds.
  3. The full job, run 5050328650244, which rebuilds every year. It took 443 seconds.
  All three compares matched every check in `scripts/run_databricks.py`.

| task | incremental job (s) | full job (s) |
|---|---|---|
| bronze | 38.6 | 104.9 |
| bronze_gate | 9.2 | 10.1 |
| silver | 116.9 | 231.2 |
| silver_gate | 13.5 | 13.4 |
| gold_events | 23.1 | 23.1 |
| gold_storms_reliability | 23.2 | 21.9 |
| gold_gate | 36.7 | 36.8 |
| whole run | 263 | 443 |

- **What was reprocessed:** bronze EAGLE-I 2025 (30,482,141 rows) and OE-417 2025 (426), the 2025 files in the shared NOAA, NWS and EIA-861 tables and the small lookup tables. In silver the stage held 28,581,825 readings, 2025 and the 24 hours before it. Silver rewrote 2025 and the last 12 hours of 2024, added 15 counties to the dimension and rebuilt `04_silver_sources.sql`. Gold rebuilt every table. The 79,598,850 earlier bronze EAGLE-I rows and the 79,555,271 earlier silver readings before the window were not touched.
- **Why the saving is smaller than the data share:** 2025 is about a quarter of the readings, but the incremental job takes 59% of the full job's time. Gold, the gates and `04_silver_sources.sql` run in full either way, and each SQL task has a fixed start-up cost on the warehouse. Bronze and silver alone took 155.5 seconds against 336.1, which is 46%.
- **Rows affected:** none beyond D-102 to D-109. Databricks matches DuckDB for every 2025 count.

## Follow-ups and the dbt star schema (Phase 14)

## D-111: An on-grid reading wins a slot over an off-grid one (**Decided**)

- **What:** D-032 now sorts the rows of one county and slot by whether the raw time sits exactly on the 15-minute mark first. The on-grid row wins. Among the rest the later raw time still wins, then the larger `customers_out`, then the later source file. The synthetic case in `scripts/test_silver_duckdb.py` flips, so the on-grid 20:45:00 reading of 9 now beats the off-grid 20:46 reading of 11. A new case puts two off-grid readings in one slot, and the later one still wins.
- **Why:** The 121 Los Angeles collisions of 2025 each pair an on-grid reading with an off-grid one seconds later, like 21:00:44. Every off-grid reading is exactly 10, while the on-grid readings range from 7 to 2,766. A run that reports the same value in 121 slots looks like a stray. The on-grid run is the regular collection that every other slot comes from.
- **Check on DuckDB:** I saved every gold table before the change, rebuilt the test database with `tasks.py test --real` (43 tests passed) and compared the tables row by row in both directions.

| table | rows | rows only before | rows only after |
|---|---|---|---|
| gold_outage_events | 635,418 | 0 | 0 |
| gold_event_storm_match | 635,418 | 0 | 0 |
| gold_county_reliability | 12,211 | 0 | 0 |
| gold_state_reliability | 212 | 0 | 0 |
| gold_year_totals | 8 | 0 | 0 |
| gold_utility_reliability | 3,878 | 0 | 0 |
| gold_oe417_check | 2,009 | 0 | 0 |
| gold_collection_runs | 140,256 | 0 | 0 |
| gold_event_thresholds | 3,079 | 0 | 0 |
| dim_county_customers | 3,079 | 0 | 0 |

  - In silver only the 121 Los Angeles slots changed, from 2025-09-06 21:00 to 2025-09-09 16:00 UTC. Their readings went from 10 each to the on-grid values, 1,210 to 74,995 customers out in all. Los Angeles's threshold is 7,600, so none of them qualifies for an event.
  - Silver 2025 still has 28,509,370 readings, with 20,992 dropout, 5 spike, 161 implausible and 3,446 overcount flags.
- **Check on Databricks:** I deployed the jobs again and ran the incremental job, run 776234826731180, in 320 seconds. Every earlier part of bronze and silver kept its row count and hash, no denominator changed, and the compare step matched DuckDB on every check. In the Los Angeles window both engines hold 269 readings adding up to 226,088, and none of them reads 10.
- **Rows affected:** 121 silver readings change value. No flag and no event changes.

## D-112: dbt runs in its own uv environment

- **What:** `dbt/pyproject.toml` and `dbt/uv.lock` hold dbt-core 1.12.7, dbt-databricks 1.13.1 and dbt-duckdb 1.12.0, with duckdb pinned at 2.0.1. dbt runs as `uv run --directory dbt dbt ...`. `scripts/run_dbt.py` does that for `tasks.py`. It fills the Databricks connection from `.env` with the same function as `run_databricks.py`, and it copies `dbt/profiles.yml.example` to `dbt/profiles.yml` on the first run. The profile reads the host, HTTP path and token from environment variables, so it holds no secret, and git ignores it anyway. Anonymous usage stats are off in `dbt_project.yml`.
- **Why:** Every dbt-databricks release from 1.11 to 1.13 needs databricks-sdk below 0.158. `run_databricks.py` uses databricks-sdk 0.169 to upload to the volume. With both in one environment, uv fell back to dbt-databricks 1.5.1 from 2023. Downgrading the SDK would change tested upload code, and 2.0.0rc1 is a pre-release. Two environments keep both current. dbt-databricks also caps dbt-core, so uv picked 1.12.7 over 1.12.8.
- **duckdb in both:** the pipeline tests and dbt open the same database files, so both lock duckdb 2.0.1. A test in `tests/test_dbt.py` fails if the two locks differ.
- **Rows affected:** none.

## D-113: The marts live in workspace.outages_marts

- **What:** dbt writes the 11 marts to their own schema in the workspace catalog. dbt created it on the first build. On DuckDB the marts go to a schema of the same name inside `workspace.duckdb`.
- **Why:** The compare step of `run_databricks.py` expects every table in `workspace.outages` to be listed in config, so marts there would fail it. A schema of their own also means a model can never replace a pipeline table, and the marts can be dropped and rebuilt without touching the pipeline. After the dbt build the compare step still found exactly the 34 pipeline tables in `workspace.outages`.
- **Rows affected:** none in `workspace.outages`.

## D-114: The star schema

- **What:** six facts and five dimensions, all built as tables from the pipeline tables.

| model | grain | built from | rows on Databricks |
|---|---|---|---|
| fct_outage_events | one outage event | gold_outage_events | 635,418 |
| fct_event_storm | one outage event and its storm | gold_event_storm_match, gold_outage_events | 635,418 |
| fct_county_year | one county and year | gold_county_reliability | 12,211 |
| fct_state_year | one state and year | gold_state_reliability | 212 |
| fct_year_totals | one year and county set | gold_year_totals | 8 |
| fct_utility_reliability | one utility, state and year | gold_utility_reliability | 3,878 |
| dim_county | one county code | gold_county_reliability, dim_county_customers, bronze_ct_planning_regions, dim_state | 3,078 |
| dim_state | one state | bronze_state_regions | 53 |
| dim_date | one UTC day | gold_outage_events | 1,826 |
| dim_event_type | one storm type | gold_event_storm_match | 28 |
| dim_utility | one EIA utility number | gold_utility_reliability | 934 |

  - **Keys.** I use the natural keys, the FIPS code, `state_abbr`, `event_id`, the date, the storm type and the EIA utility number. They are stable, unique and readable in Power BI. A hashed surrogate key would need a package and would add nothing here.
  - **Facts** keep gold's column names, so the reconciliation can use one expression on both sides. They drop the names and regions that live in the dimensions, and keep `state_abbr` next to `fips_code` so one state slicer filters every fact. `fct_outage_events` adds the UTC start and end dates and `possible_frozen_feed`, which is true when `flat_reading_hours` is above 24 (D-044). It keeps every event flag for footnotes. `fct_event_storm` adds the event's start date, so it can be filtered by date without going through the other fact.
  - **fct_state_year** is a sixth fact beyond the five I first planned. Puerto Rico's state figure is capped at the island total (D-073) and Connecticut's 2025 customers count once (D-105), so summing county rows would give wrong state numbers.
  - **dim_county** takes each county's name and state from its latest year and its denominator from silver. The Puerto Rico island total under 72000 is a state denominator, so it stays out. `geography_type` is `county`, `pr_region` or `ct_planning_region`. `ct_linked_fips` lists the planning regions an old Connecticut county overlaps, or the old counties a region overlaps. `ranking_eligible` is the static half of D-042 and `in_fixed_cohort` comes from gold. 3,062 rows are counties, 9 are Connecticut regions and 7 are Puerto Rico regions.
  - **dim_date** covers whole calendar years from the first event start to the last event end, because Power BI wants whole years in a date table. The last event ends on 2026-01-01, so it runs to 2026-12-31. It is built from a spine of digits, with no package. The ISO weekday is counted from Monday 2000-01-03, because DuckDB and Databricks number weekdays differently.
  - **dim_event_type** holds the 27 storm types that explain an event plus `unmatched`. Types left out of matching (D-069) never reach a fact.
  - **dim_utility** takes each utility's latest name. 47 of the 934 utilities changed their name between years. No utility changed its ownership type.
  - **No staging layer.** Gold is already cleaned and typed, so staging models would only rename columns.
  - **Portable SQL.** The models use dbt's cross-database macros for date math, `bool_or` and the string type. One macro of my own, `sorted_list`, joins a sorted list, because `dbt.listagg` ignores the order on Databricks. The same models run on DuckDB in CI with no change.
- **Why:** a star schema is what Power BI models best. Each fact joins its dimensions on one key, so a slicer on a dimension filters every fact. Tables rather than views keep the marts fixed between builds, so the reconciliation checks exactly what the dashboards read.
- **Rows affected:** none in the pipeline. The table above lists the mart rows.

## D-115: Two config values are copied into dbt_project.yml

- **What:** `dbt_project.yml` has two vars, `ranking_min_customers` (1,000, D-023) and `flat_reading_flag_hours` (24, D-044). A fast test in `tests/test_dbt.py` fails if either differs from `config/pipeline.yml`.
- **Why:** dbt cannot read the config file. Passing the values on the command line would make a plain `dbt build` fail. A copy with a test keeps dbt runnable on its own and still lets config have the last word.
- **Rows affected:** none.

## D-116: dbt tests, with the gold gate mirrored

- **What:** 106 data tests run with every build. There are 57 `not_null`, 16 `relationships`, 9 `unique`, 9 `accepted_values`, 8 `expression_is_true`, 4 `unique_combination_of_columns` and 3 singular tests. The last two generic tests are small files in `dbt/tests/generic/`, so the project needs no package.
  - Every key is unique and not null. Composite keys use `unique_combination_of_columns`.
  - Every foreign key in a fact has a relationship test to its dimension. Events and storm rows test each other both ways, so they are one to one.
  - Accepted values cover the geography type, the denominator source, census and FEMA regions, the weekday, the geography change, the county set, the reporting standard and the size band.
  - The expression tests and singular tests carry the names of the gold gate checks they mirror.

| gold gate check | dbt test |
|---|---|
| not_after_start | fct_outage_events_not_after_start |
| hours_outside_raw | fct_outage_events_hours_outside_raw |
| peak_below_threshold | fct_outage_events_peak_below_threshold |
| empty_hours_outside_event | fct_outage_events_empty_hours_outside_event |
| empty_matches | fct_event_storm_empty_matches |
| negative_rates | fct_county_year_negative_rates, fct_state_year_negative_rates |
| ranked_not_eligible | fct_county_year_ranked_not_eligible |
| cohort_not_comparable | fixed_cohort_comparable |
| cohort_sizes | fixed_cohort_one_size |
| null_keys, duplicate_keys | not_null and unique on every key |
| county_not_in_dim, state_not_in_regions, event_not_in_events | relationships |

  - One singular test has no gate twin. `fixed_cohort_totals_match_counties` checks that each year's fixed cohort row adds up from the cohort's county rows, so the two facts agree in a dashboard.
- **Why:** the gate checks gold before the marts exist. The dbt tests check the marts themselves, so a mistake in a model fails the build even when gold is right.
- **Rows affected:** none.

## D-117: The marts are reconciled with gold after every build

- **What:** `scripts/reconcile_marts.py` runs after `dbt build` in `tasks.py dbt-build`. For each mart it counts rows and adds up key totals on the mart and on its gold table, grouped by year, or by year and county set for the year totals. Every value must be equal. If one is not, it lists the totals that differ and exits with 1.
  - Float columns are summed as `DECIMAL(38, 6)`. A decimal sum is exact whatever order the engine adds the rows in. A double sum on Databricks can change in its last digits between two runs, so it could only be compared within a tolerance.
  - The table names come from dbt's `manifest.json`, so the script checks the tables dbt built and read, on the engine it ran on, with no schema name written twice.
  - `dim_county` is compared with `dim_county_customers` without the 72000 row, `dim_utility` and `dim_event_type` with the distinct keys of their gold table. `dim_date` is a day spine, not a copy of gold, so its relationship tests cover it instead.
  - A model without a check stops the script, so a new mart cannot skip the reconciliation.
- **Why:** dbt tests check rules inside the marts. They cannot see a mart that silently drops or doubles gold rows while every rule still holds. The reconciliation closes that gap.
- **Rows affected:** none.

## D-118: CI builds the marts with dbt-duckdb on the fixture

- **What:** `tests/test_dbt.py` builds the fixture database of D-090 into a file named `workspace.duckdb`. dbt-duckdb names the catalog after the file, so the sources resolve to `workspace.outages`, as on Databricks. The test runs `dbt build` through `run_dbt.py`, then checks that every dbt test passed, the rows of each mart and the reconciliation. CI syncs the dbt environment before the fast tests.
- **Models changed for DuckDB:** none. I wrote them portable from the start (D-114).
- **Result:** dbt builds 11 models and runs 106 tests on the fixture in about 2 seconds, and the whole test file takes about 11 with the dbt start-up. The 45 fast tests now take 13 seconds, up from about 2.5. The 3 slow tests passed on the rebuild for D-111, so all 48 pass.
- **Why:** every push now runs the models and their tests without Databricks, without secrets and at no cost.
- **Rows affected:** none.

## D-119: The first dbt build on Databricks

- **What:** `tasks.py dbt-build` built the 11 marts and ran the 106 tests in 57.8 seconds. All passed. The reconciliation matched every mart with gold in 6.8 seconds.

| year | events | customer-hours lost | county rows | utility rows |
|---|---|---|---|---|
| 2022 | 158,546 | 1,087,322,286.75 | 3,057 | 961 |
| 2023 | 153,106 | 894,239,754.50 | 3,058 | 968 |
| 2024 | 159,970 | 1,707,359,585.00 | 3,061 | 972 |
| 2025 | 163,796 | 710,054,826.50 | 3,035 | 977 |

  - `persist_docs` wrote every model description and all 121 column descriptions to Unity Catalog as comments, so they also show in the Databricks catalog.
  - `tasks.py dbt-docs` wrote the static docs site in 10.3 seconds. `docs/images/dbt_lineage.png` is a screenshot of its lineage graph, from headless Chrome on `static_index.html#!/overview?g_v=1`.
  - Spot checks against earlier records hold. Frozen feeds are 74 / 82 / 95 / 82 events, the cohort is 3,001 counties, and 2024-07-08, Beryl's landfall, is a Monday in `dim_date`.
- **Rows affected:** none in `workspace.outages`.
- **Later changes:** D-148 lowers the 2025 customer-hours by 6,916,972. The events, county rows and utility rows stay the same.

## Analysis and findings (Phase 15)

## D-120: The storm type lists are locked on four years (**Decided**)

- **What:** I reran the placebo test of D-068 and D-069 on 2022 to 2025 and kept the three lists of D-069 as they are. The test now gives each lift a 95% interval and warns only when the whole interval sits on the wrong side of `min_lift` (1.25). A matched type warns when even the top of its interval is below 1.25, and a left-out type warns when even the bottom is above it. `lift_interval_z` (1.96) in config sets the width. The report also prints each type's lift per year.
  - The interval treats the real count and the moved count as Poisson counts and works on the log scale. Its half-width is `z * sqrt(1 / real + 1 / moved)`, where `moved` adds the matches of both moves. Outages in one storm are not independent, so the interval is if anything too narrow.
- **Evidence:** Matched types together overlap 51,266 of 635,418 events (8.07%) and 11,949.5 after the move (1.88%), a chance share of 0.23. The types near the line are below.

| type | list | events real | mean after the move | lift | 95% interval |
|---|---|---|---|---|---|
| Avalanche | match | 33 | 26.5 | 1.25 | 0.81 to 1.92 |
| High Surf | no timing signal | 203 | 164.5 | 1.23 | 1.04 to 1.47 |
| Sleet | no timing signal | 13 | 8.5 | 1.53 | 0.74 to 3.15 |
| Freezing Fog | no timing signal | 5 | 2.0 | 2.50 | 0.67 to 9.31 |

  - Avalanche's lift is 1.50 / 1.09 / 1.50 / 0.86 by year. One storm more or less moves these types across the line, and every interval above includes 1.25. The data cannot place them, so I keep the lists I chose on physical grounds in D-069.
- **What a flip would change:** Leaving Avalanche out would cost 18 matched events (0.035%) and 3,948,647 matched customer-hours (0.138%). Matching Sleet and Freezing Fog would add 15 events (0.029%) and 18,504 customer-hours. Both changes together move matched customer-hours by 0.14%, so the choice is not material.
- **Rows affected:** none. The lists and every match stay the same, and the test raises no warning.

## D-121: Social vulnerability from the CDC/ATSDR SVI 2022

- **What:** `scripts/svi_counties.py` downloads the county file of SVI 2022 into `data/raw/svi/2022/` with the same download pattern as the other sources. It writes `data/reference/county_svi.csv` with one row per county, 3,144 rows. It keeps the five-digit FIPS code, the population, the overall percentile `RPL_THEMES` and the four theme percentiles. CDC's -999 becomes an empty cell. Bronze loads the file as `bronze_county_svi`, and the bronze gate checks its row count and keys, so the gate now runs 42 checks. `dim_county` gains `svi_edition`, `svi_percentile` and `svi_quartile`. Quartile 1 is a percentile under 0.25, quartile 2 under 0.5, quartile 3 under 0.75 and quartile 4 the rest.
- **Why 2022:** It is the newest edition on the CDC site, and its ACS 2018 to 2022 inputs sit closest to the study years. The quartiles come from CDC's national percentile, so quartile 4 is the most vulnerable quarter of all US counties, not of my sample. The file is committed like the other lookups, so a rerun does not need the CDC site.
- **Coverage:** Of the ranking-eligible counties, 3,010 have an SVI rank and 12 do not. Those are Connecticut's 8 old counties, because SVI 2022 already uses the 9 planning regions (D-105), the 3 Virgin Islands districts and Valdez-Cordova in Alaska (02261), which was split in 2019. The US county file has no Puerto Rico rows, and Puerto Rico's EAGLE-I rows are regions anyway (D-033). In all, 3,059 rows of `dim_county` have a quartile.
- **Rows affected:** none in silver or gold. `dim_county` gains three columns.

## D-122: A mart for OE-417 incidents

- **What:** `fct_oe417_incident` has one row per OE-417 incident and state it names, taken straight from `silver_oe417`. It adds the start date and `is_major`, which is true when the alert criteria include the loss of service to more than 50,000 customers. That criterion is a third var in `dbt_project.yml`, tested against config like the two of D-115. dbt tests cover the key, the columns that must be filled and the links to `dim_state` and `dim_date`. `reconcile_marts.py` checks the mart against silver per year.
- **Why:** Q3 checks the regional patterns and the January 2025 fires against OE-417, and the analysis queries read only the marts. `gold_oe417_check` holds days, not incidents, so it cannot name a county.
- **Rows on Databricks:** 520 / 457 / 766 / 464 rows for 390 / 348 / 622 / 426 incidents in 2022 to 2025. 147 / 124 / 197 / 96 rows are major.
- **Rows affected:** none in the pipeline.

## D-123: The analysis queries and the findings check

- **What:** `sql/analysis/` holds one query per question, `q1` to `q6`, and `footnotes.sql` for the counts behind the notes. They read only `workspace.outages_marts`. `scripts/run_analysis.py` runs them. With `--write` it puts each result table between its markers in `docs/findings.md` and draws the six charts in `docs/images/` with `scripts/charts.py`. Without it, it is the check behind `tasks.py check-findings`, and it fails in two cases.
  - A table between markers differs from a fresh run.
  - A number in the prose of `docs/findings.md`, `docs/case_study.md` or the Key Findings and Known Limitations of `README.md` is not in the results. Inside a question's section the number must come from that question's results. Footnote numbers, a few rules from config like 10,000 and 1,000, and the outside figures in `data/reference/public_reports.csv` count everywhere.
- **Details:**
  - The queries cast every published number to a DECIMAL with a fixed scale, so Databricks and DuckDB print the same digits.
  - Dates, times, decision numbers and footnote marks are not numbers to the check. A number written as a word, like "about five times", is not checked, so I write every figure that should be checked in digits.
  - Q6 needs a bootstrap that SQL cannot do. Its query returns one row per event and the script builds the tables (D-127).
  - `tests/test_analysis.py` runs every query on the fixture marts in DuckDB in CI and tests the check itself. sqlfluff now lints `sql/analysis/` too, with `hours`, `name` and `level` added to its ignore words.
  - `check-findings` is the last step of `tasks.py all`.
- **public_reports.csv:** It holds the 8 outside figures the findings quote, each with its publisher, date and URL. They are SCE's shutoff counts from its CPUC reports, SCE's and LADWP's customers out on 2025-01-08, LADWP's share of circuits cut on purpose and the PowerOutage.us jump reported by NBC News.
- **Why:** Findings go stale quietly when the data or a rule changes, because nobody rereads every number. With the check, a stale number fails the run like a failing test.
- **Rows affected:** none.

## D-124: Q3 regional patterns and the January 2025 fires

- **What:** Four patterns. The first three take matched events only.

| pattern | places | storm types | dates |
|---|---|---|---|
| Northeast winter storms | census region Northeast | Ice Storm, Blizzard, Winter Storm, Heavy Snow, Lake-Effect Snow, Winter Weather | all years |
| Gulf Coast hurricanes | TX, LA, MS, AL, FL | Hurricane (Typhoon), Tropical Storm, Tropical Depression, Storm Surge/Tide | all years |
| Texas cold snaps | TX | Ice Storm, Blizzard, Winter Storm, Heavy Snow, Winter Weather, Extreme Cold/Wind Chill, Cold/Wind Chill | all years |
| SoCal wind and fires, January 2025 | 06037, 06059, 06065, 06071, 06073, 06111 | every event, matched or not | starts from 2025-01-07 to 2025-01-31 |

  - Each pattern reports its events, counties, customer-hours and the median, 90th percentile and longest hours. Events with a possible frozen feed or empty slots count as suspect and stay out of the percentiles, as in D-125.
  - An OE-417 weather incident counts for a pattern when it names the same state and starts within one day of one of its events, the tolerance of D-075. For the Southern California counties it must also name the county in its area.
- **Why the fires take every event:** NOAA files wildfires as records that span weeks, and D-069 leaves them out of matching. A planned shutoff is a utility's choice, not storm damage, and NOAA does not record it. So the pattern takes every event in the six counties and dates, and I compare it with OE-417 and the utilities' own reports instead.
- **Los Angeles plateau:** On 2025-01-08 Los Angeles reads 1,713,949 to 1,717,886 customers out for seven readings in a row, from 21:00 to 22:30 UTC. The hour before reads 153,297 to 230,013 and the hour after 147,680 to 244,621. San Bernardino and Orange jump in exactly the same seven slots, and so does Ventura, where D-028 already drops them. PowerOutage.us showed a similar two-hour jump in Southern California at 13:45 PST. At first no cleaning rule caught it, so I kept the readings and footnoted them. The shared-slot plateau rule of D-148 now skips them like spikes. It also skips a second run on 2025-01-10 from 01:00 to 02:00 UTC in Los Angeles, San Bernardino and Tulare.
- **The third jump:** On 2025-01-09 at 02:45 and 03:00 UTC, Los Angeles reads 739,000 and 739,727 between 229,095 and 130,013. Ventura, Kern, Orange and San Bernardino jump in the same two slots. The plateau rule misses it because only Ventura and Kern clear its factor of 3 (D-148). These two readings set the peaks of Los Angeles, Ventura, Kern and Orange. A second step on 2025-01-10 at 02:15 and 02:30 UTC sets the peaks of San Bernardino and Tulare, so all six events are flagged as unverified (D-141).
- **What the outside figures show:** At their reported peaks SCE had 413,639 customers out in its whole territory and LADWP 155,092. EAGLE-I's Los Angeles peak of 739,727 is still above both together, and Ventura's 507,301 from the same jump is 158.8% of its customers. So I report the EAGLE-I peaks for this event as unusable, and the event counts and hours only with that warning.
- **Rows affected:** none by this entry. D-148 lists what the plateau rule changed.

## D-125: Q4 restoration time for large outages

- **What:** A large outage peaks at 10,000 or more customers out, the line the event threshold must always keep (D-039). Its restoration time is the event's `duration_hours`, from the first reading at or above the county threshold to the last. Q4 groups large outages by the storm type of `fct_event_storm` and reports events, median and 90th percentile hours and the median customer-hours per peak customer. Unmatched events keep their own row. Events with a possible frozen feed (D-044) or with empty slots (D-104) are counted but left out of the percentiles. Types with fewer than 10 usable events share one row, Other storm types, and a last row covers all large outages.
- **Counts:** 6,667 large outages, 13 with a possible frozen feed, 68 with empty slots and 6,586 used. Other storm types holds 28 events. Before D-148 there were 6,668 and 6,587. The plateau rule took Tulare's event of 2025-01-10 below 10,000.
- **Why:** Duration to the threshold is the closest measure of restoration that county data gives. It ends when few customers are left, so it understates the wait for the last ones. A frozen feed can stretch an event by days, and empty slots add hours with no reading, so those durations cannot be trusted. A median of fewer than 10 events says little, so small types are pooled.
- **Rows affected:** none.

## D-126: Q5 utility reliability against same-size peers

- **What:** Peers report in the same year, under the same standard (D-063) and in the same size band (D-074). A peer group needs at least five utilities with SAIDI including major event days. Each utility's SAIDI and SAIFI, with and without major event days, are divided by the peer median, and a peer median of 0 gives no ratio. Q5 reports the share of utilities more than twice their peer median each year, the peer medians of the latest year and the ten utilities with 100,000 or more customers that sit furthest above their peers by SAIDI with major event days.
- **Why:** A ratio to the peer median reads plainly, like twice its peers, and a median is not pulled by the few extreme utilities. Comparing within standard and size band follows the ranks of D-074. Showing both sides of major event days separates storm exposure from everyday reliability. The worst list keeps to large utilities because one bad feeder can swing a small utility's SAIDI.
- **Utilities compared:** 953 / 961 / 966 / 965 in 2022 to 2025.
- **Rows affected:** none.

## D-127: Q6 social vulnerability and restoration time

- **What:** The Q6 query returns one row per matched event in a ranking-eligible county with an SVI rank, leaving out possible frozen feeds and events with empty slots. `run_analysis.py` does the rest.
  - A stratum is one storm type and one size band. Size has two views. One is the peak in customers out (100 to 999, 1,000 to 9,999, 10,000 or more). The other is the peak as a share of the county's customers (under 5%, 5% to 20%, 20% or more).
  - A stratum counts only when each SVI quartile has at least 10 events in it (`analysis.min_events_per_quartile`).
  - Each event's duration is divided by its stratum's median. For each quartile I report the median of that ratio and the share of events longer than their stratum's median. The contrast is quartile 4 against quartile 1, as a ratio of medians and as a gap in that share.
  - The intervals come from a bootstrap that resamples counties within each quartile, 2,000 times with seed 2025 (`analysis.bootstrap_reps`, `analysis.bootstrap_seed`). Each draw weights an event by how often its county was drawn. The interval runs from the 2.5th to the 97.5th percentile of the draws.
- **Why:** Durations differ hugely between storm types (Q4), so a raw comparison across quartiles would compare storm mixes. Dividing by the stratum median puts every stratum on one scale, and medians resist the long tail. Outages in one county share a utility, terrain and feed, so they are not independent. Resampling events would give intervals that are too narrow. Customers out favors big counties and the share favors small ones, so a result that holds in only one view is not a finding.
- **Results:** By customers out, 48,925 events in 38 strata give a ratio of 0.95 (0.88 to 1.00) and a gap of -1.9 points (-4.7 to 0.8). By share, 48,653 events in 41 strata give 1.06 (0.95 to 1.12) and 1.7 points (-0.8 to 4.3). Each quartile holds 698 to 738 counties in the first view. The two views point in opposite directions, so I report no consistent link.
- **Limits:** The comparison is across counties, so it describes an association and cannot show a cause. A county average can hide neighborhoods that wait much longer. SVI 2022 stands for all four years.
- **Rows affected:** none.

## D-128: The Phase 15 runs on Databricks

- **What:** `tasks.py pipeline` loaded `bronze_county_svi` (3,144 rows) and rebuilt every layer in 342.3 seconds. The quality gates ran 42 bronze, 34 silver and 107 gold checks and all passed. The compare step matched DuckDB on every check. `tasks.py dbt-build` built 12 models and ran 116 tests, PASS=128, and the reconciliation matched every mart. The analysis queries return 168 rows in about 4 to 8 seconds, and `check-findings` passes. `tasks.py dbt-docs` refreshed the docs site, `docs/images/dbt_lineage.png` and `docs/data_dictionary.md`.
- **Rows affected:** none beyond the new bronze table and the new mart.

## D-129: Packages for the forecast

- **What:** numpy, scikit-learn, LightGBM and XGBoost go in the main environment. onnx, onnxmltools and onnxruntime go in the dev group. numpy was already installed through pandas and matplotlib, but `run_analysis.py` and the forecast import it, so it is now declared. XGBoost comes as the `xgboost-cpu` package.
- **Versions:** numpy 2.5.5, scikit-learn 1.10.0, lightgbm 4.7.0, xgboost-cpu 3.4.1, onnx 1.23.2, onnxmltools 1.17.0 and onnxruntime 1.32.0.
- **Why:** The forecast runs from `tasks.py forecast` on the laptop like every other script, so its model packages sit with them. Only the ONNX export and its test need the ONNX packages, and nothing in the pipeline does. On Linux the full `xgboost` wheel pulls a GPU library of about 207 MB that I never use. `xgboost-cpu` has the same API and is 5.8 MB. No package that was already locked changed version. The normal quantiles for XGBoost AFT come from the standard library `statistics.NormalDist`, so scipy stays a dependency of scikit-learn only.
- **Rows affected:** none.

## D-130: Q1 shows Los Angeles with and without the third jump

- **What:** Q1 returns two parts. `top` is the 20 largest events as before. `la` shows the Los Angeles event `06037-202501071930` twice, once as it is and once without the two readings of 2025-01-09 at 02:45 and 03:00 UTC, the third jump that the plateau rule misses (D-124, D-148). Without them, its customer-hours lose those readings' capped values times a quarter hour, its peak is the highest of its other valid readings, and its rank counts against every other event.
- **Result:** As it is, the event holds 18,436,154 customer-hours, peaks at 739,727 and ranks 17th. Without the two readings it holds 18,066,472 and still ranks 17th. Its peak falls to 398,901, below what SCE and LADWP reported together. Footnote `[^la]` in `docs/findings.md` says so. Its hours stay 432.00, since the readings sit inside the event.
- **Before D-148:** This part first left out the seven readings of 2025-01-08 from 21:00 to 22:30 UTC. With them the event held 23,252,040 customer-hours and ranked 13th. Without them it held 20,249,987 and ranked 16th, and its peak of 1,454,429 came from the run of 2025-01-10 at 01:00 that the plateau rule now skips too.
- **Why:** The rule removes the two runs that several counties share in full. The third jump is too weak for it in most counties, and a hand edit to silver would break the rebuild. Showing both versions lets a reader judge the event without changing the data.
- **Rows affected:** none.

## D-131: T90, the time to bring back 90% of the peak

- **What:** `gold_event_restoration` in `03_gold_events.sql` holds one row per event. T90 runs from the event's peak to the first slot where 90% of the peak customers have power again (`eaglei.events.t90_restored_share`).
  - The peak is the first valid reading inside the event at the event's peak value.
  - A slot counts as restored when a valid reading is at or under 10% of the peak. Once the event has ended, a collected slot with no row counts too, because no row then means nobody is out.
  - Dropout, spike, implausible and plateau readings (D-026 to D-028, D-148), empty slots (D-103) and feed gaps never count.
  - The search runs past the event end up to the county's next event start, or the end of the data. An event that finds no restored slot by then has `t90_reached` false and no T90.
  - Each county reading belongs to the latest event that started in its county by then, so the search never crosses into the next event.
- **Why:** Event hours (D-041) run until fewer customers are out than the county threshold. That includes the long tail, the slow last hours while crews reach the final customers. T90 measures the bulk of the restoration, the part most customers live through. The search has to go past the event end, because in most events 10% of the peak is below the county threshold.
- **Counts:**

| year | events | T90 reached | reached by a missing row | median T90 hours | p90 T90 hours |
|---|---|---|---|---|---|
| 2022 | 158,546 | 152,838 | 48,575 | 1.5 | 6.0 |
| 2023 | 153,106 | 147,384 | 47,028 | 1.5 | 6.25 |
| 2024 | 159,970 | 153,773 | 48,565 | 1.5 | 6.5 |
| 2025 | 163,796 | 157,267 | 48,032 | 1.5 | 6.25 |

- **Checks:** New gold gate rows check unique keys, one row per event, a peak inside its event, and a restored time after the peak and before the search end. A footnote counts the events that never reach T90 (5,708 / 5,722 / 6,197 / 6,529). The synthetic gold test has two new counties, one restored only after its event ends and one whose next event stops the search. The fixture test pins four events, among them Beryl and the Puerto Rico blackout. The compare step checks the yearly counts and sums on Databricks.
- **Rows affected:** a new gold table with 635,418 rows. The gold gate grows from 107 to 118 checks, 62 of them with limits.

## D-132: Q4 says what duration includes and adds T90

- **What:** The Q4 text now says plainly that hours run until fewer customers are out than the county threshold, so they include the long tail. Q4 adds the usable events that reach T90 and their median and 90th percentile T90 (D-131). `fct_outage_events` carries `peak_at`, `restored_at`, `t90_hours`, `t90_reached` and `t90_search_end`, with two new dbt tests.
- **Result:** 6,516 of the 6,586 usable large outages reach T90, after D-148. Their median T90 is 4.50 hours against a median duration of 11.50.
- **Why:** Duration alone made slow storms look slower than the work most customers wait for. The two measures side by side show how much of each event is tail.
- **Rows affected:** none.

## D-133: The restoration forecast, what it predicts and when

- **What:** Two hours after an outage event starts (`forecast.prediction_hours`), the forecast predicts two things.
  - Remaining hours, the event's duration minus the two hours already gone.
  - Hours from that moment until T90 (D-131).
  - The moment uses only readings stamped before it. Readings mark the start of their 15-minute run (D-017), so the last one it sees starts at 1:45.
- **Scope:** Events that last more than two hours and have a county customer count. Shorter events have already ended at the moment, so there is nothing to forecast. That leaves 60,814 / 58,755 / 62,092 / 63,010 events in 2022 to 2025, 244,671 of 635,418. One 2025 event has no county customer count.
  - An event whose T90 came at or before the moment is out of scope for T90 only, since its answer is already known.
  - An event that never reaches T90 has only a lower bound, the hours to its search end. It is left out of every error measure, and XGBoost AFT takes it as right censored.
  - An event cut off by the end of the data has only a lower bound for its remaining hours too, and is treated the same way.
- **Why:** Two hours is long enough to see how an outage is growing and short enough that most of a long event is still ahead. A forecast for events that already ended would only add easy cases and flatter the errors. Every model predicts the same thing, hours after the moment, so their errors compare directly. That is also why XGBoost AFT is fit on hours after the moment, as if every event had already lasted two hours.
- **Rows affected:** none.

## D-134: Features as of the prediction moment

- **What:** `fct_restoration_features` is a dbt mart with one row per event, all 635,418. The training script applies the scope. Every feature is computed in SQL from what was known at the moment.
  - From the county's readings so far are the customers out at the start, an hour before the moment and at the last slot, the peak so far and its share of the county's customers, the last reading as a share of the peak, hours since the peak, readings so far, slots above the threshold and customer-hours so far.
  - From the place come the county customers and threshold, census region, state and geography type.
  - From the clock come the month and the UTC hour of the moment.
  - From storms comes the storm type known so far. It is the most severe NOAA storm matched to the county that began before the moment, by the match window of D-068 and the storm list of D-069. The number of such storms comes too.
  - From the state comes how many other counties in the state are at or above their threshold at the last slot.
  - From history come the county's earlier events, their share that lasted more than two hours, the mean log remaining hours and mean log T90 of those earlier events, and hours since the last event ended. Earlier events ended before this one started, and their T90 search stops at its start (D-131).
- **What it leaves out:** Readings use the raw values and the implausible flag, which looks at one reading alone. The dropout and spike flags look ahead up to eight hours (D-026, D-078), so they are not used. NOAA end times, damage and deaths are filed later, so storms count only by their type and begin time. The gold storm match picks a storm by its overlap with the whole event, which is not known yet, so the feature picks by severity, then the earliest begin, then the storm id.
- **Limits:** The county's past events come from the cleaned pipeline, where a dropout ending a past event could depend on readings up to eight hours later. The county customer count is the fixed denominator of D-021, set from 2024. NOAA storms stand in for the warnings a utility would have in real time.
- **Checks:** dbt tests keep the shares between 0 and 1 and the slot counts inside the two hours, and tie each row to `fct_outage_events`. The reconcile step matches its rows to gold per year.
- **Rows affected:** a new mart with 635,418 rows.

## D-135: A test that no feature reads the future

- **What:** `tests/test_forecast_features.py` runs on the fixture marts. For every fixture event it rebuilds each input of `fct_restoration_features` as it stood at that event's moment.
  - Readings stamped at or after the moment are dropped, and the dropout and spike flags are blanked.
  - Storms that had not begun are dropped. End times still to come become a far future date, and damage, deaths and injuries are blanked.
  - Events that had not started are dropped. Every outcome of an event still running is blanked, the event itself included, and so is T90 when it was not yet known.
  - It then runs dbt's own compiled SQL for the model on these copies. The event's row must match the full build exactly.
  - Three leaky versions of the query run through the same check and must fail it. One reads the event's own duration, one the reading at the moment and one the dropout flags.
- **Why:** A forecast that peeks at the future scores well in testing and fails in use. Replaying the real compiled SQL tests the model as built, not a copy of its logic. Blanking instead of dropping keeps the tables' shape, so a query that reads a blanked column gives a different answer and gets caught.
- **One-off check:** I also changed the compiled SQL three ways in a scratch script. Reading the slot at the moment changed 45 of 52 fixture events. Counting the event itself in its history changed 46. Taking storms that begin an hour later changed 2. The test caught all three.
- **Rows affected:** none.

## D-136: Time split and suspect events

- **What:** The models train on 2022 and 2023. The odd ISO weeks of 2024 tune them, choosing settings and stopping the boosted models early. The even weeks of 2024 calibrate them. 2025 is the test year, scored once by `forecast_restoration.py --final`. No model is refit after tuning.
- **Suspect events:** An event with a possible frozen feed (D-044) or any empty slot (D-104) is suspect. Their hours cannot be trusted, so suspect events take no part in training, tuning or calibrating. That leaves out 257 events of 2022 to 2024. In 2025 they stay in, flagged, and every result is given for all events and for clean events.
- **Why:** A split by time is the honest test for a forecast, because it is used on outages that have not happened yet. Splitting 2024 by alternating weeks gives both halves every season. A storm's events mostly fall in one week, so they rarely sit on both sides. Calibration must use events no model has seen, which is why there is no refit.
- **Counts:** 119,413 training, 32,158 tuning and 29,833 calibration events.
- **Rows affected:** none.

## D-137: Five models, one calibration

- **What:** `scripts/forecast_restoration.py` fits five models per target on the natural log of the hours. Settings and grids live in the `forecast` section of `config/pipeline.yml`.
  - Baseline gives the 10th, 50th and 90th percentiles of training hours for the storm type so far and census region. A group with fewer than 30 training events falls back to the storm type, then to every event.
  - Ridge works on standardized features. Missing values take the training median plus a missing flag. Its p10 and p90 add the 10th and 90th percentiles of its training residuals.
  - The random forest uses the same inputs, 200 trees, half the features and half the rows per tree. Its p10 and p90 add the out-of-bag residual percentiles, since in-bag residuals are too small.
  - LightGBM, the main model, fits three quantile models for p10, p50 and p90. Each picks its own number of leaves on the tuning weeks and stops early on them.
  - XGBoost AFT fits a survival model on hours after the moment. Censored events enter as lower bounds. Its quantiles are the fitted log time plus the distribution's scale times the normal or logistic quantile.
  - Each model's settings come from the tuning weeks, by the mean absolute log error of p50, the pinball loss for LightGBM and the AFT likelihood for XGBoost.
- **Calibration:** Every model gets the same one-sided split conformal shift on log hours. On the calibration weeks, p90 moves by the residual ranked `ceil(0.9 * (n + 1))` of the n events, so at least 90% sit at or under it. p10 moves the same way from below. p50 is not shifted. After the shift p10 is capped at p50 and p90 floored at it, so the three never cross.
- **Grids:** The tuning passes chose values on the edge of four grids. I widened each once. After the first pass AFT scale went up to 1.5 and LightGBM leaves to 127. After the second Ridge alpha went up to 1000 and the forest leaf size down to 5. LightGBM then took 127 leaves for the p50 of remaining hours, the edge again, but it lowered the tuning log error by about 0.001, so I stopped there. The settings the final run chose are in `docs/forecast/training_summary.csv`.
- **Why:** The baseline is what a planner could look up in a table, so a model has to beat it to be worth anything. Ridge shows how far a straight line goes. The forest and LightGBM catch interactions, like a big storm in a small county. AFT is the only one that learns from events that never reach T90, which the others must drop. Log hours make a 2 hour miss on a 3 hour outage count more than on a 60 hour one. The conformal shift gives every model the promised coverage, so the models compare on error and interval width alone.
- **Rows affected:** none.

## D-138: Test metrics, the predictions mart and the findings check

- **What:** `forecast_restoration.py --final` scores 2025 once and writes `workspace.outages_marts.fct_restoration_predictions`, one row per event in scope and model, with p10, p50 and p90 for both targets, the same before the conformal shift and the actual hours. The script writes a Parquet file to the volume under `forecast/` and creates the table from it, because the models run in Python and not in dbt.
  - `sql/analysis/forecast_metrics.sql` scores every model the same way. It gives the median absolute error in hours, the mean absolute error of log hours, p90 coverage, p10 to p90 coverage, the median interval width and p90 coverage before the shift. It gives them overall for all and for clean events, and for LightGBM by storm type and by the size of the peak so far, next to the baseline's error.
  - `sql/analysis/forecast_scope.sql` counts the events in scope per year.
  - Permutation importance for the two LightGBM p50 models goes to `docs/forecast/permutation_importance.csv`, and the chosen settings and conformal factors to `docs/forecast/training_summary.csv`.
  - `tasks.py check-findings` now also checks the tables of `docs/forecast_results.md` against the two queries and the two CSVs, and every number in the prose of that file and of `docs/model_card_restoration.md`. Files in `sql/analysis/` outside the six questions keep their whole name as their key, like `forecast_metrics`, and a table split by a column no longer repeats that column. `model` joins the column names sqlfluff accepts as identifiers.
- **Why:** Events that never reach T90 or are cut off by the end of the data have no actual hours, so they are left out of the error measures. Coverage is judged on clean events too, because a frozen feed or an empty slot makes the actual hours wrong, not the forecast. Importance is measured on the test year with each input shuffled, so it shows what the model uses on new data. It says nothing about cause.
- **Rows affected:** a new mart table with 315,050 rows, 63,010 events times five models.

## D-139: ONNX export and the runs

- **What:** The final run saves the six LightGBM models as text and as ONNX in `build/forecast/`, which git ignores, and checks ONNX Runtime against LightGBM on every test event. `docs/forecast/model_spec.json` lists each model's input columns in order, the category levels and the conformal shifts. A fast test converts a small LightGBM model and checks the same thing in CI.
- **Runs:** `run_databricks.py --steps sql compare` rebuilt every layer with the new gold table, which took 19.2 seconds to build. The gates ran 42 bronze, 34 silver and 118 gold checks and all passed, and every compare check matched DuckDB, T90 per start year included. `tasks.py job-deploy` sent the new SQL to both jobs. Full job run 1099804439210479 finished with SUCCESS in 384 seconds and matched DuckDB too. `tasks.py dbt-build` passed all 143 models and tests, and every reconcile line matched. The final forecast run took 608.7 seconds, and ONNX Runtime matched LightGBM within 3.4e-06 log hours on every test event. `check-findings` passes on the new docs. `tasks.py dbt-docs` refreshed the docs site, `docs/data_dictionary.md` and `docs/images/dbt_lineage.png`.
- **Rows affected:** none.

## D-140: Conformal shifts per storm type

- **What:** The conformal shifts of D-137 are now set per storm type so far, a Mondrian split. A storm type with at least `forecast.mondrian_min_events` calibration events, 100 in config, gets its own p10 and p90 shifts from its own calibration events. A thinner type, and `none`, take the shifts of all calibration events as before. This applies to all five models and both targets. p50 is still never shifted.
  - `docs/forecast/group_shifts.csv` lists every type that got its own shifts, the number of calibration events behind them and the two factors. For LightGBM on remaining hours the p90 factor is 1.980 for Winter Storm and 1.838 for High Wind, against 1.056 for all events.
  - `fct_restoration_predictions` keeps the one-shift values in four new columns, `remaining_p10_single_shift`, `remaining_p90_single_shift`, `t90_p10_single_shift` and `t90_p90_single_shift`. `forecast_metrics.sql` reports p90 coverage with them next to the new coverage, so the docs show both.
  - The test year was scored once more after this change. Nothing was tuned on 2025.
- **Evidence on the tuning weeks:** Overall p90 coverage stayed at 0.899 to 0.901 for every model. By storm type it was mixed. For LightGBM on remaining hours High Wind rose from 0.762 to 0.868, Tornado from 0.826 to 0.931 and Winter Storm from 0.915 to 0.965, but Heavy Snow fell from 0.855 to 0.783, Hail from 0.858 to 0.832 and Strong Wind from 0.975 to 0.932.
- **Result on 2025:** Clean LightGBM p90 coverage of remaining hours is 92.0% with the new shifts and 92.1% with one shift. Winter Storm rose from 86.7% to 93.9%, High Wind from 87.7% to 95.1% and Tornado from 86.8% to 93.8%. Heavy Snow fell from 94.1% to 89.3%, Strong Wind from 94.3% to 89.5% and Hail from 95.5% to 90.2%. For T90, Heavy Snow fell from 94.4% to 86.9%. The ranges widen where storms run long, to a median 45.67 hours for Winter Storm.
- **Row order:** The first rerun after the dbt build gave XGBoost AFT a different number of rounds than the same settings had before, because LightGBM and XGBoost results depend on row order and the rebuilt table returned its rows in a new order. `load_events` now sorts by `event_id`. A second run without `--final` reproduced every tuning number of the final run, only the timings differed.
- **Why:** One shift for all events is set mostly by events with no storm, which are 26,079 of the calibration events for remaining hours. Types that run long were under-covered by it, so a planner would trust the p90 least in the storms that matter most. The floor of 100 events keeps each type's 90th percentile from resting on a handful of events. I keep the per-type shifts as the main ones, because they fix the three largest misses and every type stays within a few points of 90%. The one-shift columns stay in the mart so the trade can be checked.
- **Rows affected:** none in the event tables. `fct_restoration_predictions` keeps 315,050 rows with four new columns.

## D-141: Unverified events in the marts

- **What:** A dbt seed, `dbt/seeds/unverified_events.csv`, lists events whose numbers I keep but do not trust, with the reason and the decisions behind it. `fct_outage_events` joins it and gains `is_unverified` and `unverified_reason`. A test checks that every unverified event has a reason and no other event has one.
- **Why:** A flag in the mart lets every page and query mark an event without changing any total. A hand edit to silver would break the rebuild. A seed keeps the list in git and reviewable, and a new entry needs no SQL change.
- **The rule:** An event is flagged when its peak is set by a shared jump that no cleaning rule catches. A shared jump is a short run of readings that several counties of one state hold in exactly the same slots, far above the readings around them, before they all fall back together. The reason names the jump, says the peak is not trusted and gives the customer-hours the jump's readings add, with their share of the event.
- **Rows affected:** 6 of 635,418 events are flagged, all in Southern California in January 2025. `tasks.py dbt-build` passed all 149 models, seeds and tests, and every reconcile line still matches gold.
- **The first rule, two tests:** At first an event was flagged only when it failed two tests. The first asked whether the event holds a run of readings far above the hour before and after that no cleaning rule catches. The second asked whether, without that run, the peak still exceeds what the utilities reported. SCE reported 413,639 customers out across its whole territory and LADWP 155,092, so Los Angeles was held against both together and the other counties against SCE alone. The peak without the run is the highest of the other valid readings, as in D-130. Before the plateau rule existed, the tests on the run of 2025-01-08 flagged Los Angeles and San Bernardino.

| event | run on 2025-01-08 21:00 to 22:30 UTC | hour before and after, highest | flagged by a rule | peak without the run | result |
|---|---|---|---|---|---|
| 06037-202501071930 Los Angeles | 1,713,949 to 1,717,886 | 230,013 and 244,621 | none of 7 | 1,454,429 | fails both, flagged |
| 06071-202501072330 San Bernardino | 336,024 to 336,062 | 46,930 and 43,619 | none of 7 | 1,383,556 | fails both, flagged |
| 06111-202501072000 Ventura | 1,077,426 to 1,077,693 | 58,579 and 127,930 | all 7, implausible | 507,301 | passes the first, not flagged |

- **After D-148:** The plateau rule now skips this run in Los Angeles, San Bernardino and Orange, and the run of 2025-01-10 from 01:00 to 02:00 UTC in Los Angeles, San Bernardino and Tulare. The two peaks without the run, 1,454,429 and 1,383,556, both came from that second run.
- **Why the rule changed:** I ran both tests again on the third jump of 2025-01-09 at 02:45 and 03:00 UTC, which five counties share and the plateau rule misses (D-148). All five fail the first test and pass the second.

| event | readings at 02:45 and 03:00 | hour before and after, highest | flagged by a rule | peak without them | two tests |
|---|---|---|---|---|---|
| 06037-202501071930 Los Angeles | 739,000 and 739,727 | 233,932 and 398,901 | none | 398,901 | fails the first, passes the second |
| 06111-202501072000 Ventura | 507,301 and 504,391 | 127,929 and 93,283 | none, both overcount | 127,930 | fails the first, passes the second |
| 06029-202501082315 Kern | 79,327 and 79,326 | 22,160 and 20,062 | none | 22,162 | fails the first, passes the second |
| 06059-202501080715 Orange | 53,326 and 53,313 | 7,358 and 25,677 | none | 28,331 | fails the first, passes the second |
| 06071-202501072330 San Bernardino | 133,462 and 133,462 | 43,615 and 70,810 | none | 251,913 | fails the first, passes the second |

  Los Angeles now passes the second test like the other four, so the two tests would flag none of them. Keeping only Los Angeles would make it an exception to its own rule. The jump hurts the peak most. A peak is one reading, so a shared jump can set it outright, while the event's customer-hours move little in most of these events. So the new rule looks at what sets the peak.
- **The six events:** Two shared jumps set peaks. The first is the third jump above. The second is a step on 2025-01-10 at 02:15 and 02:30 UTC, right after the plateau. Los Angeles reads 362,883 and 362,313, San Bernardino 251,913 twice and Tulare 2,738 twice, and all three fall at 02:45 to 150,779, 62,224 and 441. The plateau rule cannot see this step, because its hour before is the plateau itself.

| event | peak | set at | readings | their customer-hours | share of the event | peak without them |
|---|---|---|---|---|---|---|
| 06029-202501082315 Kern | 79,327 | 2025-01-09 02:45 | 79,327 and 79,326 | 39,663.25 | 26.0% | 22,162 |
| 06037-202501071930 Los Angeles | 739,727 | 2025-01-09 03:00 | 739,000 and 739,727 | 369,681.75 | 2.0% | 398,901 |
| 06059-202501080715 Orange | 53,326 | 2025-01-09 02:45 | 53,326 and 53,313 | 26,659.75 | 13.6% | 28,331 |
| 06071-202501072330 San Bernardino | 251,913 | 2025-01-10 02:15 | 251,913 and 251,913 | 125,956.5 | 2.4% | 241,888 |
| 06107-202501100215 Tulare | 2,738 | 2025-01-10 02:15 | 2,738 and 2,738 | 1,369 | 42.8% | 493 |
| 06111-202501072000 Ventura | 507,301 | 2025-01-09 02:45 | 507,301 and 504,391 | 159,753 | 5.5% | 127,930 |

  Customer-hours count only readings at or above the county threshold, capped at the county's customers, as in every event.
- **Customer-hours:** For Los Angeles, San Bernardino and Ventura the jump's readings add 2.0% to 5.5%, so their customer-hours are barely affected. For Orange, Kern and Tulare they add 13.6%, 26.0% and 42.8%. Those events are small, so the share is large, and their reasons say so. All six stay in every total.
- **Checks:** I looked at every California event of January 2025 whose peak sits on one of these slots. Besides the six, only San Mateo 06081-202501090200 peaks there, at 1,183 on 2025-01-09 at 02:45. Its readings rise from 956 at 02:00 through 993 to 1,183 and fall slowly, with no jump in that slot. It is a real small outage, so it is not flagged.
- **San Bernardino:** Its next highest reading, 241,888 on 2025-01-08 at 07:15 UTC, is a one-slot jump that Los Angeles (331,150) and Riverside (18,936) share too. So even without the step its peak stays unclear. No event's peak sits on that slot.
- **Ventura:** Its peak of 507,301 is an overcount reading, capped at its 319,506 customers in the customer-hours like every other overcount (D-024). Its seven readings of 2025-01-08 stay implausible under D-028 and count toward the plateau rule's three counties without taking its flag.
- **Scope:** I applied the rule only to these two jumps, which I checked against the readings around them and the outside figures. The other near misses of D-148, like the two Indiana clusters, are not tested yet.

## D-142: Exports for Power BI

- **What:** `scripts/export_gold.py`, run by `tasks.py export`, writes the marts to `data/gold_exports/` for Power BI.
  - Small tables go to CSV under `summary/`, which git keeps. They are the dimensions, `fct_year_totals`, `fct_state_year`, `fct_utility_reliability` and `fct_oe417_incident`, the latest quality results of each layer, the Q6 results and the forecast importance. Together they take 1.6 MB.
  - The three large tables go to Parquet with zstd compression, which git ignores. `fct_outage_events.parquet` holds 635,418 rows in 25.4 MB, `fct_restoration_predictions.parquet` 315,050 rows in 33.4 MB and `fct_county_year.parquet` 12,211 rows.
  - The events file carries the winning storm from `fct_event_storm` on each row, so the report needs no second event table.
  - `manifest.json`, which git keeps, records each file's rows, bytes, SHA-256 and column types. `export_gold.py --check` recomputes the hashes and fails if any file changed.
  - Every query has a full sort order and the writers are fixed, so a second run gave the same 16 hashes.
- **Why:** Power BI Desktop cannot reach the Free Edition warehouse without a gateway, and a file export keeps the report reproducible from the repo. CSV keeps the small tables readable in a diff. The large tables would pass GitHub's 50 MB limit as CSV and change every run, so they stay local and the manifest proves which version a report was built from. Sorted queries make the hash a real check, not noise.
- **Rows affected:** none.

## D-143: The Power BI semantic model

- **What:** `powerbi/us_grid_outages.pbip` holds the model, which imports the 16 export files through one text parameter, `ExportFolder`. Every table's Power Query reads its file relative to it.
  - The star has Years, Dates, States, Counties, Storm Types and Utilities as dimensions. The facts are Outage Events, County Years, State Years, Year Totals, Utility Reliability, OE-417 Incidents and Forecasts. Every relationship runs one way from dimension to fact, many to one. Forecasts hang off Outage Events by event ID.
  - Counties link to States, so a state filter reaches events through their county. Years filters Dates and every yearly fact, so one year slicer works on every page.
  - Dates is marked as the date table. It keeps only the study years, 1,461 of the 1,826 days in `dim_date`, since every event and incident starts by 2025. Without that the later days would add a blank year to the slicer.
  - OE-417 Incidents link to Years by the summary year, not by start date, because 50 incidents give no start date.
  - Quality Checks have no relationship. Most checks cover every year, so their year column is filtered on its own.
  - Every table, column and measure has a description. Keys and duplicate columns are hidden. Event columns sit in display folders, and month name, day name and storm type have sort columns.
- **Why:** The model mirrors the dbt marts, so a number on a page traces back to one mart and one query. One-way filters keep each path unambiguous. A parameter lets anyone who clones the repo point the report at their own copy of the exports in one place.
- **Rows affected:** none.

## D-144: Measures and the measure checks

- **What:** A Metrics table holds 33 measures in display folders, each with a description.
  - Customer Hours Lost, Events and Worst Event come from Outage Events. Worst Event breaks ties by event ID like Q1.
  - Outage Hours per 1k Customers reads County Years when counties are filtered and State Years otherwise. That keeps Puerto Rico capped at the island total and Connecticut counted once, as D-073 and D-105 require. Grouped by storm type it divides the storm's customer-hours by all customers in the filter.
  - The fixed cohort measures read Year Totals. The ratio to the first year is the times 2022 column of Q2.
  - The restoration measures leave out possible frozen feeds and events with empty slots, like Q4.
  - The utility measures compare one utility row with its peers in the same year, standard and size band, with at least five peers, like Q5.
  - The forecast measures use LightGBM unless a model is picked, and a disconnected Forecast Target table switches between remaining hours and hours to T90.
  - Footnote measures return [1] for Beryl, [2] for unverified events, [3] for Puerto Rico regions and [4] for Connecticut planning regions. Footnote Text joins the matching notes. Title measures name the picked metric, years and region.
  - Two field parameters, Metric and Grouping, switch a visual between four measures and three groupings.
- **Checks:** `powerbi/measure_checks/` holds nine DAX queries and the values each must return, copied from `docs/findings.md` and `docs/forecast_results.md`. All nine match. Two problems showed up only there.
  - The share of utilities above twice their peer median came out about half a point high. MEDIANX over the peer rows gave a lower median in the two peer groups that hold blank SAIDI values. The measures now drop blank rows before the median.
  - The forecast check took 7.4 seconds. Moving the model and target choices into CALCULATE filters brought it to 1.8 seconds for all 50 values. The utility shares of four years take 1.2 seconds.
- **Why:** Measures and not calculated columns keep every number following the slicers. Each measure copies the filters of the SQL behind its published number, and the checks prove it, so the dashboard and the docs cannot drift apart unnoticed.
- **Rows affected:** none.

## D-145: Theme and page backgrounds

- **What:** `powerbi/theme.json` is a dark theme. The page is #0B0F14, cards are #151B23, text is #E8EDF2 with #9AA5B1 for labels, and the one accent is amber #FFB000. Fonts are Segoe UI throughout.
  - Six data colors serve storm types or other categories, #338CED, #E76624, #00A888, #9887EF, #E24D8B and #0AAC23, then three greys for context. Default bars are grey #6E7A88, so only the accent or a storm color draws the eye.
  - `scripts/powerbi_backgrounds.py` draws one 1920 by 1080 SVG per page into `powerbi/backgrounds/`, plus a 480 by 270 tooltip page. Each has a header band, a filter strip, card areas and a footnote strip on a 12 column grid with 32 pixel margins and 16 pixel gutters. The script prints every card's position, which `powerbi/dashboard_plan.md` uses.
- **Why:** I checked the six colors with a palette validator for color blind safety. The closest pair under any color blindness differs by a ΔE of 10.1, the closest under normal vision by 20.1, and every color has at least 3 to 1 contrast on the card color. Eight colors failed, so storm types beyond six fold into grey. The first context grey had 2.96 to 1 contrast, so I lightened it to 3.96 to 1. A drawn grid keeps every page aligned without measuring by hand in Desktop.
- **Rows affected:** none.
- **Later:** The redesign replaced this theme and these backgrounds with a light theme (D-151). The background script moved to `powerbi/tools/backgrounds.js` (D-155).

## D-146: The Power BI project in git

- **What:** The report is saved as a Power BI project (PBIP), which stores the model as TMDL text and the report as JSON. `.gitignore` leaves out `.pbi/cache.abf`, the imported data, and `.pbi/localSettings.json`, which is per machine.
- **Why:** Text files show each model change in a diff and keep data out of git. The model holds no credentials, since it reads local files. The `ExportFolder` parameter holds my local path, so anyone else changes that one value after cloning.
- **Rows affected:** none.

## D-147: Coverage intervals per storm type

- **What:** `forecast_metrics.sql` gives each storm type's p90 coverage a 95% Wilson score interval, shown as two columns in the storm table of `docs/forecast_results.md`. Heavy Snow covers 89.3% of 272 test events for remaining hours, with an interval of 85.1% to 92.5%. For hours to T90 it covers 86.9% of 251 events, with an interval of 82.1% to 90.5%.
- **Why:** A type a little under 90% on a few hundred events may just be noise. Both Heavy Snow intervals include 90%, so neither shortfall is a clear miss. The T90 one only just includes it. I chose Wilson because it stays inside 0 to 100% and behaves well for shares near 1. The exact Clopper-Pearson interval for the remaining-hours case is 85.0% to 92.7%, so the choice changes nothing here.
- **Rows affected:** none. The forecasts and shifts are unchanged.

---

## Shared-slot plateaus (Phase 16a)

Counts below come from `scripts/sensitivity_plateau.py`. It reads the silver test database kept by `test_silver_duckdb.py --all-years` and prints every table in D-148 in about two minutes. Times are UTC.

## D-148: Runs that several counties share in the same slots are skipped like spikes (**Decided**)

- **What:** A county run is 2 to 12 readings in a row, each at least 5,000. Its lowest reading must be within 2% of its highest. Its lowest reading must also be at least 3 times the baseline and at least 5,000 above it. The baseline is the highest reading in the hour before or the hour after, and each of those hours must hold a reading. Dropout readings count in neither the run nor the baseline. A run is a plateau when at least 3 counties of one state have a run in exactly the same slots. Puerto Rico is left out. Each reading of a plateau gets `is_plateau` unless an earlier rule already flagged it, so spike and implausible readings count toward the 3 counties but keep their own flag. Gold skips plateau readings like spikes (D-040), and the overcount flag of D-024 leaves them alone. The values sit in `eaglei.cleaning.plateau` in config.
- **Why:** On 2025-01-08 from 21:00 to 22:30, Los Angeles, San Bernardino, Orange and Ventura all jump to many times the hour before and after in exactly the same seven slots. They stay flat and fall back together. On 2025-01-10 from 01:00 to 02:00, Los Angeles, San Bernardino and Tulare do the same for five slots. Real outages in neighboring counties do not start and end in the same quarter hour and stay flat in between, so the shared timing points to a fault in the feed. No earlier rule caught either run (D-124). Only Ventura's readings of January 8 were already flagged, as implausible.
- **Tulare:** January 10 needs Tulare as its third county, so I checked it first. OE-417 has no California incident after 2025-01-08 07:00. Tulare's jump of 7,730 is far below the 50,000-customer line that makes an outage reportable. NOAA has only a Frost/Freeze record for the county those days. I found no sign of a real outage.
- **Sensitivity:** Each row moves one setting away from config and keeps the rest. A county run is one county's run that passes every limit. Readings are those inside caught runs. Customer-hours are what those readings carried before the rule, counting only otherwise valid readings at or above the county threshold. A storm onset is the first 6 hours of a storm-matched event, 51,266 in all. Onsets hit counts onsets that hold a caught run. Shape only counts onsets that hold a run passing every limit before the shared-slot test.

| varied | value | clusters | county runs | readings | customer-hours | onsets hit | onsets, shape only | 2025-01-08 counties | 2025-01-10 counties |
|---|---|---|---|---|---|---|---|---|---|
| min_counties | 2 | 8 | 19 | 85 | 7,253,716.0 | 0 | 46 | 4 | 3 |
| min_counties | 3 (config) | 2 | 7 | 43 | 6,916,972.0 | 0 | 46 | 4 | 3 |
| min_counties | 4 | 1 | 4 | 28 | 4,033,356.5 | 0 | 46 | 4 | 0 |
| min_jump_factor | 2 | 3 | 11 | 54 | 7,282,650.25 | 0 | 64 | 4 | 4 |
| min_jump_factor | 3 (config) | 2 | 7 | 43 | 6,916,972.0 | 0 | 46 | 4 | 3 |
| min_jump_factor | 4 | 1 | 4 | 28 | 4,033,356.5 | 0 | 39 | 4 | 0 |
| min_jump_factor | 5 | 1 | 4 | 28 | 4,033,356.5 | 0 | 36 | 4 | 0 |
| max_flat_share | 0.005 | 2 | 7 | 43 | 6,916,972.0 | 0 | 34 | 4 | 3 |
| max_flat_share | 0.01 | 2 | 7 | 43 | 6,916,972.0 | 0 | 40 | 4 | 3 |
| max_flat_share | 0.02 (config) | 2 | 7 | 43 | 6,916,972.0 | 0 | 46 | 4 | 3 |
| max_flat_share | 0.05 | 2 | 7 | 43 | 6,916,972.0 | 0 | 59 | 4 | 3 |
| min_slots | 1 | 12 | 47 | 83 | 7,377,845.75 | 5 | 126 | 4 | 3 |
| min_slots | 2 (config) | 2 | 7 | 43 | 6,916,972.0 | 0 | 46 | 4 | 3 |
| min_slots | 3 | 2 | 7 | 43 | 6,916,972.0 | 0 | 29 | 4 | 3 |
| max_slots | 4 | 0 | 0 | 0 | 0.0 | 0 | 32 | 0 | 0 |
| max_slots | 8 | 2 | 7 | 43 | 6,916,972.0 | 0 | 45 | 4 | 3 |
| max_slots | 12 (config) | 2 | 7 | 43 | 6,916,972.0 | 0 | 46 | 4 | 3 |
| max_slots | 16 | 2 | 7 | 43 | 6,916,972.0 | 0 | 49 | 4 | 3 |
| min_jump_customers | 500 | 27 | 94 | 345 | 7,116,220.0 | 1 | 1,941 | 4 | 4 |
| min_jump_customers | 1000 | 10 | 36 | 140 | 7,050,474.25 | 0 | 1,145 | 4 | 3 |
| min_jump_customers | 2500 | 3 | 10 | 49 | 6,925,550.75 | 0 | 282 | 4 | 3 |
| min_jump_customers | 5000 (config) | 2 | 7 | 43 | 6,916,972.0 | 0 | 46 | 4 | 3 |
| min_jump_customers | 7500 | 2 | 7 | 43 | 6,916,972.0 | 0 | 14 | 4 | 3 |
| min_jump_customers | 10000 | 1 | 4 | 28 | 4,033,356.5 | 0 | 6 | 4 | 0 |
| both_sides | True (config) | 2 | 7 | 43 | 6,916,972.0 | 0 | 46 | 4 | 3 |
| both_sides | False | 7 | 27 | 137 | 7,325,698.25 | 3 | 67 | 4 | 3 |
| exclude_pr | True (config) | 2 | 7 | 43 | 6,916,972.0 | 0 | 46 | 4 | 3 |
| exclude_pr | False | 4 | 13 | 55 | 6,962,945.0 | 0 | 51 | 4 | 3 |

- **Placebo:** At config the rule catches no storm onset, 0 of 51,266. Up to 46 onsets hold a run of the right shape in one county, so the shared-slot test is what keeps real storms out. One slot instead of two hits 5 onsets, dropping the both-sides test hits 3, and a jump of 500 hits 1.
- **Margins:** For each caught cluster, the value of each limit at which it loses the county it needs.

| start | slots | counties | factor drops it above | flat share it needs | jump drops it above |
|---|---|---|---|---|---|
| 2025-01-08 21:00 | 7 | 4 | 7.16 | 0.192% | 289,094 |
| 2025-01-10 01:00 | 5 | 3 | 3.82 | 0.315% | 7,730 |

  - January 8 has a county to spare, so it stays caught when 4 counties are required, and only a factor above 7.16 drops it.
  - January 10 has no spare county. It needs Los Angeles, San Bernardino and Tulare all three. Requiring 4 counties, a factor above 3.82 or a jump above 7,730 drops it. The config values of 3 and 5,000 sit inside that margin, but not by much.
  - Both clusters are flat far inside 2%, so the flat limit decides nothing between 0.5% and 5%.
- **Why these values:**
  - 3 counties, not 2. At 2 the rule adds six two-county clusters, five of them with fewer than 70,000 customer-hours and no OE-417 incident in their counties.
  - A jump of 5,000, not 1,000. At 1,000 it catches 10 clusters. The eight small ones have no outside evidence, and removing whole events on shape alone is worse than keeping them.
  - A factor of 3. At 2 it also catches the third jump below in three counties, but the shape-only onsets rise from 46 to 64, so more real storm rises would rest on the shared-slot test alone.
  - Both sides required. Without it the rule catches 7 clusters and hits 3 onsets, among them Massachusetts on 2025-07-04, when OE-417 has two weather incidents for the state.
  - Puerto Rico left out. With it the rule adds clusters on 2022-04-14 and 2024-08-01. OE-417 has a Puerto Rico generator loss at 08:06 on 2024-08-01, and load shedding after a generator trip has the same shape and is real.
  - 2 to 12 slots. One slot would turn the rule into a shared spike rule that hits real onsets. The caught clusters do not change between 8 and 16 slots, and 12 leaves room for runs up to three hours.
- **Known misses:** `sensitivity_plateau.py` lists every cluster that one looser setting would catch, so a later change can be checked against them.
  - The third jump in Southern California, 2025-01-09 at 02:45 and 03:00. Los Angeles, Ventura, Kern, Orange and San Bernardino jump in the same two slots and fall back. Only Ventura, at 3.94 times its baseline, and Kern, at 3.58, clear the factor of 3. Orange reaches 2.08, San Bernardino 1.88 and Los Angeles 1.85, because each has a high reading in the hour after, 25,677, 70,810 and 398,901. A factor of 2 would catch Kern, Orange and Ventura with 226,076.0 customer-hours, and still not Los Angeles. The jump sets the peaks of Los Angeles, Ventura, Kern and Orange, so those events are flagged (D-141).
  - Two clusters in northern Indiana. On 2024-09-08 from 04:30, Lake, LaPorte, Marshall and Porter jump for 4 slots, with 69,215.0 customer-hours. On 2024-09-22 from 05:00, the same four with Elkhart and Steuben jump for 3 slots, with 101,260.5. Too few of their counties have a reading on both sides, so both fail the both-sides test. OE-417 has no Indiana incident within a day of either. They look like the same kind of fault, but without a reading on each side the rule cannot tell a fault from an outage that began or ended in a gap.
  - A step on 2025-01-10 at 02:15 and 02:30, right after the second plateau. Los Angeles, San Bernardino and Tulare hold flat at 362,883, 251,913 and 2,738 and fall together at 02:45. The rule cannot see it, because the hour before is the plateau itself, so no run clears the factor. It sets the peaks of San Bernardino and Tulare (D-141).
  - A one-slot jump on 2025-01-08 at 07:15 in Los Angeles, San Bernardino and Riverside. One slot is below the rule's minimum of two, and a shared spike rule would hit real storm onsets (the min_slots 1 row above).
  - The others one step away are a Minnesota cluster on 2024-01-23, a Maryland one on 2025-01-29 that lasts 12 slots, Massachusetts on 2025-07-04 and five more two-county clusters.
- **The stage:** My first version found the baselines with RANGE windows over every reading, about 108 million rows, and took 176 seconds on DuckDB. Now the stage keeps only readings of 5,000 or more and joins each to the readings at exact offsets of one to four slots, with SEQUENCE and EXPLODE as in D-079. It takes 15 seconds on DuckDB and 9.4 seconds on Databricks, and both versions give the same 43 rows, the 36 plateau readings and Ventura's 7 implausible ones.
- **Incremental loads:** A plateau flag can depend on readings up to 225 minutes after it, a whole run and the hour after. The 510 minutes of context that D-107 already keeps cover that. `load_params` now checks both reaches.
- **Denominators:** unchanged. They are locked to 2022 to 2024 (D-106), and both runs fall in 2025.
- **Rows affected:** 36 readings in 2025 get `is_plateau`, 12 in Los Angeles, 12 in San Bernardino, 7 in Orange and 5 in Tulare. Overcount readings in 2025 fall from 3,446 to 3,441, since San Bernardino's five readings of 1,383,556 are now plateau readings, and overcount counties fall from 73 to 72. No reading carries two flags. Four events change, and 2025 keeps 163,796 events.

| event before | event after | hours | customer-hours before | customer-hours after | peak before | peak after |
|---|---|---|---|---|---|---|
| 06037-202501071930 Los Angeles | same | 432.00 | 23,252,039.75 | 18,436,154 | 1,717,886 | 739,727 |
| 06071-202501072330 San Bernardino | same | 220.50 | 6,803,984 | 5,159,197 | 1,383,556 | 251,913 |
| 06059-202501080715 Orange | same | 29.00 | 639,193.75 | 195,979.5 | 253,449 | 53,326 |
| 06107-202501100100 Tulare | 06107-202501100215 | 5.75 to 4.50 | 16,284.25 | 3,199.25 | 10,468 | 2,738 |

  - 2025 loses 6,916,972 customer-hours, from 710,054,827 to 703,137,855. Los Angeles moves from 13th to 17th in Q1, and California from 16th to 18th among states in 2025.
  - T90 grows from 1.75 to 26.5 hours in Los Angeles and from 1.75 to 20.75 hours in San Bernardino. Orange's falls from 1.25 to 0.5 hours, since its peak now comes from the third jump, which falls back at once. Tulare's new event has a T90 of 4.5 hours and leaves the large outages of Q4, which now hold 6,667.
  - The NOAA matched share of 2025 customer-hours falls from 53.2% to 52.7%. The OE-417 check keeps every label, and its California sums for 2025-01-07, 01-08 and 01-10 fall.
  - In the forecast, the Los Angeles and San Bernardino targets for hours to T90 grew, from 25.25 to 56.0 and from 49.25 to 69.5 hours. Their LightGBM p90 of 32.30 and 65.35 stayed, so both flipped from covered to missed. 219 later 2025 events in scope got new predictions, every one in the four counties after the changed event (20 in Los Angeles, 26 in Orange, 100 in San Bernardino and 73 in Tulare), through the county's past T90 hours. Tulare's new event enters the T90 scope, so the T90 tables hold 59,119 events, one more. The models and shifts did not change, and a second scoring matched the first.
- **Runs:** The DuckDB full and incremental rebuilds give the same hash for 2024 and 2025 (D-107). The quality gates pass 42 bronze, 34 silver and 118 gold checks. On Databricks the SQL run took 374 seconds and matched DuckDB on every compare check. `tasks.py job-deploy` redeployed both jobs, and incremental job run 445704196779716 succeeded in 250 seconds with all 27 proof rows yes. `tasks.py dbt-build` passed all 149, every reconcile line matches, and `tasks.py check-findings` passes.
- **Later finding:** Time travel showed one more changed row, in `gold_event_restoration`. Tulare's earlier event 06107-202501071645 kept its T90 of 7.25 hours, but its search end moved from 2025-01-10 01:00 to 02:15. The T90 search stops at the county's next event start (D-131), and that event now starts at 02:15 instead of 01:00. No number in the findings changes (D-166).


## D-149: Coverage shares average integer flags

- **What:** `forecast_metrics.sql` builds its four coverage flags as `THEN 1 ELSE 0` instead of `THEN 1.0 ELSE 0.0`. `tests/test_sql_rules.py` now fails on any 0 or 1 decimal flag in the SQL files and dbt models.
- **Why:** Databricks reads `1.0` as a decimal, and the average of a decimal keeps only four more places. A share just under a rounding edge was rounded up there first and then rounded again by the cast to one place. DuckDB averages to a double, so the local tests never showed it. Measure check 08 found it (D-144). The Power BI measure gave 91.7% single shift coverage for the baseline's hours to T90 on clean events, while the published table said 91.8%. A search of every SQL file, dbt model and script found no other decimal flag or decimal average in a share. Integer flags average to a double on both engines.
- **Rows affected:** two table cells in `docs/forecast_results.md`, both single shift p90 coverage for hours to T90. Clean events with the baseline go from 91.8% to 91.7%, and all events with LightGBM from 91.3% to 91.2%. No other value in the 52 rows of the query changes, and no prose quotes either cell.

## D-150: County maps for the Hardest hit page

- **What:** The Hardest hit map is three Shape maps keyed on the 5-digit county FIPS code, one for the lower 48 states with DC and two insets for Alaska and Hawaii. Their map files sit in `powerbi/maps/`.
  - `counties-10m.json` is us-atlas 3.0.1 from npm, published 2023-04-19 and kept unchanged. us-atlas is ISC licensed (Copyright 2013-2019 Michael Bostock, see `us-atlas-LICENSE.txt`). Its county lines come from the US Census Bureau 2017 cartographic boundary files, which are public domain. The file's SHA-256 is 145aaf5d1433352a6a1d8e86b5f149c7c653f9171baf14aaf75ee66575def1b0.
  - `build_maps.py` cuts it into `us-counties-lower48.json` (3,108 counties), `us-counties-alaska.json` (29) and `us-counties-hawaii.json` (5). It keeps the counties of each region and drops the arcs no county uses, so each file's bounds fit its region. It moves the Aleutian points east of the 180th meridian to the west side, so Alaska stays in one frame. Rerun it with `uv run python powerbi/maps/build_maps.py` after changing the source file.
  - The report embeds the three files as ShapeMap resources, in the encoding Desktop writes when a custom map is loaded by hand. The projection is Mercator, since the custom map menu offers no Albers.
  - Puerto Rico regions are filtered off the maps. They are LUMA regions keyed by one municipio's code each, so they would paint a single municipio.
- **Why:** Azure Maps placed no data in this Desktop session. The university tenant most likely blocks its geocoding, since five variants failed the same way. A Shape map needs no online service, matches on FIPS codes instead of names that repeat (Baltimore city and Baltimore County), and keeps the map files in git. The full US file drew the map tiny, because the Aleutians cross the 180th meridian and stretch the frame, so I cut it in three.
- **Coverage:** 3,068 of the 3,078 counties in `dim_county` match the 2017 lines. The nine Connecticut planning regions of 2025 and Chugach, Alaska, split from Valdez-Cordova in 2019, do not draw. The ranks and the county table still include them.
- **Rows affected:** none.

## D-151: The report redesign

- **What:** I rebuilt the report on a light theme with one question per page. Each page title answers its question with a number from the data.
  - Nine pages in reading order. Overview, 2024 season (new), Hardest hit, Storms, Event detail, Utilities, Forecast, Equity and Data quality. Four tooltip pages for a county, a state, a storm type and the footnotes, plus a help tooltip for each page. `powerbi/dashboard_plan.md` has the layout of every page and `powerbi/design_brief.md` the colors and type.
  - The Daylight theme replaces the dark theme of D-145. The page is #F6F4EF, cards are white, text is #1F2933 with #52606D for labels, and one accent, teal #0F766E, marks the item that matters on a chart.
  - Storm types take the color of one of seven families, plus Other and Unmatched. I picked the seven colors with a search over the Okabe-Ito and Paul Tol color blind palettes. Each has at least 3 to 1 contrast on white. The families and the unmatched grey stay at least 15.1 apart in CIELAB under normal vision, deuteranopia, protanopia and tritanopia. A family always shows with its icon and name as well.
  - Maps and heat tables share one scale from pale blue to deep brown. The edges are fixed per metric near the quintiles of all state-years and county-years, so a color means the same thing in every year. Hours per 1,000 customers adds a sixth bin at 100,000 and over, which holds 2 state-years and 76 rankable county-years.
  - The model gained the tables Trend Years, Story Stops, Heat Legend, Forecast Band and Actual Band, the storm family columns on Storm Types and a Month start column on Dates. One relationship links Heat Legend to the Metric chips, so the map legend follows the picked metric. The Metrics table went from 58 to 115 measures, after the removal in D-152. No imported table, export or the `ExportFolder` parameter changed.
- **Rules picked from the data:**
  - **2024 season stops.** A state joins a stop when it holds at least 5% of the customer-hours that NOAA matched to a tropical storm record in the stop's days. Beryl has no NOAA record (D-081), so its stop ranks all events instead. A stop then counts every event that started in its states and days, matched or not, so inland Helene outages filed as floods still count.

    | Stop | Events that started (UTC) | States | Their share |
    |---|---|---|---|
    | Beryl | 8 to 9 July 2024 | TX | 98.4% of all customer-hours in the window |
    | Debby | 5 to 9 August | FL, GA | 71.7% and 24.4% of tropical-matched |
    | Francine | 11 to 12 September | LA | 98.2% of tropical-matched |
    | Helene | 26 to 28 September | SC, GA, NC, FL | 40.8%, 33.1%, 19.1% and 7.0% of tropical-matched |
    | Milton | 9 to 11 October | FL | 100% of tropical-matched, rounded |
    | Whole year | all of 2024 | all | |

  - **Timeline labels.** Months at or above 125 million customer-hours get a label, and so does December 2022 for Elliott. A storm name appears only where the month's worst event is in that storm's path. Other months name their worst county. A county label gives way to a larger labelled month next to it, so August 2024 (Cuyahoga, OH) between Beryl and Helene has none. The worst single event of December 2022 is Moore, NC on 4 December. But events that started from 22 to 26 December hold 52,281,625.25 of the month's 94,044,395 customer-hours, so the label says Elliott. A line under the chart says that unmatched means NOAA filed no storm record.
  - **Event detail.** The page opens on the largest 2025 event that is not unverified and has a forecast not marked suspect (D-136, D-141). That is Allegheny, PA from 29 April 2025, with 14,412,368 customer-hours over 195.75 hours. The help text names Los Angeles in January 2025 as the drill through example, because it shows every flag.
- **Check 10:** The redesign put numbers on screen that no other check held. These are the fixed cohort changes on the Overview cards, the stop numbers, the labelled months and the default event. `powerbi/measure_checks/10_report_numbers.sql` computes them with DuckDB from the exports, never from the model, and writes the 65 rows of `10_report_numbers.csv`. `10_report_numbers.dax` returns the same rows from the model, and the two match.
- **Why:** The first build (D-143 to D-145) showed the right numbers but left the reader to find the story. An operations director wants the answer in the title and the reason in the first chart. I also wanted a light page where only color with a meaning stands out. Picking stop states and labelled months by a rule keeps my own taste out of what the pages stress.
- **Rows affected:** none.

## D-152: Eight unused report measures removed

- **What:** I deleted eight measures from the Metrics table in one model change.
  - Cohort Bar Color, Footnote Line, Forecast P50 Hours, Forecast Actual Hours and Title Page served the first build of the pages (D-143 to D-145). The redesign dropped the cohort columns, the footnote strip, the forecast scatter and the subtitle card that used them.
  - Fixed-Cohort YoY Change came with the model (D-144) and was never placed on a page. The Overview cards use the Change measures of the redesign instead.
  - Legend In Metric and Legend Text Color came with the redesign for the map legend tables. The bar legends that replaced them read Legend Label and Legend Color only.
- **Why:** No page, visual, bookmark or other measure uses them now. A measure nobody reads still shows in the field list and still has to stay right when the data changes.
- **Checks:** Before the change, `INFO.CALCDEPENDENCY` listed no object that refers to any of the eight, and no file of the report names them. After it, the model holds 115 measures and none is in an error state. The nine measure checks and check 10 return the same 196 rows as before. `powerbi/tools/measures.json` and the plan docs no longer list them.
- **Rows affected:** none.

## D-153: Hex tile map of the states

- **What:** The Overview map is two Shape maps of the same size stacked on each other. `powerbi/maps/build_hex.py` writes both map files from a fixed layout.
  - `us-states-hex.json` holds one pointy-top hexagon for each state, DC, Puerto Rico and the Virgin Islands, 53 tiles in all. Each is keyed by its 2-digit state FIPS code from `data/reference/state_regions.csv`. The state letters are cut out as holes, and the inner parts of letters such as A and O stay as small islands.
  - `us-states-hex-labels.json` holds the same hexagons without holes. It sits underneath and takes the letter color from the Hex Label Color measure, so the letters show through the holes. They are dark on bins 0 to 4 and white on bins 5 and 6.
  - Both files share one bounding box, so both maps fit the same frame and line up. The grid sits on the equator, so the Mercator projection stretches it by less than 1%.
  - The letters are DejaVu Sans Bold outlines from matplotlib. Each letter is set on its own with a gap, because kerned outlines can overlap and two overlapping holes flip back to the tile color.
  - The Hex Color measure bins the metric picked in the Metric chips with the edges in Heat Legend (D-151). Hover opens the state tooltip.
  - Rerun it with `uv run python powerbi/maps/build_hex.py`. Two runs give byte for byte the same files. `build.js` copies both into the report as ShapeMap resources.
- **Why:** On a normal state map, large empty states look important and small dense ones disappear. Equal tiles give every state the same weight, and Puerto Rico and the Virgin Islands get a tile of their own. A Shape map cannot draw labels, so the letters are cut into the shapes. Azure Maps is blocked in my tenant (D-150).
- **Rows affected:** none.

## D-154: Legends and colors on every chart

- **What:** Every color, size or line style with a meaning has a legend or a direct label, and color is never the only cue.
  - The heat legends are small bar charts on Heat Legend, one bar per bin with its real range, colored by the Legend Color measure. The last bar is the no events swatch. Each sits at the left of its map on Overview, 2024 season and Hardest hit.
  - The storm key is one image, `powerbi/backgrounds/storm-legend.svg`, with each family's swatch and name. It sits in the same box at the right of the chip strip on every page that colors by storm.
  - Paired bars have a legend with plain names and labels on the bars. The footer has the flag key for ⚠ and the notes [1] to [4]. Single series charts have no legend.
  - Every chart, map and tooltip sets its own colors through fill rules, color measures or a fill per storm family. None falls back to the theme palette.
- **Why:**
  - I first built the heat legends as tables. Desktop draws sort and filter pills over tables in edit view, and no setting hides them. Bar charts have no pills.
  - Desktop fills a selected chip with the first theme color made 40% darker, and no chip setting changes that. So the first theme color is #19C5B7, which turns into the accent #0F766E on a selected chip. That color must then never fill a chart by accident, which is why every visual sets its own colors.
- **Checks:**
  - A scan of the visual files found no data visual without its own colors.
  - On screenshots of all 13 pages a pixel count found no #19C5B7. The same count finds 16,870 pixels of #0F766E on Overview, so the method sees colors.
  - A DAX test found no blank from any color measure across every metric and year, 54 states, 3,078 counties and the six stops.
  - Every text and fill pair has at least 4.5 to 1 contrast except text on the fourth heat bin #D5621C, at 3.93 dark and 3.75 white. Every such cell also carries its number (`powerbi/review_notes.md`).
- **Rows affected:** none.

## D-155: Page generator, background script and display limits

- **What:**
  - `powerbi/tools/gen.js` holds every page, visual, filter, interaction and bookmark of the report. `powerbi/tools/build.js` writes them with the theme, images and maps into `powerbi/us_grid_outages.Report`. It stops on a page that repeats a visual name.
  - `powerbi/tools/backgrounds.js` writes `powerbi/backgrounds/daylight.svg` and `storm-legend.svg` from the constants in gen.js. It prints the contrast of every text color on every surface it uses. It replaces `scripts/powerbi_backgrounds.py` from D-145, which I deleted once nothing referred to it. The nine dark backgrounds of the first build were no longer in the report, so I deleted them from `powerbi/backgrounds/`.
  - `build.js` copies the county maps of D-150 from `powerbi/maps/` as they are. Parsed, they equal the files Desktop wrote before, only without the extra whitespace.
  - The flags on Event detail are measures with the format `"Yes";"Yes";"No"`, so a blank shows as No instead of an empty card.
  - A card value stops at about four lines and a card subtitle at three. So the footnotes tooltip is a one-cell table, whose row grows with its text, on a 720 by 300 page. Each help tooltip page is as tall as its text.
  - The largest event card on 2024 season uses 16 pt text with wrap, so "Terrebonne, LA" fits.
- **Why:** Writing pages from one script keeps the grid, colors and chip states the same on every page, and a rebuild after a model change takes seconds. The duplicate name check exists because two visuals with one name share a folder, and the later one silently replaced the first. That is how the Data quality flags table once went missing.
- **Rows affected:** none.

## D-156: Utility and state as the key of the worst 12 chart

- **What:**
  - A column `Utility Reliability[Utility and state]` joins the utility name and the state, for example "Appalachian Power Co (VA)". It drops the " - (TN)" style suffix that EIA adds to some names, since the state follows anyway.
  - The Utilities chart of the 12 large utilities furthest above their peer median, and its Top N filter, rank on that column instead of the utility name.
  - The every-utility table lists the same column, so it shows the same names as the chart. Its separate State column is gone.
  - Labels sit only on the darker bar with major event days, on a white background. The value without major event days is in the tooltip and the table.
  - The headline starts "Of utilities with 100,000+ customers", since the table below includes small utilities with far higher ratios.
- **Why:** The independent review (`powerbi/review_16d.md`, A1) found that the Top N filter worked the ratio out per utility name. For a utility that reports in several states the ratio is blank at that level, so the chart dropped Appalachian Power Co in Virginia (6.09) and West Virginia (5.65), Avista Corp in Idaho (5.31) and Indiana Michigan Power Co in Michigan (5.09). Name and state is unique in every year, with as many rows as utility number and state.
- **Rows affected:** none in the data. The chart now runs from Great Lakes Energy Coop (MI) at 24.02 to Consumers Energy Co (MI) at 3.78, and all 12 rows are in measure check 10 (D-164).

## D-157: Event detail takes only the event ID from a drill-through

- **What:**
  - The drill-through on Event detail no longer keeps all filters. Only the Event ID passes.
  - `County Customer Hours All Events` removes every filter, then keeps the event's county and the month on the axis. So the county history holds even if another filter slips through.
- **Why:** A drill-through kept every filter of the source row by default, including its event start and the year chip. After a drill from Overview the chart titled "by month, 2022 to 2025" showed one month for Los Angeles instead of 48 (review A2).
- **Rows affected:** none. A DAX query gives 48 months for Los Angeles with and without a filter on its event start. The click itself is in `powerbi/review_notes.md` under the interactions I could not see.

## D-158: Headlines and words that follow the selection

- **What:**
  - `Selected Region Text` notices a filter on any state column, so a click on the Texas hex reads "in Texas". `Title Hardest Hit` says "had" instead of "lost the most" when one county is picked. `Title Forecast` names a storm type picked on the dot chart.
  - The Storms headline skips unmatched outages, as the findings table does. The event table title names the pick, for example "Ten largest events, 2024".
  - The Overview subtitle says the card bars and change lines keep the same 3,001 counties.
  - With median restoration hours picked, the Overview heat key and the state tooltip read "Median restoration hours (15-minute steps)". A new measure, `Map Metric Label`, adds the words. `Map Metric Name` stays as it was, because five measures match its text against the metric chips and the `Heat Legend` rows.
- **Why:** The review found three headlines that kept their national wording after a click had narrowed the number, and a headline that read wider than its scope (B1, B2). It also asked for smaller honesty fixes, among them a key that says restoration times move in 15-minute steps (B6).
- **Rows affected:** none. The review records the DAX results before and after, for example "2024 was the worst year in Texas, 20,795.5 hours per 1,000 customers, 8.48 times 2022" after a hex click. A query over the four metric chips shows that only the median label changes, and Texas in 2024 keeps its 1.5 hours and its heat bin.

## D-159: Colors that pass contrast and keep their meaning

- **What:**
  - Heat bin 4 is `#E3722C` instead of `#D5621C`, in the `Heat Legend` table and in `HEAT` in gen.js. Dark text on it reaches 4.71 to 1.
  - The forecast calibration grid uses its own teal ramp, `TEAL` in gen.js, from `#F2F3F5` to `#0F766E`. Cells at 30% or more of their row take white text.
  - The NOAA storm card on Event detail writes the storm name in dark text, with the family icon in color at its left.
  - The forecast table on Event detail has no data bars.
- **Why:** Dark text on the old bin 4 reached only 3.93 to 1 (review D1). Of the lighter and darker shades I tested, `#E3722C` keeps the larger step to its neighbours under simulated color blindness. On the grid the darkest cells sit on the diagonal, where the forecast was right, so the outage palette read as bad news there (B4). Three family colors sit at the 3 to 1 floor as text (D3). The Ridge p90 of 5,021.25 hours set the bar scale and left the other models as slivers (B5).
- **Rows affected:** none. `node powerbi/tools/backgrounds.js` prints every pair and reports none under its target.

## D-160: Plain names on screen

- **What:**
  - Two display columns give readable names. `Storm Types[Storm type name]` writes the unmatched type as "Unmatched", like the storm family, and `Forecasts[Model name]` reads Baseline, LightGBM, Random forest, Ridge and XGBoost AFT. Chips, axes and tables use them instead of the codes.
  - Equity says "most vulnerable" and "least vulnerable" and "Quartile 1 to 4" instead of Q1 and Q4.
  - Question numbers and decision IDs moved out of subtitles into footers.
  - The flag column on Data quality reads "Empty slots (2025 data)", since the 6 events it counts in 2024 run into empty 2025 slots.
  - The Forecast card value and the Data quality subtitle no longer cut off.
- **Why:** Q4 meant a quartile on one page and question 4 on another (review C1). Codes like `xgboost_aft` and a lower case "unmatched" read as leftovers to anyone who did not build the model (C3, C5). A decision ID tells a reader nothing in a subtitle, but it is useful in a footer (C2).
- **Rows affected:** none.
## D-161: How long, a page of past restoration times

- **What:**
  - A page after Storms. A reader picks one storm family, one outage size and any regions, and four cards give how long past outages like that lasted. They show the 10th percentile, the median and the 90th percentile of duration, and the median hours from the peak until 90% of the peak customers were back (T90).
  - A card shows a number only when 30 or more usable past outages sit behind it, or 30 usable T90 values for the T90 card. Below that it says "Too few past outages to estimate", and the line under the cards gives the count. The duration band chart is empty under 30 as well.
  - Outage size is peak customers out, under 1,000, 1,000 to 10,000, 10,000 to 100,000 and 100,000 or more. Duration bands run from under 1 hour to 4 days or more. Both are columns of `Outage Events` with a hidden sort order.
  - A table lists the 15 longest usable outages of the pick, and a right-click opens one in Event detail.
  - The subtitle and the help say the page describes past outages, not a forecast for one outage.
  - The page is called How long in the navigation. "What to expect" does not fit, since eleven buttons leave about 72 pixels each.
- **Why:** A range resting on a handful of events would look more certain than it is, so I set the floor at 30. Usable outages follow the findings rule and leave out possible frozen feeds and events with empty 2025 slots (D-044, D-103, D-104). Duration ends when the county falls back under its event threshold (D-038), and the page says so.
- **Rows affected:** none. All outages give 634,019 usable past outages, 0.25, 1.50 and 6.75 hours and a T90 of 1.50 hours. These, the eight band shares, the 15 longest and four sample picks are in check 10.

## D-162: Seasons, a page of months and days

- **What:**
  - Small multiples, one panel per census region. Each panel stacks the region's customer-hours by month and storm family as a share of the region's four years, so the panels compare on one scale.
  - A calendar for one picked year below it. Rows are months, columns days 1 to 31, and each cell gives millions of customer-hours of outages that started that day, colored on a new `Heat Legend` metric, customer-hours per day. A dot means under 1 million and 0 means no outage.
  - The headline names each region's worst month, and the calendar title names the worst day of the picked year and regions. Region chips change both views and the year chip only the calendar.
- **Why:** The other pages answer where and which storm, but not when in the year. Four years is a short record, so the subtitle says one storm can own a month and gives Fiona as the example.
- **Rows affected:** none. Check 10 holds each region's worst month and its share, from South September at 31.2% to Territory September at 50.2%, the worst day of each year with 359.0 million on 27 September 2024, and the Fiona share. Events that started from 17 to 30 September 2022 hold 85.1% of the Territory's September customer-hours, and 83.4% of its large outage thunderstorm customer-hours. That second share backs the new note on the Storms region chart.

## D-163: Against similar outages, and the Event detail layout

- **What:**
  - A card on Event detail gives the share of usable past outages of the same storm family and outage size that ended sooner than this one. When fewer than 30 share the family, it compares by size alone and says how many shared the family. It compares nothing when the event itself has a possible frozen feed or empty 2025 slots, or when fewer than 30 peers exist.
  - The peak check is a wrapped one-column table under a Peak check heading, sized for the longest reason, which runs to seven lines for San Bernardino. A card title stops at three lines and a card value at fewer, while a table row grows with its text.
  - The forecast table shrank to its five rows and lists models by display name.
- **Why:** The review found empty space and a cut reason on Event detail (F5, C4). The card fills the space with a question a reader asks of one event, whether it was unusual for its kind.
- **Rows affected:** none. Allegheny is longer than 72.1% of 111 past outages of 100,000 or more customers, of which only 27 were thunderstorm outages. Lee, FL is longer than 94.3% of 35 tropical storm outages of that size. Los Angeles in January 2025 is not compared. All three are in check 10.

## D-164: The measure checks from one command

- **What:**
  - `powerbi/tools/run_checks.ps1` finds the one Analysis Services engine that Power BI Desktop runs, reads its port and loads the query client that ships with Desktop. It runs every `.dax` file in `powerbi/measure_checks/` and writes each result to `build/pbi_checks/`.
  - `powerbi/tools/compare_checks.py` compares each result with the expected CSV of the same name, numbers within 1e-9 and text exactly. It prints one line per check and exits with 1 on any difference.
  - `uv run python tasks.py check-pbi` runs both. On any system but Windows it stops before anything runs and says why. CI does not run it. Two tests cover the comparer and that stop.
  - Check 10 grew from 65 to 187 rows with the numbers of D-156 and D-161 to D-163, all computed with DuckDB on the exports.
  - `powerbi/tools/measures.json` now holds the 61 report measures that the redesigns and their follow-ups added or changed, copied from the model. `Event Month Color` there still had the old amber and grey of the dark theme.
- **Why:** Running ten queries by hand and comparing by eye took long enough that it was skipped. The checks need the model that only Desktop holds, so they cannot run in CI.
- **Rows affected:** none. All ten checks match in 318 rows. A copy of the expected files with one value changed fails with the row named.

## D-165: The 2024 season map and daily chart follow the stop

- **What:**
  - The county map zooms on its own data. `Story Heat Color` is blank outside the picked stop's states, so the map shows Texas for Beryl and the Southeast for Helene.
  - Two measures, `Story Axis Start` and `Story Axis End`, set the range of the daily chart's date axis. A stop shorter than a week gets two empty days on each side. Whole year keeps 1 January to 31 December. The subtitle and the help say the empty days fall outside the stop.
  - The Largest event card now comes before Explained by a NOAA storm in the tab order, as on screen.
- **Why:** A date axis labels hours when it spans two days, so Beryl read "Jul 08, 12" (review F2). The review proposed a category axis with a small minimum width. I built and tested it. Power BI keeps each category about 18 pixels wide whatever the setting, so Whole year showed only January and a scroll bar. A week or more on a date axis gives day labels, and Debby, Beryl and Whole year all read by day or month on screen. The `Dates[Day label]` column I added for the category axis went with it.
- **Rows affected:** none.

---

## Databricks features (Phase 17)

`docs/databricks_plan.md` has the plan and what Free Edition allows. Times are UTC.

## D-166: Time travel shows what each rule changed

- **What:** `scripts/time_travel.py` reads the Delta history of my tables on Databricks.
  - `history` writes the data changes in the history of silver, the main gold tables and the events mart to `docs/databricks/table_history.csv`. It keeps the version, time, operation, `REPLACE WHERE` predicate, rows written, copied and deleted and files written and removed. Comment and tag entries change no rows, so it leaves them out.
  - `diff` compares two versions of one table row by row with `sql/databricks/history/compare_versions.sql`, on the columns both versions have. It writes one line per changed column, and one line per added or removed row.
  - `restore-demo` deep clones `gold_outage_events` into `workspace.outages_scratch` and deletes the 2025 rows as a bad write. It then restores the copy and checks it against the real table by row count and hash sum, as in the D-107 proof, and drops the scratch schema. It refuses any write outside the scratch schema, and a fast test covers that guard.
- **Limits:** Databricks refuses time travel to a version committed more than 168 hours ago, even when its files still exist. History entries last 30 days. Predictive optimization runs VACUUM and OPTIMIZE on its own. It ran VACUUM on `gold_outage_events` at 2026-12-21 23:59 and compacted 14 files into 1 at 2026-12-22 00:33. Both changed no data, but each adds a table version.
- **Captures:** The versions from before the 2025 load and before the plateau rule were about to pass the limit, so I read them on 2026-12-22 and kept the results in `docs/databricks/time_travel/`. They can never be read again, so those files are the record.

| comparison | versions | result | decision |
|---|---|---|---|
| 2025 load, gold events of 2022 to 2024 | 23 to 25 | 67 events of 2024 changed, all ending in 2025 after it, with 3,599,897.5 more customer-hours. None added or removed, none in 2022 or 2023. One more spans a dropout | D-107 |
| Plateau rule, gold events | 38 to 41 | Los Angeles, San Bernardino and Orange changed, and Tulare's event got a new ID. 2025 lost 6,916,972 customer-hours | D-148 |
| Plateau rule, T90 | 2 to 4 | The four T90 changes of D-148, plus Tulare 06107-202501071645 with a new search end and the same T90 | D-148 |
| Plateau rule, year totals | 12 to 14 | Only 2025 changed, by 6,916,972 customer-hours in both county sets | D-148 |
| Unverified rule, events mart | 34 to 36 | 2 unverified events, then 1, then 6 | D-141 |

  Every number matches its decision. The fifth T90 row is new, and D-148 now notes it.
- **Restore:** The demo kept 635,418 rows and the hash sum -3493891805485930846278 from the real table to the copy. The bad write left 471,622 rows, and the restore brought back the same count and hash. The real table kept both, and the scratch schema was gone at the end. Automatic compaction committed on the copy right after the bad write, so the restore failed once with `DELTA_CONCURRENT_WRITE`. The demo now tries a statement again after that error, up to two times. The second try worked.
- **Why:** The incremental proof (D-107) and the rule tests show that a change did what I meant. Time travel shows the same change from the platform side, row by row and without a rebuild. A restore on a copy shows how to undo a bad load without touching a real table.
- **Not done:** I did not raise the retention of the real tables. It would change their properties and keep more storage, and the committed captures cover the need. An older state can always be rebuilt from git with the DuckDB tests.
- **Rows affected:** none.

## D-167: An incremental load copies all of the year before

- **What:** The history of `silver_outages` shows what each incremental load wrote. `REPLACE WHERE` drops every file that holds a row inside its predicate and writes that file's other rows again. Delta calls them copied rows.

| version | load | rows deleted | rows copied | rows written |
|---|---|---|---|---|
| 40 | first incremental load, `run_databricks.py` | 43,579 | 79,555,271 | 108,108,220 |
| 44 | incremental job right after it | 28,552,949 | 0 | 28,552,949 |
| 52 | incremental job after a full job | 28,552,949 | 27,657,755 | 56,210,704 |
| 67 | incremental job for D-148 | 28,552,949 | 27,657,755 | 56,210,704 |

- **Why it happens:** The rewrite window starts 12 hours before New Year (D-107), so it holds 43,579 rows of 2024. Silver is already clustered by year and state (D-050). That keeps 2022 and 2023 out of loads 52 and 67. But silver is small for Delta, two files after each compaction, so 2024 and 2025 share one file of 34 MB. To delete the window a load drops that file and copies the rest of 2024 into a new one. A finer cluster key would not change this, because the table is too small to split into more files. The first load copied every earlier row, because the full rebuild before it had written silver as 2 files that mixed every year. Load 44 copied nothing, because load 40 had just written the window and 2025 into a file of their own.
- **Cost:** A load writes 56,210,704 rows to replace 28,552,949, about twice the work it needs. The copy stays at one year of rows however many years the table holds. The incremental silver task took 116.9 seconds in D-110. The data is right either way, as the D-107 hashes prove.
- **Possible fix, later:** Delete the window with `DELETE`, which marks rows in a deletion vector instead of copying the file, then insert the new rows. DuckDB already runs this step as a delete and an insert (`scripts/test_silver_duckdb.py`). On Databricks the two statements would need one transaction to keep the single commit that D-107 chose `REPLACE WHERE` for. That needs a test on the warehouse first, and the saving is about a minute per load, so it waits.
- **Rows affected:** none.

## D-168: Catalog comments and tags come from the dbt yml

- **What:** Every column of the gold tables and the marts now has a comment in Unity Catalog, from the same text as `docs/data_dictionary.md`.
  - `dbt/models/sources.yml` describes all 138 columns of the 11 gold tables. Where a mart column copies a gold column, the text is the same. The predictions mart is a second source, `forecast`, with its 31 columns, because `scripts/forecast_restoration.py` writes it and not dbt.
  - `meta` entries become tags. Each of the 26 tables has a `layer` tag, gold or mart. 48 derived columns have a `rule` tag with the decision behind them, like D-024 on `customer_hours_lost` and D-108 on `in_fixed_cohort`.
  - dbt keeps writing the comments of the marts it builds, and now of the seed too. `scripts/catalog_docs.py` writes the comments that differ and every tag, then checks all 26 tables. `tasks.py catalog` runs it after `dbt parse`, and `all` runs it after the forecast.
  - `scripts/data_dictionary.py` writes the dictionary for the same 26 tables, marts first and gold after.
- **One text per table:** The pipeline SQL writes each gold table comment on every run, so `sources.yml` repeats that text. `tests/test_catalog_docs.py` fails if the two differ, and does the same for the predictions comment in the forecast script. It also fails if a gold table has no source entry or a `rule` tag names a decision that does not exist. I reworded the `gold_event_thresholds` comment in `03_gold_events.sql`, because it held a formula after a colon.
- **Tested first:** On a scratch schema, comments and tags kept their values through `CREATE OR REPLACE TABLE ... AS SELECT`, so a pipeline run or a dbt build does not lose them. One `ALTER COLUMN` statement can comment several columns, and a quote in the text needs a backslash.
- **Proof that no data changed:** The first run wrote 89 statements to 26 tables in 36 seconds. Every table had the same row count and hash sum before and after. The second hash could have come from the result cache, so I ran it again with the cache off and compared each table with its version from before the write through time travel. All 26 match, in `docs/databricks/catalog_write_proof.csv`. The writes added only `CHANGE COLUMNS` and `SET TBLPROPERTIES` entries to the history of 13 tables. Tags added no table version. The script now turns the cache off itself, and a second run wrote nothing.
- **Before:** 180 of the 214 mart columns had a comment and 2 of the 497 pipeline columns. Now the check covers 352 columns and passes.
- **Not done:** Grants. With one user in the workspace they have nothing to show.
- **Rows affected:** none.

## D-169: Lineage matches the repo edge for edge

- **What:** `scripts/lineage.py` reads `system.access.table_lineage` and writes every edge into a gold table or a mart to `docs/databricks/lineage.csv`. It works out the edges the repo implies without Databricks. For the marts they are the parents in the dbt manifest. For gold they are the tables that each `CREATE`, `INSERT` or `MERGE` statement in `sql/databricks/` reads when it writes a gold table.
- **Result:** Lineage holds 90 edges into the 26 tables, from the job runs of 2026-12-14 and 2026-12-15 and the dbt builds up to 2026-12-16 00:03. All 87 edges between tables match, 62 from the SQL and 25 from dbt. None is missing and none is extra. `gold_quality_results` alone reads 36 tables, the inputs of every quality gate.
- **Not tables:** Three edges have a source that is not a table, and the CSV lists them as they are. The predictions mart comes from a Parquet file in the volume. The seed and some rows of `gold_quality_results` have no source table at all.
- **Why not in `all`:** System tables can lag a run by a few hours, so a check right after a pipeline run could miss a new edge. I run it by hand the day after a change.
- **Rows affected:** none.

## D-170: A Genie space on the marts

- **What:** `databricks/genie/outage_marts.geniespace.json` defines a Genie space on 12 marts. They are the outage events, storm matches, county years, state years, year totals, utility reliability, OE-417 incidents and the county, date, storm type, state and utility dimensions.
  - One text instruction holds the definitions from `docs/findings.md`. It covers UTC, customer-hours, hours per 1,000 customers, the fixed cohort, large outages, usable events, `ranking_eligible`, Puerto Rico regions, unmatched and unverified events, SAIDI and SAIFI, the peer ratio and why OE-417 customers are never summed.
  - 11 join specs link each fact to its dimensions on the natural keys of D-114.
  - Entity matching is on for county, state, storm type and utility name, so Genie compares the names a user types with the stored values.
  - 5 sample questions and 3 example SQL queries. I ran each example on the warehouse before I added it. None repeats a benchmark question, and `tests/test_genie_benchmark.py` checks that.
- **Deploy:** A `genie_spaces` resource in `databricks.yml` points at the file and takes the warehouse from the same lookup as the jobs. `tasks.py job-deploy` deploys it with the jobs, so no space or warehouse ID goes into git. The benchmark script reads the space ID from `databricks bundle summary`. In the dev target the space name gets the dev prefix, like the jobs.
- **Why:** Someone who does not write SQL can ask the marts a question and see the SQL behind the answer. The instruction holds the same definitions as my findings, so a well-asked question gets the published number. The column comments of D-168 help Genie pick the right column.
- **Free Edition:** Genie bills to its own free SKU, and its SQL runs on the warehouse.
- **Later finding:** Genie joins the lines of an instruction and of an example query with nothing between them. Until D-174 the instruction ran together and the three example queries could not run as Genie saw them.
- **Rows affected:** none.

## D-171: Genie gets 10 of 12 published answers

- **What:** `scripts/genie_benchmark.py` asks the 12 questions in `docs/genie/benchmark_questions.csv`, each in a new conversation. It keeps the SQL Genie wrote, its result and its text, and scores each answer by numbers with the rule I fixed in the plan. Each published answer comes from a table in `docs/findings.md`, and a test fails if one is missing there.
- **Result:** On 2026-12-22, 10 of 12 were correct, 1 partly and 1 wrong, with no question unanswered. The run took 246 seconds. The details are in `docs/genie/benchmark.md` and `docs/genie/benchmark_results_2026-12-22.csv`.
- **The misses:**
  - Question 9 gave the right Los Angeles peak, 739,727, but never mentioned that the event is unverified (D-141).
  - Question 12 found the right row but gave the utility number 38084 and no name. It is Great Lakes Energy Coop, and Genie never joined `dim_utility`.
- **A gap in my rule:** Question 1 passed on the FIPS code 48201, because the question file accepts the code there. Question 12 accepts only the name. Two answers with a code and no name got different verdicts. A name for both gives 9 of 12, a code for both gives 11. I kept the score the fixed rule gave and did not change the question file after the run.
- **Not done:** I did not tune the space on these questions. A note on the unverified flag or a hint to join `dim_utility` would likely fix both misses, but then the benchmark would no longer test anything new.
- **Later:** The run used a space whose instruction lines and example queries ran together. D-174 fixes that and records a wrong answer seen outside the benchmark. The score of this run stays 10 of 12.
- **Run 2:** On 2026-12-22 from 20:29 UTC I ran the benchmark once more on the fixed space with the name rule of D-176. It got 11 of 12, with question 9 still partly right, because it leaves out the unverified flag. It is not a held-out score, because the misses of run 1 and the two failures outside the benchmark led to every fix before it. `docs/genie/benchmark.md` shows both runs side by side.
- **Held-out run 1:** On 2026-12-22 from 20:58 UTC I asked 12 new questions that no fix had seen. It got 10 of 12, with the unverified flag missed again and one median left empty (D-177).
- **Rows affected:** none.

## D-172: A Databricks dashboard for pipeline health

- **What:** `databricks/dashboards/pipeline_health.lvdash.json` defines a dashboard with two pages. It reads live from the warehouse, so it shows the state after the last run without an export.
  - **Data health:** the latest quality gate of each layer, events and customer-hours per year, the events I footnote (possible frozen feeds, empty slots, unverified) and hours per 1,000 customers on the fixed cohort.
  - **Pipeline runs:** every run of the full and incremental jobs from `system.lakeflow`, and the tasks of the latest run of each.
- **Deploy:** A `dashboards` resource in `databricks.yml` points at the file, with the warehouse from the same lookup as the jobs. `tasks.py job-deploy` creates and publishes it. Viewers query with their own rights, because I am the only user. The queries name their tables in full, because they read `outages`, `outages_marts` and `system.lakeflow`. The system tables also hold account, workspace and warehouse IDs, and no query selects them.
- **Check:** `scripts/check_dashboard.py` runs the four dataset queries from the file and compares 34 values with `docs/databricks/dashboard_checks.csv`. Each line there names the decision or findings table the value comes from. Run lengths match within 1 second, because my decisions give them in whole seconds. On 2026-12-22 all 34 matched, in `docs/databricks/dashboard_check_results.csv`. Two of the eight job runs have no published length, so they have no check. `tests/test_check_dashboard.py` checks that every widget reads a field its query selects, every grid row is full and every source exists.
- **Colors:** The Okabe-Ito palette, which stays readable with the common kinds of color blindness.
- **Why:** Power BI shows the findings. This page answers a different question, whether the last run was healthy, and how long each run and task took. Before, that took a query per gate and a click through each job run.
- **Lint:** The new top-level `databricks/` folder from D-170 made ruff sort the SDK import `from databricks import sql` as a local package, which failed 10 scripts once the ruff cache was cleared. `pyproject.toml` now names `databricks` as third party.
- **Not done:** Alerts and a schedule. The jobs are paused in dev mode (D-097), so the page changes only when I run a job.
- **Rows affected:** none.

## D-173: Two product names pass the hygiene scan

- **What:** My hygiene scan blocks a list of words in every file and commit message. Two exact product names now pass it, AI/BI with the slash and in capitals, and Genie. The scan masks those two names before it looks for the banned words, so the two letters on their own still fail anywhere else. Every other rule stays as it was.
- **Where:** The scan lives outside the repo, because its own word list would break the rule it checks. This entry is its record.
- **How I write them:** In prose I write "Databricks dashboard" and use a product name only where a reader needs it, like a README heading or the name of the Genie space. The query a Genie answer runs is "the SQL Genie wrote".
- **Rows affected:** none.

## D-174: Restoration time means event duration in Genie

- **What happened:** On 2026-12-22 I asked the Genie space "Which storm type has the longest median restoration time for large outages?" outside the benchmark. It answered Hurricane (Typhoon) at 111.75 hours, Ice Storm at 57.1 and Thunderstorm Wind with 1,364 events at 19.5. The SQL Genie wrote took the median of `t90_hours` over events where `t90_reached` is true. Those are the T90 columns of Q4. My findings measure duration, 178.00 hours for hurricanes, 118.75 for ice storms and 35.50 for Thunderstorm Wind over 1,378 usable events of 1,397. The marts give the same numbers. The storm type was right and the measure and numbers were wrong.
- **Cause:** The instruction never said which column restoration time means, and T90 fits those words.
- **Fix:** Two new instruction lines. Restoration time, duration and how long an outage lasts mean `duration_hours` over usable events, with an exact median per storm type only from 10 usable events, as in Q4. T90 is its own measure, used only when a question asks for it, kept to events where `t90_reached` is true and named T90 in the answer.
- **A second fault:** Genie joins the lines of an instruction and of an example query as they are. My lines had no line break at the end, so the instruction read as one block and all three example queries ran words together, like `rank_in_yearFROM`. Every line now ends with a line break, the three examples run on the warehouse as joined, and `tests/test_genie_benchmark.py` fails on a line without one. The test fails on the old file.
- **Links:** Genie's answers in the workspace can end with a link to the conversation, which holds the host and the workspace IDs. `scripts/genie_benchmark.py` now removes links from Genie's text and errors before it writes them.
- **Check:** After the redeploy I asked the same question once. Genie used `duration_hours` over usable events with at least 10 per type and answered Hurricane (Typhoon) at 178.0 hours. It showed only the top type. "What is the median T90 of large hurricane outages?" got 111.75 hours, named as the median T90. Both questions are the ones the fix was written for, so they show that Genie follows the new lines and not that it handles other wording. `docs/genie/benchmark.md` has the details.
- **Score:** The benchmark run of 2026-12-22 stays 10 of 12 and I did not run it again. The next run tests a changed space, and the new duration line now states the measure behind question 11.
- **Later:** A later answer to the same question had two more faults, recorded in D-175.
- **Rows affected:** none.

## D-175: Unmatched does not tell the cause, also in Genie

- **What happened:** At 20:01 UTC on 2026-12-22, after D-174, the Genie space answered the restoration question again in the workspace. Hurricane (Typhoon) at 178.0 hours over 43 usable events was right, and so were Ice Storm, Blizzard and Thunderstorm Wind. Two lines of its summary were wrong.
  - It wrote "Thunderstorm Wind (1,378 events)" and "3,845 events with no NOAA storm record". Those are the usable counts of 1,397 and 3,882 large outages, given as if they were all of them.
  - It said unmatched events "may be localized equipment failures rather than weather-driven outages". Unmatched only means no NOAA record matches. The largest event of all, Beryl in Harris County, is unmatched because the Houston forecast office filed no NOAA events for July 2024 (D-081). My findings say the cause is sometimes weather NOAA did not file and sometimes not weather, and the data cannot tell which.
- **Fix:** I rewrote the one unmatched line of the instruction instead of adding a second one. It still says unmatched is not a storm type. It now adds that unmatched does not mean a cause other than weather, names Beryl as the largest unmatched event, and tells Genie never to describe unmatched events as equipment failures or non-weather outages or to guess their cause. The space is deployed with it, and the deployed text has the line on its own.
- **Not done:** I added no line for the counts, because the medians are right and only the wording of the counts misleads. The benchmark score of run 1 stays 10 of 12.
- **Tested:** At 20:32 UTC I asked once which storm type has the shortest median restoration time for large outages. Genie left unmatched out and answered Hail at 8.5 hours over 23 events, as in Q4, and did not call unmatched outages equipment failures or non-weather. The line is tested and passed once. The answer never mentions unmatched. It also came through the API, and none of my API answers has had a Key Findings summary like the workspace answer that failed. So the check is narrower than the failure.
- **Rows affected:** none.

## D-176: The Genie benchmark counts places and utilities by name

- **What:** From run 2 on, a place or utility in a Genie answer counts only by its name, like Harris or Great Lakes Energy, or by a state's postal abbreviation like PR. A FIPS code or a utility number does not count. Questions 1, 6 and 7 of `docs/genie/benchmark_questions.csv` no longer accept a FIPS code. Question 12 already took only the name.
- **Why:** In run 1 question 1 passed on the FIPS code 48201 while question 12 failed for giving the utility number 38084. Both answers left a reader to look up a code, so they should get the same verdict. The space is for people who do not write SQL, so the name is what counts. Questions 6 and 7 change too, so the same gap cannot move to them. Genie named both counties in run 1, so their outcomes would not change.
- **Run 1:** Its recorded score stays 10 of 12. Under this rule it would have been 9.
- **Guard:** `tests/test_genie_benchmark.py` fails if an entity in the question file is a code of five or more digits, and on the old file it fails for questions 1, 6 and 7. A new score case checks that a row with only the FIPS code is wrong.
- **Files:** A second run on the same date writes `benchmark_results_<date>_2.csv`, so it never overwrites the first.
- **Rows affected:** none.

## D-177: A held-out Genie benchmark

- **What:** 12 new questions in `docs/genie/heldout_questions.csv`, each with the SQL that gives its expected answer on the marts. They cover the marts and kinds of question of the benchmark, without repeating or rewording any of its 12. I committed them before any went to Genie and ran them once, with no retry. `scripts/genie_benchmark.py --questions` asks them and writes `heldout_results_<date>.csv`.
- **Why:** Run 2 is not held out, because its fixes came from the questions it scores (D-171). A held-out set shows how the space does on questions no fix has seen.
- **Changed before the run:** When I reviewed the answers, question 10 also took 4.37 and 4.38, the two ways 4.375 rounds. Question 12 also took 219.06, the median over the 115 utilities, where each utility's state rows are weighted by customers. The median over the 128 utility rows is 222.03, which is how my findings take peer medians (D-126). A plain average per utility gives 223.28, and I did not accept it. The scorer now reads values split by `|`. Scored again with it, runs 1 and 2 keep every outcome except question 1 of run 1, which the name rule had already changed (D-176).
- **Guard:** `tests/test_genie_benchmark.py` checks the name rule on both files. It checks that no held-out question reaches a similarity of 0.8 or more with a benchmark, sample or example question. The closest one reaches 0.78. Each expected answer must score correct. 20 wrong answers must fail. Each one is what Genie would return if it missed the rule a question tests. For question 8 that means partly, because the value is right but the flag is missing.
- **Held-out run 1:** 10 of 12 correct, 1 partly and 1 wrong. Question 8 gave the Kern customer-hours without the unverified flag. Question 12 filtered on a size band label that does not exist, got an empty median and said the data was missing. No fix was made after the questions were frozen. `docs/genie/benchmark.md` lists every answer.
- **Rows affected:** none.
