# EAGLE-I Data Profile

I profiled the raw EAGLE-I files for 2022 to 2025 (Figshare v4) plus the metadata files with DuckDB, reading every column as text so nothing was silently converted. I profiled 2025 the same way before loading it. Findings 1 to 5 come from 2022 to 2024, and findings 6 and 7 cover what changed in 2025. The tables below the summary are refreshed by `scripts/profile_eaglei.py`. This summary is mine. Each known data finding is checked against these counts in `docs/decisions.md` (D-015).

## Key findings

### 1. MCC is not a safe denominator, so 2024 total_customers should lead

MCC undercounts customers badly in many counties. Of 3,051 counties that have both an MCC value and a 2024 `total_customers`, 372 differ by more than 2x, and in 357 of them MCC is the smaller value. The worst cases are Buena Vista VA (MCC 1 vs 3,365), Henderson NC (24 vs 69,102) and Waynesboro VA (6 vs 11,820). Against MCC, 145 to 241 counties a year show more customers out than customers, so most of those "impossible" readings come from a bad denominator, not bad outage data. My denominator rule gives each county one value. It is the 2024 `total_customers`, or the larger of that and MCC when they differ by more than 2x, or MCC when there is no 2024 value. Under that rule two outage counties have no denominator at all. They are Chugach AK (02063, 2024 only) and Norton VA (51720, all three years). I later replaced this rule with D-021 in `docs/decisions.md`, which keeps the 2024 value unless a clean reading proves it too small. Under D-021, 40 outage counties fall below 1,000 customers and will be footnoted (D-023).

### 2. Zero readings exist, so a row does not always mean customers are out

Between 3.9% and 5.0% of rows report `customers_out = 0` (1,280,476 in 2022, 1,306,670 in 2023, 1,085,214 in 2024). Most of them continue a run of zeros (793,350 in 2024), and a smaller share (35,554 in 2024) follow a positive reading, which looks like an explicit "restored" marker. A missing row is still ambiguous (zero, or not collected), but an explicit zero is a real zero. Event logic has to treat the two differently.

### 3. Some readings exceed the county's customer count: one real event, one data error

Against the file's own 2024 `total_customers`, 8,441 rows in 68 counties report more customers out than customers. Harris TX during Hurricane Beryl peaks at 1,660,703 out of 1,344,930 (1.23x) on 2024-07-08 19:15 UTC, a real event with an inflated count. Cochise AZ is different. It reads 16 → 718,642 → 347 customers out in three consecutive readings on 2024-07-03 (8.8x its 81,291 customers). That is a one-reading spike, the mirror image of a feed dropout, and capping with `LEAST(customers_out, customers)` alone would still count Cochise as 100% out for 15 minutes.

### 4. Collection gaps are rare but real, and the known dropout is confirmed

3 slots in 2022, 16 in 2023 and 41 in 2024 have no row in any county (at most 0.12% of the year). The longest is a 9-hour gap on 2024-05-24 from 00:15 to 09:15 UTC. The only off-grid timestamp in the three years is 2023-03-22 20:31 (819 rows). It replaces the 20:30 run, so flooring it to 20:30 creates no duplicates. The Harris feed dropout matches the earlier build exactly. Harris has 1,095,633 out at 00:30 UTC on 2024-07-10, 2,323 from 00:45 to 01:45, then 1,050,184 at 02:00.

### 5. The files are structurally clean, but coverage metadata stops in 2022 and Puerto Rico is reported by region

There are no duplicate (fips, timestamp) pairs, no unparseable timestamps or counts, no negative counts, and no nulls except 73 rows of `total_customers` in 2024 (the two no-denominator counties above). FIPS codes keep their leading zeros in the outage files. Only MCC lost them (312 of 3,233 codes). Each FIPS maps to exactly one county and state name. The customers-out column is `customers_out` in 2022 and 2024 but `sum` in 2023. Two limits matter for reporting. `coverage_history.csv` and `DQI.csv` end in 2022, so ORNL publishes no coverage or quality figures for 2023 and 2024. And only 6 to 7 of Puerto Rico's 78 municipios appear in the outage data. At first this looked like thin coverage, but a closer check (D-029) shows these rows are LUMA's operating regions filed under the namesake municipio. Their 2024 `total_customers` sum to 1,485,249, against an MCC island total of 1,485,262. Puerto Rico is fully covered, but only at region level, so it cannot be mapped or ranked by municipio.

### 6. 2025 has empty values, new codes and a few duplicate readings

The 2025 file drops `total_customers` and has 1,972,650 rows (6.5%) with an empty `customers_out`, in 3,027 counties. Earlier years had none. No slot is empty everywhere, so these are not collection gaps. Most come in runs, and 2,724 runs last more than a day. Silver keeps them apart from the readings (D-103), and gold keeps runs of up to 24 hours inside events (D-104). Puerto Rico's island-wide blackout shows why. All six regions go empty for 15 hours from 2025-04-17 00:00 UTC, right after 1,157,939 customers were out. Without the skip each region would split into two events. With it, each region is one event of 40.5 to 77.75 hours, and the six hold 16,701,432 customer-hours. OE-417 has no Puerto Rico incident on the day the blackout started. Connecticut switches from 8 counties to 9 planning regions on 2025-05-29 at 17:00 UTC, and both report until 18:30 (D-105). Six other counties appear for the first time and Bristol VA drops out. Los Angeles has 121 off-grid readings in September, and each one lands in a slot that already has an on-grid reading (D-103).

