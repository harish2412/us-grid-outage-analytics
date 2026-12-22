# Time travel captures

These files compare old versions of my Databricks tables with newer ones. I read them on 2026-12-22 between 00:20 and 00:35 UTC, right before the old versions passed the 7-day limit of Delta time travel. Databricks refuses any version committed more than 168 hours ago, so none of these comparisons can be read again. The files are the record.

Every query was read-only. No table changed.

## Files

| File | Table and versions | What changed | Matches |
|---|---|---|---|
| `gold_outage_events_versions.csv` | `gold_outage_events`, 14 versions | Events, 2025 and 2024 customer-hours and the Los Angeles peak in each version I tried. Versions 16 and older were already refused | D-107, D-148 |
| `d107_gold_outage_events_v23_v25.csv` | `gold_outage_events` 23 to 25, events of 2022 to 2024 | The 2025 load changed 67 events of 2024, all ending in 2025 after it. None added, none removed, none in 2022 or 2023. They gained 3,599,897.5 customer-hours, and one more of them spans a dropout | D-107 |
| `d148_gold_outage_events_v38_v41.csv` | `gold_outage_events` 38 to 41 | The plateau rule changed Los Angeles, San Bernardino and Orange, and replaced Tulare 06107-202501100100 with 06107-202501100215. 2025 lost 6,916,972 customer-hours | D-148 |
| `d148_gold_event_restoration_v2_v4.csv` | `gold_event_restoration` 2 to 4 | T90 went from 1.75 to 26.5 hours in Los Angeles, 1.75 to 20.75 in San Bernardino and 1.25 to 0.5 in Orange. Tulare's new event has 4.5. Tulare's earlier event 06107-202501071645 kept its T90 and only its search end moved | D-148 |
| `d148_gold_year_totals_v12_v14.csv` | `gold_year_totals` 12 to 14 | Only the 2025 rows changed. Both county sets lost 6,916,972 customer-hours | D-148 |
| `d141_fct_outage_events_unverified_v34_v36.csv` | `outages_marts.fct_outage_events` 34, 35 and 36 | 2 unverified events under the first rule, 1 right after the plateau rule and 6 under the new rule, each with its reason | D-141 |

The version numbers in each file name are Delta table versions. `gold_outage_events_versions.csv` gives the commit time of each one. All times are UTC.

## How I compared two versions

Each diff joins the two versions on the key and keeps the rows that differ in any column. For the 2025 load the older version has no `empty_hours` column yet, since D-104 added it with 2025, so that comparison leaves the column out of the newer side.

```sql
WITH before AS (
    SELECT * FROM workspace.outages.gold_outage_events VERSION AS OF 23
),
after AS (
    SELECT * EXCEPT (empty_hours) FROM workspace.outages.gold_outage_events VERSION AS OF 25
    WHERE year <= 2024
)
SELECT COALESCE(a.event_id, b.event_id) AS event_id, ...
FROM before AS b
FULL OUTER JOIN after AS a
    ON a.event_id = b.event_id
WHERE NOT (TO_JSON(STRUCT(b.*)) <=> TO_JSON(STRUCT(a.*)))
```

`<=>` is equality that treats two empty values as equal, so a row that exists on only one side also shows up. The other diffs use the same pattern on their own tables and versions.

Column names that end in `_before` and `_after` hold the older and newer value. In the event files `ch` stands for customer-hours.

## Reading versions again

`scripts/time_travel.py` does these reads from the repo (D-166). `diff` runs `sql/databricks/history/compare_versions.sql` on any two versions read within 7 days, and writes one line per changed column. `history` writes `docs/databricks/table_history.csv`, which keeps the rows written, copied and deleted by every load. The runbook has the commands.
