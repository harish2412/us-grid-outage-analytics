# Storm, Zone, Reliability and Disturbance Sources: Data Profile

I profiled the four sources that sit next to EAGLE-I for 2022 to 2025 with DuckDB. I added 2025 before loading it. They are NOAA Storm Events details, the NWS zone-county correlation files, EIA Form 861 and the DOE-417 (OE-417) annual summaries. Every file was read as text first, so nothing was converted behind my back. The tables below the summary are refreshed by `scripts/profile_sources.py`. This summary is mine. The download and profile choices are in `docs/decisions.md` (D-051 to D-057, and D-102 for 2025).

## Key findings

### 1. EAGLE-I 2024 customer counts run high against EIA in several states

EIA-861 gives the official customer count of every utility, so it is a good referee for my denominators. Summed by state, the 2024 EAGLE-I `total_customers` is 1.078 times the EIA count nationally. It is within 10% of EIA in 40 states, more than 10% higher in 10 and more than 10% lower in 3 (Alaska 0.75, Nebraska 0.86 and DC 0.89). The worst cases are Massachusetts at 2.08 times EIA, South Carolina at 1.93 and Hawaii at 1.38. MCC is within 10% of EIA in 49 states and holds 0.942 times the EIA count, but it has its own big misses, like North Carolina at 0.31. At county level all 14 Massachusetts counties have an EAGLE-I count above 1.5 times MCC. Suffolk MA has 1,666,496 against an MCC of 947,211. Nationally 749 of 3,051 counties are above 1.5 times MCC. My first denominator rule (D-021) started from the 2024 value, so outages per 1,000 customers came out too low in these states. D-058 now uses EIA as a referee. The first version of this profile left EIA's Adjustment rows out of the EIA counts by mistake, which made EAGLE-I look a little worse than it is (D-059).

### 2. NOAA times are local standard time, and the conversion to UTC checks out

NOAA writes each time in local time with the offset in `CZ_TIMEZONE`, like `CST-6`. UTC is the local time minus that offset, so `CST-6` adds 6 hours. Most offices use standard time all year. `CST-6` has 141,732 rows and 98,588 of them fall between April and October. I checked the rule against two storms with documented times. Hurricane Ian made landfall in Lee FL at 19:05 UTC and the Rolling Fork tornado started in Issaquena MS at 00:57 UTC. Both match to the minute. Only 279 rows carry a daylight label (`PDT-7`, `EDT-4`, `CDT-5`), all from six offices. The begin time has to come from `BEGIN_YEARMONTH`, `BEGIN_DAY` and `BEGIN_TIME`, because `BEGIN_DATE_TIME` has a two-digit year.

### 3. About half the storms are coded by zone, and zones change twice a year

Zone-coded events (`CZ_TYPE` Z) are 36,960 / 33,078 / 30,083 / 31,240 rows in 2022 / 2023 / 2024 / 2025, against 32,927 / 42,515 / 39,719 / 42,265 county-coded rows. NWS published eight zone files that were in force during these years. Each new file added 8 to 145 zones and removed 4 to 52. Looking a zone up in the file in force on the event date finds 99.95 / 99.90 / 99.72 / 99.67% of land zone events. The newest study file alone finds only 96.70 / 98.44 / 98.79 / 99.58%, so the dated lookup is worth the extra work. A few zones are in no dated file at all. WY198 and WY199 appear only in the March 2022 file but NOAA used them through 2025. FL107 and IL014 are in no file. One zone event covers 1.27 counties on average, so 120,009 zone events become 152,754 event-county pairs.

### 4. Storms reach almost every EAGLE-I county, and most misses are counties EAGLE-I does not cover

County-coded events match an EAGLE-I county 97.83 / 97.77 / 97.38 / 97.92% of the time. Land zone events reach one 97.05 / 96.90 / 96.80 / 97.15% of the time. Most misses are real counties with no EAGLE-I outage rows, 475 / 769 / 629 / 565 county-coded events, mostly in Nebraska plus DeKalb AL and Goshen WY. Puerto Rico adds 208 / 133 / 378 / 291 misses, because NOAA codes municipios and EAGLE-I reports LUMA regions (D-029). NOAA also uses its own state codes for territories (99 for Puerto Rico, 96 for the Virgin Islands) and 80 to 95 for marine areas, so they need a mapping before any FIPS join. In the end 3,069 of 3,079 EAGLE-I counties have at least one storm event in 2022-2025. The 9 Connecticut planning regions are among the 10 without one, because NOAA and the 2025 zone file still use the old county codes (D-105).

### 5. EIA reliability covers two thirds of customers, and OE-417 can label causes but not time them

In EIA-861, "." marks a missing value, and the sheets have three header rows that name each column in parts. IEEE SAIDI without major event days is reported in 696 / 709 / 730 / 742 utility-state rows. Those utilities serve 66.96 / 67.08 / 67.26 / 67.43% of all customers, so any utility ranking leaves out about a third of customers. Reliability rows find their sales row 99.48% of the time or better. OE-417 changed its layout every year until 2024. 2024 and 2025 share one layout, with four title rows and no NERC Region column. 2023 mixes 107 Excel serial dates and 32 blank begin dates with text dates. Times are fractions of a day before 2024 and `hh:mm AM/PM` after. Restore dates read "Unknown", "Unkonwn" or, from 2024, "N/A" on 197 / 166 rows. The form asks for a time zone but the summaries drop it. Event type names changed in 2024 too. OE-417 is useful to confirm a cause and the states hit, but outage timing should come from EAGLE-I.

<!-- profile:start -->
## Profile tables

Last refreshed 2026-12-15 03:22 UTC by `uv run python scripts/profile_sources.py` (DuckDB 2.0.1, memory_limit 8GB, threads 8). Raw files are read as text and never modified. EAGLE-I counties are the 3,079 FIPS codes in the 2022-2025 files.


## Files

| source | file | MB | sha256 (first 12) | server Last-Modified |
|---|---|---|---|---|
| noaa_storms | 2022/StormEvents_details-ftp_v1.0_d2022_c20261119.csv.gz | 15.23 | 9dc456141499 | Thu, 19 Nov 2026 22:22:35 GMT |
| noaa_storms | 2023/StormEvents_details-ftp_v1.0_d2023_c20261119.csv.gz | 16.42 | 731b7c9e7390 | Thu, 19 Nov 2026 22:29:46 GMT |
| noaa_storms | 2024/StormEvents_details-ftp_v1.0_d2024_c20261119.csv.gz | 15.98 | c8cd847ae2e0 | Thu, 19 Nov 2026 22:36:24 GMT |
| noaa_storms | 2025/StormEvents_details-ftp_v1.0_d2025_c20261119.csv.gz | 15.57 | dfa462740144 | Thu, 19 Nov 2026 22:43:57 GMT |
| nws_zones | 2021/bp08se21.dbx | 0.33 | c8a56fcf8684 | Wed, 08 Sep 2021 16:04:07 GMT |
| nws_zones | 2022/bp13se22.dbx | 0.34 | 01f2e70b7156 | Fri, 18 Nov 2022 19:30:04 GMT |
| nws_zones | 2022/bp22mr22.dbx | 0.33 | 8c7147225355 | Thu, 07 Apr 2022 15:52:58 GMT |
| nws_zones | 2023/bp08mr23.dbx | 0.34 | 08b1f1268db8 | Fri, 13 Jan 2023 17:57:17 GMT |
| nws_zones | 2023/bp19se23.dbx | 0.34 | 4b76cb627bdb | Tue, 08 Aug 2023 11:38:33 GMT |
| nws_zones | 2024/bp05mr24.dbx | 0.34 | ca0b04f84273 | Mon, 08 Apr 2024 14:44:52 GMT |
| nws_zones | 2024/bp10se24.dbx | 0.35 | 14c6e54d9bb7 | Thu, 27 Jun 2024 13:27:27 GMT |
| nws_zones | 2025/bp18mr25.dbx | 0.35 | 721c00ea7a60 | Thu, 06 Feb 2025 13:59:52 GMT |
| eia861 | 2022/f8612022.zip | 4.39 | fe2530295d93 | Wed, 04 Oct 2023 19:47:28 GMT |
| eia861 | 2023/f8612023.zip | 4.60 | 0acd67ab84cd | Wed, 26 Mar 2025 13:05:02 GMT |
| eia861 | 2024/f8612024.zip | 4.57 | 77ce49c60ac5 | Thu, 04 Dec 2025 19:58:07 GMT |
| eia861 | 2025/f8612025.zip | 4.76 | f59f6c732bf6 | Wed, 07 Oct 2026 13:48:05 GMT |
| oe417 | 2022/2022_Annual_Summary.xls | 0.13 | 5eb3b3ca666e | Tue, 08 Dec 2026 02:19:58 GMT |
| oe417 | 2023/2023_Annual_Summary.xls | 0.12 | 712806caf47d | Tue, 08 Dec 2026 02:19:58 GMT |
| oe417 | 2024/2024_Annual_Summary.xlsx | 0.04 | adf4d94201ad | Tue, 08 Dec 2026 02:19:58 GMT |
| oe417 | 2025/2025_Annual_Summary.xlsx | 0.03 | b574f2262f00 | Tue, 08 Dec 2026 02:19:58 GMT |