### 7. Southern California's January 2025 readings look high

The largest 2025 reading is Los Angeles at 1,717,886 customers out on 2025-01-08 21:00 UTC, during the wind and fire days. That is 45% of its 3,799,750 customers. The event it belongs to is 2025's largest, with 23,252,040 customer-hours over 432 hours. San Bernardino reads up to 1,383,556 against 845,358 customers in the same days, so 5 of its readings are flagged as overcounts and capped. Los Angeles stays under its count, so no rule touches it. I keep both as published, but the findings should footnote them until they are checked against utility reports. Later the plateau rule of D-148 skipped this Los Angeles reading and the six after it, and San Bernardino's five readings of 1,383,556, which now count as plateau readings and not overcounts. The event figures here are from before that rule.

<!-- profile:start -->
## Profile tables

Last refreshed 2026-12-15 01:57 UTC by `uv run python scripts/profile_eaglei.py --years 2022 2023 2024 2025` (DuckDB 2.0.1, memory_limit 8GB, threads 8). Raw files are read as text and never modified. Timestamps are shown as stored (UTC).

## 2022: eaglei_outages_2022.csv

### Columns

| column | type DuckDB would guess |
|---|---|
| fips_code | VARCHAR |
| county | VARCHAR |
| state | VARCHAR |
| customers_out | BIGINT |
| run_start_time | TIMESTAMP |


The customers-out column is `customers_out`. The file does not start with a UTF-8 BOM.

### Overview

| metric | value |
|---|---|
| rows | 25,796,465 |
| distinct FIPS (raw text) | 3,057 |
| distinct FIPS (5-digit) | 3,057 |
| distinct state values | 53 |
| min timestamp | 2022-01-01 00:00:00 |
| max timestamp | 2022-12-31 23:45:00 |
| distinct timestamps | 35,037 |
| timestamps that fail to parse | 0 |
| timestamps outside 2022 | 0 |
| customers out that fail to parse | 0 |
| rows with customers out = 0 | 1,280,476 |
|   zero right after a positive reading (15 min earlier) | 51,123 |
|   zero right after another zero (15 min earlier) | 926,471 |
|   zero with no reading 15 min earlier | 302,882 |
| rows with customers out < 0 | 0 |
| max customers out | 456,573 |
| non-numeric FIPS | 0 |
| FIPS shorter than 5 digits (leading zeros lost) | 0 |
| Puerto Rico counties (72xxx) | 7 |
| US Virgin Islands districts (78xxx) | 3 |


Null counts (raw text)

| column | nulls |
|---|---|
| fips_code | 0 |
| county | 0 |
| state | 0 |
| customers_out | 0 |
| run_start_time | 0 |


FIPS with more than one county or state name

_none_

### Largest customers-out readings

| fips | county | state | timestamp (UTC) | customers out |
|---|---|---|---|---|
| 12071 | Lee | Florida | 2022-09-29 00:00:00 | 456,573 |
| 12071 | Lee | Florida | 2022-09-28 23:45:00 | 456,323 |
| 12071 | Lee | Florida | 2022-09-28 23:30:00 | 454,611 |
| 12071 | Lee | Florida | 2022-09-28 23:15:00 | 454,291 |
| 12071 | Lee | Florida | 2022-09-28 23:00:00 | 454,176 |
| 12071 | Lee | Florida | 2022-09-28 22:45:00 | 447,196 |
| 12071 | Lee | Florida | 2022-09-28 22:30:00 | 447,087 |
| 12071 | Lee | Florida | 2022-09-28 22:15:00 | 446,941 |
| 12071 | Lee | Florida | 2022-09-29 03:45:00 | 444,483 |
| 12071 | Lee | Florida | 2022-09-29 03:30:00 | 444,447 |

### Duplicate (fips, timestamp) pairs

| metric | value |
|---|---|
| pairs with more than one row | 0 |
| extra rows beyond the first | 0 |
| pairs with conflicting customers out | 0 |

### Empty customers-out values

No row has an empty customers-out value.

### Off-grid timestamps

| metric | value |
|---|---|
| distinct timestamps not on a 15-minute mark | 0 |
| rows at those timestamps | 0 |
| rows that would collide with an existing on-grid row after flooring | 0 |

_none_

### Timestamps missing nationwide

| metric | value |
|---|---|
| expected 15-minute slots in 2022 | 35,040 |
| slots with no row in any county | 3 |
| share of slots missing (%) | 0.009 |
| separate gaps | 2 |
| gaps of a single slot | 1 |
| longest gap (15-minute slots) | 2 |


Longest gaps (top 10)

| gap start (UTC) | gap end (UTC) | slots | hours |
|---|---|---|---|
| 2022-10-19 00:15:00 | 2022-10-19 00:45:00 | 2 | 0.50 |
| 2022-10-18 23:15:00 | 2022-10-18 23:30:00 | 1 | 0.25 |

