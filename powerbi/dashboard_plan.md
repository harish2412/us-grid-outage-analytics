# Dashboard plan

This is how I build the eight report pages of `us_grid_outages.pbip` by hand. The model, measures, theme and backgrounds already exist (D-143 to D-145). Every headline number comes from `docs/findings.md` or `docs/forecast_results.md`, and the measure checks in `measure_checks/` prove the measures return it.

## Setup for every page

- Page size is custom, 1920 by 1080 pixels.
- The page background is the page's SVG from `backgrounds/`, with no transparency and image fit set to Normal. Wallpaper is #0B0F14.
- Each visual sits exactly on its card area. Positions below are x, y, width and height in pixels, from `scripts/powerbi_backgrounds.py`.
- Visual backgrounds are off, since the SVG draws the cards. Titles are on, left aligned, 14 pt.
- The header band, 0 to 96, holds the page title as a text box at 32, 24 with the headline under it, and the navigation buttons on the right. The Title Page measure goes in a card at 32, 64, 900, 28 as the subtitle.
- The filter strip at 32, 104, 1856, 48 holds the synced slicers and the reset button.
- The footnote strip at 32, 1036, 1856, 32 holds a card with Footnote Text, 9 pt, #9AA5B1.
- Turn off Auto date/time under File, Options, Current file, Data load, so Desktop drops its hidden date tables.

## Storm type colors

Color follows the storm type on every page, never its rank. Set these under Data colors wherever Storm type is the legend or the axis. All other types are #6E7A88 and unmatched is #4A5562.

| storm type | color |
|---|---|
| Thunderstorm Wind | #338CED |
| Hurricane (Typhoon) | #E76624 |
| Winter Storm | #00A888 |
| High Wind | #9887EF |
| Tropical Storm | #E24D8B |
| Ice Storm | #0AAC23 |

Single series bars use the theme grey. The amber accent #FFB000 marks one thing per visual, like the selected year or the 90% target line.

## Slicers and navigation

- Year uses Years[Year] as a tile slicer, and Region uses States[Census region] as a dropdown. Both sync across Overview, Where it hits hardest, Storms and restoration, Utility benchmark and Data quality and coverage (View, Sync slicers). The forecast page covers 2025 only, and the equity page all years, so they carry no year slicer.
- The reset button at 1736, 112, 136, 32 runs the bookmark Reset, captured with no slicer selections on the Overview page.
- Eight navigation buttons sit in the header from x 1040, each 100 by 32 at y 32 with a 6 pixel gap, using a page navigation action. The current page's button uses the accent.

## 1. Overview

**Headline:** In 2024 the fixed cohort lost 9,770.1 outage hours per 1,000 customers, 2.00 times 2022.

| visual | position | fields and measures | alt text |
|---|---|---|---|
| Card, customer-hours lost | 32, 168, 452, 128 | Customer Hours Lost, Footnote Markers in the title | Customer-hours lost in the selected years and region. |
| Card, outage events | 500, 168, 452, 128 | Events | Number of county outage events in the selection. |
| Card, fixed cohort | 968, 168, 452, 128 | Fixed Cohort Hours per 1k, Fixed-Cohort Ratio to First Year as the subtitle | Outage hours per 1,000 customers in the counties that report every year. |
| Card, restoration | 1436, 168, 452, 128 | Median Restoration Hours, T90 Hours as the subtitle | Median outage duration and median time to restore 90% of the peak. |
| Line chart, cohort trend | 32, 312, 920, 336 | Axis Years[Year], value Fixed Cohort Hours per 1k, line accent, markers on, data labels on | Fixed cohort outage hours per 1,000 customers by year, 4,896.3 in 2022, 5,210.7 in 2023, 9,770.1 in 2024 and 3,923.3 in 2025. |
| Table, top events | 968, 312, 920, 336 | Outage Events[Event ID], Counties[County], States[State abbr], Outage Events[Event start], Customer Hours Lost, Storm Types[Storm type], Footnote Markers, top 10 by Customer Hours Lost | The ten largest events by customer-hours in the selection with their storm type. |
| Bar chart, metric by grouping | 32, 664, 1076, 360 | Axis Grouping field parameter, value Metric field parameter, title from Title Metric by Grouping, top 15 | The chosen metric for each state, region or storm type. |
| Decomposition tree | 1124, 664, 764, 360 | Analyze Customer Hours Lost, explain by States[Census region], States[State], Storm Types[Storm type], Dates[Month name] | Customer-hours split by region, state, storm type and month. |

Slicers in the filter strip are Year, Region, and the Metric and Grouping field parameters as dropdowns.

**Footnotes:** Footnote Text. Under the trend I add a fixed note that years compare only on the fixed cohort of 3,001 counties (D-108).

