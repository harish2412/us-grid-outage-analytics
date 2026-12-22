# Runbook

How I deploy and run the pipeline job on Databricks, what I do when a run fails, and how I rerun every check after a change.

After a rule or data change I run these in order. `tasks.py all` covers the first five.

1. `tasks.py pipeline` or `job-run`, then `dbt-build`.
2. `tasks.py forecast` when the events changed.
3. `tasks.py catalog` for the comments and tags.
4. `tasks.py export` for Power BI.
5. `tasks.py check-findings`.
6. `scripts/time_travel.py history`, and `diff` for the tables the change touched, within 7 days.
7. `scripts/check_dashboard.py`, after I update any expected value the change moved.
8. The day after, `scripts/lineage.py`, once the system tables have caught up.
9. `scripts/genie_benchmark.py` when the marts or the space changed, as a new dated run.

## Task runner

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
| `check-findings` | Reruns every analysis query on the marts and fails if a table or number in `docs/findings.md`, `docs/case_study.md`, the forecast docs or the README findings has changed |
| `check-pbi` | Runs the ten Power BI measure checks against the model open in Power BI Desktop and compares each with its expected CSV. It needs Windows and an open Desktop, so it is not part of `all` and CI does not run it. |
| `all` | Runs setup, download, test, pipeline, dbt-build, forecast, catalog, export and check-findings in that order |
| `clean` | Deletes git-ignored caches. With `--raw` it also deletes `data/raw/`, which holds every download, the Parquet copies and the DuckDB test database. With `--dry-run` it only lists them. |

Targets run in the order given, and the run stops at the first failure. For example, `uv run python tasks.py test --real quality` rebuilds the test database and then checks it. Each run writes a log to `logs/` with a line for every step and a summary table at the end.

`clean` keeps the downloads, the Parquet copies and the DuckDB test database unless I pass `--raw`, because they take minutes to rebuild. It asks git about each path first and keeps anything git does not ignore. It never touches `logs/` or `.venv/`.

## Tests

The tests run the real SQL files in DuckDB, which stands in for Databricks.

- `tests/test_synthetic.py` runs the synthetic cases in `scripts/test_*_duckdb.py`. Every made-up reading there has a known answer.
- `tests/test_fixture_pipeline.py` builds every layer from a small cut of the real data in `tests/fixtures/`, with the quality gates in between. It checks each cleaning rule, event, storm match and ranking exactly. `tests/fixtures/README.md` lists the cases and credits the sources.
- `tests/test_incremental.py` loads three synthetic counties both ways, all years at once and then one new year on top. The tables must come out the same, and an outage across New Year must stay one event.
- `tests/test_dbt.py` builds the dbt marts with dbt-duckdb on the same fixture, runs every dbt test and reconciles the marts with gold. The models need no change to run on DuckDB.
- `tests/test_analysis.py` runs every analysis query on the fixture marts. It also tests the findings check and finds a gap planted in made-up data with the Q6 bootstrap.
- `tests/test_forecast_features.py` rebuilds each forecast input as it stood at the prediction moment and replays dbt's compiled SQL on it, so a feature that reads the future fails (D-135).
- `tests/test_full_data.py` rebuilds the test database from all the downloads and checks every table against `config/pipeline.yml`. It is marked slow and runs only with `tasks.py test --real`.
- Smaller tests cover the task runner, the SQL rules, the forecast export, the catalog comments, lineage, time travel, the dashboard, the Genie benchmark and the Power BI check comparer.

GitHub Actions runs the ruff checks, sqlfluff and the fast tests on every push and pull request. CI uses no secrets and never calls Databricks.

## What the job does

The job `us-grid-outage-pipeline` lives in `databricks.yml` (D-097). It rebuilds every table in `workspace.outages` from the files already in the volume. It has seven SQL tasks on the Serverless Starter Warehouse, and each one waits for the one before it.