### Customers out greater than total customers


Against MCC modeled customers

| metric | value |
|---|---|
| rows | 18,933 |
| counties | 145 |

Counties with the highest ratio (worst reading each, top 10)

| fips | county | state | timestamp | customers out | MCC | ratio |
|---|---|---|---|---|---|---|
| 51820 | Waynesboro | Virginia | 2022-04-26 18:45:00 | 4,823 | 6 | 803.83 |
| 37089 | Henderson | North Carolina | 2022-12-24 12:30:00 | 11,430 | 24 | 476.25 |
| 51530 | Buena Vista | Virginia | 2022-05-27 05:30:00 | 403 | 1 | 403.00 |
| 51678 | Lexington | Virginia | 2022-03-23 22:00:00 | 871 | 16 | 54.44 |
| 48243 | Jeff Davis | Texas | 2022-05-23 22:30:00 | 2,267 | 44 | 51.52 |
| 37001 | Alamance | North Carolina | 2022-06-18 00:15:00 | 19,191 | 925 | 20.75 |
| 48377 | Presidio | Texas | 2022-07-21 23:30:00 | 2,436 | 131 | 18.60 |
| 37141 | Pender | North Carolina | 2022-12-24 20:30:00 | 245,938 | 14,750 | 16.67 |
| 04023 | Santa Cruz | Arizona | 2022-02-21 07:00:00 | 18,825 | 1,340 | 14.05 |
| 37077 | Granville | North Carolina | 2022-04-26 21:30:00 | 82,528 | 6,395 | 12.91 |


## 2023: eaglei_outages_2023.csv

### Columns

| column | type DuckDB would guess |
|---|---|
| fips_code | VARCHAR |
| county | VARCHAR |
| state | VARCHAR |
| sum | BIGINT |
| run_start_time | TIMESTAMP |


The customers-out column is `sum`. The file does not start with a UTF-8 BOM.

### Overview

| metric | value |
|---|---|
| rows | 26,101,051 |
| distinct FIPS (raw text) | 3,058 |
| distinct FIPS (5-digit) | 3,058 |
| distinct state values | 53 |
| min timestamp | 2023-01-01 00:00:00 |
| max timestamp | 2023-12-31 23:45:00 |
| distinct timestamps | 35,024 |
| timestamps that fail to parse | 0 |
| timestamps outside 2023 | 0 |
| customers out that fail to parse | 0 |
| rows with customers out = 0 | 1,306,670 |
|   zero right after a positive reading (15 min earlier) | 42,927 |
|   zero right after another zero (15 min earlier) | 885,455 |
|   zero with no reading 15 min earlier | 378,288 |
| rows with customers out < 0 | 0 |
| max customers out | 348,829 |
| non-numeric FIPS | 0 |
| FIPS shorter than 5 digits (leading zeros lost) | 0 |
| Puerto Rico counties (72xxx) | 6 |
| US Virgin Islands districts (78xxx) | 3 |


Null counts (raw text)

| column | nulls |
|---|---|
| fips_code | 0 |
| county | 0 |
| state | 0 |
| sum | 0 |
| run_start_time | 0 |


FIPS with more than one county or state name

_none_

### Largest customers-out readings

| fips | county | state | timestamp (UTC) | customers out |
|---|---|---|---|---|
| 06067 | Sacramento | California | 2023-01-08 11:00:00 | 348,829 |
| 06067 | Sacramento | California | 2023-01-08 10:00:00 | 347,618 |
| 06067 | Sacramento | California | 2023-01-08 09:45:00 | 347,315 |
| 06067 | Sacramento | California | 2023-01-08 09:30:00 | 346,955 |
| 06067 | Sacramento | California | 2023-01-08 10:45:00 | 346,850 |
| 06067 | Sacramento | California | 2023-01-08 10:30:00 | 346,766 |
| 06067 | Sacramento | California | 2023-01-08 08:45:00 | 346,761 |
| 06067 | Sacramento | California | 2023-01-08 09:15:00 | 346,662 |
| 06067 | Sacramento | California | 2023-01-08 10:15:00 | 346,617 |
| 06067 | Sacramento | California | 2023-01-08 09:00:00 | 346,412 |

### Duplicate (fips, timestamp) pairs

| metric | value |
|---|---|
| pairs with more than one row | 0 |
| extra rows beyond the first | 0 |
| pairs with conflicting customers out | 0 |

### Empty customers-out values

No row has an empty customers-out value.

### Off-grid timestamps

| metric | value |
|---|---|
| distinct timestamps not on a 15-minute mark | 1 |
| rows at those timestamps | 819 |
| rows that would collide with an existing on-grid row after flooring | 0 |

| timestamp | rows |
|---|---|
| 2023-03-22 20:31:00 | 819 |

### Timestamps missing nationwide

| metric | value |
|---|---|
| expected 15-minute slots in 2023 | 35,040 |
| slots with no row in any county | 16 |
| share of slots missing (%) | 0.046 |
| separate gaps | 11 |
| gaps of a single slot | 10 |
| longest gap (15-minute slots) | 6 |