## Match rates

| join | year | key | rows with a key | matched | match % |
|---|---|---|---|---|---|
| NOAA county events | 2022 | state + county FIPS | 32,906 | 32,191 | 97.83 |
| NOAA county events | 2023 | state + county FIPS | 42,481 | 41,535 | 97.77 |
| NOAA county events | 2024 | state + county FIPS | 39,693 | 38,652 | 97.38 |
| NOAA county events | 2025 | state + county FIPS | 42,211 | 41,332 | 97.92 |
| NOAA land zone events | 2022 | zone, dated version | 33,945 | 32,945 | 97.05 |
| NOAA land zone events | 2023 | zone, dated version | 30,065 | 29,132 | 96.90 |
| NOAA land zone events | 2024 | zone, dated version | 27,468 | 26,590 | 96.80 |
| NOAA land zone events | 2025 | zone, dated version | 28,750 | 27,931 | 97.15 |
| EIA reliability to sales | 2022 | utility number + state | 964 | 959 | 99.48 |
| EIA reliability to sales | 2023 | utility number + state | 970 | 965 | 99.48 |
| EIA reliability to sales | 2024 | utility number + state | 974 | 969 | 99.49 |
| EIA reliability to sales | 2025 | utility number + state | 979 | 974 | 99.49 |
| EIA service territory counties | 2022 | state + county name | 3,232 | 3,017 | 93.35 |
| EIA service territory counties | 2023 | state + county name | 3,232 | 3,017 | 93.35 |
| EIA service territory counties | 2024 | state + county name | 3,232 | 3,017 | 93.35 |
| EIA service territory counties | 2025 | state + county name | 3,229 | 3,017 | 93.43 |
| OE-417 county mentions | 2022 | state + county name | 590 | 585 | 99.15 |
| OE-417 county mentions | 2023 | state + county name | 440 | 436 | 99.09 |
| OE-417 county mentions | 2024 | state + county name | 616 | 616 | 100.00 |
| OE-417 county mentions | 2025 | state + county name | 392 | 389 | 99.23 |
| OE-417 events with a county or state | 2022 | state name | 390 | 390 | 100.00 |
| OE-417 events with a county or state | 2023 | state name | 348 | 310 | 89.08 |
| OE-417 events with a county or state | 2024 | state name | 622 | 622 | 100.00 |
| OE-417 events with a county or state | 2025 | state name | 426 | 426 | 100.00 |

NOAA county and zone rates count events whose location reaches an EAGLE-I county. Name-based rates are measurements, not pipeline joins.


## NOAA Storm Events details

### Rows and parsing check

| year | file | rows (DuckDB) | rows (Python csv) | equal |
|---|---|---|---|---|
| 2022 | StormEvents_details-ftp_v1.0_d2022_c20261119.csv.gz | 69,887 | 69,887 | true |
| 2023 | StormEvents_details-ftp_v1.0_d2023_c20261119.csv.gz | 75,593 | 75,593 | true |
| 2024 | StormEvents_details-ftp_v1.0_d2024_c20261119.csv.gz | 69,802 | 69,802 | true |
| 2025 | StormEvents_details-ftp_v1.0_d2025_c20261119.csv.gz | 73,505 | 73,505 | true |


### Rows, events and date range by year

| year | rows | distinct event_id | distinct episodes | first begin (local) | last begin (local) | unparsed begin | ends next year |
|---|---|---|---|---|---|---|---|
| 2022 | 69,887 | 69,887 | 10,464 | 2022-01-01 00:00 | 2022-12-31 23:30 | 0 | 0 |
| 2023 | 75,593 | 75,593 | 10,359 | 2023-01-01 00:00 | 2023-12-31 05:35 | 0 | 0 |
| 2024 | 69,802 | 69,802 | 9,909 | 2024-01-01 00:00 | 2024-12-31 23:30 | 0 | 0 |
| 2025 | 73,505 | 73,505 | 9,932 | 2025-01-01 00:00 | 2025-12-31 23:40 | 0 | 0 |


`BEGIN_DATE_TIME` is text like `13-FEB-22 04:00:00` with a two-digit year. The begin time above is built from `BEGIN_YEARMONTH`, `BEGIN_DAY` and `BEGIN_TIME` instead. Rows where the two disagree on the year: 0.


### Nulls by column (51 columns, only those with nulls)

| column | 2022 | 2023 | 2024 | 2025 |
|---|---|---|---|---|
| DAMAGE_PROPERTY | 16,391 | 17,830 | 15,046 | 16,389 |
| DAMAGE_CROPS | 15,808 | 18,329 | 15,413 | 17,126 |
| MAGNITUDE | 36,149 | 35,279 | 33,335 | 34,169 |
| MAGNITUDE_TYPE | 43,358 | 47,068 | 42,298 | 43,432 |
| FLOOD_CAUSE | 64,650 | 68,957 | 62,498 | 65,169 |
| CATEGORY | 69,864 | 75,577 | 69,726 | 73,505 |
| TOR_F_SCALE | 68,503 | 74,071 | 67,664 | 71,861 |
| TOR_LENGTH | 68,503 | 74,071 | 67,664 | 71,861 |
| TOR_WIDTH | 68,503 | 74,071 | 67,664 | 71,861 |
| TOR_OTHER_WFO | 69,671 | 75,394 | 69,451 | 73,206 |
| TOR_OTHER_CZ_STATE | 69,671 | 75,394 | 69,451 | 73,206 |
| TOR_OTHER_CZ_FIPS | 69,671 | 75,394 | 69,451 | 73,206 |
| TOR_OTHER_CZ_NAME | 69,671 | 75,394 | 69,451 | 73,206 |
| BEGIN_RANGE | 34,036 | 30,143 | 27,611 | 28,846 |
| BEGIN_AZIMUTH | 34,036 | 30,143 | 27,611 | 28,846 |
| BEGIN_LOCATION | 34,036 | 30,143 | 27,611 | 28,846 |
| END_RANGE | 34,036 | 30,143 | 27,611 | 28,846 |
| END_AZIMUTH | 34,036 | 30,143 | 27,611 | 28,846 |
| END_LOCATION | 34,036 | 30,143 | 27,611 | 28,846 |
| BEGIN_LAT | 34,036 | 30,143 | 27,611 | 28,846 |
| BEGIN_LON | 34,036 | 30,143 | 27,611 | 28,846 |
| END_LAT | 34,036 | 30,143 | 27,611 | 28,846 |
| END_LON | 34,036 | 30,143 | 27,611 | 28,846 |
| EVENT_NARRATIVE | 13,739 | 13,241 | 11,905 | 10,894 |


### Location coding

| year | CZ_TYPE C (county) | CZ_TYPE Z (zone) | of which marine zones | other |
|---|---|---|---|---|
| 2022 | 32,927 | 36,960 | 2,989 | 0 |
| 2023 | 42,515 | 33,078 | 2,994 | 0 |
| 2024 | 39,719 | 30,083 | 2,561 | 0 |
| 2025 | 42,265 | 31,240 | 2,418 | 0 |


State codes that are not standard state FIPS (marine areas use 80 to 95, territories 96 to 99):