| Task | SQL file | What it does |
|---|---|---|
| bronze | 01_bronze.sql | loads the raw files as text |
| bronze_gate | gate_bronze.sql | bronze quality checks |
| silver | 02_silver.sql | silver outages, denominators and the other sources (02 and 04) |
| silver_gate | gate_silver.sql | silver quality checks |
| gold_events | 03_gold_events.sql | collection runs, thresholds and outage events |
| gold_storms_reliability | 05_gold_storms_reliability.sql | storm matches, reliability tables, OE-417 check |
| gold_gate | gate_gold.sql | gold quality checks and footnote counts |

Each task retries once after a minute and fails after an hour. The schedule runs daily at 06:00 UTC, but it starts paused, so the job only runs when I start it. These values live in `config/pipeline.yml` under `databricks.job`.

A second job, `us-grid-outage-pipeline-incremental`, has the same seven tasks. Its bronze and silver tasks run `01_bronze_incremental.sql` and `02_silver_incremental.sql`, which load only the newest year in `eaglei.years` and leave the earlier years as they are (D-107). The gold tasks and the gates run the same files as the full job. `job-deploy` deploys both jobs.

The job does not upload files. New or changed raw files still go to the volume with `uv run python scripts/run_databricks.py --steps convert upload`.

## Before the first deploy

1. The Databricks CLI is installed and signed in. `databricks current-user me --profile DEFAULT` shows my user.
2. The profile name is `databricks.job.cli_profile` in config. The bundle signs in through that profile, so it needs no token from `.env`.
3. The files are in the volume. A full `uv run python tasks.py pipeline` has run at least once.

## Deploy

```
uv run python tasks.py job-deploy
```

This runs three steps.

1. `scripts/build_job_sql.py` renders the SQL files from config into `build/databricks/`. Git ignores that folder. The script refuses a statement on any object outside `workspace.outages`. It also writes the job settings into `.databricks/bundle/dev/variable-overrides.json`.
2. `databricks bundle validate --strict` checks the bundle.
3. `databricks bundle deploy` uploads the rendered files and creates or updates both jobs, the Genie space and the dashboard.

The dev target runs in development mode, so the job shows up as `[dev harizzprojects] us-grid-outage-pipeline`. Deploy again after any change to the SQL, the config or `databricks.yml`. The job always runs the files of the last deploy.

## Run

```
uv run python tasks.py job-run
```

`scripts/run_job.py` starts one run and waits for it. Then it prints each task with its result, attempt, start time and duration, and the link to the run page. After that the compare step of `scripts/run_databricks.py` checks the tables against the DuckDB results. To show a run that already happened, use `uv run python scripts/run_job.py --run-id <id>`.

I can also start the job from the Jobs page in the workspace with Run now.

## Load a new year

1. Download the year with `uv run python tasks.py download`, or one script with `--years <year>`. A source that has not published the year stops with a message. That year stays off the source's list in config until it is out, and the rest of the pipeline runs without it (D-102).
2. Profile it before loading with `uv run python tasks.py profile`. I read the new year's tables in `docs/data_profile.md` for changed columns, empty values and FIPS codes that appear or disappear.
3. Add the year to `eaglei.years` and to each source that has published it. Then `uv run python tasks.py test --real` rebuilds the DuckDB test database. I take the new expected counts for `quality.expected_rows` and the compare constants in `scripts/run_databricks.py` from that database.
4. Load it. `uv run python tasks.py pipeline --incremental` converts and uploads the files, runs the incremental SQL with the gates and compares every table. With the job instead, I upload with `--steps convert upload`, run `job-deploy` and then `uv run python tasks.py job-run --incremental`.
5. Read the proof table. Before and after the load the runner records each earlier year's row count and a hash sum of all its columns, in bronze and silver, and every earlier denominator. Every line must say `yes`. If any part changed, the run ends with exit code 1.