Longest gaps (top 10)

| gap start (UTC) | gap end (UTC) | slots | hours |
|---|---|---|---|
| 2023-06-11 12:15:00 | 2023-06-11 13:45:00 | 6 | 1.50 |
| 2023-01-08 15:15:00 | 2023-01-08 15:30:00 | 1 | 0.25 |
| 2023-01-25 23:15:00 | 2023-01-25 23:30:00 | 1 | 0.25 |
| 2023-03-13 22:00:00 | 2023-03-13 22:15:00 | 1 | 0.25 |
| 2023-04-20 00:00:00 | 2023-04-20 00:15:00 | 1 | 0.25 |
| 2023-06-07 18:30:00 | 2023-06-07 18:45:00 | 1 | 0.25 |
| 2023-06-15 19:00:00 | 2023-06-15 19:15:00 | 1 | 0.25 |
| 2023-07-25 14:15:00 | 2023-07-25 14:30:00 | 1 | 0.25 |
| 2023-08-08 10:15:00 | 2023-08-08 10:30:00 | 1 | 0.25 |
| 2023-08-14 18:15:00 | 2023-08-14 18:30:00 | 1 | 0.25 |

### Customers out greater than total customers


Against MCC modeled customers

| metric | value |
|---|---|
| rows | 12,240 |
| counties | 180 |

Counties with the highest ratio (worst reading each, top 10)

| fips | county | state | timestamp | customers out | MCC | ratio |
|---|---|---|---|---|---|---|
| 51530 | Buena Vista | Virginia | 2023-07-14 16:45:00 | 572 | 1 | 572.00 |
| 37089 | Henderson | North Carolina | 2023-07-18 22:45:00 | 9,024 | 24 | 376.00 |
| 51820 | Waynesboro | Virginia | 2023-06-27 01:00:00 | 1,346 | 6 | 224.33 |
| 51678 | Lexington | Virginia | 2023-07-18 14:15:00 | 1,473 | 16 | 92.06 |
| 48243 | Jeff Davis | Texas | 2023-03-22 14:15:00 | 1,001 | 44 | 22.75 |
| 48377 | Presidio | Texas | 2023-03-02 22:00:00 | 2,618 | 131 | 19.98 |
| 04023 | Santa Cruz | Arizona | 2023-02-01 18:30:00 | 19,353 | 1,340 | 14.44 |
| 16023 | Butte | Idaho | 2023-07-19 07:15:00 | 1,043 | 81 | 12.88 |
| 37063 | Durham | North Carolina | 2023-08-16 00:30:00 | 67,952 | 6,008 | 11.31 |
| 48443 | Terrell | Texas | 2023-06-26 01:45:00 | 626 | 70 | 8.94 |


## 2024: eaglei_outages_2024.csv

### Columns

| column | type DuckDB would guess |
|---|---|
| fips_code | VARCHAR |
| county | VARCHAR |
| state | VARCHAR |
| customers_out | BIGINT |
| run_start_time | TIMESTAMP |
| total_customers | BIGINT |


The customers-out column is `customers_out`. The file does not start with a UTF-8 BOM.

### Overview

| metric | value |
|---|---|
| rows | 27,701,334 |
| distinct FIPS (raw text) | 3,061 |
| distinct FIPS (5-digit) | 3,061 |
| distinct state values | 53 |
| min timestamp | 2024-01-01 00:00:00 |
| max timestamp | 2024-12-31 23:45:00 |
| distinct timestamps | 35,095 |
| timestamps that fail to parse | 0 |
| timestamps outside 2024 | 0 |
| customers out that fail to parse | 0 |
| rows with customers out = 0 | 1,085,214 |
|   zero right after a positive reading (15 min earlier) | 35,554 |
|   zero right after another zero (15 min earlier) | 793,350 |
|   zero with no reading 15 min earlier | 256,310 |
| rows with customers out < 0 | 0 |
| max customers out | 1,660,703 |
| non-numeric FIPS | 0 |
| FIPS shorter than 5 digits (leading zeros lost) | 0 |
| Puerto Rico counties (72xxx) | 6 |
| US Virgin Islands districts (78xxx) | 3 |


Null counts (raw text)

| column | nulls |
|---|---|
| fips_code | 0 |
| county | 0 |
| state | 0 |
| customers_out | 0 |
| run_start_time | 0 |
| total_customers | 73 |


FIPS with more than one county or state name

_none_

### Largest customers-out readings

| fips | county | state | timestamp (UTC) | customers out |
|---|---|---|---|---|
| 48201 | Harris | Texas | 2024-07-08 19:15:00 | 1,660,703 |
| 48201 | Harris | Texas | 2024-07-08 19:30:00 | 1,660,703 |
| 48201 | Harris | Texas | 2024-07-08 19:45:00 | 1,660,701 |
| 48201 | Harris | Texas | 2024-07-08 20:45:00 | 1,652,421 |
| 48201 | Harris | Texas | 2024-07-08 20:30:00 | 1,652,419 |
| 48201 | Harris | Texas | 2024-07-08 20:00:00 | 1,652,417 |
| 48201 | Harris | Texas | 2024-07-08 20:15:00 | 1,652,417 |
| 48201 | Harris | Texas | 2024-07-08 21:30:00 | 1,617,708 |
| 48201 | Harris | Texas | 2024-07-08 21:00:00 | 1,617,707 |
| 48201 | Harris | Texas | 2024-07-08 21:15:00 | 1,617,707 |