## 2. Where it hits hardest

**Headline:** Yancey County, North Carolina lost 497,603.9 hours per 1,000 customers in 2024 after Helene.

| visual | position | fields and measures | alt text |
|---|---|---|---|
| Filled map, counties | 32, 168, 1076, 856 | Location Counties[Map location], color saturation Outage Hours per 1k Customers, sequential from #151B23 to #FFB000, tooltip page 09 | Outage hours per 1,000 customers by county, darker means more. Puerto Rico regions and Connecticut planning regions do not show on the map. |
| Bar chart, state ranks | 1124, 168, 764, 420 | Axis States[State], value Outage Hours per 1k Customers, top 15, sorted descending | States ranked by outage hours per 1,000 customers. |
| Table, county ranks | 1124, 604, 764, 420 | Counties[County], States[State abbr], County Years[Customers], Outage Hours per 1k Customers, County Years[Rank in year], filter County Years[Ranking eligible] is True, top 15 | Rankable counties with the most outage hours per 1,000 customers. |

Year and Region slicers are synced. Use one year at a time for ranks. With several years the measure gives the average per year.

**Footnotes:** Counties under 1,000 customers and Puerto Rico regions are not ranked (D-023, D-042). Three of the 2022 top five use customer counts from MCC.

## 3. Storms and restoration

**Headline:** The median large hurricane outage lasted 178.00 hours, but 90% of its peak was back in 111.75.

| visual | position | fields and measures | alt text |
|---|---|---|---|
| Small multiples column chart, duration | 32, 168, 1232, 500 | Small multiples Storm Types[Storm type], axis Years[Year], value Median Restoration Hours, filter Outage Events[Peak customers out] at least 10,000, Usable Events at least 10, 3 by 3 grid | Median duration of large outages by year for each storm type. |
| Clustered bar, median and T90 | 1280, 168, 608, 500 | Axis Storm Types[Storm type], values Median Restoration Hours and T90 Hours, same filter, sorted by Median Restoration Hours | For each storm type, how long large outages lasted next to how long 90% of the peak took to come back. |
| Table, regional patterns | 32, 684, 764, 340 | States[Census region], Events, Customer Hours Lost, Median Restoration Hours, Matched to Storm % | Events, customer-hours, median duration and storm match share by census region. |
| Table, storm types | 812, 684, 1076, 340 | Storm Types[Storm type], Events, Usable Events, Median Restoration Hours, P90 Restoration Hours, T90 Hours, P90 T90 Hours, same filter | The Q4 table of how long large outages last by storm type. |

**Footnotes:** Large means a peak of 10,000 or more customers out. Possible frozen feeds and events with empty slots are counted but left out of the hours (D-044, D-104). Beryl shows as unmatched because NOAA filed no storm for it.

## 4. Event detail

**Headline:** A drill-through page. With no event chosen it shows Beryl in Harris County, 137,447,054 customer-hours, the largest event of 2022 to 2025.

Drill-through fields are Outage Events[Event ID] and Counties[FIPS code], with Keep all filters on. A back button sits at 1736, 32, 136, 32.

| visual | position | fields and measures | alt text |
|---|---|---|---|
| Card, county | 32, 168, 296, 128 | Counties[County] and States[State abbr] | County and state of the event. |
| Card, start | 344, 168, 296, 128 | Outage Events[Event start] | When the event started, in UTC. |
| Card, hours | 656, 168, 296, 128 | Outage Events[Duration hours], T90 hours as the subtitle | How long the event lasted and how long 90% of the peak took to come back. |
| Card, peak | 968, 168, 296, 128 | Outage Events[Peak customers out] | Most customers out at once. |
| Card, customer-hours | 1280, 168, 296, 128 | Customer Hours Lost | Customer-hours lost in the event. |
| Card, storm | 1592, 168, 296, 128 | Storm Types[Storm type], Outage Events[Overlap hours] as the subtitle | The storm that explains the event, or unmatched. |
| Table, quality flags | 32, 312, 608, 712 | Spans feed gap, Spans dropout, Implausible readings, Possible frozen feed, Flat reading hours, Empty hours, Is unverified, Unverified reason, Ranking eligible, Counties[Denominator source] | Every data quality flag on the event and why. |
| Column chart, county history | 656, 312, 1232, 348 | Axis Dates[Date] by month, value Customer Hours Lost, filter to the county only, with Edit interactions so the event filter does not apply | Customer-hours lost by month in the same county over the four years. |
| Table, forecast range | 656, 676, 1232, 348 | Forecasts[Model], Forecasts[Prediction at], Remaining P10, Remaining P50, Remaining P90, Actual remaining hours | The 2025 forecast of remaining hours two hours into the event, by model, next to what happened. Empty for events before 2025 or out of scope. |