On 2025 the incremental job took 263 seconds and the full job 443 (D-110). Running the incremental load twice is safe. The second run rewrites the same rows. Silver rewrites from 12 hours before New Year, so an outage that crosses it is rebuilt with both sides. The window lives in config under `eaglei.incremental`.

## Rerun a failed task

A failed task has already been retried once. When it still fails, the run stops and the tasks after it are skipped.

1. Open the run page from the `job-run` output and read the error of the failed task.
2. Fix the cause. If the fix is in the SQL or config, run `uv run python tasks.py job-deploy` again.
3. Repair the run. Repair reruns the failed task and the tasks that were skipped after it, and keeps the tasks that passed. It runs the files of the latest deploy, so a fix deployed after the failure is picked up. In the workspace I click Repair run. From the CLI it is

```
databricks jobs repair-run <run_id> --rerun-all-failed-tasks --profile DEFAULT
```

4. Show the result with `uv run python scripts/run_job.py --run-id <run_id>`, then run `uv run python scripts/run_databricks.py --steps compare`.

Every SQL task can safely run twice. The pipeline files use `CREATE OR REPLACE TABLE` or replace a fixed range of rows, and each gate first deletes its own rows for the run before it writes them again.

### What a repair does to the quality history

I tested this in D-101. I set a wrong expected row count for `silver_oe417` in config, deployed and ran the job. The silver gate failed, retried once and failed again, and the three gold tasks were skipped. Then I put the config back, deployed again and repaired the run.

| Task | First run | Repair |
|---|---|---|
| bronze, bronze_gate, silver | passed | kept |
| silver_gate | failed twice | passed |
| gold_events, gold_storms_reliability, gold_gate | skipped | passed |

- An automatic retry keeps the job's start time. The retry deleted the first attempt's silver rows and wrote 29 again, not 58.
- A repair gets a new start time. `{{job.start_time.iso_datetime}}` is the time the repair started, not the time the run started. The repaired silver gate and the gold gate wrote their rows under the repair's time, and bronze kept the first run's time.
- The failed silver rows stay in `gold_quality_results` under the first run's time. The history is append-only, so that failure stays visible.
- So the latest time stamp no longer holds all three layers after a repair. Every reader takes the latest run of each layer instead. A repair never rebuilds the layers before the failed task, so each layer's latest checks describe the tables as they are now. The compare step and `tests/test_full_data.py` do the same.

The repair took 72 seconds. The next normal run passed every task and the compare step.

## A failed quality gate

A gate task fails with a message like `QUALITY GATE FAILED after the silver layer. 1 of 29 checks failed.` The next layer never starts, so gold keeps the tables of the last good run. The gate retries once, and the retry fails the same way, because the data has not changed.

1. Find the failed checks. The message names the run time. In the SQL editor I run

```sql
WITH latest AS (
    SELECT layer, MAX(run_started_at) AS run_started_at
    FROM workspace.outages.gold_quality_results
    GROUP BY layer
)
SELECT q.layer, q.check_type, q.check_name, q.table_name, q.year, q.value, q.min_value, q.max_value, q.description
FROM workspace.outages.gold_quality_results AS q
INNER JOIN latest AS l
    ON l.layer = q.layer AND l.run_started_at = q.run_started_at
WHERE q.passed = FALSE;
```

2. Decide what kind of failure it is.
   - A row count outside its 1% range means a file was lost or added, or a rule changed the counts. If the data changed on purpose, like a new year, I update `quality.expected_rows` in config and record why in `docs/decisions.md`.
   - A key, range or duplicate check means bad data got through. I find the rows, fix the rule in the SQL and test it in DuckDB first with `uv run python tasks.py test --real quality`.
3. Deploy again and repair the run, as in the section above.

I never loosen a limit only to make a gate pass. A changed limit needs a decision in `docs/decisions.md`.

## Turn the schedule on

The schedule is paused on purpose. To turn it on, I set `schedule_pause_status: UNPAUSED` in config and deploy a target without development mode, because development mode keeps every schedule paused. Free Edition has a daily compute quota, so a daily full rebuild only makes sense once new data arrives each day.