### Duplicate (fips, timestamp) pairs

| metric | value |
|---|---|
| pairs with more than one row | 0 |
| extra rows beyond the first | 0 |
| pairs with conflicting customers out | 0 |

### Empty customers-out values

No row has an empty customers-out value.

### Off-grid timestamps

| metric | value |
|---|---|
| distinct timestamps not on a 15-minute mark | 0 |
| rows at those timestamps | 0 |
| rows that would collide with an existing on-grid row after flooring | 0 |

_none_

### Timestamps missing nationwide

| metric | value |
|---|---|
| expected 15-minute slots in 2024 | 35,136 |
| slots with no row in any county | 41 |
| share of slots missing (%) | 0.117 |
| separate gaps | 5 |
| gaps of a single slot | 3 |
| longest gap (15-minute slots) | 36 |


Longest gaps (top 10)

| gap start (UTC) | gap end (UTC) | slots | hours |
|---|---|---|---|
| 2024-05-24 00:15:00 | 2024-05-24 09:15:00 | 36 | 9.00 |
| 2024-05-23 01:30:00 | 2024-05-23 02:00:00 | 2 | 0.50 |
| 2024-04-24 18:00:00 | 2024-04-24 18:15:00 | 1 | 0.25 |
| 2024-10-17 18:30:00 | 2024-10-17 18:45:00 | 1 | 0.25 |
| 2024-12-19 20:00:00 | 2024-12-19 20:15:00 | 1 | 0.25 |

### Customers out greater than total customers

Against the file's own `total_customers`

| metric | value |
|---|---|
| rows | 8,441 |
| counties | 68 |
| counties whose total_customers changes during the year | 0 |

Largest excess (top 10)

| fips | county | state | timestamp | customers out | total customers | ratio |
|---|---|---|---|---|---|---|
| 04003 | Cochise | Arizona | 2024-07-03 22:30:00 | 718,642 | 81,291 | 8.84 |
| 48201 | Harris | Texas | 2024-07-08 19:15:00 | 1,660,703 | 1,344,930 | 1.23 |
| 48201 | Harris | Texas | 2024-07-08 19:30:00 | 1,660,703 | 1,344,930 | 1.23 |
| 48201 | Harris | Texas | 2024-07-08 19:45:00 | 1,660,701 | 1,344,930 | 1.23 |
| 48201 | Harris | Texas | 2024-07-08 20:45:00 | 1,652,421 | 1,344,930 | 1.23 |
| 48201 | Harris | Texas | 2024-07-08 20:30:00 | 1,652,419 | 1,344,930 | 1.23 |
| 48201 | Harris | Texas | 2024-07-08 20:00:00 | 1,652,417 | 1,344,930 | 1.23 |
| 48201 | Harris | Texas | 2024-07-08 20:15:00 | 1,652,417 | 1,344,930 | 1.23 |
| 48201 | Harris | Texas | 2024-07-08 21:30:00 | 1,617,708 | 1,344,930 | 1.20 |
| 48201 | Harris | Texas | 2024-07-08 21:00:00 | 1,617,707 | 1,344,930 | 1.20 |


Against MCC modeled customers

| metric | value |
|---|---|
| rows | 42,798 |
| counties | 241 |

Counties with the highest ratio (worst reading each, top 10)

| fips | county | state | timestamp | customers out | MCC | ratio |
|---|---|---|---|---|---|---|
| 37089 | Henderson | North Carolina | 2024-09-28 11:45:00 | 131,460 | 24 | 5,477.50 |
| 51820 | Waynesboro | Virginia | 2024-09-27 21:00:00 | 8,777 | 6 | 1,462.83 |
| 51530 | Buena Vista | Virginia | 2024-09-27 19:15:00 | 607 | 1 | 607.00 |
| 48243 | Jeff Davis | Texas | 2024-01-08 20:30:00 | 2,358 | 44 | 53.59 |
| 51678 | Lexington | Virginia | 2024-04-21 23:45:00 | 817 | 16 | 51.06 |
| 37001 | Alamance | North Carolina | 2024-03-20 00:00:00 | 26,704 | 925 | 28.87 |
| 31165 | Sioux | Nebraska | 2024-05-16 21:45:00 | 2,936 | 143 | 20.53 |
| 48377 | Presidio | Texas | 2024-05-28 22:15:00 | 2,460 | 131 | 18.78 |
| 48015 | Austin | Texas | 2024-05-17 01:15:00 | 126,963 | 9,780 | 12.98 |
| 48043 | Brewster | Texas | 2024-08-22 22:30:00 | 2,467 | 222 | 11.11 |

### Feed dropout check: FIPS 48201, 2024-07-10 00:00:00 to 2024-07-10 03:00:00 UTC

