# Test fixtures

These files are a small cut of the real source data, about 550 KB in all. The pytest suite in `tests/` runs the real SQL files on them and checks every result exactly. I built them with `scripts/build_fixtures.py` from the downloads in `data/raw/`, and the files are not edited by hand. D-090 in `docs/decisions.md` explains the design.

## Cases

Each EAGLE-I window keeps every reading of its counties, so the cleaning rules see the same neighbours as in the full run.

| Case | County | Window (UTC) | What it checks |
|---|---|---|---|
| Feed dropout | Harris TX (48201) | 2024-07-07 12:00 to 07-19 23:45 | About 1.1 million out falls to about 2,300 from 00:45 to 01:45 on 07-10 and comes back. These readings are dropouts (D-026). Hurricane Beryl is the largest event of the project. |
| Overcount | Polk TX (48373) | same as Harris | Readings above the 11,122 customers are overcount and readings above twice that are implausible (D-024, D-028). |
| Long flat dropout | Hillsborough FL (12057) | 2024-10-09 06:00 to 10-20 05:45 | 385,261 out falls to 58 for 5.5 hours on 10-12 and comes back. The 8 hour rule for large flat drops catches it (D-078). Hurricane Milton matches NOAA zone events. |
| Nationwide feed gap | Hillsborough FL | same as above | No county reports at 2024-10-17 18:30. The gap sits inside the Milton event and does not split it (D-025, D-038). |
| Spike | Cochise AZ (04003) | 2024-07-03 18:00 to 07-04 03:45 | One reading of 718,642 between readings of 16 and 347 (D-027). |
| Off-grid timestamp | Cook IL (17031) | 2023-03-22 18:00 to 22:45 | The raw 20:31 reading is floored to 20:30 (D-020). |
| Year boundary | St. John the Baptist LA (22095) | 2022-12-30 06:00 to 2023-01-02 05:45 | A dropout at midnight on 1 January uses the last reading of 2022 (D-026). A Thunderstorm Wind event matches the first outage. |
| Heartbeat | Phillips KS (20147) | the 2022 to 2024 windows except Cook's, and the blackout window | A few customers out in every collected slot. Without it, every slot the sample lacks would look like a nationwide feed gap. It never reaches the event threshold. Its 2025 readings put it in the fixed cohort (D-108). |
| Event across New Year | Monongalia WV (54061) | 2024-12-31 06:00 to 2025-01-02 05:45 | An outage that starts on New Year's Eve stays one 32 hour event of 2024 and matches a NOAA Thunderstorm Wind event (D-107). |
| Empty values | Puerto Rico's six regions | 2025-04-15 06:00 to 04-18 23:45 | The April 2025 blackout. Bronze keeps the empty values and silver keeps only their slots. Each region stays one event with 15 empty hours inside it (D-103, D-104). |
| Planning regions | Connecticut's 8 old counties and 9 regions | 2025-05-29 12:00 to 05-30 05:45 | The regions start at 17:00 and the old counties stop by 18:30. The regions take their denominators from the old counties through the Census crosswalk and keep the state total (D-105). |
| 2024 denominators | Puerto Rico's regions and Connecticut's old counties | 2024-01-17 01:15 | One quiet slot gives these counties their 2024 customer counts, so their denominators match the full run. |
| 2025 heartbeat | Danville VA (51590) | the three 2025 windows | Does the heartbeat job in 2025, where Phillips KS misses slots. |

The other inputs match these counties and days.

- `eaglei/metadata/MCC.csv` keeps the MCC rows of the sample counties as published, with the byte order mark, the FIPS codes without leading zeros and the Grand Total row.
- `noaa_storms/` keeps one 2022 Thunderstorm Wind event in 22095, four 2024 Milton events in Hillsborough's zones, one marine zone event that silver leaves out and the 2024 Monongalia storm. For 2025 it keeps two Hartford County storms, one before the switch to planning regions and one after it, which reaches three regions (D-105).
- `nws_zones/2024/bp10se24.dbx` keeps the lines for Harris and Hillsborough's zones. It also keeps lines for the other states the OE-417 sample names, so each state gets the same main time zone and zone count as in the full file (D-064). `nws_zones/2025/bp18mr25.dbx` keeps the same lines from the newest zone file, which sets the OE-417 time zones.
- `oe417/` keeps one 2022 incident across four states, the 2023 LUMA Energy incident in Puerto Rico (D-080) and seven 2024 incidents in Texas and Florida in the weeks of Beryl and Milton. For 2025 it keeps the Puerto Rico filing of the blackout week and the Arizona incident restored a minute before it began (D-109).
- `eia861/2024/` keeps the Florida rows of the reliability and sales files.

The NOAA files are plain CSV here so a diff can show them. The tests gzip them, and turn the EIA-861 and OE-417 CSVs into Parquet, before the bronze loaders read them.

## What differs from the full run

Every silver reading and flag in the windows matches the full DuckDB run, and so does every event outside Hillsborough. A few results differ because the sample holds only a few counties.

- Hillsborough keeps its 2024 count of 735,451 customers. In the full run the EIA-861 state referee moves it to its MCC count of 998,906 (D-058), and that needs every Florida county. Its event threshold is 1,471 here and 1,998 in the full run. So Milton starts at 16:00, not 17:30, and runs to 10-18 23:15 as one 223.25 hour event.
- Cook and St. John the Baptist have no 2024 readings here, so their denominators fall back to MCC.
- Danville keeps its 2024 count of 35,902 customers. The full run uses its MCC count of 56,266 through the Virginia referee (D-058). It stays far below either threshold in the windows.
- Reliability ranks, the fixed cohort and the EAGLE-I side of the OE-417 check only cover the sample counties.

## Sources and credits

- EAGLE-I county outage data from Oak Ridge National Laboratory, Figshare article 24237376 version 4, DOI 10.6084/m9.figshare.24237376.v4. It is licensed under CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/). I kept a subset of rows and did not change any value.
- NOAA National Centers for Environmental Information, Storm Events Database, details files created 2026-11-19 (https://www.ncei.noaa.gov/pub/data/swdi/stormevents/csvfiles/).
- NOAA National Weather Service, zone to county correlation files bp10se24 and bp18mr25 (https://www.weather.gov/gis/ZoneCounty).
- U.S. Department of Energy, Office of Cybersecurity, Energy Security, and Emergency Response, OE-417 annual summaries (https://doe417.pnnl.gov/).
- U.S. Energy Information Administration, a part of the Department of Energy, Form EIA-861 reliability and sales files for 2024 (https://www.eia.gov/electricity/data/eia861/).

NOAA, NWS, DOE and EIA data are works of the U.S. government and are in the public domain.