## dbt marts

The marts for Power BI are a dbt project in `dbt/` (D-112 to D-118). dbt reads the gold tables in `workspace.outages` and writes the star schema to `workspace.outages_marts`. It never writes to the pipeline schema.

### Build

Run it after a pipeline run or a job run, so the marts read the latest gold tables.

```
uv run python tasks.py dbt-build
```

1. `scripts/run_dbt.py build` runs `dbt build` from the dbt environment. It builds the 13 marts and runs every dbt test. A failed test stops the build and dbt names the test.
2. `scripts/reconcile_marts.py` compares each mart with its gold table, row counts and totals per year. Every line must say `true`. If one does not, the run ends with exit code 1 and lists the totals that differ.

The first run copies `dbt/profiles.yml.example` to `dbt/profiles.yml`. The connection comes from `.env`, the same three values the pipeline uses, so the profile holds no secret. Git ignores `dbt/profiles.yml` anyway.

### Docs

```
uv run python tasks.py dbt-docs
```

This writes `dbt/target/static_index.html`. It opens straight from disk and shows every model and column with its description, the tests and the lineage graph. To show only the graph, open it with `#!/overview?g_v=1` at the end of the address. It then writes `docs/data_dictionary.md` from the same docs, for the marts and the gold tables. That step stops if a built column has no description in the yml files.

### A failed dbt test

1. Find the test in the dbt output. Its name says the model, the column and the rule, like `not_null_fct_outage_events_fips_code`.
2. Run its SQL to see the rows. dbt writes it under `dbt/target/compiled/us_grid_outage_analytics/models/` or `dbt/target/compiled/us_grid_outage_analytics/tests/`.
3. Most tests mirror a check in the gold gate. If the gate passed and the dbt test failed, the mart changed the data, so the fix is in the model. If both failed, the fix is in the pipeline.

### Run dbt by hand

```
uv run --directory dbt dbt build --target databricks
```

This needs the three `DATABRICKS_` variables in the shell. `run_dbt.py` sets them from `.env`, so I use it unless I need a dbt option it does not pass, like `--select`.

## Forecast

The restoration forecast trains on the features mart, so it runs after `dbt-build` (D-133 to D-139).

```
uv run python tasks.py forecast
```

It runs `scripts/forecast_restoration.py --final`, which takes about ten minutes on my laptop.

1. It reads the events in scope from `fct_restoration_features` and `fct_outage_events`.
2. It trains every model on 2022 and 2023, tunes on the odd weeks of 2024 and calibrates on the even weeks. The log shows each model's scores on the tuning weeks.
3. It scores 2025 and writes `fct_restoration_predictions` to `workspace.outages_marts`, through a Parquet file in the volume under `forecast/`.
4. It writes `docs/forecast/permutation_importance.csv`, `docs/forecast/training_summary.csv`, `docs/forecast/group_shifts.csv` and `docs/forecast/model_spec.json`, and saves the LightGBM models as text and ONNX in `build/forecast/`, which git ignores.

Without `--final` the script stops after step 2 and never reads 2025. I use that while changing the models, so the test year stays unseen until the design is fixed. Rerunning `--final` with the same code and config gives the same models, because every model has a fixed seed. Run `check-findings` afterwards, since the forecast docs read the new results.

## Findings

The numbers in `docs/findings.md`, `docs/case_study.md` and the README findings come from the queries in `sql/analysis/`, which read the marts (D-123). The forecast docs, `docs/forecast_results.md` and `docs/model_card_restoration.md`, also read the two CSVs in `docs/forecast/` (D-138). Run the check after every dbt build and forecast run.

```
uv run python tasks.py check-findings
```

It reruns every query and ends with exit code 1 if a table or a number in those files no longer matches. Each problem names the file, the line and the number.