| STATE_FIPS | STATE | CZ_TYPE | rows | mapped to |
|---|---|---|---|---|
| 81 | LAKE ST CLAIR | Z | 119 |  |
| 83 | GUAM WATERS | Z | 3 |  |
| 85 | GULF OF MEXICO | Z | 3,678 |  |
| 86 | E PACIFIC | Z | 9 |  |
| 87 | ATLANTIC SOUTH | Z | 2,488 |  |
| 88 | ATLANTIC NORTH | Z | 3,181 |  |
| 89 | GULF OF ALASKA | Z | 12 |  |
| 90 | LAKE HURON | Z | 106 |  |
| 91 | LAKE MICHIGAN | Z | 525 |  |
| 92 | LAKE SUPERIOR | Z | 356 |  |
| 93 | ST LAWRENCE R | Z | 6 |  |
| 94 | LAKE ONTARIO | Z | 81 |  |
| 95 | LAKE ERIE | Z | 398 |  |
| 96 | VIRGIN ISLANDS | C | 9 | 78 |
| 96 | VIRGIN ISLANDS | Z | 47 | 78 |
| 97 | AMERICAN SAMOA | C | 112 |  |
| 97 | AMERICAN SAMOA | Z | 59 |  |
| 98 | GUAM | C | 23 |  |
| 98 | GUAM | Z | 112 |  |
| 99 | PUERTO RICO | C | 1,456 | 72 |
| 99 | PUERTO RICO | Z | 354 | 72 |


### Time zones

| CZ_TIMEZONE | offset (hours) | rows | rows April to October | WFOs |
|---|---|---|---|---|
| CST-6 | -6 | 141,732 | 98,588 |  |
| EST-5 | -5 | 91,513 | 62,032 |  |
| MST-7 | -7 | 35,005 | 22,275 |  |
| PST-8 | -8 | 15,517 | 5,662 |  |
| AST-4 | -4 | 1,900 | 1,518 |  |
| AKST-9 | -9 | 1,295 | 416 |  |
| HST-10 | -10 | 1,237 | 689 |  |
| PDT-7 | -7 | 217 | 77 | LOX, MTR, SLC |
| SST-11 | -11 | 171 | 57 |  |
| GST10 | 10 | 138 | 82 |  |
| EDT-4 | -4 | 50 | 33 | CAE, JAX |
| CDT-5 | -5 | 12 | 12 | HGX |


Check against storms with documented times:

| storm | NOAA begin (local) | CZ_TIMEZONE | begin + offset = UTC | documented (UTC) |
|---|---|---|---|---|
| Hurricane Ian landfall, Lee FL | 2022-09-28 14:05 | EST-5 | 2022-09-28 19:05 | 2022-09-28 19:05 |
| Rolling Fork tornado start, Issaquena MS | 2023-03-24 18:57 | CST-6 | 2023-03-25 00:57 | 2023-03-25 00:57 |


### Event types

| event type | 2022 | 2023 | 2024 | 2025 | zone coded | total |
|---|---|---|---|---|---|---|
| Thunderstorm Wind | 17,595 | 21,237 | 19,940 | 21,931 | 0 | 80,703 |
| Hail | 7,180 | 11,761 | 8,941 | 9,238 | 0 | 37,120 |
| Drought | 6,873 | 5,815 | 3,473 | 3,291 | 19,451 | 19,452 |
| High Wind | 5,179 | 3,491 | 3,994 | 4,755 | 17,415 | 17,419 |
| Flash Flood | 3,097 | 3,625 | 4,661 | 5,563 | 0 | 16,946 |
| Winter Weather | 4,762 | 2,891 | 3,557 | 4,458 | 15,668 | 15,668 |
| Heat | 1,947 | 3,323 | 3,171 | 2,883 | 11,322 | 11,324 |
| Winter Storm | 3,644 | 2,348 | 2,112 | 3,084 | 11,188 | 11,188 |
| Excessive Heat | 1,416 | 5,024 | 2,660 | 1,439 | 10,539 | 10,539 |
| Flood | 1,961 | 2,846 | 2,472 | 2,557 | 0 | 9,836 |
| Marine Thunderstorm Wind | 2,579 | 2,643 | 2,192 | 2,133 | 9,547 | 9,547 |
| Heavy Snow | 2,318 | 2,540 | 2,210 | 1,842 | 8,904 | 8,910 |
| Tornado | 1,384 | 1,522 | 2,138 | 1,644 | 0 | 6,688 |
| Extreme Cold/Wind Chill | 1,855 | 408 | 705 | 1,731 | 4,699 | 4,699 |
| Strong Wind | 1,066 | 1,101 | 1,311 | 1,164 | 4,640 | 4,642 |
| Heavy Rain | 1,047 | 875 | 918 | 632 | 0 | 3,472 |
| Cold/Wind Chill | 992 | 121 | 741 | 1,065 | 2,919 | 2,919 |
| Dense Fog | 571 | 444 | 839 | 632 | 2,486 | 2,486 |
| Blizzard | 854 | 433 | 332 | 596 | 2,215 | 2,215 |
| Frost/Freeze | 423 | 533 | 393 | 330 | 1,679 | 1,679 |
| Wildfire | 421 | 297 | 336 | 352 | 1,404 | 1,406 |
| Coastal Flood | 205 | 210 | 382 | 268 | 1,065 | 1,065 |
| Tropical Storm | 230 | 226 | 544 | 10 | 1,010 | 1,010 |
| Lightning | 261 | 264 | 191 | 288 | 0 | 1,004 |
| Funnel Cloud | 204 | 212 | 279 | 190 | 0 | 885 |
| Ice Storm | 261 | 283 | 113 | 153 | 810 | 810 |
| Waterspout | 215 | 216 | 192 | 149 | 772 | 772 |
| Debris Flow | 179 | 165 | 171 | 216 | 0 | 731 |
| Dust Storm | 238 | 84 | 88 | 321 | 729 | 731 |
| High Surf | 341 | 147 | 109 | 55 | 652 | 652 |
| Lake-Effect Snow | 88 | 28 | 124 | 180 | 420 | 420 |
| Rip Current | 82 | 110 | 73 | 72 | 337 | 337 |
| Marine High Wind | 105 | 52 | 64 | 84 | 305 | 305 |
| Marine Tropical Storm | 45 | 42 | 74 | 18 | 179 | 179 |
| Avalanche | 29 | 54 | 26 | 34 | 143 | 143 |
| Storm Surge/Tide | 32 | 30 | 71 | 4 | 137 | 137 |
| Astronomical Low Tide | 43 | 13 | 17 | 51 | 124 | 124 |
| Hurricane (Typhoon) | 23 | 16 | 76 | 0 | 115 | 115 |
| Marine Hail | 29 | 28 | 22 | 25 | 104 | 104 |
| Tropical Depression | 22 | 13 | 36 | 3 | 74 | 74 |
| Sleet | 42 | 8 | 6 | 13 | 69 | 69 |
| Freezing Fog | 3 | 33 | 5 | 11 | 52 | 52 |
| Dense Smoke | 3 | 46 | 0 | 0 | 49 | 49 |
| Sneakerwave | 1 | 10 | 15 | 15 | 41 | 41 |
| Dust Devil | 10 | 2 | 7 | 3 | 0 | 22 |
| Marine Hurricane/Typhoon | 4 | 5 | 11 | 0 | 20 | 20 |
| Tsunami | 9 | 0 | 0 | 10 | 19 | 19 |
| Marine Strong Wind | 5 | 1 | 3 | 6 | 15 | 15 |
| Marine Tropical Depression | 3 | 6 | 1 | 0 | 10 | 10 |
| Lakeshore Flood | 4 | 3 | 1 | 1 | 9 | 9 |
| Marine Dense Fog | 4 | 0 | 2 | 3 | 9 | 9 |
| Volcanic Ashfall | 1 | 7 | 0 | 0 | 8 | 8 |
| Seiche | 2 | 0 | 3 | 2 | 7 | 7 |
| Marine Lightning | 0 | 1 | 0 | 0 | 1 | 1 |


### Damage values

| DAMAGE_PROPERTY form | rows |
|---|---|
| number + K | 221,564 |
| null | 65,656 |
| number + M | 1,436 |
| number only | 119 |
| number + B | 12 |


## NOAA joins to EAGLE-I counties