| timestamp (UTC) | customers out |
|---|---|
| 2024-07-10 00:00:00 | 1,100,627 |
| 2024-07-10 00:15:00 | 1,100,627 |
| 2024-07-10 00:30:00 | 1,095,633 |
| 2024-07-10 00:45:00 | 2,323 |
| 2024-07-10 01:00:00 | 2,322 |
| 2024-07-10 01:15:00 | 2,322 |
| 2024-07-10 01:30:00 | 2,322 |
| 2024-07-10 01:45:00 | 2,339 |
| 2024-07-10 02:00:00 | 1,050,184 |
| 2024-07-10 02:15:00 | 1,050,184 |
| 2024-07-10 02:30:00 | 1,041,416 |
| 2024-07-10 02:45:00 | 1,041,416 |


## 2025: eaglei_outages_2025.csv

### Columns

| column | type DuckDB would guess |
|---|---|
| fips_code | VARCHAR |
| county | VARCHAR |
| state | VARCHAR |
| customers_out | BIGINT |
| run_start_time | TIMESTAMP |


The customers-out column is `customers_out`. The file does not start with a UTF-8 BOM.

### Overview

| metric | value |
|---|---|
| rows | 30,482,141 |
| distinct FIPS (raw text) | 3,076 |
| distinct FIPS (5-digit) | 3,076 |
| distinct state values | 53 |
| min timestamp | 2025-01-01 00:00:00 |
| max timestamp | 2025-12-31 23:45:00 |
| distinct timestamps | 35,149 |
| timestamps that fail to parse | 0 |
| timestamps outside 2025 | 0 |
| customers out that fail to parse | 0 |
| rows with customers out = 0 | 1,139,675 |
|   zero right after a positive reading (15 min earlier) | 32,020 |
|   zero right after another zero (15 min earlier) | 1,107,377 |
|   zero with no reading 15 min earlier | 211 |
| rows with customers out < 0 | 0 |
| max customers out | 1,717,886 |
| non-numeric FIPS | 0 |
| FIPS shorter than 5 digits (leading zeros lost) | 0 |
| Puerto Rico counties (72xxx) | 6 |
| US Virgin Islands districts (78xxx) | 3 |


Null counts (raw text)

| column | nulls |
|---|---|
| fips_code | 0 |
| county | 0 |
| state | 0 |
| customers_out | 1,972,650 |
| run_start_time | 0 |


FIPS with more than one county or state name

_none_

### Largest customers-out readings

| fips | county | state | timestamp (UTC) | customers out |
|---|---|---|---|---|
| 06037 | Los Angeles | California | 2025-01-08 21:00:00 | 1,717,886 |
| 06037 | Los Angeles | California | 2025-01-08 22:30:00 | 1,717,445 |
| 06037 | Los Angeles | California | 2025-01-08 22:00:00 | 1,715,196 |
| 06037 | Los Angeles | California | 2025-01-08 21:45:00 | 1,714,897 |
| 06037 | Los Angeles | California | 2025-01-08 21:30:00 | 1,714,492 |
| 06037 | Los Angeles | California | 2025-01-08 22:15:00 | 1,714,346 |
| 06037 | Los Angeles | California | 2025-01-08 21:15:00 | 1,713,949 |
| 06037 | Los Angeles | California | 2025-01-10 01:00:00 | 1,454,429 |
| 06037 | Los Angeles | California | 2025-01-10 01:45:00 | 1,451,254 |
| 06037 | Los Angeles | California | 2025-01-10 02:00:00 | 1,449,949 |

### Duplicate (fips, timestamp) pairs

| metric | value |
|---|---|
| pairs with more than one row | 0 |
| extra rows beyond the first | 0 |
| pairs with conflicting customers out | 0 |

### Empty customers-out values

| metric | value |
|---|---|
| rows with an empty value | 1,972,650 |
| counties with at least one | 3,027 |
| timestamps with at least one | 34,078 |
| timestamps where every row is empty | 0 |


Runs of consecutive empty slots per county

| run length | runs | slots |
|---|---|---|
| 1 slot | 174,689 | 174,689 |
| 2 to 4 slots (up to 1 h) | 65,693 | 170,017 |
| 5 to 96 slots (up to 24 h) | 51,604 | 917,715 |
| over 96 slots | 2,724 | 710,229 |


Timestamps with the largest share of empty rows (top 10)

| timestamp (UTC) | empty rows | rows |
|---|---|---|
| 2025-08-01 19:15:00 | 2,138 | 2,641 |
| 2025-10-16 08:15:00 | 848 | 1,265 |
| 2025-11-13 09:15:00 | 726 | 1,116 |
| 2025-01-28 10:45:00 | 586 | 902 |
| 2025-02-26 01:45:00 | 952 | 1,470 |
| 2025-01-28 11:00:00 | 586 | 905 |
| 2025-01-13 11:00:00 | 609 | 948 |
| 2025-02-27 09:30:00 | 584 | 956 |
| 2025-01-02 09:30:00 | 627 | 1,030 |
| 2025-12-11 09:15:00 | 634 | 1,049 |

### Off-grid timestamps

| metric | value |
|---|---|
| distinct timestamps not on a 15-minute mark | 121 |
| rows at those timestamps | 121 |
| rows that would collide with an existing on-grid row after flooring | 121 |

