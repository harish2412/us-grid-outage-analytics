# US Grid Outage Analytics

[![CI](https://github.com/harish2412/us-grid-outage-analytics/actions/workflows/ci.yml/badge.svg)](https://github.com/harish2412/us-grid-outage-analytics/actions/workflows/ci.yml)

This project measures how many hours of power customers lost in every US county from 2022 to 2025, and how much of that storms explain.

I built it on my own as a portfolio project for data engineering, analytics engineering and data analyst roles.

It reads the DOE EAGLE-I feed of customers out per county every 15 minutes, turns it into outage events and matches each event to NOAA storm records. The pipeline runs on Databricks as bronze, silver and gold SQL, and dbt builds a star schema on top. A Power BI report, a restoration forecast and a Genie space read the marts. Every cleaning rule is a numbered decision in [docs/decisions.md](docs/decisions.md), and `tasks.py check-findings` reruns every published number against the data.

## What Makes It Different

- **Feed dropouts with a gate.** The feed sometimes drops a large outage to near zero for hours and then returns to it. A drop from 10,000 or more customers that stays under 10% of that level may now last 8 hours, which keeps Hurricane Milton in Hillsborough County as one event instead of 9. One 8 hour window for every drop would have merged 5,492 events in 2022 alone, many of them real restorations ([D-078][d078]).
- **An EIA referee for county customer counts.** EAGLE-I's 2024 customer counts ran 2.08 times the EIA-861 count in Massachusetts and 1.93 times in South Carolina, which makes outages per 1,000 customers look too small. In the 9 states more than 10% above EIA, 469 counties move to the smaller MCC count and 56 keep theirs because a clean outage reading proves it ([D-058][d058]).
- **A plateau rule with a placebo test.** On 8 January 2025 four Southern California counties jumped to many times their usual readings in exactly the same seven slots and fell back together. The rule skips a flat run that 3 or more counties of one state share slot for slot. It catches none of the 51,266 storm onsets, although up to 46 of them have the same shape in a single county ([D-148][d148]).
- **A fixed cohort so years compare fairly.** EAGLE-I covers a different set of counties each year, so a national total can grow with coverage alone. The 3,001 counties that report in all four years keep the same customers, and in them 2024 lost 2.00 times 2022's hours per 1,000 customers, against 1.99 across every county ([D-108][d108]).
- **Databricks checked against DuckDB on every table.** The same SQL files run on Databricks and in DuckDB, and after each Databricks run a compare step checks the rows, flags and sums of every table. It caught one real engine difference that row counts would have missed ([D-066][d066]). After each dbt build every mart is reconciled with its gold table to the last decimal ([D-117][d117]).
- **A forecast scored once on a year it never saw.** Two hours into an outage, LightGBM predicts the hours left and the hours until 90% of the peak customers are back. It trained on 2022 and 2023, used alternate weeks of 2024 to tune and calibrate, and scored 2025 once. Conformal shifts per storm type lifted p90 coverage of the hours left for Winter Storm from 86.7% to 93.9% and for High Wind from 87.7% to 95.1% ([model card](docs/model_card_restoration.md), D-133 to D-140).
- **Two independent paths to every Power BI number.** Ten DAX queries run against the model in Power BI Desktop. Each result must equal values that came another way, from the published findings tables or from DuckDB on the exports, 318 rows in all ([D-164][d164]). The checks found a rounding fault in a Databricks decimal average, and its fix changed two published table cells ([D-149][d149]).
- **A Genie benchmark with a held-out run.** I score a Genie space by number against published answers, with the rule fixed before the first run. It got 10 of 12 on the first run and 10 of 12 on 12 new questions that I froze in git before any reached Genie. Every miss is in the [failure log](docs/genie/benchmark.md), including two seen outside the benchmark (D-170 to D-177).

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

The report in `powerbi/us_grid_outages.pbip` has 11 pages. Each title states its finding with the number, and every number on screen is checked against DuckDB or the findings. It uses only the visuals that ship with Power BI.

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

A small Node.js script, `powerbi/tools/gen.js`, writes the pages, and `powerbi/dashboard_plan.md` is its readable copy. With the report open, `uv run python tasks.py check-pbi` runs the ten measure checks in `powerbi/measure_checks/`. `powerbi/review_notes.md` has my review scores and what is left.

## Databricks Features

Beyond the pipeline I used four Databricks features, each to answer a question about my own data. `docs/databricks_plan.md` has the plan and what Free Edition allows, and `docs/runbook.md` the steps to rerun each one.

### Delta Time Travel

`scripts/time_travel.py` reads older table versions to show what each rule changed, row by row and without a rebuild. The comparisons that can no longer be read are kept in `docs/databricks/time_travel/`, and every count matches its decision (D-166). A restore demo on a scratch copy deletes 2025 from the events table and gets back the same 635,418 rows and hash. The history also showed that an incremental load writes 56,210,704 silver rows to replace 28,552,949 ([D-167][d167]).

### Unity Catalog

The descriptions in the dbt yml files are comments on all 352 columns of the gold tables, the marts and the seed, and 48 derived columns carry a `rule` tag that names their decision (D-168). `scripts/lineage.py` compares the lineage Unity Catalog recorded with the repo, and all 87 edges between tables match (D-169).

![Unity Catalog lineage of gold_outage_events](docs/images/uc_lineage.png)

### Genie

A Genie space on 12 marts answers plain English questions with the definitions from my findings (D-170). It got 10 of 12 on its first benchmark run and 11 of 12 after fixes drawn from those misses, so the second score is not held out. On 12 held-out questions it got 10 right (D-171, D-176, D-177). The [benchmark file](docs/genie/benchmark.md) has every answer, the SQL Genie wrote, a gap I found in my own scoring rule and two failures seen outside the benchmark (D-174, D-175).

![Genie answer to the restoration question](docs/images/genie_answer.png)

*The Genie answer to the restoration question after the instruction fix (D-174). I cut off the summary under the chart, because it had two faults (D-175). Every failure my checks caught is in the [benchmark file](docs/genie/benchmark.md#failures-seen-outside-the-benchmark).*

### AI/BI Dashboard

A two-page dashboard shows the latest quality gates, the yearly totals of the marts and every job run with its tasks, read live from the warehouse and the system tables. `scripts/check_dashboard.py` runs its queries and all 34 values match my decisions and findings (D-172).

![Dashboard page Data health](docs/images/dashboard_data_health.png)

![Dashboard page Pipeline runs](docs/images/dashboard_pipeline_runs.png)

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
    M --> N[Genie space]
    R -. same SQL .-> D[DuckDB tests]
```

Every layer is plain SQL in `sql/databricks/`. The same files run in DuckDB for the tests, so I check each rule on my laptop before it runs on Databricks. A quality gate runs after each layer and stops the run if any check fails.

On Databricks the pipeline runs as two jobs from the Asset Bundle in `databricks.yml`. The full job rebuilds every year. The incremental job loads only the newest year into bronze and silver, keeps an outage that crosses New Year as one event and proves with hashes that earlier years did not change (D-097, D-107).

dbt builds a star schema from gold into `workspace.outages_marts`, with eight facts and five dimensions (D-114). The analysis queries, the forecast, the Power BI exports and the Genie space all read it.

![dbt lineage graph](docs/images/dbt_lineage.png)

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

## Tech Stack

| Area | Tools |
|---|---|
| Platform | Databricks SQL warehouse, Unity Catalog volume, Databricks Asset Bundles |
| Databricks features | Delta time travel, Unity Catalog comments, tags and lineage, a Genie space, an AI/BI dashboard |
| Transformation | SQL, dbt with dbt-databricks and dbt-duckdb |
| Local engine and tests | DuckDB, pytest |
| Forecast | LightGBM, XGBoost, scikit-learn, ONNX |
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

## Setup and Running

I use uv for the Python environment. Python 3.12 and every package version are pinned in `uv.lock`. dbt has its own environment in `dbt/` with its own lock file, because dbt-databricks needs an older Databricks SDK than the pipeline scripts use.

```
uv run python tasks.py setup
```

This checks that both environments match their lock files and that `.env` exists. To create it, copy `.env.example` to `.env` and fill in the three Databricks connection values. Git ignores the file.

Every task runs through `tasks.py`, which works the same on Windows and Linux. These are the targets I use most.

```
uv run python tasks.py download          # every source into data/raw/, skipping files already there
uv run python tasks.py test              # ruff, sqlfluff and the fast tests, as in CI
uv run python tasks.py test --real       # also rebuilds the DuckDB test database from all four years
uv run python tasks.py pipeline          # the SQL on Databricks with the gates, then a compare with DuckDB
uv run python tasks.py dbt-build         # builds and tests the marts, then reconciles them with gold
uv run python tasks.py check-findings    # fails if a published table or number changed
uv run python tasks.py all               # setup, download, test, pipeline, dbt-build, forecast, catalog, export, check-findings
```

The table of every target, and the steps to deploy the jobs, repair a failed run, load a new year and handle a failed gate, are in [docs/runbook.md](docs/runbook.md).

## Data Quality and Testing

After each layer, `sql/databricks/90_quality_checks.sql` checks what was just built, and the run stops if any check fails. The latest run passed 42 bronze, 34 silver and 118 gold checks (D-148). They cover these rules.

- Row counts stay within 1% of the expected counts in `config/pipeline.yml`.
- Key columns are never empty, and keys are unique in every silver and gold table.
- Values stay in valid ranges. For example, customer counts are never negative, readings sit on the 15-minute grid and events end after they start.
- Every county, state and source row in a fact table exists in its lookup table.
- Every reading that qualifies for an event sits in exactly one outage event, and each event's customer-hours equal the sum of its readings.

Every result goes to `gold_quality_results` with the time of its run, so the table keeps a history. `uv run python tasks.py quality` runs the same checks on the local DuckDB copy.

The tests run the real SQL files in DuckDB, which stands in for Databricks. They cover synthetic readings with known answers, a small cut of the real data in `tests/fixtures/`, a new year loaded on top of the old ones, a dbt build with dbt-duckdb, every analysis query and a check that no forecast feature reads the future. The slow tests rebuild the test database from all the downloads and run only with `tasks.py test --real`. GitHub Actions runs ruff, sqlfluff and the fast tests on every push and pull request. CI uses no secrets and never calls Databricks. The runbook describes each test file.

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

## Next Steps

- Run the dbt models on Snowflake. They already run unchanged on DuckDB in CI (D-118).
- Load the incremental window with a delete and an insert in one transaction, so a load no longer copies a year of silver rows (D-167).
- Add a production target, since the dev target keeps the daily schedule paused (D-097).
- Define hours per 1,000 customers once as a metric view that Genie and the dashboard share (`docs/databricks_plan.md`).
- Get the Genie space to report the unverified flag, which it missed in all three answers that needed it, then write a new held-out set (`docs/genie/benchmark.md`).
- Add a peer median column so the Utilities page loads faster (`powerbi/review_notes.md`).
- Revisit the plateau rule's known misses, the January 9 jump in Southern California and two clusters in northern Indiana (D-148).

## License

The code is under the MIT License in [LICENSE](LICENSE). The datasets are not part of that license. Each one keeps its publisher's terms.

- **EAGLE-I** is licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Please credit it as below. Oak Ridge National Laboratory does not endorse this project. I changed the data. `tests/fixtures/` holds a small cut of the raw rows with no value changed, and `data/gold_exports/` holds summaries that my cleaning rules in `docs/decisions.md` built from it.

  > Brelsford, C., Tennille, S., Myers, A., Chinthavali, S., Tansakul, V., Denman, M., et al. (2023). The Environment for Analysis of Geo-Located Energy Information's Recorded Electricity Outages 2014-2025. figshare. Dataset. https://doi.org/10.6084/m9.figshare.24237376.v4

- **The Social Vulnerability Index** in `data/reference/county_svi.csv` comes from Centers for Disease Control and Prevention, Agency for Toxic Substances and Disease Registry, Geospatial Research, Analysis, and Services Program. CDC/ATSDR Social Vulnerability Index 2022 Database US. Downloaded on 2026-12-15.
- **The county map** in `powerbi/maps/counties-10m.json` is us-atlas 3.0.1 under the ISC license in `powerbi/maps/us-atlas-LICENSE.txt`. Its county lines come from the U.S. Census Bureau.
- **NOAA, NWS, EIA, DOE and Census data** are works of the U.S. government and in the public domain in the United States.
- **The outside figures** in `data/reference/public_reports.csv` are 8 numbers quoted from utility, regulator and news reports, each with its publisher, date and link.

[d058]: docs/decisions.md#d-058-eia-referees-the-2024-customer-counts-in-states-where-they-run-high-decided
[d066]: docs/decisions.md#d-066-databricks-matches-duckdb-for-the-new-sources-and-the-referee
[d078]: docs/decisions.md#d-078-large-drops-that-stay-flat-may-stay-low-for-up-to-8-hours-decided
[d108]: docs/decisions.md#d-108-year-totals-over-a-fixed-cohort-of-counties
[d117]: docs/decisions.md#d-117-the-marts-are-reconciled-with-gold-after-every-build
[d148]: docs/decisions.md#d-148-runs-that-several-counties-share-in-the-same-slots-are-skipped-like-spikes-decided
[d149]: docs/decisions.md#d-149-coverage-shares-average-integer-flags
[d164]: docs/decisions.md#d-164-the-measure-checks-from-one-command
[d167]: docs/decisions.md#d-167-an-incremental-load-copies-all-of-the-year-before