### County-coded events (CZ_TYPE C)

| year | events | outside EAGLE-I states (Guam, Samoa) | county in EAGLE-I | county not in EAGLE-I | match rate % (in-area) |
|---|---|---|---|---|---|
| 2022 | 32,927 | 21 | 32,191 | 715 | 97.83 |
| 2023 | 42,515 | 34 | 41,535 | 946 | 97.77 |
| 2024 | 39,719 | 26 | 38,652 | 1,041 | 97.38 |
| 2025 | 42,265 | 54 | 41,332 | 879 | 97.92 |


Why county codes in EAGLE-I states miss. A code found in a zone file is a real county:

| year | events that miss | Puerto Rico municipio (EAGLE-I has LUMA regions) | real county EAGLE-I does not cover | code in no zone file | distinct counties |
|---|---|---|---|---|---|
| 2022 | 715 | 208 | 475 | 32 | 136 |
| 2023 | 946 | 133 | 769 | 44 | 121 |
| 2024 | 1,041 | 378 | 629 | 34 | 141 |
| 2025 | 879 | 291 | 565 | 23 | 122 |


Most frequent county codes that miss:

| county_fips | state | CZ_NAME | events |
|---|---|---|---|
| 01049 | AL | DEKALB | 161 |
| 31087 | NE | HITCHCOCK | 128 |
| 31041 | NE | CUSTER | 118 |
| 56015 | WY | GOSHEN | 106 |
| 31033 | NE | CHEYENNE | 100 |
| 31141 | NE | PLATTE | 89 |
| 31035 | NE | CLAY | 85 |
| 31057 | NE | DUNDY | 72 |
| 31001 | NE | ADAMS | 69 |
| 31029 | NE | CHASE | 63 |
| 72061 | PR | GUAYNABO | 63 |
| 31137 | NE | PHELPS | 61 |
| 08095 | CO | PHILLIPS | 60 |
| 31099 | NE | KEARNEY | 59 |
| 31129 | NE | NUCKOLLS | 58 |


### Zone-coded events (CZ_TYPE Z, land zones only)

| year | land zone events | zone in version valid on the date | zone in latest study version | zone in any version | found only by the dated version | found only by the latest | reaches an EAGLE-I county | dated match % | latest match % | any version match % | reach % |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 2022 | 33,945 | 33,927 | 32,825 | 33,940 | 1,107 | 5 | 32,945 | 99.95 | 96.70 | 99.99 | 97.05 |
| 2023 | 30,065 | 30,036 | 29,597 | 30,053 | 444 | 5 | 29,132 | 99.90 | 98.44 | 99.96 | 96.90 |
| 2024 | 27,468 | 27,391 | 27,136 | 27,454 | 258 | 3 | 26,590 | 99.72 | 98.79 | 99.95 | 96.80 |
| 2025 | 28,750 | 28,655 | 28,630 | 28,735 | 25 | 0 | 27,931 | 99.67 | 99.58 | 99.95 | 97.15 |


Why zone events do not reach an EAGLE-I county:

| year | events that miss | zone not in the dated version | zone in Puerto Rico (municipios) | zone counties not covered by EAGLE-I |
|---|---|---|---|---|
| 2022 | 1,000 | 18 | 18 | 964 |
| 2023 | 933 | 29 | 33 | 871 |
| 2024 | 878 | 77 | 97 | 704 |
| 2025 | 819 | 95 | 21 | 703 |


Zone events in Guam and American Samoa (outside EAGLE-I): 171. Marine zone events are left out of the table.


Zones not found in the version valid on the event date:

| state_zone | CZ_NAME | events | first | last | in another version |
|---|---|---|---|---|---|
| WY199 | SHERIDAN FOOTHILLS | 31 | 2022-02-20 | 2025-12-18 | bp22mr22 |
| WY198 | NORTHEAST BIGHORN MOUNTAINS | 25 | 2022-02-20 | 2025-12-18 | bp22mr22 |
| FL107 | NORTH WALTON | 23 | 2022-10-25 | 2025-12-01 |  |
| ME033 | INTERIOR CUMBERLAND HIGHLANDS | 13 | 2022-01-17 | 2024-01-09 | bp05mr24 bp10se24 bp18mr25 bp22mr22 |
| IL014 | COOK | 11 | 2024-06-06 | 2024-12-04 |  |
| WA510 | ADMIRALTY INLET AREA | 8 | 2024-11-04 | 2025-02-25 | bp05mr24 bp08mr23 bp08se21 bp13se22 bp19se23 bp22mr22 |
| AK102 | ANCHORAGE | 7 | 2024-11-13 | 2025-01-24 | bp05mr24 bp19se23 |
| AK155 | KUSKOKWIM DELTA | 7 | 2024-11-04 | 2025-03-08 | bp05mr24 bp08mr23 bp08se21 bp13se22 bp19se23 bp22mr22 |
| WA558 | SEATTLE AND VICINITY | 7 | 2024-11-19 | 2025-02-25 | bp05mr24 bp08mr23 bp08se21 bp13se22 bp19se23 bp22mr22 |
| WA516 | NORTH COAST | 6 | 2024-11-04 | 2025-02-24 | bp05mr24 bp08mr23 bp08se21 bp13se22 bp19se23 bp22mr22 |
| AK121 | KENAI PENINSULA | 5 | 2024-11-03 | 2025-01-14 | bp05mr24 bp08mr23 bp08se21 bp13se22 bp19se23 bp22mr22 |
| AK132 | NORTHEAST PRINCE WILLIAM SOUND | 5 | 2024-11-18 | 2025-01-28 | bp05mr24 bp19se23 |
| WA503 | WESTERN WHATCOM COUNTY | 5 | 2024-11-04 | 2025-02-25 | bp05mr24 bp08mr23 bp08se21 bp13se22 bp19se23 bp22mr22 |
| WA507 | EVERETT AND VICINITY | 5 | 2024-11-19 | 2025-02-05 | bp05mr24 bp08mr23 bp08se21 bp13se22 bp19se23 bp22mr22 |
| AK181 | ALASKA PENINSULA | 4 | 2024-09-16 | 2025-01-26 | bp05mr24 bp08mr23 bp08se21 bp13se22 bp19se23 bp22mr22 |


Mapped through the dated version, 120,009 zone events become 152,754 event-county pairs (1.27 counties per event). 146,225 of those pairs land on an EAGLE-I county.


3,069 of 3,079 EAGLE-I counties have at least one storm event in 2022-2025, by county code or through a zone.


## NWS zone-county correlation files

| version | in force from | until | lines | distinct zone-county pairs | repeated lines | zones | counties | states |
|---|---|---|---|---|---|---|---|---|
| bp08se21 | 2021-09-08 | 2022-03-21 | 4,623 | 4,592 | 31 | 3,789 | 3,231 | 55 |
| bp22mr22 | 2022-03-22 | 2022-09-12 | 4,707 | 4,677 | 30 | 3,882 | 3,268 | 59 |
| bp13se22 | 2022-09-13 | 2023-03-07 | 4,736 | 4,705 | 31 | 3,898 | 3,268 | 59 |
| bp08mr23 | 2023-03-08 | 2023-09-18 | 4,763 | 4,732 | 31 | 3,923 | 3,270 | 59 |
| bp19se23 | 2023-09-19 | 2024-03-04 | 4,769 | 4,737 | 32 | 3,957 | 3,270 | 59 |
| bp05mr24 | 2024-03-05 | 2024-09-09 | 4,793 | 4,762 | 31 | 3,978 | 3,269 | 59 |
| bp10se24 | 2024-09-10 | 2025-03-17 | 4,831 | 4,800 | 31 | 4,024 | 3,269 | 59 |
| bp18mr25 | 2025-03-18 |  | 4,836 | 4,805 | 31 | 4,028 | 3,269 | 59 |


A line is one polygon, so a zone that covers a county in two pieces repeats the same pair.


### Changes between versions

| version | zones added | zones removed | zones with a changed county list |
|---|---|---|---|
| bp22mr22 | 145 | 52 | 11 |
| bp13se22 | 56 | 40 | 0 |
| bp08mr23 | 47 | 22 | 0 |
| bp19se23 | 69 | 35 | 2 |
| bp05mr24 | 45 | 24 | 1 |
| bp10se24 | 84 | 38 | 0 |
| bp18mr25 | 8 | 4 | 1 |


