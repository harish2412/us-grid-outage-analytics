# US Grid Outage Analytics

[![CI](https://github.com/harish2412/us-grid-outage-analytics/actions/workflows/ci.yml/badge.svg)](https://github.com/harish2412/us-grid-outage-analytics/actions/workflows/ci.yml)

## Overview

This project measures how many hours of power US customers lost to outages from 2022 to 2025, and how much of that storms explain. It reads county outage readings from the DOE EAGLE-I feed, matches outage events to NOAA storm records, and compares utilities with their EIA-861 reliability reports.

The pipeline runs on Databricks in bronze, silver and gold layers. dbt builds a star schema on top of gold. A LightGBM model forecasts how long an outage will last once it is two hours old.

## Questions Answered

Each question has a table and short insights in `docs/findings.md`, backed by a query in `sql/analysis/`.

1. Which outage events were the largest?
2. How many outage hours per 1,000 customers did each state and county lose?
3. How do Northeast winter storms, Gulf Coast hurricanes, Texas cold snaps and the January 2025 Southern California outages compare?
4. How long do large outages last for each storm type?
5. Which utilities fall behind their same-size peers on reliability?
6. Do socially vulnerable counties wait longer for power after comparable storms?

## Data Sources

| Source | What it adds | Publisher |
|---|---|---|
| [EAGLE-I](https://figshare.com/articles/dataset/24237376/4) | Customers out per county every 15 minutes | Oak Ridge National Laboratory, CC BY 4.0 |
| [Storm Events Database](https://www.ncei.noaa.gov/pub/data/swdi/stormevents/csvfiles/) | Storm type, place and time | NOAA NCEI |
| [Zone and county files](https://www.weather.gov/gis/ZoneCounty) | Maps NOAA forecast zones to counties | National Weather Service |
| [EIA-861](https://www.eia.gov/electricity/data/eia861/) | Utility customers and reliability scores | U.S. Energy Information Administration |
| [OE-417](https://doe417.pnnl.gov/) | Reported grid incidents and their causes | U.S. Department of Energy |
| [County changes](https://www.census.gov/programs-surveys/geography/technical-documentation/county-changes.html) | Crosswalk for the Connecticut planning regions | U.S. Census Bureau |
| [Social Vulnerability Index](https://www.atsdr.cdc.gov/place-health/php/svi/svi-data-documentation-download.html) | County vulnerability scores | CDC and ATSDR |

`tasks.py download` fetches every source into `data/raw/`. Smaller lookup tables, like the census and FEMA regions, are committed in `data/reference/`.

## Architecture

```mermaid
flowchart LR
    R[Downloads] --> C[Parquet copies]
    C --> V[Databricks volume]
    V --> B[Bronze]
    B --> S[Silver]
    S --> G[Gold]
    G --> M[dbt marts]
    M --> F[Restoration forecast]
    M --> E[Power BI exports]
```

Every layer is plain SQL in `sql/databricks/`. The same files run in DuckDB for the tests, so each rule is checked on a laptop before it runs on Databricks. A quality gate runs after each layer and stops the run if any check fails.

## Tech Stack

| Area | Tools |
|---|---|
| Platform | Databricks SQL warehouse, Unity Catalog volume, Databricks Asset Bundles |
| Databricks features | Delta time travel, Unity Catalog comments, tags and lineage, a Genie space, an AI/BI dashboard |
| Transformation | SQL, dbt with dbt-databricks and dbt-duckdb |
| Local engine and tests | DuckDB, pytest |
| Forecast | LightGBM, XGBoost, scikit-learn |
| Python | pandas, pyarrow, matplotlib, uv |
| Checks and CI | ruff, sqlfluff, GitHub Actions |
| BI | Power BI report and semantic model, pages written by a Node.js script, DAX measure checks |

## Repository Structure

```
config/             pipeline settings, thresholds and expected row counts
sql/databricks/     bronze, silver, gold and quality check SQL
sql/analysis/       the queries behind every finding
dbt/                star schema models, tests and seeds
scripts/            downloads, runners, forecast, exports and charts
tests/              pytest suite and the real data fixture
data/reference/     lookup tables committed with the repo
data/gold_exports/  summary exports for Power BI
powerbi/            report pages, page generator, semantic model, theme, maps, screenshots and measure checks
docs/               decisions log, findings, case study, model card, runbook and Databricks checks
databricks/         the Genie space and dashboard definitions
databricks.yml      the Databricks jobs, Genie space and dashboard
tasks.py            the task runner
```

## Setup

I use uv for the Python environment. Python 3.12 and every package version are pinned in `uv.lock`.

```
uv run python tasks.py setup
```

This checks that both environments match their lock files and that `.env` exists. dbt has its own environment in `dbt/` with its own `uv.lock`, because dbt-databricks needs an older Databricks SDK than the pipeline scripts use. The pipeline target reads the Databricks connection from `.env`. To create it, copy `.env.example` to `.env` and fill in the three values. Git ignores the file.

## Running the Pipeline

Every task runs through one runner, `tasks.py`. It is plain Python, so the same command works on Windows and Linux.

```
uv run python tasks.py <target> [<target> ...]
```

| Target | What it does |
|---|---|
| `setup` | Checks the locked environment and that `.env` exists |
| `download` | Downloads EAGLE-I, NOAA Storm Events, the NWS zone files, EIA-861 and OE-417 into `data/raw/`. Files already there are skipped. |
| `profile` | Refreshes the tables in `docs/data_profile.md` and `docs/data_profile_sources.md` |
| `test` | Runs the ruff lint and format checks, sqlfluff and the fast pytest suite, the same checks as CI. With `--real` it also runs the slow tests, which rebuild the DuckDB test database from all four years and check it. |
| `quality` | Runs the quality gates on the DuckDB test database |
| `pipeline` | Runs the pipeline on Databricks with the quality gates, then compares every table with DuckDB. With `--incremental` it loads only the newest year into bronze and silver. |
| `job-deploy` | Renders the SQL from config and deploys the Databricks jobs, the Genie space and the dashboard in `databricks.yml` |
| `job-run` | Runs the deployed job once, shows each task with its duration, then compares every table with DuckDB. With `--incremental` it runs the incremental job and proves the earlier years did not change. |
| `export` | Writes the Power BI exports to `data/gold_exports/` with a manifest of rows and hashes |
| `dbt-build` | Builds the dbt marts on Databricks, runs every dbt test, then checks that each mart matches its gold table |
| `dbt-docs` | Writes the dbt docs site, with every model, column and the lineage graph, to `dbt/target/static_index.html`. It also writes `docs/data_dictionary.md` from the same docs. |
| `forecast` | Trains the restoration forecast on 2022 to 2024, scores 2025 once and writes the predictions mart and `docs/forecast/` |
| `catalog` | Writes the dbt descriptions and meta tags of the gold tables and marts to Unity Catalog as comments and tags, proves with row counts and hashes that no data changed, then checks the catalog against the yml files |
| `check-findings` | Reruns every analysis query on the marts and fails if a table or number in `docs/findings.md`, `docs/case_study.md`, the forecast docs or the findings below has changed |
| `check-pbi` | Runs the ten Power BI measure checks against the model open in Power BI Desktop and compares each with its expected CSV. It needs Windows and an open Desktop, so it is not part of `all` and CI does not run it. |
| `all` | Runs setup, download, test, pipeline, dbt-build, forecast, catalog, export and check-findings in that order |
| `clean` | Deletes git-ignored caches. With `--raw` it also deletes `data/raw/`, which holds every download, the Parquet copies and the DuckDB test database. With `--dry-run` it only lists them. |

Targets run in the order given, and the run stops at the first failure. For example, `uv run python tasks.py test --real quality` rebuilds the test database and then checks it. Each run writes a log to `logs/` with a line for every step and a summary table at the end.

`clean` keeps the downloads, the Parquet copies and the DuckDB test database unless I pass `--raw`, because they take minutes to rebuild. It asks git about each path first and keeps anything git does not ignore. It never touches `logs/` or `.venv/`.

On Databricks the pipeline also runs as a job, defined as a Databricks Asset Bundle in `databricks.yml`. It has one SQL task per layer step and a quality gate task after each layer. Its daily schedule starts paused. `docs/runbook.md` explains how to deploy it, run it, repair a failed run and handle a failed quality gate.

A second job loads a new year without touching the years before it. Bronze and silver write only the new year with `REPLACE WHERE`, and silver starts 12 hours before New Year so an outage that crosses it stays one event. Gold is rebuilt in full. Before and after the load the runner compares a row count and a hash of every earlier year, and it stops if any of them changed. `docs/decisions.md` records the design in D-107.

The analysis queries and the Power BI exports read a star schema that dbt builds from the gold tables into `workspace.outages_marts`. It has eight facts (outage events, their storm, county years, state years, year totals, utility reliability, OE-417 incidents and the forecast features) and five dimensions (county, state, date, storm type and utility). The county dimension also carries the county's CDC/ATSDR Social Vulnerability Index (D-121). After every build, `scripts/reconcile_marts.py` checks that each mart has the same rows and totals per year as its gold table, to the last decimal.

![dbt lineage graph](docs/images/dbt_lineage.png)

## Data Quality

The pipeline builds one layer at a time. Bronze comes first, then silver, then gold. After each layer, `sql/databricks/90_quality_checks.sql` checks what was just built, and the run stops if any check fails. The checks cover these rules.

- Row counts stay within 1% of the expected counts in `config/pipeline.yml`.
- Key columns are never empty.
- Keys are unique in every silver and gold table.
- Values stay in valid ranges. For example, customer counts are never negative, readings sit on the 15-minute grid and events end after they start.
- Every county, state and source row in a fact table exists in its lookup table.
- Every reading that qualifies for an event sits in exactly one outage event, and each event's customer-hours equal the sum of its readings.

Every result goes to `gold_quality_results` with the time of the run, so the table keeps a history of every run. The same table holds the counts behind the footnotes in my findings, like the NOAA events filed in marine zones. `uv run python tasks.py quality` runs the same checks on the local DuckDB copy. The cleaning decisions behind each rule are in `docs/decisions.md`.

EAGLE-I covers more counties in later years, so a total over every reporting county can grow just because coverage grew. When I compare years, I use the fixed cohort in `gold_year_totals`. It holds the 3,001 counties that report in every year from 2022 to 2025, with the same customers each year (D-108).

## Testing

The tests run the real SQL files in DuckDB, which stands in for Databricks.

- `tests/test_synthetic.py` runs the synthetic cases in `scripts/test_*_duckdb.py`. Every made-up reading there has a known answer.
- `tests/test_fixture_pipeline.py` builds every layer from a small cut of the real data in `tests/fixtures/`, with the quality gates in between. It checks each cleaning rule, event, storm match and ranking exactly. `tests/fixtures/README.md` lists the cases and credits the sources.
- `tests/test_incremental.py` loads three synthetic counties both ways, all years at once and then one new year on top. The tables must come out the same, and an outage across New Year must stay one event.
- `tests/test_dbt.py` builds the dbt marts with dbt-duckdb on the same fixture, runs every dbt test and reconciles the marts with gold. The models need no change to run on DuckDB.
- `tests/test_analysis.py` runs every analysis query on the fixture marts. It also tests the findings check and finds a gap planted in made-up data with the Q6 bootstrap.
- `tests/test_full_data.py` rebuilds the test database from all the downloads and checks every table against `config/pipeline.yml`. It is marked slow and runs only with `tasks.py test --real`.

GitHub Actions runs the ruff checks, sqlfluff and the fast tests on every push and pull request. CI uses no secrets and never calls Databricks.

## Key Findings

I answer six questions in `docs/findings.md`, with a table and a few insights each. Every number there and here comes from a query in `sql/analysis/`, and `tasks.py check-findings` fails if one of them changes. `docs/case_study.md` turns the results into a one-page brief for a utility operations manager.

- Hurricane Beryl in Harris County, Texas, is the largest outage event from 2022 to 2025, at 137,447,054 customer-hours. NOAA has no storm record for it.
- 2024 was the worst year. The fixed cohort of 3,001 counties lost 9,770.1 hours per 1,000 customers, 2.00 times 2022. Every reporting county together gives 1.99 times, so the rise is real outages and not wider coverage.
- Among large outages, with 10,000 or more customers out, hurricanes last a median 178.00 hours and ice storms 118.75 hours. Thunderstorm wind causes the most of them, 1,397, with a median of 35.50 hours.
- Each year 25.9% to 27.8% of utilities report SAIDI more than twice the median of their same-size peers. Without major event days it is still 19.2% to 21.3%.
- I find no consistent link between a county's social vulnerability and how long its outages last after comparable storms. The most vulnerable quartile's median is 0.95 times the least vulnerable one's (0.88 to 1.00) when size is customers out, and 1.06 times (0.95 to 1.12) when size is the share of customers out.
- Two hours into an outage, a LightGBM forecast predicts how much longer it lasts and when 90% of the peak customers have power again. I scored it once on 2025, a year it never saw while I built it. Its p90 covered 92.0% of clean events for the remaining hours, and its biggest gains over a lookup table came for storm events and large outages. `docs/model_card_restoration.md` explains it and `docs/forecast_results.md` has every score.
- The January 2025 Southern California outages show the limits of the data. EAGLE-I cannot tell a planned shutoff from storm damage, and its Los Angeles County peak of 739,727 is more than the two utilities there reported together.

![Outage hours per 1,000 customers in the fixed cohort](docs/images/cohort_hours_per_1000.png)

![How long large outages last, by storm type](docs/images/restoration_by_storm.png)

## Power BI Report

The report `powerbi/us_grid_outages.pbip` has 11 pages. Each title states the finding with its number, and every number on screen is checked against DuckDB or the findings (see below). It uses only the visuals that ship with Power BI.

![Overview page](powerbi/screenshots/01_overview.png)

![Event detail page](powerbi/screenshots/07_event_detail.png)

![2024 season page](powerbi/screenshots/02_2024_season.png)

| Page | What it shows |
|---|---|
| [Overview](powerbi/screenshots/01_overview.png) | The four years on the fixed cohort, a hex map of the states, the monthly timeline and the ten largest events |
| [Event detail](powerbi/screenshots/07_event_detail.png) | One event with its data quality flags, its county's 48 months, the forecast made two hours in and how it compares with similar outages |
| [2024 season](powerbi/screenshots/02_2024_season.png) | Five storms of 2024 and the whole year, with a map zoomed to each storm's states and its daily losses |
| [How long](powerbi/screenshots/05_how_long.png) | How long past outages lasted for a storm family, size and region, with a range only when 30 or more outages sit behind it |
| [Storms](powerbi/screenshots/04_storms.png) | Restoration hours by storm type and what drives large outages in each region |
| [Seasons](powerbi/screenshots/06_seasons.png) | Each region's customer-hours by month and a calendar of the worst days in one year |
| [Hardest hit](powerbi/screenshots/03_hardest_hit.png) | County and state ranks of outage hours per 1,000 customers |
| [Forecast](powerbi/screenshots/09_forecast.png) | How the restoration forecast scored on 2025, by storm type and by model |
| [Utilities](powerbi/screenshots/08_utilities.png) | Utilities against their same-size peers on SAIDI, with and without major event days |
| [Equity](powerbi/screenshots/10_equity.png) | Outage length by county social vulnerability |
| [Data quality](powerbi/screenshots/11_data_quality.png) | The latest quality gate run, the fixed cohort and the data quality flags by year |

To open it you need Power BI Desktop on Windows.

1. Run `uv run python tasks.py export`. Git keeps the small summary CSVs but not the three large Parquet files.
2. Open `powerbi/us_grid_outages.pbip`.
3. Under Transform data, Edit parameters, set `ExportFolder` to the full path of `data/gold_exports` in your clone.
4. Refresh.

I write the pages with a small Node.js script, `powerbi/tools/gen.js`, instead of by hand, and `powerbi/dashboard_plan.md` is its readable copy. `powerbi/measure_checks/` holds ten DAX queries with the values they must return. With the report open, `uv run python tasks.py check-pbi` runs them all against the model and fails on any difference. `powerbi/review_notes.md` has my review scores and what is left, and `docs/runbook.md` the full steps.

## Databricks Features

Beyond the pipeline, I used four Databricks features where each answers a question about my own data. `docs/databricks_plan.md` has the plan and what Free Edition allows, and `docs/runbook.md` the steps to rerun each one.

### Delta Time Travel

`scripts/time_travel.py` reads older versions of my tables to show what each rule changed, row by row and without a rebuild. Before the old versions expired I captured the 2025 load and the plateau rule in `docs/databricks/time_travel/`, and every count matches its decision (D-166). A restore demo deletes 2025 from a scratch copy of the events table, restores it and gets back the same 635,418 rows and hash. The history also showed that an incremental load writes 56,210,704 silver rows to replace 28,552,949, because its window starts 12 hours before New Year and those rows share a file with the rest of 2024 (D-167).

### Unity Catalog

The descriptions in the dbt yml files are now comments on all 352 columns of the 11 gold tables, the marts and the seed, and their `meta` entries are tags. 48 derived columns carry a `rule` tag with the decision behind them. `tasks.py catalog` writes them and proves with row counts and hashes that no data changed (D-168). `scripts/lineage.py` compares the lineage Unity Catalog recorded with the repo, and all 87 edges between tables match (D-169).

![Unity Catalog lineage of gold_outage_events](docs/images/uc_lineage.png)

### Genie

A Genie space on 12 marts answers questions in plain English with the definitions from my findings (D-170). I asked it 12 questions with published answers, once and without tuning. It got 10 right, 1 partly right and 1 wrong. It gave the Los Angeles peak without its unverified flag, and it named the worst utility only by its number. `docs/genie/benchmark.md` has every answer, the SQL Genie wrote and a gap I found in my own scoring rule (D-171). Outside the benchmark it answered a question about restoration time with T90 instead of event duration, so I fixed its instruction and recorded the miss (D-174). A later answer guessed that unmatched outages were equipment failures, so the instruction now says unmatched does not tell the cause (D-175). A second run on the fixed space, with places and utilities counted only by name, got 11 of 12 (D-176). The fixes came from the first run's misses, so that score is not held out. On 12 new held-out questions that no fix had seen it got 10 right, 1 partly right and 1 wrong (D-177). It again left out an unverified flag, and it filtered on a size band label that does not exist and then said the data was missing.

![Genie answer to the restoration question](docs/images/genie_answer.png)

*The Genie answer to the restoration question after the instruction fix (D-174). I cut off the summary under the chart, because it had two faults (D-175). Every failure my checks caught is in the [benchmark file](docs/genie/benchmark.md#failures-seen-outside-the-benchmark).*

### AI/BI Dashboard

A two-page dashboard shows the latest quality gates, the yearly totals of the marts and every job run with its tasks, read live from the warehouse and the system tables. `scripts/check_dashboard.py` runs its queries and all 34 values match my decisions and findings (D-172).

![Dashboard page Data health](docs/images/dashboard_data_health.png)

![Dashboard page Pipeline runs](docs/images/dashboard_pipeline_runs.png)

## Known Limitations

- EAGLE-I misses outages shorter than 15 minutes and is less reliable for small and rural utilities.
- EAGLE-I is county-level. Utility comparisons come only from EIA-861, which utilities report themselves.
- EAGLE-I has a row only when customers are out, so a missing reading can mean zero customers out or a collection gap. The cleaning rules in `docs/decisions.md` decide which one I assume.
- Coverage changes from year to year, so I compare years only on the fixed cohort.
- Some EAGLE-I readings exceed the county's customers. I keep the raw values, flag them and cap the per-1,000 measures at the county's customers.
- A run of readings that several counties of one state share in exactly the same slots is a feed fault, and a cleaning rule skips it. The rule needs three counties, so a smaller or partial fault stays in the data.
- An event's hours end when the county drops below its threshold, not when the last customer is back.
- NOAA storm records explain 69.3%, 66.7%, 66.2% and 52.7% of customer-hours in 2022 to 2025. The rest has no record, sometimes because NOAA filed none and sometimes because the cause was not weather.
- Puerto Rico reports by its six LUMA regions, not by municipio, so it counts in state totals but not in county ranks.
- The restoration forecast is tested on one year and covers only events longer than two hours. Its coverage holds over all events but not inside every storm type. It is a portfolio model and must not be used to tell anyone when their power will return.
- The Genie space got 10 of 12 benchmark questions right on its first run and 11 of 12 after fixes drawn from its misses, so the second score is not held out. On 12 held-out questions it got 10 right. Its answers can change from day to day. A number from Genie needs the SQL beside it.
- The social vulnerability results describe an association across counties. They do not show a cause, and a county average can hide neighborhoods that wait longer.

## License

The code is under the MIT License in [LICENSE](LICENSE). The datasets are not part of that license. Each one keeps its own terms from the publisher named in the Data Sources table.
