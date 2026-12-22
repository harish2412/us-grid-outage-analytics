# Databricks plan (Phase 17)

This plan covers what I add on Databricks beyond running SQL. Each part answers a question about the data or the pipeline, runs again from the repo, and is checked against numbers the project already publishes. Times are UTC.

I approved parts A, B and C on 2026-12-22, and D if time allows. E waits.

## What Free Edition allows

I checked each feature on 2026-12-22 between 00:10 and 00:50 with the DEFAULT CLI profile and the Serverless Starter Warehouse. Every write test ran in a throwaway schema or bundle that I removed straight after. No table in `outages` or `outages_marts` changed.

| Feature | Allowed | What I saw |
|---|---|---|
| CLI login and warehouse | yes | `SELECT 1` answered in 6 seconds from a stopped warehouse |
| Table history | yes | `gold_outage_events` has 47 versions since 2026-12-14 |
| Time travel | yes, for 7 days | Versions committed in the last 168 hours read fine. Older ones fail with `DELTA_UNSUPPORTED_TIME_TRAVEL_BEYOND_DELETED_FILE_RETENTION_DURATION` |
| Automatic VACUUM | on | Predictive optimization ran VACUUM on `gold_outage_events` at 2026-12-21 23:59 |
| Shallow and deep clone | yes | Both worked, deep clone also from an old version |
| RESTORE | yes | A changed scratch table came back to version 0 |
| Table and column comments | yes | The pipeline already writes table comments. 180 of 214 mart columns have one. Only 2 of 497 pipeline columns do |
| Tags | yes | Table and column tags worked, and both survived `CREATE OR REPLACE TABLE AS SELECT` |
| Lineage | yes | `system.access.table_lineage` holds every gold and mart table with its sources. `column_lineage` has 21,015 rows for the two schemas |
| Other system tables | yes | `system.billing.usage`, `system.query.history`, `system.lakeflow.job_run_timeline` and `system.compute.warehouses` all answer |
| Grants | yes, but nothing to show | `SHOW GRANTS` on `outages_marts` is empty. I own everything and the workspace has one user |
| Genie spaces | yes | A test space answered "How many states are in the table?" through the conversation API in 15 seconds, with its SQL and the right count, 53 |
| Databricks dashboards | yes | A test dashboard deployed |
| Dashboards and Genie spaces in the bundle | yes | `databricks bundle deploy` created both from `dashboards` and `genie_spaces` resources with `file_path`, and `bundle destroy` removed both |

## Build order

| Order | Part | Rating | Time | Warehouse use |
|---|---|---|---|---|
| 1 | A. Time travel record and restore demo | build now | 1.5 h | about 25 small statements, under 2 GB read |
| 2 | B. Column comments, tags and lineage from the dbt docs | build now | 2 h | about 40 metadata statements and 3 system table reads |
| 3 | C. Genie space and a 12 question benchmark | build now | 2.5 to 3 h | 12 Genie questions, about 30 statements on the marts |
| 4 | D. Databricks dashboard for pipeline health | build now if time is left | 2 to 2.5 h | about 10 small queries, run twice |
| 5 | E. Other ideas | later or skip | | |

Every query reads gold, the marts or system tables. None reads bronze. The docs, README, runbook and checks at the end take about 1.5 hours more, so the whole list is about 10 hours. If time runs out, D moves to later.

The workspace used 22.0 SQL DBUs on 2026-12-15, a day with several full pipeline runs, and was not stopped. This plan should stay well under that. If Databricks refuses a connection, I stop and say so.

## A. Delta time travel

**Question:** What did each of my rules change in gold, and can a bad load be undone?

**What I build:**

- `scripts/time_travel.py` with three commands.
  - `history` writes the history of the main silver, gold and mart tables to `docs/databricks/table_history.csv`. It keeps the version, time, operation, rows written and deleted and the `REPLACE WHERE` predicate, but no user names.
  - `diff` compares two versions of one table row by row, on the columns both versions have, and writes the changed rows to a CSV.
  - `restore-demo` shows recovery from a bad load on a scratch copy. It clones `gold_outage_events` into a scratch schema and deletes the 2025 rows as a fake bad write. Then it restores the copy and checks its row count and hash against the real table, and drops the schema. It refuses any write outside the scratch schema.