### Time zone codes (latest study version)

| TIME_ZONE | lines | states |
|---|---|---|
| C | 1,606 | AL, AR, FL, IA, IL, IN, KS, KY, LA, MI, MN, MO, MS, ND, NE, OK, SD, TN, TX, WI |
| E | 1,421 | CT, DC, DE, FL, GA, IN, KY, MA, MD, ME, MI, NC, NH, NJ, NY, OH, PA, RI, SC, TN, VA, VT, WV |
| M | 850 | AZ, CO, ID, KS, MT, ND, NE, NM, SD, TX, UT, WY |
| P | 579 | AZ, CA, ID, NV, OR, WA |
| A | 117 | AK |
| V | 81 | PR, VI |
| m | 61 | AZ |
| H | 43 | HI |
| G | 22 | FM, GU, MP |
| CM | 10 | ND, SD, TX |
| F | 9 | FM |
| J | 9 | MH, PW |
| K | 9 | MH |
| MP | 6 | ID, OR |
| S | 5 | AS |
| CE | 3 | FL |
| MC | 2 | NE |
| h | 2 | AK |
| e | 1 | VA |


### Counties per zone and zones per county (latest study version)

| measure | min | median | max |
|---|---|---|---|
| counties per zone | 1 | 1.00 | 10 |
| zones per county | 1 | 1.00 | 19 |


### County codes against EAGLE-I

| version | EAGLE-I counties found | EAGLE-I counties missing | zone-file counties not in EAGLE-I | Connecticut codes in the zone file |
|---|---|---|---|---|
| bp08se21 | 3,068 | 11 | 163 | 09001 09003 09005 09007 09009 09011 09013 09015 |
| bp22mr22 | 3,068 | 11 | 200 | 09001 09003 09005 09007 09009 09011 09013 09015 |
| bp13se22 | 3,068 | 11 | 200 | 09001 09003 09005 09007 09009 09011 09013 09015 |
| bp08mr23 | 3,068 | 11 | 202 | 09001 09003 09005 09007 09009 09011 09013 09015 |
| bp19se23 | 3,068 | 11 | 202 | 09001 09003 09005 09007 09009 09011 09013 09015 |
| bp05mr24 | 3,068 | 11 | 201 | 09001 09003 09005 09007 09009 09011 09013 09015 |
| bp10se24 | 3,068 | 11 | 201 | 09001 09003 09005 09007 09009 09011 09013 09015 |
| bp18mr25 | 3,068 | 11 | 201 | 09001 09003 09005 09007 09009 09011 09013 09015 |


EAGLE-I counties missing from the latest study version:

| fips | county | state |
|---|---|---|
| 02261 | Valdez-Cordova | Alaska |
| 09110 | Capitol | Connecticut |
| 09120 | Greater Bridgeport | Connecticut |
| 09130 | Lower Connecticut River Valley | Connecticut |
| 09140 | Naugatuck Valley | Connecticut |
| 09150 | Northeastern Connecticut | Connecticut |
| 09160 | Northwest Hills | Connecticut |
| 09170 | South Central Connecticut | Connecticut |
| 09180 | Southeastern Connecticut | Connecticut |
| 09190 | Western Connecticut | Connecticut |
| 15005 | Kalawao | Hawaii |


## EIA Form 861

### Workbooks and sheets

| year | workbook | sheet | header rows | data rows | footer rows | columns |
|---|---|---|---|---|---|---|
| 2022 | Reliability_2022.xlsx | Reliability_States | 3 | 960 | 1 | 28 |
| 2022 | Reliability_2022.xlsx | Reliability_Territories | 3 | 4 | 1 | 28 |
| 2022 | Sales_Ult_Cust_2022.xlsx | States | 3 | 2,829 | 1 | 24 |
| 2022 | Sales_Ult_Cust_2022.xlsx | Territories | 3 | 13 | 1 | 24 |
| 2022 | Sales_Ult_Cust_2022.xlsx | Decoupled |  |  |  | not profiled |
| 2022 | Service_Territory_2022.xlsx | Counties_States | 1 | 11,782 | 0 | 6 |
| 2022 | Service_Territory_2022.xlsx | Counties_Territories | 1 | 90 | 0 | 6 |
| 2023 | Reliability_2023.xlsx | Reliability_States | 3 | 967 | 1 | 28 |
| 2023 | Reliability_2023.xlsx | Reliability_Territories | 3 | 3 | 1 | 28 |
| 2023 | Reliability_2023.xlsx | State Totals |  |  |  | not profiled |
| 2023 | Sales_Ult_Cust_2023.xlsx | States | 3 | 2,822 | 1 | 24 |
| 2023 | Sales_Ult_Cust_2023.xlsx | Territories | 3 | 10 | 1 | 24 |
| 2023 | Sales_Ult_Cust_2023.xlsx | Decoupled |  |  |  | not profiled |
| 2023 | Service_Territory_2023.xlsx | Counties_States | 1 | 11,782 | 0 | 6 |
| 2023 | Service_Territory_2023.xlsx | Counties_Territories | 1 | 90 | 0 | 6 |
| 2024 | Reliability_2024.xlsx | Reliability_States | 3 | 971 | 1 | 28 |
| 2024 | Reliability_2024.xlsx | Reliability_Territories | 3 | 3 | 1 | 28 |
| 2024 | Reliability_2024.xlsx | State Totals |  |  |  | not profiled |
| 2024 | Sales_Ult_Cust_2024.xlsx | States | 3 | 2,815 | 1 | 24 |
| 2024 | Sales_Ult_Cust_2024.xlsx | Territories | 3 | 13 | 1 | 24 |
| 2024 | Sales_Ult_Cust_2024.xlsx | Decoupled |  |  |  | not profiled |
| 2024 | Service_Territory_2024.xlsx | Counties_States | 1 | 11,776 | 0 | 6 |
| 2024 | Service_Territory_2024.xlsx | Counties_Territories | 1 | 90 | 0 | 6 |
| 2025 | Reliability_2025.xlsx | Reliability_States | 3 | 976 | 1 | 28 |
| 2025 | Reliability_2025.xlsx | Reliability_Territories | 3 | 3 | 1 | 28 |
| 2025 | Reliability_2025.xlsx | State Totals |  |  |  | not profiled |
| 2025 | Sales_Ult_Cust_2025.xlsx | States | 3 | 2,869 | 1 | 24 |
| 2025 | Sales_Ult_Cust_2025.xlsx | Territories | 3 | 11 | 1 | 24 |
| 2025 | Sales_Ult_Cust_2025.xlsx | Decoupled |  |  |  | not profiled |
| 2025 | Service_Territory_2025.xlsx | Counties_States | 1 | 11,803 | 0 | 6 |
| 2025 | Service_Territory_2025.xlsx | Counties_Territories | 1 | 90 | 0 | 6 |


### Reliability values (states and territories)

| year | rows | utilities | states | repeated utility + state |
|---|---|---|---|---|
| 2022 | 964 | 899 | 55 | 0 |
| 2023 | 970 | 905 | 54 | 0 |
| 2024 | 974 | 911 | 54 | 0 |
| 2025 | 979 | 913 | 54 | 0 |


Each metric column, by year. "." is EIA's missing value.

