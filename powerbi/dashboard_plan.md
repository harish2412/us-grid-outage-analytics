# Dashboard plan

This is the layout of every page of `us_grid_outages.pbip` as built. `tools/gen.js` holds the same layout as code and `tools/build.js` writes it, so this file is the readable copy (D-155). Positions are x, y, width and height in pixels on a 1920 by 1080 page. The colors, type and interactions are in `design_brief.md`.

## Setup for every page

- Page size is custom, 1920 by 1080. The background is `daylight.svg`, the page color #F6F4EF with a hairline under the header and over the footer.
- The theme is `theme.json`, registered by build.js as `Daylight-<hash>.json`.
- Auto date/time is off under File, Options, Current file, Data load, so Desktop keeps no hidden date tables.
- Header. The title card at 32, 12, 984, 38 reads a title measure. The subtitle at 32, 54, 976, 26. The page navigator at 1024, 22, 804, 40. The ? help card at 1840, 22, 48, 40.
- Chip strip at y 92 to 140. Year chips at 72, 92, 312, 48 and region chips at 464, 92, 620, 48 where a page has them. Reset is 104 by 40 at y 96, right after the last chips (x 1104 on Overview, Hardest hit and Storms, 1152 on Forecast, 1768 on Utilities). The storm key image at 1232, 92, 656, 48 on Overview, 2024 season and Storms.
- Footer. The source line at 32, 1028, 1188, 40, the flag key at 1232, 1028, 596, 40 and the ⓘ notes card at 1840, 1026, 48, 40.
- Cards are visual containers, white with a #E4E0D8 border, 10 pixel corners and a soft shadow.

## Overview

Title measure Title Overview. Year chips pick one year, 2024 by default, shared with Hardest hit.

| Visual | Position | Fields |
|---|---|---|
| Four KPI cards | 32, 152, 452, 124 and every 468 to the right | Cohort Hours per 1k, Customer Hours Lost, Events, Matched to Storm %, each with a Change Label card and a four-year trend column chart on Trend Years |
| Metric chips | 540, 300, 552, 56 | Metric field parameter, hours per 1,000 by default |
| Heat legend | 48, 372, 280, 276 | Map Metric Name, then a bar chart of Heat Legend labels colored by Legend Color |
| Hex map, letter layer | 336, 364, 756, 288 | State FIPS, Hex Label Color, map `us-states-hex-labels.json` |
| Hex map, tiles | 336, 364, 756, 288 | State FIPS, Map Metric Value, Hex Color, map `us-states-hex.json`, state tooltip |
| Metric by grouping | 1124, 288, 764, 372 | Title Metric by Grouping, grouping chips (State, Census region, Storm type), bar chart with Accent Top Color |
| Timeline | 32, 672, 1100, 344 | Month start, Customer Hours Lost stacked by Storm family, a hidden line on Month Label Anchor that carries the Month Label text |
| Ten largest events | 1148, 672, 740, 344 | Storm Icon, County, State abbr, Event start, Customer Hours Lost as bars, Flag Icon, Footnote Markers, Event ID |

The timeline ignores the year chip. Right-click an event in the table to drill through to Event detail.

## 2024 season

Title measure Story Title. The stop chips at 32, 92, 744, 48 pick one of Beryl, Debby, Francine, Helene, Milton and Whole year. Previous and Next buttons sit at 792, 96, 196, 40 and 1000, 96, 196, 40. Each stop bookmark shows only its own pair.

| Visual | Position | Fields |
|---|---|---|
| Caption | 32, 152, 1856, 80 | Story Caption |
| Four cards | 32, 248, 452, 120 and every 468 to the right | Story Customer Hours, Story Events, Story Largest Event with Story Largest Event Hours, Story Matched % |
| County map | 336, 436, 756, 572 | FIPS code, Story Hours per 1k, Story Heat Color, tooltips Story Customer Hours and Story Events |
| Heat legend | 48, 452, 280, 260 | Hours per 1,000 customers |
| Daily columns | 1124, 384, 764, 300 | Date, Story Customer Hours stacked by Storm family |
| Counties that lost the most | 1124, 700, 764, 316 | County, State abbr, Story Customer Hours, Story Hours per 1k, Story Events |

## Hardest hit

Title measure Title Hardest Hit. One year, 2024 by default, shared with Overview.

| Visual | Position | Fields |
|---|---|---|
| Heat legend | 48, 220, 280, 260 | Hours per 1,000 customers |
| Lower 48 map | 336, 204, 756, 540 | FIPS code, Outage Hours per 1k Customers, Hours per 1k Color, county tooltip |
| Alaska inset | 32, 768, 620, 248 | same, map `us-counties-alaska.json` |
| Hawaii inset | 668, 768, 440, 248 | same, map `us-counties-hawaii.json` |
| States, top 15 | 1124, 152, 764, 420 | State, Outage Hours per 1k Customers, top state in teal, state tooltip |
| Counties, top 15 | 1124, 588, 764, 428 | County, State abbr, customers, Outage Hours per 1k Customers on the heat scale, rank, County Count Source |

## Storms

Title measure Title Storms. Year chips take any years and default to all four.

| Visual | Position | Fields |
|---|---|---|
| How long large outages last | 32, 152, 1076, 448 | Storm type, Median Restoration Hours and T90 Hours as a pair, storm tooltip |
| What drives each region | 1124, 152, 764, 448 | Census region, Customer Hours Lost as 100% stacked bars by Storm family |
| Restoration table | 32, 616, 1856, 400 | Storm Icon, Storm type, Storm family, Events, Usable Events, Median Restoration Hours, P90 Restoration Hours, T90 Hours, P90 T90 Hours |