- `sql/databricks/history/compare_versions.sql` holds the diff query with `${before_version}` and `${after_version}` placeholders, so sqlfluff lints it like the pipeline SQL.
- `docs/databricks/time_travel.md` explains what each comparison shows.

**Already captured:** The versions from before the 2025 load and before the plateau rule were about to pass the 7-day limit. Version 23 expired at 01:03 on 2026-12-22 and version 38 expires at 08:22. So I read them during the preflight and kept the results. They are read-only results and I commit them with part A.

| Comparison | Versions | Result | Published |
|---|---|---|---|
| 2025 load, gold events 2022 to 2024 | 23 to 25 | 67 events of 2024 changed, all now ending in 2025. None added or removed, none in 2022 or 2023. +3,599,897.5 customer-hours. 1 more event spans a dropout | D-107: 67 events, +3,599,897, one more dropout span, 2024 keeps 159,970 events |
| Plateau rule, gold events | 38 to 41 | Los Angeles, San Bernardino and Orange changed. Tulare 06107-202501100100 became 06107-202501100215. 2025 lost 6,916,972 customer-hours | D-148 table of four events and 6,916,972 |
| Plateau rule, T90 | 2 to 4 of `gold_event_restoration` | Los Angeles 1.75 to 26.5 hours, San Bernardino 1.75 to 20.75, Orange 1.25 to 0.5, Tulare's new event 4.5. Tulare's earlier event 06107-202501071645 changed only its search end, with the same T90 | D-148 has the four T90 changes but not the fifth row |
| Plateau rule, year totals | 12 to 14 of `gold_year_totals` | Only 2025 changed. Both county sets lost 6,916,972 customer-hours | D-148, and findings Q2 for the new values |
| Unverified rule, events mart | 34, 35, 36 of `fct_outage_events` | 2 events under the first rule, 1 right after the plateau rule, 6 under the new rule | D-141 |
| 2025 load, silver writes | history of `silver_outages` | The first `REPLACE WHERE reading_time >= 2024-12-31 12:00` deleted 43,579 rows and wrote 108,108,220. Later loads deleted 28,552,949 and wrote 56,210,704 | D-107 rewrite window of 43,579 rows |

The silver history adds something the hash proof could not show. The first incremental load replaced 43,579 rows of 2024 and the 28,509,370 rows of 2025, but it physically rewrote all 108,108,220 rows. Silver then sat in three files that mixed every year. After the full job clustered silver by year, each incremental load rewrote the rows of 2025 and the window plus all 27,657,755 earlier rows of 2024. That is double what it logically replaces, since the 12-hour lookback reaches into the 2024 files. The data stayed the same, as the hashes proved, so this is a cost finding and not a correctness one.

**Repeatable after VACUUM:** Time travel works only inside 7 days, and the history entries themselves last 30 days.

- The committed CSVs are the lasting record, each with the versions and times it came from.
- `diff` works for any pair of versions inside 7 days. The runbook says to run it right after a rule change.
- `restore-demo` needs no old version, so it runs the same way at any time.
- An older state comes back from git. `tasks.py test --real` rebuilds any earlier commit in DuckDB, which matched Databricks at every phase.
- I would not raise the retention on the real tables. It changes their properties and keeps more storage, and the record above covers the need.

**Checks:** Every number in the table above is compared with its decision. `restore-demo` must end with the same row count and hash as the real table and with the scratch schema gone.

**Rating:** build now, first. The captures are done, so the rest is scripts and docs.

## B. Unity Catalog

**Question:** Can someone who opens a table in the catalog read what each column means, the same text as in `docs/data_dictionary.md`?

**What I build:**

- Column descriptions for the gold tables in `dbt/models/sources.yml`. Where a mart column copies a gold column under the same name, the text is the same. The forecast predictions mart and the `unverified_events` seed get descriptions too, since they are the 34 mart columns without a comment.
- `meta` entries in the same yml for tags. Each table gets a `layer` tag (gold or mart). A derived column gets a `rule` tag naming its decision, for example `customer_hours_lost` gets D-024 for the cap and `in_fixed_cohort` gets D-108. About 20 columns qualify.
- `scripts/catalog_docs.py` reads `dbt/target/manifest.json` and writes the comments and tags with `COMMENT ON` and `SET TAGS`, one statement per table where Databricks allows several columns at once. With `--check` it reads `information_schema` and fails on any column whose comment or tags differ from the yml.
- `scripts/data_dictionary.py` adds the gold tables, the predictions mart and the seed, so the dictionary and the catalog come from one source.
- A new target, `tasks.py catalog`, runs the apply and then the check. It runs in `all` after `dbt-build`, because a pipeline run rebuilds gold and the check proves the comments are still there.
- Lineage goes to `docs/databricks/lineage.csv` from `system.access.table_lineage`. A check compares the mart edges with the parents in the dbt manifest and the gold edges with the tables each SQL statement reads. A screenshot of the lineage graph of `gold_outage_events` in Catalog Explorer goes in the README.