| column | year | rows | numeric | "." | blank | other text |
|---|---|---|---|---|---|---|
| IEEE Standard / All Events (With Major Event Days) / SAIDI (minutes per year) | 2022 | 964 | 714 | 250 | 0 | 0 |
| IEEE Standard / All Events (With Major Event Days) / SAIDI (minutes per year) | 2023 | 970 | 734 | 236 | 0 | 0 |
| IEEE Standard / All Events (With Major Event Days) / SAIDI (minutes per year) | 2024 | 974 | 746 | 228 | 0 | 0 |
| IEEE Standard / All Events (With Major Event Days) / SAIDI (minutes per year) | 2025 | 979 | 754 | 225 | 0 | 0 |
| IEEE Standard / All Events (With Major Event Days) / SAIFI (times per year) | 2022 | 964 | 678 | 286 | 0 | 0 |
| IEEE Standard / All Events (With Major Event Days) / SAIFI (times per year) | 2023 | 970 | 695 | 275 | 0 | 0 |
| IEEE Standard / All Events (With Major Event Days) / SAIFI (times per year) | 2024 | 974 | 712 | 262 | 0 | 0 |
| IEEE Standard / All Events (With Major Event Days) / SAIFI (times per year) | 2025 | 979 | 719 | 260 | 0 | 0 |
| IEEE Standard / All Events (With Major Event Days) / CAIDI (minutes per interruption) | 2022 | 964 | 677 | 287 | 0 | 0 |
| IEEE Standard / All Events (With Major Event Days) / CAIDI (minutes per interruption) | 2023 | 970 | 695 | 275 | 0 | 0 |
| IEEE Standard / All Events (With Major Event Days) / CAIDI (minutes per interruption) | 2024 | 974 | 710 | 264 | 0 | 0 |
| IEEE Standard / All Events (With Major Event Days) / CAIDI (minutes per interruption) | 2025 | 979 | 718 | 261 | 0 | 0 |
| IEEE Standard / Without Major Event Days / SAIDI (minutes per year) | 2022 | 964 | 696 | 268 | 0 | 0 |
| IEEE Standard / Without Major Event Days / SAIDI (minutes per year) | 2023 | 970 | 709 | 261 | 0 | 0 |
| IEEE Standard / Without Major Event Days / SAIDI (minutes per year) | 2024 | 974 | 730 | 244 | 0 | 0 |
| IEEE Standard / Without Major Event Days / SAIDI (minutes per year) | 2025 | 979 | 742 | 237 | 0 | 0 |
| IEEE Standard / Without Major Event Days / SAIFI (times per year) | 2022 | 964 | 658 | 306 | 0 | 0 |
| IEEE Standard / Without Major Event Days / SAIFI (times per year) | 2023 | 970 | 669 | 301 | 0 | 0 |
| IEEE Standard / Without Major Event Days / SAIFI (times per year) | 2024 | 974 | 695 | 279 | 0 | 0 |
| IEEE Standard / Without Major Event Days / SAIFI (times per year) | 2025 | 979 | 707 | 272 | 0 | 0 |
| IEEE Standard / Without Major Event Days / CAIDI (minutes per interruption) | 2022 | 964 | 653 | 311 | 0 | 0 |
| IEEE Standard / Without Major Event Days / CAIDI (minutes per interruption) | 2023 | 970 | 666 | 304 | 0 | 0 |
| IEEE Standard / Without Major Event Days / CAIDI (minutes per interruption) | 2024 | 974 | 693 | 281 | 0 | 0 |
| IEEE Standard / Without Major Event Days / CAIDI (minutes per interruption) | 2025 | 979 | 703 | 276 | 0 | 0 |
| IEEE Standard / Loss of Supply Removed (With Major Event Days) / SAIDI (minutes per year) | 2022 | 964 | 626 | 338 | 0 | 0 |
| IEEE Standard / Loss of Supply Removed (With Major Event Days) / SAIDI (minutes per year) | 2023 | 970 | 634 | 336 | 0 | 0 |
| IEEE Standard / Loss of Supply Removed (With Major Event Days) / SAIDI (minutes per year) | 2024 | 974 | 644 | 330 | 0 | 0 |
| IEEE Standard / Loss of Supply Removed (With Major Event Days) / SAIDI (minutes per year) | 2025 | 979 | 661 | 318 | 0 | 0 |
| IEEE Standard / Loss of Supply Removed (With Major Event Days) / SAIFI (times per year) | 2022 | 964 | 592 | 372 | 0 | 0 |
| IEEE Standard / Loss of Supply Removed (With Major Event Days) / SAIFI (times per year) | 2023 | 970 | 597 | 373 | 0 | 0 |
| IEEE Standard / Loss of Supply Removed (With Major Event Days) / SAIFI (times per year) | 2024 | 974 | 614 | 360 | 0 | 0 |
| IEEE Standard / Loss of Supply Removed (With Major Event Days) / SAIFI (times per year) | 2025 | 979 | 629 | 350 | 0 | 0 |
| IEEE Standard / Loss of Supply Removed (With Major Event Days) / CAIDI (minutes per interruption) | 2022 | 964 | 579 | 385 | 0 | 0 |
| IEEE Standard / Loss of Supply Removed (With Major Event Days) / CAIDI (minutes per interruption) | 2023 | 970 | 588 | 382 | 0 | 0 |
| IEEE Standard / Loss of Supply Removed (With Major Event Days) / CAIDI (minutes per interruption) | 2024 | 974 | 601 | 373 | 0 | 0 |
| IEEE Standard / Loss of Supply Removed (With Major Event Days) / CAIDI (minutes per interruption) | 2025 | 979 | 612 | 367 | 0 | 0 |
| IEEE Standard / Number of Customers | 2022 | 964 | 719 | 245 | 0 | 0 |
| IEEE Standard / Number of Customers | 2023 | 970 | 736 | 234 | 0 | 0 |
| IEEE Standard / Number of Customers | 2024 | 974 | 749 | 225 | 0 | 0 |
| IEEE Standard / Number of Customers | 2025 | 979 | 759 | 220 | 0 | 0 |
| IEEE Standard / Highest Dist. Voltage | 2022 | 964 | 701 | 263 | 0 | 0 |
| IEEE Standard / Highest Dist. Voltage | 2023 | 970 | 720 | 250 | 0 | 0 |
| IEEE Standard / Highest Dist. Voltage | 2024 | 974 | 734 | 240 | 0 | 0 |
| IEEE Standard / Highest Dist. Voltage | 2025 | 979 | 745 | 234 | 0 | 0 |
| IEEE Standard / Outages Recorded Automatically | 2022 | 964 | 0 | 0 | 245 | 719 |
| IEEE Standard / Outages Recorded Automatically | 2023 | 970 | 0 | 0 | 236 | 734 |
| IEEE Standard / Outages Recorded Automatically | 2024 | 974 | 0 | 0 | 225 | 749 |
| IEEE Standard / Outages Recorded Automatically | 2025 | 979 | 0 | 0 | 221 | 758 |
| Other Standard / All Events (With Major Event Days) / SAIDI (minutes per year) | 2022 | 964 | 241 | 723 | 0 | 0 |
| Other Standard / All Events (With Major Event Days) / SAIDI (minutes per year) | 2023 | 970 | 231 | 739 | 0 | 0 |
| Other Standard / All Events (With Major Event Days) / SAIDI (minutes per year) | 2024 | 974 | 222 | 752 | 0 | 0 |
| Other Standard / All Events (With Major Event Days) / SAIDI (minutes per year) | 2025 | 979 | 214 | 765 | 0 | 0 |
| Other Standard / All Events (With Major Event Days) / SAIFI (times per year) | 2022 | 964 | 216 | 748 | 0 | 0 |
| Other Standard / All Events (With Major Event Days) / SAIFI (times per year) | 2023 | 970 | 207 | 763 | 0 | 0 |
| Other Standard / All Events (With Major Event Days) / SAIFI (times per year) | 2024 | 974 | 200 | 774 | 0 | 0 |
| Other Standard / All Events (With Major Event Days) / SAIFI (times per year) | 2025 | 979 | 194 | 785 | 0 | 0 |
| Other Standard / All Events (With Major Event Days) / CAIDI With MED | 2022 | 964 | 213 | 751 | 0 | 0 |
| Other Standard / All Events (With Major Event Days) / CAIDI With MED | 2023 | 970 | 205 | 765 | 0 | 0 |
| Other Standard / All Events (With Major Event Days) / CAIDI With MED | 2024 | 974 | 199 | 775 | 0 | 0 |
| Other Standard / All Events (With Major Event Days) / CAIDI With MED | 2025 | 979 | 193 | 786 | 0 | 0 |
| Other Standard / Without Major Event Days / SAIDI (minutes per year) | 2022 | 964 | 202 | 762 | 0 | 0 |
| Other Standard / Without Major Event Days / SAIDI (minutes per year) | 2023 | 970 | 196 | 774 | 0 | 0 |
| Other Standard / Without Major Event Days / SAIDI (minutes per year) | 2024 | 974 | 193 | 781 | 0 | 0 |
| Other Standard / Without Major Event Days / SAIDI (minutes per year) | 2025 | 979 | 189 | 790 | 0 | 0 |
| Other Standard / Without Major Event Days / SAIFI (times per year) | 2022 | 964 | 178 | 786 | 0 | 0 |
| Other Standard / Without Major Event Days / SAIFI (times per year) | 2023 | 970 | 172 | 798 | 0 | 0 |
| Other Standard / Without Major Event Days / SAIFI (times per year) | 2024 | 974 | 171 | 803 | 0 | 0 |
| Other Standard / Without Major Event Days / SAIFI (times per year) | 2025 | 979 | 169 | 810 | 0 | 0 |
| Other Standard / Without Major Event Days / CAIDI Without MED | 2022 | 964 | 169 | 795 | 0 | 0 |
| Other Standard / Without Major Event Days / CAIDI Without MED | 2023 | 970 | 165 | 805 | 0 | 0 |
| Other Standard / Without Major Event Days / CAIDI Without MED | 2024 | 974 | 166 | 808 | 0 | 0 |
| Other Standard / Without Major Event Days / CAIDI Without MED | 2025 | 979 | 161 | 818 | 0 | 0 |
| Other Standard / Number of Customers | 2022 | 964 | 245 | 719 | 0 | 0 |
| Other Standard / Number of Customers | 2023 | 970 | 232 | 738 | 0 | 0 |
| Other Standard / Number of Customers | 2024 | 974 | 225 | 749 | 0 | 0 |
| Other Standard / Number of Customers | 2025 | 979 | 218 | 761 | 0 | 0 |
| Other Standard / Inactive Accounts Included | 2022 | 964 | 0 | 0 | 721 | 243 |
| Other Standard / Inactive Accounts Included | 2023 | 970 | 0 | 0 | 736 | 234 |
| Other Standard / Inactive Accounts Included | 2024 | 974 | 0 | 0 | 747 | 227 |
| Other Standard / Inactive Accounts Included | 2025 | 979 | 0 | 0 | 761 | 218 |
| Other Standard / Momentary Interruptions | 2022 | 964 | 1 | 0 | 720 | 243 |
| Other Standard / Momentary Interruptions | 2023 | 970 | 0 | 0 | 736 | 234 |
| Other Standard / Momentary Interruptions | 2024 | 974 | 0 | 0 | 747 | 227 |
| Other Standard / Momentary Interruptions | 2025 | 979 | 0 | 0 | 759 | 220 |
| Other Standard / Highest Dist. Voltage | 2022 | 964 | 238 | 726 | 0 | 0 |
| Other Standard / Highest Dist. Voltage | 2023 | 970 | 225 | 745 | 0 | 0 |
| Other Standard / Highest Dist. Voltage | 2024 | 974 | 220 | 754 | 0 | 0 |
| Other Standard / Highest Dist. Voltage | 2025 | 979 | 214 | 765 | 0 | 0 |
| Other Standard / Outages Recorded Automatically | 2022 | 964 | 0 | 0 | 720 | 244 |
| Other Standard / Outages Recorded Automatically | 2023 | 970 | 0 | 0 | 737 | 233 |
| Other Standard / Outages Recorded Automatically | 2024 | 974 | 0 | 0 | 748 | 226 |
| Other Standard / Outages Recorded Automatically | 2025 | 979 | 0 | 0 | 760 | 219 |