1. If the data or a rule changed on purpose, refresh the tables and charts with `uv run python scripts/run_analysis.py --write`. It never touches the prose.
2. Fix each number the check still names by hand. Check that the sentence around it still holds, since a changed number can change the insight.
3. Run `check-findings` again until it passes, then commit the docs and the charts together.

A new outside figure goes in `data/reference/public_reports.csv` with its publisher, date and URL before the prose quotes it.

## Exports for Power BI

The report reads files, not the warehouse (D-142). Export after every dbt build and forecast run.

```
uv run python tasks.py export
```

It writes the small tables to `data/gold_exports/summary/` as CSV and the three large ones to `data/gold_exports/` as Parquet, which git ignores. It rewrites `data/gold_exports/manifest.json` with each file's rows and hash. To check that the files on disk are the ones the manifest names, without exporting again:

```
uv run python scripts/export_gold.py --check
```

A changed CSV or manifest after an export means the marts changed. Commit them with the change that caused it.

## Power BI

The report is the Power BI project `powerbi/us_grid_outages.pbip` (D-143 to D-146). Git keeps the model and report definitions but not the imported data, so a fresh clone opens with empty tables.

1. Run `tasks.py export` so the Parquet files exist.
2. Open `powerbi/us_grid_outages.pbip` in Power BI Desktop.
3. Under Transform data, Edit parameters, set `ExportFolder` to the full path of `data/gold_exports` in your clone.
4. Refresh. Every table should load with the row count in `manifest.json`.
5. Save. Only the definition files change, since `.pbi/cache.abf` and `.pbi/localSettings.json` stay out of git.

### Measure checks

`powerbi/measure_checks/` holds ten DAX queries, each with a CSV of the values it must return. Checks 01 to 09 copy their values from `docs/findings.md` and `docs/forecast_results.md` (D-144). Check 10 covers the numbers on screen that no other check holds (D-151, D-161 to D-163). Those are the fixed cohort changes, the 2024 season stops, the labelled timeline months, the How long ranges and picks, each region's worst month, the worst day of each year, the Fiona shares, the similar outages card and the 12 utilities on the Utilities chart. Rerun them after a refresh, after an export, after changing a measure and after `check-findings` changed a published number.

With `powerbi/us_grid_outages.pbip` open in Power BI Desktop, run from the repo root

```
uv run python tasks.py check-pbi
```

It runs every `.dax` file against the open model with `powerbi/tools/run_checks.ps1`, writes each result to `build/pbi_checks/` and compares it with its CSV through `powerbi/tools/compare_checks.py` (D-164). Numbers must match within 1e-9 and text exactly. It prints one line per check and fails on any difference, naming the row and the column. It needs Windows and exactly one open Desktop, because the model only runs there. On any other system it stops with a message before it runs anything, and CI does not run it.

To run one check by hand instead, open the DAX query view in Desktop, paste the `.dax` file, run it and compare the result with the `.csv` of the same name.

If the docs changed on purpose, update the CSV of checks 01 to 09 from the new docs, not from the query result, then rerun the query. If a query differs and the docs did not change, the measure or the model is wrong.

Check 10 takes its expected values from the exports, never from the model. After `tasks.py export`, write them again from the repo root.

```
uv run python -c "import duckdb, sys; duckdb.sql(open(sys.argv[1], encoding='utf-8').read()).write_csv(sys.argv[2])" powerbi/measure_checks/10_report_numbers.sql powerbi/measure_checks/10_report_numbers.csv
```

A changed CSV means the data changed. Then run `tasks.py check-pbi` to compare the model with the new CSV.

### Report pages

I write the report pages with a small Node.js script instead of by hand (D-155). `powerbi/tools/gen.js` holds every page, visual, chip, filter, interaction and bookmark. `powerbi/tools/build.js` writes them into `powerbi/us_grid_outages.Report` and registers the theme, the two images and the five maps. It needs Node.js and no packages. `powerbi/dashboard_plan.md` is the readable copy of the layout.