**Checks:** `catalog --check` covers every gold and mart column. The lineage check must find every dbt edge and every gold source. Two edges I expect to differ get written down, not hidden. `gold_quality_results` reads 36 tables, and `fct_restoration_predictions` comes from a Parquet file with no table behind it.

**Free Edition:** comments, tags and lineage all work. Grants have nothing to show with one user, so I skip them and say why.

**Rating:** build now, second. Genie reads these comments, so C works better after B.

## C. Genie space

**Question:** Can someone who does not write SQL get my published numbers from the marts, and how often does Genie get them wrong?

**What I build:**

- `databricks/genie/outage_marts.geniespace.json` with the 12 marts that answer the findings. They are the outage events, storm matches, county years, state years, year totals, utility reliability, OE-417 incidents and the county, state, storm type, utility and date dimensions.
  - One text instruction with the definitions from `docs/findings.md`. It covers customer-hours, hours per 1,000 customers, the fixed cohort for comparing years, large outages at 10,000 or more customers, usable events without a possible frozen feed or empty slots, `ranking_eligible`, Puerto Rico regions, unverified events, unmatched storms and UTC.
  - Join specs from each fact to its dimensions on the natural keys of D-114.
  - Sample questions and a few example SQL queries. None of them repeats a benchmark question, the same way the forecast never saw 2025 while I built it.
- A `genie_spaces` resource in `databricks.yml` that points at the file. The warehouse comes from the same lookup the job uses, so no ID goes into git. `tasks.py job-deploy` then deploys the space with the jobs.
- `docs/genie/benchmark_questions.csv` with 12 questions, each with its published answer, the file and table it comes from and its match rule.
- `scripts/genie_benchmark.py` asks each question in a new conversation and saves the SQL Genie wrote, its result and its text. It scores each answer by the rule below and writes `docs/genie/benchmark_results.csv` and a score table in `docs/genie/benchmark.md`.

**Benchmark:**

| # | Question | Published answer | Source | Level |
|---|---|---|---|---|
| 1 | Which outage event lost the most customer-hours? | Harris, TX, 137,447,054 | Q1 | easy |
| 2 | How many counties are in the fixed cohort? | 3,001 | Q2 year table | easy |
| 3 | Comparing the same counties every year, which year lost the most outage hours per 1,000 customers? | 2024, 9,770.1 | Q2 year table | medium |
| 4 | How many times 2022's hours per 1,000 customers did the fixed cohort lose in 2024? | 2.00 | Q2 year table | medium |
| 5 | Which state lost the most outage hours per 1,000 customers in 2022? | Puerto Rico, 195,891.0 | Q2 state table | medium |
| 6 | Which county lost the most outage hours per 1,000 customers in 2024? | Yancey, NC, 497,603.9 | Q2 county table | medium |
| 7 | Which county lost the most outage hours per 1,000 customers in 2025? | Montmorency, MI, 338,916.8 | Q2 county table | medium |
| 8 | How many large outages had no storm record? | 3,882 | Q4 | medium |
| 9 | What was the peak customers out in the Los Angeles County event of January 2025? | 739,727, flagged unverified | Q1 Los Angeles table | medium |
| 10 | How many large outages did thunderstorm wind cause? | 1,397 | Q4 | medium |
| 11 | What is the median duration of large hurricane outages? | 178.00 hours | Q4 | hard |
| 12 | Which utility with at least 100,000 customers had the highest SAIDI with major event days against its peers in 2025? | Great Lakes Energy Coop, MI, 24.02 times | Q5 worst table | hard |

The scoring rule is fixed before the run.