## Event detail

Title measure Title Event. A drill through page on Outage Events[Event ID]. It opens on Allegheny, PA, 42003-202504292015 (D-151). Back sits at 32, 96, 104, 40.

| Visual | Position | Fields |
|---|---|---|
| County and event | 32, 152, 440, 120 | Event County Line, Event ID Line |
| Five cards | 484 to 1888 at y 152 | Event start, Duration hours, Peak customers out, Customer Hours Lost, Storm event type |
| Trust cards | 32, 288, 520, 442 | T90 hours, Overlap hours, Flat reading hours, Empty hours, then Flag Spans Dropout, Flag Spans Feed Gap, Flag Frozen Feed, Flag Implausible and Flag Unverified as Yes or No |
| Peak check | 32, 746, 520, 270 | Event Peak Check, with a note on how a shared feed jump is found |
| County by month | 568, 288, 1320, 400 | Month start, County Customer Hours All Events, Event Month Color |
| Forecast table | 568, 704, 1320, 312 | Model, Prediction at, Remaining P10, P50 and P90, Actual remaining hours |

## Utilities

Title measure Title Utilities. One year, 2025 by default. Size band chips at 1144, 92, 600, 48.

| Visual | Position | Fields |
|---|---|---|
| SAIDI explainer | 32, 152, 1856, 32 | text |
| Twelve furthest above peers | 32, 196, 1232, 500 | Utility name, State abbr, Utility SAIDI vs Peer Median with and without MED |
| Share above twice the peer median | 1280, 196, 608, 500 | Year, Share Above Twice Peer Median with and without MED |
| Every utility | 32, 712, 1636, 304 | Utility name, State abbr, Reporting standard, Size band, customers, SAIDI with and without MED and their ratios on the heat scale |
| Ratio legend | 1684, 712, 204, 304 | Times peer SAIDI |

The share chart ignores the year chip, so it always shows every year.

## Forecast

Title measure Title Forecast. Model chips at 80, 92, 640, 48, LightGBM by default. Target chips at 808, 92, 320, 48, Remaining hours by default.

| Visual | Position | Fields |
|---|---|---|
| Four cards | 32, 152, 452, 120 and every 468 to the right | Forecast p90 Coverage with the one-shift value, Forecast Median Error, Forecast Mean Log Error, Forecast Events |
| Range in words | 32, 288, 1856, 40 | Forecast Range Words |
| p90 by storm type | 32, 344, 1076, 400 | Storm type so far, Forecast p90 Coverage and the one-shift value, with the 90% target line |
| Calibration grid | 1124, 344, 588, 400 | Forecast band by Actual band, Forecast Grid Count shaded by share of the row |
| Grid legend | 1728, 344, 160, 400 | Share of forecast row |
| Every model | 32, 760, 1076, 256 | Model, Forecast Events, Forecast Median Error, Forecast Mean Log Error, coverage with both calibrations |
| What LightGBM relies on | 1124, 760, 764, 256 | Feature, Forecast Importance Rise |

The model table ignores the model chip.

## Equity

Title measure Title Equity. No chips, since the page shows the fixed results of question 6.

| Visual | Position | Fields |
|---|---|---|
| SVI explainer | 32, 100, 1856, 40 | text |
| Finding | 32, 152, 1856, 84 | text with the two ratios |
| Longer than typical, by customers out | 32, 252, 532, 420 | SVI quartile, Longer %, with low and high as dashed lines |
| Longer than typical, by share out | 580, 252, 528, 420 | same |
| Q4 against Q1 | 1124, 252, 764, 236 | View, Events, Strata, Q4 vs Q1 with its interval, Longer gap with its interval |
| How to read this | 1124, 504, 764, 168 | text |
| Median hours by quartile | 32, 688, 1856, 328 | Storm type, Size, Events, Q1 to Q4 median hours |

## Data quality

Title measures Title Quality and Subtitle Quality. No chips.

| Visual | Position | Fields |
|---|---|---|
| Four cards | 32, 152, 452, 120 and every 468 to the right | Checks Passed Text, counties in the fixed cohort, Events Frozen Feed, Events Unverified |
| Counties each year | 32, 288, 920, 360 | Year, Counties Every County and Counties Fixed Cohort as a pair |
| Flags by start year | 968, 288, 920, 360 | Year, Events Spans Dropout, Events Spans Feed Gap, Events Frozen Feed, Events Implausible, Events Empty Slots, Events Unverified |
| Every check with limits | 32, 664, 1856, 304 | Check Status Icon, Layer, Check type, Check name, Table name, Year, Value, Min value, Max value, Description |
| Plateau note | 32, 976, 1856, 40 | text on D-148 and its known misses |

## Tooltip pages

| Page | Size | Visuals |
|---|---|---|
| County tooltip | 480 by 270 | county and state names, Outage Hours per 1k Customers, Events, hours per 1,000 by year with the picked year in teal |
| State tooltip | 480 by 270 | state name, Map Metric Value and Map Metric Name, hours per 1,000 by year |
| Storm tooltip | 480 by 300 | storm type and family, Events, Median Restoration Hours, customer-hours by month in the family color |
| Footnotes tooltip | 720 by 300 | one-cell table with Footnote Text, so long notes wrap |
| Help tooltips | 640 wide, as tall as the text | how to read the page, what each color means, and that Desktop needs Ctrl and click on buttons |

## Bookmarks

- Reset puts every chip on every page back to its default.
- Six stop bookmarks on 2024 season set the stop chip and show that stop's Previous and Next buttons.