Other text values in the metric columns:

| column | value | rows |
|---|---|---|
| IEEE Standard / Outages Recorded Automatically | Y | 2,230 |
| Other Standard / Inactive Accounts Included | N | 808 |
| IEEE Standard / Outages Recorded Automatically | N | 730 |
| Other Standard / Outages Recorded Automatically | Y | 493 |
| Other Standard / Momentary Interruptions | F | 431 |
| Other Standard / Outages Recorded Automatically | N | 429 |
| Other Standard / Momentary Interruptions | L | 375 |
| Other Standard / Momentary Interruptions | O | 118 |
| Other Standard / Inactive Accounts Included | Y | 114 |


### Retail sales and customers

| year | rows | utilities | Part A | Part B | Part C | Part D | "." in total customers | customers (Parts A, B, D) |
|---|---|---|---|---|---|---|---|---|
| 2022 | 2,842 | 1,535 | 1,774 | 907 | 76 | 85 | 0 | 160,595,614 |
| 2023 | 2,832 | 1,538 | 1,825 | 853 | 76 | 78 | 0 | 162,017,023 |
| 2024 | 2,828 | 1,523 | 1,836 | 834 | 73 | 85 | 0 | 163,921,931 |
| 2025 | 2,880 | 1,535 | 1,875 | 840 | 74 | 91 | 82 | 165,744,407 |


Customers come from `TOTAL / Customers / Count`. The sheet footnote says to add Parts A, B and D for customers and to leave out 'Behind the Meter' owners. EIA's Adjustment rows (utility 99999) have a blank owner and stay in, because they stand for small utilities on the short form.


### Joins

| year | reliability utility-states | found in sales | with IEEE SAIDI without MED | sales customers | customers of SAIDI reporters | match % | customer coverage % |
|---|---|---|---|---|---|---|---|
| 2022 | 964 | 959 | 696 | 160,595,614 | 107,532,462 | 99.48 | 66.96 |
| 2023 | 970 | 965 | 709 | 162,017,023 | 108,680,015 | 99.48 | 67.08 |
| 2024 | 974 | 969 | 730 | 163,921,931 | 110,261,744 | 99.49 | 67.26 |
| 2025 | 979 | 974 | 742 | 165,744,407 | 111,760,913 | 99.49 | 67.43 |


State codes not in `state_regions.csv`: AS, GU, MP.


Customer counts by state for 2024, joined on the state code. EAGLE-I is the sum of its 2024 `total_customers` and MCC the sum of `MCC.csv`, both over the counties each file lists. 53 states compared. EAGLE-I is within 10% of EIA in 40 states, more than 10% lower in 3 and more than 10% higher in 10. Nationally it holds 1.078 times the EIA count. MCC is within 10% in 49 states and holds 0.942 times the EIA count.


States where EAGLE-I differs from EIA by more than 10%:

| state | EIA customers 2024 | EAGLE-I total_customers 2024 | EAGLE-I / EIA | MCC | MCC / EIA |
|---|---|---|---|---|---|
| AK | 356,597 | 267,310 | 0.75 | 335,515 | 0.94 |
| NE | 1,131,588 | 977,635 | 0.86 | 1,036,741 | 0.92 |
| DC | 345,680 | 308,844 | 0.89 | 325,122 | 0.94 |
| OK | 2,197,270 | 2,481,257 | 1.13 | 2,066,485 | 0.94 |
| DE | 531,590 | 627,374 | 1.18 | 508,412 | 0.96 |
| FL | 11,746,863 | 14,032,596 | 1.20 | 11,192,057 | 0.95 |
| VA | 4,103,962 | 4,915,491 | 1.20 | 3,962,973 | 0.97 |
| NC | 5,827,707 | 7,115,460 | 1.22 | 1,821,437 | 0.31 |
| SD | 516,156 | 658,178 | 1.27 | 471,806 | 0.91 |
| MO | 3,347,315 | 4,321,653 | 1.29 | 2,892,799 | 0.86 |
| HI | 484,669 | 668,078 | 1.38 | 504,268 | 1.04 |
| SC | 2,991,209 | 5,758,961 | 1.93 | 2,832,284 | 0.95 |
| MA | 3,273,330 | 6,799,970 | 2.08 | 3,298,434 | 1.01 |


County level, in the states where EAGLE-I is more than 1.5 times EIA:

| state | counties with both values | EAGLE-I more than 1.5x MCC | median EAGLE-I / MCC | largest county | its EAGLE-I | its MCC |
|---|---|---|---|---|---|---|
| MA | 14 | 14 | 2.11 | 25025 | 1,666,496 | 947,211 |
| SC | 46 | 41 | 1.99 | 45051 | 636,919 | 259,189 |


Nationally, 749 of 3,051 counties with both values have an EAGLE-I 2024 count above 1.5 times MCC.


### Service territory counties against EAGLE-I (by name, measurement only)