**Footnotes:** Footnote Text, which names Beryl, the unverified Southern California events of January 2025, Puerto Rico regions and Connecticut planning regions when the event is one of them.

## 5. Utility benchmark

**Headline:** Great Lakes Energy Coop ran 24.02 times its peer median SAIDI in 2025, 3.22 times without major event days.

| visual | position | fields and measures | alt text |
|---|---|---|---|
| Scatter, peers | 32, 168, 1232, 520 | X Utility Reliability[SAIDI without MED], Y Utility Reliability[SAIDI with MED], details Utilities[Utility name] and States[State abbr], legend Utility Reliability[Size band], log scale on both axes | Each utility's SAIDI with and without major event days. Points far above the diagonal lose most of their time to storms. |
| Clustered column, share above twice | 1280, 168, 608, 520 | Axis Years[Year], values Share Above Twice Peer Median and Share Above Twice Peer Median without MED | Share of utilities more than twice their peer median, with and without major event days, by year. |
| Table, utilities | 32, 704, 1856, 320 | Utilities[Utility name], States[State abbr], Utility Reliability[Reporting standard], Utility Reliability[Size band], Utility Reliability[Customers], SAIDI with MED, Utility SAIDI vs Peer Median, SAIDI without MED, Utility SAIDI vs Peer Median without MED, sorted by Utility SAIDI vs Peer Median, conditional icon when above 2 | Utilities with their SAIDI against the median of their peers. |

Slicers are Year (pick one), Region and Utility Reliability[Size band]. A peer group needs five utilities.

**Footnotes:** EAGLE-I is county-level, so utility comparisons come only from EIA-861, which utilities report themselves. Peers share the year, reporting standard and size band (D-063, D-074).

## 6. Restoration forecast

**Headline:** Two hours into a 2025 outage, the p90 forecast held the real remaining time for 92.0% of clean events, with a median miss of 1.30 hours.

| visual | position | fields and measures | alt text |
|---|---|---|---|
| Card, coverage | 32, 168, 452, 128 | Forecast p90 Coverage, Forecast p90 Coverage One Shift as the subtitle | Share of events whose real hours came at or under the p90 forecast. The target is 90%. |
| Card, median error | 500, 168, 452, 128 | Forecast Median Error | Median gap in hours between the middle forecast and what happened. |
| Card, events | 968, 168, 452, 128 | Forecast Events | Number of 2025 events scored. |
| Slicers, model and target | 1436, 168, 452, 128 | Forecasts[Model] as a dropdown, Forecast Target[Target] as tiles | Pick a model and what it predicts. LightGBM is used when no model is picked. |
| Scatter, predicted and actual | 32, 312, 1232, 400 | X Remaining P50, Y Actual remaining hours, details Outage Events[Event ID], log scale, a y equals x line in grey, sampling off and top 3,500 points by Customer Hours Lost | Forecast against real remaining hours for each event. Points above the line ran longer than predicted. |
| Bar chart, coverage by storm | 1280, 312, 608, 400 | Axis Forecasts[Storm type so far], values Forecast p90 Coverage and Forecast p90 Coverage One Shift, constant line at 0.9 in accent | p90 coverage by storm type with the storm's own calibration and with one calibration for all. |
| Key influencers | 32, 728, 1232, 296 | Analyze Forecasts[Actual remaining hours], explain by Forecasts[Storm type so far], Forecasts[Census region], Forecasts[Size band] | What pushes remaining hours up. |
| Bar chart, importance | 1280, 728, 608, 296 | Axis Forecast Importance[Feature], value Forecast Importance[Log error rise], filter Predicts is remaining, top 10 | Which inputs LightGBM relies on most, by how much the error grows when each is shuffled. |

A page filter keeps Forecasts[Is suspect] False, so the page shows clean events like the published results.

**Footnotes:** Coverage is judged on clean events, without possible frozen feeds or empty slots (D-136). Storm types with fewer than 100 calibration events use the shift of all events (D-140). The model card is `docs/model_card_restoration.md`.

## 7. Equity

**Headline:** I find no consistent link between social vulnerability and restoration time. The most vulnerable quartile's median is 0.95 times the least vulnerable one's, with a 95% interval of 0.88 to 1.00.

