# Runbook

How I deploy and run the pipeline job on Databricks, and what I do when a run fails.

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
3. `databricks bundle deploy` uploads the rendered files and creates or updates the job.

The dev target runs in development mode, so the job shows up as `[dev harizzprojects] us-grid-outage-pipeline`. Deploy again after any change to the SQL, the config or `databricks.yml`. The job always runs the files of the last deploy.

## Run

```
uv run python tasks.py job-run
```

`scripts/run_job.py` starts one run and waits for it. Then it prints each task with its result, attempt, start time and duration, and the link to the run page. After that the compare step of `scripts/run_databricks.py` checks the tables against the DuckDB results. To show a run that already happened, use `uv run python scripts/run_job.py --run-id <id>`.

I can also start the job from the Jobs page in the workspace with Run now.

## Rerun a failed task

A failed task has already been retried once. When it still fails, the run stops and the tasks after it are skipped.

1. Open the run page from the `job-run` output and read the error of the failed task.
2. Fix the cause. If the fix is in the SQL or config, run `uv run python tasks.py job-deploy` again.
3. Repair the run. Repair reruns the failed task and every task after it, and keeps the tasks that passed. In the workspace I click Repair run. From the CLI it is

```
databricks jobs repair-run <run_id> --rerun-all-failed-tasks --profile DEFAULT
```

4. Show the result with `uv run python scripts/run_job.py --run-id <run_id>`, then run `uv run python scripts/run_databricks.py --steps compare`.

Every SQL task can safely run twice. The pipeline files use `CREATE OR REPLACE TABLE`, and each gate first deletes its own rows for the run before it writes them again.

## A failed quality gate

A gate task fails with a message like `QUALITY GATE FAILED after the silver layer. 1 of 29 checks failed.` The next layer never starts, so gold keeps the tables of the last good run. The gate retries once, and the retry fails the same way, because the data has not changed.

1. Find the failed checks. The message names the run time. In the SQL editor I run

```sql
SELECT check_type, check_name, table_name, year, value, min_value, max_value, description
FROM workspace.outages.gold_quality_results
WHERE run_started_at = (SELECT MAX(run_started_at) FROM workspace.outages.gold_quality_results)
  AND passed = FALSE;
```

2. Decide what kind of failure it is.
   - A row count outside its 1% range means a file was lost or added, or a rule changed the counts. If the data changed on purpose, like a new year, I update `quality.expected_rows` in config and record why in `docs/decisions.md`.
   - A key, range or duplicate check means bad data got through. I find the rows, fix the rule in the SQL and test it in DuckDB first with `uv run python tasks.py test --real quality`.
3. Deploy again and repair the run, as in the section above.

I never loosen a limit only to make a gate pass. A changed limit needs a decision in `docs/decisions.md`.

## Turn the schedule on

The schedule is paused on purpose. To turn it on, I set `schedule_pause_status: UNPAUSED` in config and deploy a target without development mode, because development mode keeps every schedule paused. Free Edition has a daily compute quota, so a daily full rebuild only makes sense once new data arrives each day.

## Local runner

`uv run python tasks.py pipeline` still runs the same SQL from my laptop, with the upload and compare steps. It is the fallback when the job cannot run.