| timestamp | rows |
|---|---|
| 2025-09-06 21:00:44 | 1 |
| 2025-09-06 21:15:40 | 1 |
| 2025-09-06 21:30:40 | 1 |
| 2025-09-06 21:45:48 | 1 |
| 2025-09-06 22:00:41 | 1 |
| 2025-09-06 22:15:40 | 1 |
| 2025-09-06 22:30:43 | 1 |
| 2025-09-06 22:45:45 | 1 |
| 2025-09-06 23:00:42 | 1 |
| 2025-09-06 23:15:41 | 1 |

### Timestamps missing nationwide

| metric | value |
|---|---|
| expected 15-minute slots in 2025 | 35,040 |
| slots with no row in any county | 12 |
| share of slots missing (%) | 0.034 |
| separate gaps | 1 |
| gaps of a single slot | 0 |
| longest gap (15-minute slots) | 12 |


Longest gaps (top 10)

| gap start (UTC) | gap end (UTC) | slots | hours |
|---|---|---|---|
| 2025-03-20 20:30:00 | 2025-03-20 23:30:00 | 12 | 3.00 |

### Customers out greater than total customers


Against MCC modeled customers

| metric | value |
|---|---|
| rows | 17,509 |
| counties | 197 |

Counties with the highest ratio (worst reading each, top 10)

| fips | county | state | timestamp | customers out | MCC | ratio |
|---|---|---|---|---|---|---|
| 51530 | Buena Vista | Virginia | 2025-11-14 10:00:00 | 719 | 1 | 719.00 |
| 51820 | Waynesboro | Virginia | 2025-05-12 19:15:00 | 3,006 | 6 | 501.00 |
| 37089 | Henderson | North Carolina | 2025-05-17 23:00:00 | 10,372 | 24 | 432.17 |
| 51678 | Lexington | Virginia | 2025-07-18 20:30:00 | 1,068 | 16 | 66.75 |
| 48377 | Presidio | Texas | 2025-03-04 17:15:00 | 3,599 | 131 | 27.47 |
| 48243 | Jeff Davis | Texas | 2025-05-05 04:00:00 | 827 | 44 | 18.80 |
| 37001 | Alamance | North Carolina | 2025-07-07 15:15:00 | 12,360 | 925 | 13.36 |
| 56043 | Washakie | Wyoming | 2025-04-19 14:30:00 | 2,607 | 265 | 9.84 |
| 31165 | Sioux | Nebraska | 2025-05-19 00:15:00 | 1,274 | 143 | 8.91 |
| 48443 | Terrell | Texas | 2025-04-24 11:00:00 | 617 | 70 | 8.81 |


## FIPS codes that appear or disappear between years

A code is new when no earlier profiled year has it, and gone when the year before had it but this year does not. First and last timestamps are within the year the row is listed under for new codes, and within the year before for gone codes.

| year | change | fips | county | state | first timestamp | last timestamp | rows |
|---|---|---|---|---|---|---|---|
| 2023 | new | 28117 | Prentiss | Mississippi | 2023-11-13 14:45:00 | 2023-11-29 16:30:00 | 498 |
| 2023 | new | 30033 | Garfield | Montana | 2023-08-25 17:00:00 | 2023-11-29 19:30:00 | 14 |
| 2023 | gone | 72031 | Carolina | Puerto Rico | 2022-01-01 04:00:00 | 2022-12-31 22:00:00 | 32,621 |
| 2024 | new | 02063 | Chugach | Alaska | 2024-09-26 09:00:00 | 2024-12-27 18:30:00 | 66 |
| 2024 | new | 28081 | Lee | Mississippi | 2024-01-23 19:15:00 | 2024-12-31 23:45:00 | 25,063 |
| 2024 | new | 28141 | Tishomingo | Mississippi | 2024-02-15 17:00:00 | 2024-12-31 20:30:00 | 391 |
| 2024 | new | 53047 | Okanogan | Washington | 2024-05-06 14:00:00 | 2024-11-13 13:30:00 | 6 |
| 2024 | gone | 02261 | Valdez-Cordova | Alaska | 2023-02-16 20:30:00 | 2023-12-13 23:00:00 | 137 |
| 2025 | new | 09110 | Capitol | Connecticut | 2025-05-29 17:00:00 | 2025-12-31 23:45:00 | 16,943 |
| 2025 | new | 09120 | Greater Bridgeport | Connecticut | 2025-05-29 17:00:00 | 2025-12-31 19:30:00 | 7,310 |
| 2025 | new | 09130 | Lower Connecticut River Valley | Connecticut | 2025-05-29 19:45:00 | 2025-12-31 22:45:00 | 10,034 |
| 2025 | new | 09140 | Naugatuck Valley | Connecticut | 2025-05-29 17:00:00 | 2025-12-31 23:45:00 | 12,955 |
| 2025 | new | 09150 | Northeastern Connecticut | Connecticut | 2025-05-29 17:00:00 | 2025-12-31 23:45:00 | 9,093 |
| 2025 | new | 09160 | Northwest Hills | Connecticut | 2025-05-29 17:00:00 | 2025-12-31 19:30:00 | 11,418 |
| 2025 | new | 09170 | South Central Connecticut | Connecticut | 2025-05-29 17:00:00 | 2025-12-31 19:15:00 | 10,863 |
| 2025 | new | 09180 | Southeastern Connecticut | Connecticut | 2025-05-29 17:00:00 | 2025-12-31 22:45:00 | 10,525 |
| 2025 | new | 09190 | Western Connecticut | Connecticut | 2025-05-29 17:00:00 | 2025-12-31 23:45:00 | 17,100 |
| 2025 | new | 20025 | Clark | Kansas | 2025-03-14 21:30:00 | 2025-12-19 02:00:00 | 140 |
| 2025 | new | 20057 | Ford | Kansas | 2025-03-03 20:15:00 | 2025-12-31 23:45:00 | 24,445 |
| 2025 | new | 20097 | Kiowa | Kansas | 2025-03-14 21:30:00 | 2025-12-26 20:45:00 | 5,001 |
| 2025 | new | 20119 | Meade | Kansas | 2025-03-14 21:30:00 | 2025-12-19 02:00:00 | 159 |
| 2025 | new | 47091 | Johnson | Tennessee | 2025-07-10 17:45:00 | 2025-12-20 01:15:00 | 12,805 |
| 2025 | new | 48403 | Sabine | Texas | 2025-03-11 19:00:00 | 2025-12-31 21:15:00 | 5,123 |
| 2025 | new | 53039 | Klickitat | Washington | 2025-04-25 21:45:00 | 2025-11-28 03:30:00 | 732 |
| 2025 | gone | 51520 | Bristol | Virginia | 2024-10-08 13:45:00 | 2024-10-17 12:45:00 | 841 |