| visual | position | fields and measures | alt text |
|---|---|---|---|
| Text box, the null result | 32, 168, 1856, 128 | Static text. No consistent link. Measured by peak, the most vulnerable quartile is 0.95 times the least (0.88 to 1.00). Measured by share out, 1.06 times (0.95 to 1.12). The two point in opposite directions. | The equity question has a null result. |
| Line and error bars, quartiles | 32, 312, 920, 400 | SVI Restoration rows where Part is quartile, axis SVI quartile, legend View, value Longer %, error bars Longer low and Longer high | Share of outages longer than typical for their storm and size, by SVI quartile, near 50% in every quartile. |
| Clustered bar, Q4 against Q1 | 968, 312, 920, 400 | SVI Restoration rows where Part is contrast, axis View, value Q4 vs Q1 with error bars Q4 vs Q1 low and high, constant line at 1 | The most vulnerable quartile against the least, with intervals that include no difference. |
| Table, strata | 32, 728, 1856, 296 | SVI Restoration rows where Part is strata, Storm type, Size, Q1 to Q4 median hours | Median hours by quartile in the largest groups of storm type and size. |

No year or region slicer. The results are fixed outputs of Q6.

**Footnotes:** SVI 2022 has no rank for 12 rankable counties, the old Connecticut counties, the Virgin Islands and Valdez-Cordova. Intervals come from resampling counties (D-127).

## 8. Data quality and coverage

**Headline:** All 138 quality checks with limits passed in the latest run, 42 bronze, 34 silver and 62 gold.

| visual | position | fields and measures | alt text |
|---|---|---|---|
| Card, checks | 32, 168, 452, 128 | Count of Quality Checks[Check name] where Passed is True | Checks with limits that passed in the latest run of each layer. |
| Card, counties | 500, 168, 452, 128 | Year Totals[Counties reporting] where County set is fixed_cohort | Counties that report in every study year. |
| Card, flagged events | 968, 168, 452, 128 | Events with Outage Events[Possible frozen feed] True | Events whose feed repeated one reading for more than 24 hours. |
| Card, unverified | 1436, 168, 452, 128 | Events with Outage Events[Is unverified] True, Unverified reason as the tooltip | Events kept in the data but marked unverified. |
| Clustered column, coverage | 32, 312, 920, 340 | Axis Years[Year], legend Year Totals[County set], value Year Totals[Counties reporting] | Counties reporting each year, all counties against the fixed cohort. |
| Stacked column, flags | 968, 312, 920, 340 | Axis Years[Year], values Events filtered to each flag, Spans dropout, Spans feed gap, Possible frozen feed, Implausible readings, Empty hours above 0 | Events per year that carry each data quality flag. |
| Table, checks | 32, 668, 1856, 356 | Quality Checks[Layer], Check type, Check name, Table name, Year, Value, Min value, Max value, Passed, Description, conditional color on Passed | Every check of the latest run with its value and limits. |

**Footnotes:** Coverage grew over the years, so only the fixed cohort compares years (D-108). Gold rows without a pass or fail are footnote counts.

## Report page tooltip

Page 09, 480 by 270 pixels, background `09_county_tooltip.svg`, set as a tooltip page with Counties[FIPS code] as its field. The map, the county table and the top events table use it.

- Title text box at 16, 12 with Counties[County] and States[State abbr].
- Card at 16, 44, 220, 56 with Outage Hours per 1k Customers.
- Card at 244, 44, 220, 56 with Events.
- Line chart at 16, 112, 448, 142 with axis Dates[Date] by month and value Customer Hours Lost, the mini county timeline.

## Bookmarks and story mode

- Reset, on Overview with every slicer cleared, used by the reset button.
- Story 1 to Story 6 walk through the findings in order, each a bookmark with a short text box in the header.
  1. Overview with no filters. Outages doubled in 2024 on the fixed cohort.
  2. Where it hits hardest with 2024 picked. Helene's counties in North Carolina top the ranks.
  3. Storms and restoration. Hurricanes and ice storms take longest, and most of an event is tail.
  4. Event detail on Beryl in Harris County, the largest event and an unmatched one.
  5. Utility benchmark with 2025 picked. Great Lakes Energy Coop after the March ice storm.
  6. Restoration forecast. The p90 holds for 92.0% of clean events.
- A Story button in the header starts at Story 1, and Next and Back buttons step through the group.

## Performance and accessibility

- Run Performance analyzer on every page after the first refresh. Each visual should finish in about 2 seconds. In the model the slowest measure checks took 1.8 seconds for 50 forecast values and 1.2 seconds for the utility shares of four years.
- If the forecast scatter is slow, keep the top 3,500 points and leave sampling off so outliers stay visible.
- Every visual has the alt text above. Tab order follows the reading order, header, filter strip, then cards from top left.
- Text is #E8EDF2 or #9AA5B1 on #151B23, both well above 4.5 to 1. Storm colors have at least 3 to 1 against the cards, and every chart with color also has labels or a legend, so color never carries meaning alone.
- Screenshots of the finished pages go in `screenshots/`, one PNG per page named like the backgrounds.