| year | distinct state + county names | match one EAGLE-I county | match two or more | no match | match % |
|---|---|---|---|---|---|
| 2022 | 3,232 | 3,017 | 6 | 209 | 93.35 |
| 2023 | 3,232 | 3,017 | 6 | 209 | 93.35 |
| 2024 | 3,232 | 3,017 | 6 | 209 | 93.35 |
| 2025 | 3,229 | 3,017 | 6 | 206 | 93.43 |


Most common names with no match:

| state | county | utility rows |
|---|---|---|
| AK | Bethel | 10 |
| NE | Custer | 8 |
| NE | Wayne | 7 |
| WY | Goshen | 7 |
| AK | Lake and Peninsula | 6 |
| NE | Banner | 6 |
| AK | Skagway Hoonah Angoon | 5 |
| ND | Billings | 5 |
| NE | Chase | 5 |
| NE | Cheyenne | 5 |
| NE | Clay | 5 |
| NE | Cuming | 5 |
| NE | Frontier | 5 |
| NE | Greeley | 5 |
| NE | Merrick | 5 |


## DOE-417 (OE-417) annual summaries

### Layout

| year | file | title rows | header row | data rows | footer rows | columns | columns without a common name |
|---|---|---|---|---|---|---|---|
| 2022 | 2022_Annual_Summary.xls | 1 | 2 | 390 | 0 | 11 | none |
| 2023 | 2023_Annual_Summary.xls | 1 | 2 | 348 | 0 | 11 | none |
| 2024 | 2024_Annual_Summary.xlsx | 4 | 5 | 622 | 2 | 10 | none |
| 2025 | 2025_Annual_Summary.xlsx | 4 | 5 | 426 | 2 | 10 | none |


Columns are renamed to one set of names here (`date_began`, `area_affected`, and so on). 2024 has no NERC Region column.


### Date and time formats

| year | column | form | rows |
|---|---|---|---|
| 2022 | date began | text mm/dd/yyyy | 390 |
| 2022 | date restored | text mm/dd/yyyy | 334 |
| 2022 | date restored | Unknown | 55 |
| 2022 | date restored | Excel serial number | 1 |
| 2022 | time began | fraction of a day | 390 |
| 2022 | time restored | fraction of a day | 335 |
| 2022 | time restored | Unknown | 55 |
| 2023 | date began | text mm/dd/yyyy | 209 |
| 2023 | date began | Excel serial number | 107 |
| 2023 | date began | blank | 32 |
| 2023 | date restored | text mm/dd/yyyy | 181 |
| 2023 | date restored | Excel serial number | 119 |
| 2023 | date restored | Unknown | 43 |
| 2023 | date restored | other text | 5 |
| 2023 | time began | fraction of a day | 348 |
| 2023 | time restored | fraction of a day | 296 |
| 2023 | time restored | Unknown | 46 |
| 2023 | time restored | other text | 5 |
| 2023 | time restored | text hh:mm | 1 |
| 2024 | date began | text mm/dd/yyyy | 622 |
| 2024 | date restored | text mm/dd/yyyy | 425 |
| 2024 | date restored | other text | 197 |
| 2024 | time began | text hh:mm AM/PM | 622 |
| 2024 | time restored | text hh:mm AM/PM | 425 |
| 2024 | time restored | other text | 197 |
| 2025 | date began | text mm/dd/yyyy | 426 |
| 2025 | date restored | text mm/dd/yyyy | 260 |
| 2025 | date restored | other text | 166 |
| 2025 | time began | text hh:mm AM/PM | 426 |
| 2025 | time restored | text hh:mm AM/PM | 260 |
| 2025 | time restored | other text | 166 |


Restore dates that are not dates:

| year | date restored | rows |
|---|---|---|
| 2022 | Unknown | 53 |
| 2022 | Unknown  | 2 |
| 2023 | Unknown | 39 |
| 2023 | - Unknown | 4 |
| 2023 | Unknown  | 4 |
| 2023 | Unkonwn | 1 |
| 2024 | N/A | 197 |
| 2025 | N/A | 166 |


The form asks the filer to tick a time zone next to each date and time (lines F and G of the DOE-417 instructions), but no summary year carries that column. A UTC time needs the zone of the affected area.


### Unknown and blank values

| year | rows | demand loss Unknown | demand loss blank | customers Unknown | customers blank | customers numeric | customers affected (sum of numeric) |
|---|---|---|---|---|---|---|---|
| 2022 | 390 | 98 | 0 | 38 | 0 | 352 | 13,178,009 |
| 2023 | 348 | 81 | 0 | 37 | 0 | 311 | 9,761,854 |
| 2024 | 622 | 438 | 0 | 401 | 0 | 219 | 63,166,129 |
| 2025 | 426 | 192 | 0 | 156 | 0 | 264 | 6,152,587 |


### Event types (most common raw values)

| event type | 2022 | 2023 | 2024 | 2025 |
|---|---|---|---|---|
| Vandalism | 80 | 40 | 33 | 2 |
| Weather or natural disaster | 0 | 0 | 102 | 50 |
| Severe Weather | 84 | 33 | 0 | 0 |
| System Operations | 87 | 18 | 0 | 0 |
| Suspicious Activity | 53 | 36 | 0 | 0 |
| Unknown | 0 | 0 | 50 | 25 |
| Other | 0 | 0 | 53 | 13 |
| Other; Additional Information/Comments (limit 250 characters): | 0 | 0 | 19 | 39 |
| Generator loss or failure not due to fuel supply interruption or deficiency or transmission failure.; Additional Information/Comments (limit 250 characters): | 0 | 0 | 16 | 31 |
| - Weather or natural disaster | 0 | 43 | 0 | 0 |
| Generator loss or failure | 0 | 0 | 39 | 0 |
| Transmission Interruption | 27 | 11 | 0 | 0 |
| Additional Information/Comments (limit 250 characters): | 0 | 0 | 9 | 27 |
| Generator loss or failure not due to fuel supply interruption or deficiency or transmission failure. | 0 | 0 | 12 | 24 |
| Weather or natural disaster; Additional Information/Comments (limit 250 characters): | 0 | 0 | 18 | 18 |
| Suspicious activity;   - Aircraft or Unmanned Aerial System (UAS) | 0 | 0 | 11 | 20 |
| Suspicious activity | 4 | 0 | 26 | 0 |
| - Other | 0 | 28 | 0 | 0 |
| - Suspicious activity | 0 | 24 | 0 | 0 |
| Actual Physical Attack/Vandalism | 10 | 13 | 0 | 0 |


### Area affected

| year | events | name at least one county | name states only | name no known state | contain a part that is not a state |
|---|---|---|---|---|---|
| 2022 | 390 | 287 | 103 | 0 | 0 |
| 2023 | 348 | 222 | 88 | 38 | 38 |
| 2024 | 622 | 383 | 239 | 0 | 0 |
| 2025 | 426 | 258 | 168 | 0 | 0 |


Areas that name no known state:

| area affected | events |
|---|---|
| LUMA Energy | 9 |
| Austin Energy | 2 |
| Bonneville Power Administration | 2 |
| Consolidated Edison of New York, Inc. | 2 |
| Consumers Energy Co | 2 |
| Pacificorp | 2 |
| Seminole Electric Cooperative Inc | 2 |
| American Electric Power (Regulated Generation) | 1 |
| Apex Generating Station | 1 |
| First Energy Solutions Corp. | 1 |
| GenOn Energy – New Castle Power LLC | 1 |
| ISO New England | 1 |


County names against EAGLE-I (by state and name, measurement only):

| year | county mentions | match one EAGLE-I county | match two or more | no match | match % |
|---|---|---|---|---|---|
| 2022 | 590 | 585 | 3 | 2 | 99.15 |
| 2023 | 440 | 436 | 2 | 2 | 99.09 |
| 2024 | 616 | 616 | 0 | 0 | 100.00 |
| 2025 | 392 | 389 | 0 | 3 | 99.23 |


County mentions with no match:

| state | county key | mentions |
|---|---|---|
| Puerto Rico | sanjuanmunicipio | 2 |
| Maryland | cityof | 1 |
| Nebraska | kearney | 1 |
| Nebraska | platte | 1 |
| Nebraska | wayne | 1 |
| Virginia | cityof | 1 |

<!-- profile:end -->