- **Correct:** Genie's result holds the published value at the published precision, for the right event, place or utility.
- **Partly:** the value is right but the answer drops a condition the published number depends on, like the unverified flag in question 9.
- **Wrong:** a different value or a different event, place or utility.
- **No answer:** Genie asks back, fails or times out.

The score is the number correct out of 12. Partly answers are listed but not counted. Each question runs once, after part B, and I do not tune the space on the benchmark this session. Genie can answer differently on another day, so the results file records the date. A rerun with `uv run python scripts/genie_benchmark.py` writes a new dated file.

**Checks:** Each published answer is taken from `docs/findings.md`, which `check-findings` keeps current. The script compares numbers, never text.

**Free Edition:** Genie use bills to its own free SKU, `GENIE_FREE_USAGE`, and its SQL runs on the warehouse.

**Rating:** build now, third.

## D. Databricks dashboard

**Question:** Is the pipeline healthy right now, and how long do its runs take? Power BI cannot answer that. It reads exported files, not the warehouse, and it cannot see the system tables.

**What I build:** `databricks/dashboards/pipeline_health.lvdash.json` as a `dashboards` resource in `databricks.yml`, with two pages.

| Page | Shows | Checked against |
|---|---|---|
| Data health | The latest gate per layer with checks run and passed. Events and customer-hours per year. Possible frozen feeds, events with empty slots and unverified events per year. The fixed cohort per 1,000 customers per year | Gates 42, 34 and 118 (D-139, D-148). Events per year (D-119). Frozen feeds 74, 82, 95 and 82 (findings note). Empty slot events 6 and 1,085 (D-109). Unverified 6 (D-141). Cohort 4,896.3, 5,210.7, 9,770.1 and 3,880.6 (Q2, Power BI check 02) |
| Pipeline runs | Every job run from `system.lakeflow.job_run_timeline` with its result and length, and the task times of the latest full and incremental run | Run lengths in D-100, D-110, D-111, D-139 and D-148 |

`scripts/check_dashboard.py` runs every query in the dashboard file and compares each value on screen with `docs/databricks/dashboard_checks.csv`. Run lengths may differ by a second or two between the Jobs API and the system table, so that check allows two seconds and says so.

**Rating:** build now if time is left, fourth.

## E. Other ideas

| Idea | Question it answers | Rating | Why |
|---|---|---|---|
| Task times from `system.query.history` per job run | Which layer costs the most? | with D | It fits the Pipeline runs page if the task table holds the task times. Otherwise later |
| DBUs per day from `system.billing.usage` | What does the project cost? | later | No published number to check it against. A runbook query is enough for now |
| Peer median columns in `fct_utility_reliability` | Can the Utilities share chart drop from 1.9 to 2.6 seconds? | later | The mart change alone does nothing until the Power BI measure reads it. That needs a Desktop session, a Save as, the `PBI_ProTooling` fix and `check-pbi`. It belongs in a Power BI session |
| Metric view for hours per 1,000 customers | Can Genie and the dashboard share one definition? | later | Useful once both exist. It adds a new object type to test |
| Higher retention on gold | Can time travel reach further back? | skip | Changes real tables and storage for a need the committed record already covers |
| Grants and sharing | Who can read the marts? | skip | One user in Free Edition, nothing real to show |

## Hygiene scan and product names

The scan stays outside the repo, because its own word list would break the rule it checks. It keeps every rule. Two exact product names get an exception, AI/BI with the slash and in capitals, and Genie. The scan masks those two names before it looks for the banned words, so the two letters on their own still fail anywhere else. In prose I write "Databricks dashboard" and use the product name only where a reader needs it, like the README heading. I never name Databricks' built-in helper that Genie runs on. Genie's SQL is "the SQL Genie wrote", never the banned word for made by a tool.

## What only the UI can do

- Screenshots of the Genie space with one answer, the dashboard pages and the lineage graph in Catalog Explorer need a signed-in browser. I will list the exact clicks in the runbook.
- Publishing the dashboard can run from the CLI with `databricks lakeview publish`. Viewing it needs the browser.

## Decisions to record

D-166 time travel and the captured comparisons, with the fifth T90 row of the plateau rule. D-167 what an incremental load physically rewrites. D-168 comments and tags from the dbt docs. D-169 lineage. D-170 the Genie space. D-171 the benchmark and its score. D-172 the dashboard. D-173 product names in the hygiene scan.