## MCC.csv (modeled customers per county)

| metric | value |
|---|---|
| header | County_FIPS, Customers |
| starts with UTF-8 BOM | true |
| rows (excluding header) | 3,234 |
| non-numeric FIPS rows | 1 |
| Grand Total value | 154,451,840 |
| sum of county rows | 154,451,840 |
| Grand Total equals sum of counties | true |
| county rows | 3,233 |
| FIPS shorter than 5 digits (leading zeros lost) | 312 |
| duplicate FIPS after padding | 0 |
| counties with fewer than 1,000 customers | 125 |
| counties with 0 customers | 0 |
| Puerto Rico counties (72xxx) | 78 |
| US Virgin Islands districts (78xxx) | 3 |


Non-numeric FIPS rows

| fips | customers |
|---|---|
| Grand Total | 154451840 |


FIPS length before padding

| length | rows |
|---|---|
| 4 | 312 |
| 5 | 2,921 |


FIPS coverage between MCC and the outage files

| year | FIPS in outages but not MCC | FIPS in MCC but not outages |
|---|---|---|
| 2022 | 9 | 185 |
| 2023 | 9 | 184 |
| 2024 | 10 | 182 |
| 2025 | 19 | 176 |


MCC compared with 2024 total_customers (largest value per county)

| metric | value |
|---|---|
| counties in both | 3,051 |
| MCC only (no 2024 value) | 182 |
| 2024 only (no MCC value) | 8 |
| differ by more than 2x | 372 |
|   of which 2024 value is larger (MCC undercounts) | 357 |
|   of which MCC is larger | 15 |
| median ratio (larger / smaller) | 1.20 |
| no usable denominator under the denominator rule | 11 |
| denominator below 1,000 under the rule | 71 |


Outage counties with no denominator (has_denominator = false under the rule)

| fips | outage years |
|---|---|
| 02063 | 2024, 2025 |
| 09110 | 2025 |
| 09120 | 2025 |
| 09130 | 2025 |
| 09140 | 2025 |
| 09150 | 2025 |
| 09160 | 2025 |
| 09170 | 2025 |
| 09180 | 2025 |
| 09190 | 2025 |
| 51720 | 2022, 2023, 2024, 2025 |


Largest differences (top 10)

| fips | MCC | 2024 total_customers | ratio |
|---|---|---|---|
| 51530 | 1 | 3,365 | 3,365.00 |
| 37089 | 24 | 69,102 | 2,879.30 |
| 51820 | 6 | 11,820 | 1,970.00 |
| 51678 | 16 | 2,991 | 186.90 |
| 37001 | 925 | 90,017 | 97.30 |
| 37129 | 2,544 | 148,021 | 58.20 |
| 48243 | 44 | 1,835 | 41.70 |
| 37063 | 6,008 | 174,306 | 29.00 |
| 37181 | 863 | 23,635 | 27.40 |
| 48019 | 1,495 | 33,685 | 22.50 |


Case check, FIPS 37089

| fips | MCC | 2024 total_customers (max) | distinct 2024 values |
|---|---|---|---|
| 37089 | 24 | 69,102 | 1 |


## coverage_history.csv and DQI.csv

| file | rows | first year | last year | distinct groups |
|---|---|---|---|---|
| coverage_history.csv (by state) | 280 | 2018 | 2022 | 56 |
| DQI.csv (by FEMA region) | 50 | 2018 | 2022 | 10 |

<!-- profile:end -->