1. Save the report in Power BI Desktop first. A reload over unsaved work loses that work.
2. Run `node powerbi/tools/build.js` from the repo root. It rewrites only the pages it owns and stops if a page repeats a visual name.
3. Close and reopen `powerbi/us_grid_outages.pbip` in Desktop, so Desktop reads the new files.
4. Check each page, its help tooltip and its footnotes tooltip. Scores and open items go in `powerbi/review_notes.md`.

A model change, such as a new measure, goes into the model in Desktop. After it I use File, Save as to the same pbip and check that the TMDL files changed. Save as can write a second tool name into `PBI_ProTooling` in `powerbi/us_grid_outages.SemanticModel/definition/model.tmdl`. I set it back to `["DevMode"]` before I commit. Then I run step 2 again, because the save also rewrites the page files in Desktop's own format. So git holds what build.js wrote. `powerbi/tools/measures.json` lists the 61 report measures that the redesigns and their follow-ups added or changed, copied from the model, and a change to one of them goes into the model and into that file.

The theme is `powerbi/theme.json`. `node powerbi/tools/backgrounds.js` redraws `powerbi/backgrounds/daylight.svg` and the storm key `storm-legend.svg` from the constants in gen.js, and prints the contrast of every text color on the surfaces it uses. Run build.js after it to copy them into the report.

The two hex maps on Overview come from `uv run python powerbi/maps/build_hex.py` (D-153) and the county maps from `uv run python powerbi/maps/build_maps.py` (D-150). build.js copies all five into the report.

Final screenshots of the pages, cropped to the canvas, go in `powerbi/screenshots/`. Before I take them I check that 2024 season opens on Beryl and Event detail on Allegheny, PA, the defaults in gen.js.

## Time travel

Databricks keeps each old version of a table for 7 days and its history entry for 30 (D-166). `scripts/time_travel.py` reads both. It only reads real tables.

```
uv run python scripts/time_travel.py history
```

It rewrites `docs/databricks/table_history.csv` with every data change in the history of silver, the main gold tables and the events mart. Run it after a pipeline or job run and commit the CSV if it changed, because entries older than 30 days disappear from Databricks.

After a rule change, compare the table before and after it within 7 days, while the old version can still be read. The version numbers come from the history CSV.

```
uv run python scripts/time_travel.py diff --table gold_outage_events --key event_id --before 38 --after 41 --where "year = 2025"
```

It writes `docs/databricks/time_travel/diff_gold_outage_events_v38_v41.csv`, with one line per changed column and one line per added or removed row. `--out` writes it somewhere else. A table outside `workspace.outages` needs its schema, such as `outages_marts.fct_outage_events`. Commit the file with the decision that explains it.

To show how a bad load is undone, without touching a real table

```
uv run python scripts/time_travel.py restore-demo
```

It deep clones `gold_outage_events` into `workspace.outages_scratch`, deletes 2025 from the copy, restores the copy and checks its rows and hash against the real table. It drops the scratch schema at the end, even after an error, and stops before any write outside it. If table maintenance commits on the copy in between, the step tries again, up to two times. The last run took 22 seconds on a running warehouse.

## Unity Catalog comments and tags

The yml files in `dbt/` describe every column of the gold tables and the marts (D-168). dbt writes the comments of the marts it builds. The gold tables, the predictions mart and the seed get theirs from `scripts/catalog_docs.py`, which also writes every `meta` entry as a tag. Each table has a `layer` tag, gold or mart, and a derived column has a `rule` tag with the decision behind it.

```
uv run python tasks.py catalog
```

It runs `dbt parse` to refresh `dbt/target/manifest.json`, then writes only the comments and tags that differ from the catalog. It takes the row count and hash sum of every table it changes before and after the write and fails if one differs. Then it reads `information_schema` and fails on a column without a comment or on any comment or tag that differs from the yml. `--check` on the script runs only the last part.

A comment or tag change goes into the yml, never into Catalog Explorer, because the next run writes the yml back. The gold table descriptions repeat the `COMMENT ON TABLE` text in `sql/databricks/` and the predictions mart repeats the comment in `scripts/forecast_restoration.py`. `tests/test_catalog_docs.py` fails if they drift apart, so change both together. After a change run `tasks.py dbt-docs`, which rewrites `docs/data_dictionary.md` from the same yml.

Comments and tags survive `CREATE OR REPLACE TABLE`, so a pipeline run or a dbt build keeps them. A new column needs a description before `catalog` passes.

## Lineage

Unity Catalog records which table each query read to write another. To compare that with the repo

```
uv run python scripts/lineage.py
```

It reads `system.access.table_lineage` and writes every edge into a gold table or a mart to `docs/databricks/lineage.csv` (D-169). Each edge is matched against the dbt parents in the manifest or against the tables that the gold statements in `sql/databricks/` read. It fails on an edge only one side has. Sources that are not tables, like the Parquet file behind the predictions mart, are listed as they are. System tables can lag a run by a few hours, so run it the day after a pipeline or dbt change, then commit the CSV. The graph itself is in Catalog Explorer, on the Lineage tab of a table. A screenshot of it shows the owner's email on every table card, so I cover those lines before I commit one, as in `docs/images/uc_lineage.png`.

## Genie space

The Genie space lets me ask the marts questions in plain English (D-170). Its definition is `databricks/genie/outage_marts.geniespace.json`, and `job-deploy` creates or updates it with the jobs. I change the tables, the instruction, the join specs or the examples in that file, never in the workspace, so git keeps the definition. Then I deploy again. An example question must not repeat a benchmark question, or `tests/test_genie_benchmark.py` fails. Genie joins the lines of an instruction or an example query as they are, so every line but the last ends with `\n`, and the same test checks that. An answer in the workspace can end with a link that holds the host and the workspace IDs, so I copy only its numbers into the repo.

To ask it a question by hand

1. In the workspace sidebar, open Genie.
2. Open `[dev harizzprojects] US grid outages`.
3. Pick a sample question or type one. The answer shows a table and a short text.
4. Open the SQL under the answer to see the query Genie ran.

To score it against my published numbers

```
uv run python scripts/genie_benchmark.py
```

It asks the 12 questions in `docs/genie/benchmark_questions.csv`, each in a new conversation, and writes `docs/genie/benchmark_results_<date>.csv` (D-171). It reads the space ID from `databricks bundle summary`, so the space has to be deployed first. A run takes about 4 minutes of warehouse time. After a change to `docs/findings.md`, the fast tests fail if a published answer in the question file is no longer in its findings table. Write the new score into `docs/genie/benchmark.md` and keep the older results files.

## Pipeline health dashboard

The dashboard in `databricks/dashboards/pipeline_health.lvdash.json` shows the latest quality gates, the yearly totals of the marts and every job run (D-172). `job-deploy` creates, updates and publishes it with the jobs.

To check its numbers against my published ones

```
uv run python scripts/check_dashboard.py
```

It runs each dataset query of the file and compares the values in `docs/databricks/dashboard_checks.csv`, then writes `docs/databricks/dashboard_check_results.csv`. It fails on a value that differs or a dataset with no rows. After a rule or data change, update the expected value and its source in the checks file first. A new job run needs no change, but its length is checked only once a decision publishes it. The system tables can lag a run by a few hours.

To open it

1. In the workspace sidebar, open Dashboards.
2. Open `[dev harizzprojects] US grid outage pipeline health`. It has two pages, Data health and Pipeline runs.

I change it in the JSON file and deploy again. If I change it in the dashboard editor instead, this writes the edit back to the file before I commit.

```
databricks bundle generate dashboard --resource pipeline_health --force -t dev --profile DEFAULT
```

## Local runner

`uv run python tasks.py pipeline` still runs the same SQL from my laptop, with the upload and compare steps. It is the fallback when the job cannot run.
