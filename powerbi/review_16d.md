# Independent review of the report

I reviewed the nine report pages, the four tooltip pages and the nine help pages as if someone else had built them. Every number below comes from a check I ran during this review. I ran DAX queries against the model open in Power BI Desktop and DuckDB queries on the exports in `data/gold_exports/`. Where a number is on screen, I compared it with a fresh screenshot of the open Desktop window.

Desktop reported unsaved changes during the review. I never reloaded it. The screenshots show the window as it was left, so Overview is on 2025 and Event detail shows the Los Angeles event from a drill-through.

Ratings
- **Must fix** means a wrong number, a false claim or a failed accessibility rule.
- **Should fix** means a reader can be misled or slowed down.
- **Nice to have** means polish.

## Summary

| ID | Finding | Rating |
|---|---|---|
| A1 | The Utilities "12 large utilities" chart drops every utility that reports in more than one state | Must fix |
| A2 | After a drill-through, the Event detail county history shows only the event, 1 month instead of 48 | Must fix |
| B1 | Three headlines change their number after a click but keep wording that hides the click | Must fix |
| D1 | Heat bin 4 `#D5621C` gives 3.93 to 1 with the dark text on it | Must fix |
| D2 | The Storms region chart alt text claims tropical storms lead in the Territory. Thunderstorms do | Must fix |
| B2 to B5, C1 to C5, D3, F1, F2, F4, F5, F7, G1 | Scope words, palettes, cut labels, jargon, map zoom, day axis, labels, empty space, check runner, README | Should fix |
| The rest | Polish listed in each section | Nice to have |

My recommendation is to fix all must fix and should fix items now. I would also build two new pages, a restoration calculator (H1) and a Seasons page (H2), and add an "against similar outages" card to Event detail (H10).

## A. Accuracy

### The ten measure checks against the live model

I ran each `.dax` file in `powerbi/measure_checks/` against the open model and compared the result with its expected CSV by position. Numbers had to match within 1e-9 and text exactly.

| Check | Rows | Result |
|---|---|---|
| 01 year totals | 4 | Match |
| 02 top events | 20 | Match |
| 03 state hours per 1,000 | 20 | Match |
| 04 county hours per 1,000 | 20 | Match |
| 05 restoration by storm | 19 | Match |
| 06 utility share | 4 | Match |
| 07 utility worst | 10 | Match |
| 08 forecast models | 10 | Match |
| 09 forecast by storm | 24 | Match |
| 10 report numbers | 65 | Match |
| All | 196 | All match in 20 s |

To prove the comparison can fail, I changed 9770.1 to 9770.2 in a copy of one expected file and deleted a row of check 02. It flagged both.

### On-screen numbers that no check covers

| # | Page | Number on screen | How I checked | Result |
|---|---|---|---|---|
| V1 | Hardest hit | State bars 2024, ranks 6 to 15, FL 22,581.1 down to VT 10,264.9 | DuckDB on `fct_state_year` | Match |
| V2 | Hardest hit | County table 2024, ranks 6 to 12, Jefferson GA 222,885.0 down to Pierce 170,227.5 | DuckDB on `fct_county_year` | Match |
| V3 | 2024 season | Beryl stop table, Harris 137,447,054 and 75,202.8 down to Walker 1,159,061 and 31,982.0 | DuckDB on the events export | Match |
| V4 | Event detail | Default event T90 117.5, overlap 1.0, flat 0.5, empty 0.0, the five flags, and the five forecast rows (LightGBM 19.95, 53.97 and 148.93 against 193.75 actual) | DuckDB on the events and predictions exports | Match |
| V5 | Forecast | All 49 cells of the calibration grid, total 62,052 | DuckDB on the predictions export | Match |
| V6 | Data quality | Flag counts by year, dropout 5,965, 5,153, 5,299 and 4,343 (20,760), feed gap 1,117, frozen 333, implausible 16, empty 1,091, unverified 6 | DuckDB on the events export | Match |
| V7 | Data quality | Counties reporting 3,049, 3,051, 3,053 and 3,028 against the cohort of 3,001 | DuckDB on `fct_county_year`, Puerto Rico regions left out as in findings Q2 | Match |
| V8 | Storms | Region shares of large outage customer-hours, all 20 family shares of 5% or more | DuckDB and a DAX query, which agree on every share | Match |
| V9 | Utilities | Peer median 183.2 for IEEE 100k to 1M in 2025, Kentucky Power 4.97 and 3.83, Consumers 3.78 and 1.40, Omaha 3.05 and 1.00, City of Milan 112.04 | DuckDB on the utility exports | Match |
| V10 | Data quality | Headline 138 of 138 checks with limits passed, 194 in all (bronze 42, silver 34, gold 118) | DuckDB on `quality_results.csv` | Match |
| V11 | 2024 season | Whole year table, Harris 179 events and 171,528,225, Pinellas 184 and 52,313,083, Hillsborough 110 and 38,503,403, Greenville 129 and 34,304,110 | DuckDB on the events export | Match |
| V12 | Forecast | Headline 92.0% by default, 90.9% after a Blizzard click and 89.3% after a Heavy Snow click, the same as the dot labels | DAX with the page filter on clean outages | Match |
| V13 | Several | Numbers in alt text. Hurricane 178.00 and 111.75 hours, utility shares 25.9% to 27.8% and 19.2% to 21.3%, Equity 0.95 (0.88 to 1.00) and 1.06 (0.95 to 1.12) | DAX | Match |

I also compared the LightGBM importance bars with `docs/forecast_results.md` and the Equity tables with findings Q6 by eye. They agree, but that is a comparison with a document, not a query.

Numbers that no check covers after this review are the map and hex colors, the daily chart on 2024 season, the stop tables other than Beryl and Whole year, the Overview bars when grouped by region or storm type, the state and county tooltips, and the Utilities worst 12 chart. I propose adding the fixed worst 12 rows, the Storms region shares and the new views to check 10.

### A1. The worst 12 utilities chart drops multi-state utilities (must fix)

The chart ranks with a Top N filter on `Utilities[Utility name]`. Power BI works out `Utility SAIDI vs Peer Median` at the name level for that filter. For a utility that reports in several states the measure is blank at that level, so the filter drops it. I confirmed this with DAX. Kentucky Power gives 4.97 and Great Lakes 24.02 at the name level, while Appalachian Power Co, Avista Corp and Indiana Michigan Power Co give blank.

By name and state, four rows qualify (100,000 or more customers and more than twice the peer median) and are missing from the chart.

| Utility | State | Customers | Times peer median |
|---|---|---|---|
| Appalachian Power Co | VA | 553,079 | 6.09 |
| Appalachian Power Co | WV | 417,331 | 5.65 |
| Avista Corp | ID | 148,201 | 5.31 |
| Indiana Michigan Power Co | MI | 132,525 | 5.09 |

In their place the chart shows rows that should rank lower, from First Electric 3.53 down to Omaha 3.05. Check 07 passes because it tests the measure, not the visual's filter.

Fix. Name and state is unique in every year (961, 968, 972 and 977 rows, the same count as utility number and state). I would add a column `Utility Reliability[Utility and state]` and rank on it. The chart then shows Great Lakes 24.02 down to Consumers 3.78, the findings Q5 list plus two. Its 12 rows go into check 10.

### A2. Event detail loses the county history after a drill-through (must fix)

The page opens with only the Event ID filter, so the default view is fine. A real drill-through keeps all filters by default. It brings along the source row's `Event start` and the year chip. On the Los Angeles screenshot the chart titled "by month, 2022 to 2025" has a single bar. DAX gives 48 months for the Event ID alone, 12 months with the year chip, and 1 month with the row's Event start.

Fix. Turn off "keep all filters" on the Event detail page so only the Event ID passes. Also make `County Customer Hours All Events` ignore event and year filters, so the chart holds even if a filter slips through. I can test the measure with DAX. The click itself needs a check in Desktop.

## B. Honesty of the visuals

### B1. Headlines that hide a click (must fix)

| Page | Click | What the headline says | Why it misleads |
|---|---|---|---|
| Overview | A hex tile, Texas in 2024 | "2024 was the worst year, 20,795.5 hours per 1,000 customers, 8.48 times 2022" | 20,795.5 is the Texas number, but the text reads as national. The bar title says "all states and territories". A click on a state bar instead gives "in Texas", because the hex map filters `State FIPS` and the text only looks at `State` |
| Hardest hit | Harris on the county map | "Harris, TX lost the most, 93,849.9 hours per 1,000 customers in 2024" | Harris is not the 2024 leader. V2 alone has six counties above 170,000 |
| Forecast | A Heavy Snow dot | "LightGBM's p90 held for 89.3% of clean 2025 outages" | 89.3% is Heavy Snow only |

Fix. `Selected Region Text` should notice a filter on any state column. `Title Hardest Hit` should say "had", with no "lost the most", when one county is picked. `Title Forecast` should name the storm type when one is picked.

### B2. Utilities headline scope (should fix)

The headline "Great Lakes Energy Coop ran 24.02 times its peers' SAIDI in 2025" holds only among utilities with 100,000 or more customers. The table below starts with City of Milan at 112.04. The headline should say "Of utilities with 100,000+ customers".

### B3. The Territory bar in the Storms region chart (should fix)

Thunderstorms take 48.7% of large outage customer-hours in the Territory and tropical storms only 8.6%. Of the Territory's large outage Thunderstorm Wind customer-hours, 83.4% come from events that started between 2022-09-17 and 2022-09-30, the days of Fiona. NOAA filed Fiona for Puerto Rico as Thunderstorm Wind and Flash Flood (findings Q1). The chart needs that note, or readers will think Puerto Rico's worst outages were thunderstorms.

### B4. The forecast grid uses the outage palette (should fix)

Everywhere else, orange and brown mean more outage, so worse. On the calibration grid the darkest cells sit on the diagonal, where the forecast was about right. I would switch the grid to a single teal ramp, which also removes bin 4 from that page.

### B5. Event detail forecast table bars (should fix)

The Actual hours bars are the same length in every row because the actual value is one number. In the default event, Ridge's p90 of 5,021.25 sets the scale, so the other models get slivers. I would remove the data bars from this table and keep the numbers.

### B6. Smaller honesty points (nice to have)

- The Overview card "Customer-hours lost, every county" shows an every-county number above fixed cohort bars. The change line says "in the fixed cohort", but the bars do not. A small caption "bars and change use the fixed cohort" would close that gap.
- "Ten largest events" filters by the picked year and regions but does not say so. It should read "Ten largest events, 2025".
- The Storms headline can name unmatched outages as a storm type. In the Territory in 2023 it reads "unmatched outages last longest, 8.13 hours". It should skip unmatched, as the Q4 text does.
- Median restoration hours bins step every 15 minutes (1.25, 1.50, 1.75 and 2.00). That is the data's resolution, but it can make 45 minutes look dramatic. The key title should say "15-minute steps".

### Checked and kept

- The 5% stop rule is in the footer, and the Beryl stop shows 1.0% matched (check 10), so the gap is visible and footnoted [1].
- The 125M label threshold plus Elliott labels names, not values. Every labelled month is in check 10.
- The forecast dot plot runs 85% to 97%. Dots with a 90% target line do not need a zero baseline. Every bar and column chart I checked starts at zero.

## C. Clarity

### Five-second test

| Page | What a reader gets in five seconds | Pass | Main issue |
|---|---|---|---|
| Overview | 2025 vs 2022 in hours per 1,000, where it was worst, the largest events | Yes | Title of the event table lacks the year |
| 2024 season | The picked storm, its loss and its counties | Partly | The map shows the whole country for a Texas storm (F1) |
| Hardest hit | Which county and state lost the most per 1,000 | Yes | The Count column is mostly empty and unexplained |
| Storms | Hurricanes take longest, what drives each region | Yes | "Q4 table of the findings" and "unmatched" in lower case |
| Event detail | One event, its size and whether to trust it | Partly | The peak check reason is cut off. The history breaks after a drill-through (A2) |
| Utilities | Which large utilities trail their peers | Partly | A1 and B2 |
| Forecast | The p90 holds about 92% of the time | Partly | p10, p50, p90 and "clean" are explained only in a line under the cards. Model chips use code names |
| Equity | No consistent link to social vulnerability | Partly | "Q4 outages run 0.95 times Q1" reads like question 4 |
| Data quality | Every gate check passed | Yes | Subtitle sits in a white box unlike other pages |

### Findings

| ID | Finding | Rating |
|---|---|---|
| C1 | "Q4" means an SVI quartile on Equity and question 4 on Storms. "Q6" means question 6. I would write "most vulnerable quarter of counties" and drop the question numbers from subtitles | Should fix |
| C2 | Decision IDs such as D-131, D-136 and D-147 sit in subtitles. They belong in footers and tooltips | Should fix |
| C3 | Model chips and the model tables use `baseline`, `lightgbm`, `random_forest`, `ridge` and `xgboost_aft`. They should read Baseline, LightGBM, Random forest, Ridge and XGBoost AFT, the names the headline already uses | Should fix |
| C4 | Cut text. The Forecast card label "Calibrated per storm type" loses its descenders. The Event detail peak check reason ends in "The two rea...". The 2024 season daily axis shows "Jul 08, 12..." | Should fix |
| C5 | "unmatched" shows in lower case as a storm type in the Storms chart and table | Should fix |
| C6 | Numeric column headers sit left over right-aligned numbers, tables cut a half row at the bottom, and the Sort and Filter pills show on tables | Nice to have |
| C7 | The timeline's "Milton" label box overlaps the Helene column. Month labels are 8 pt, the smallest text in the report. Footers are 9 pt | Nice to have |
| C8 | The "Empty 2025" flag shows 6 events in 2024. They are the Puerto Rico blackout events that start on 2024-12-31 and run into empty 2025 slots. The label should say "Empty slots (2025 data)" | Nice to have |

## D. Accessibility

### Contrast

| Color | Where | Against | Ratio | Rule | Result |
|---|---|---|---|---|---|
| Bin 4 `#D5621C` | Hex letters, Utilities ratio cells, forecast grid | Dark text `#1F2933` | 3.93 | 4.5 | Fail |
| Bin 4 `#D5621C` | Same | White | 3.75 | 4.5 | Fail |
| Wind `#C68800` | Event detail storm name | White card | 3.03 | 3.0 large text | Barely |
| Snow and cold `#2AA0CC` | Event detail storm name | White card | 3.00 | 3.0 large text | Barely |
| Unmatched `#878F9C` | Event detail storm name | White card | 3.26 | 3.0 large text | Barely |
| Footnote `#616E7C` | Footers on the page | Page `#F6F4EF` | 4.74 | 4.5 | Pass |
| Muted `#52606D` | Subtitles | Page | 5.87 | 4.5 | Pass |
| Pair light `#7A93AB` | Without major event days bars | White | 3.19 | 3.0 non-text | Pass |

### D1. Bin 4 (must fix)

I tested shades of the same hue and saturation, and measured the step to the neighbouring bins in CIELAB under simulated protan, deutan and tritan vision (Machado 2009).

| Bin 4 | Text | Ratio | Deutan step 3 to 4 | Deutan step 4 to 5 |
|---|---|---|---|---|
| `#D5621C` now | Dark | 3.93 | 17.9 | 21.7 |
| `#E3722C` lighter | Dark | 4.71 | 13.5 | 26.0 |
| `#B85418` darker | White | 4.86 | 27.7 | 11.8 |

I recommend `#E3722C`. Dark text stays on bins 0 to 4 and white on 5 and 6, so the text color column does not change. Its smallest colorblind step (13.5) is larger than the darker option's (11.8). The color lives in the `Heat Legend` table and in `HEAT` in `gen.js`. I would check every page that shows it after the change.

### D2. False alt text (must fix)

The Storms region chart alt text says "Tropical storms lead in the South and Territory". Screen readers would read a false claim. It should say tropical storms lead in the South, thunderstorms in the Midwest and Territory, high wind in the West, and thunderstorms and snow almost tie in the Northeast (32.0% and 30.8%).

### D3. Storm color as text (should fix)

The NOAA storm card on Event detail writes the storm name in its family color. Three families sit right at the 3 to 1 floor. I would write the name in dark text next to the colored storm icon.

### Alt text, tab order and color-only meaning

- Every visual on all 22 pages has alt text except text boxes, which screen readers read as text. The alt texts describe the default view and do not follow the chips. I checked every number in them (V13).
- Empty frame text boxes behind each panel take a tab stop with nothing to read (nice to have).
- Tab order follows each panel from title to value. On 2024 season the Largest event card is tabbed after Explained by a NOAA storm, though it sits before it (nice to have).
- No meaning depends on color alone except the maps. They have a key, hex letters and tooltips. Flags say Yes in words and change lines carry arrows and the words better or worse.

## E. Edge cases

| Case | How | Result |
|---|---|---|
| Each year on Overview | DAX | 2022 baseline 4,896.3, 2023 1.06 times, 2024 worst year 9,770.1 at 2.00 times, 2025 0.79 times. Two years picked gives "Pick one year to see how it compares". Correct |
| Territory, 2024 | DAX | "2024 was the worst year in the Territory, 118,382.5 hours per 1,000 customers, 2.79 times 2022" and "St. John, VI led the Territory with 181,477.5". Correct |
| Two regions, South and West, 2025 | DAX | "Wilkinson, MS led the picked regions with 88,945.9". Correct |
| One state from a bar click | DAX | "in Texas" appears. Correct |
| One state from a hex click | DAX | Place dropped (B1) |
| One county on the Hardest hit map | DAX | "lost the most" (B1) |
| Near-empty selection, Storms in the Territory in 2023 | DAX | Only unmatched has 10 usable outages. The headline names it as a storm type (B6) |
| Utilities in the Territory, and size band 1M and over | DAX | PREPA 16.38 in both, 6 rows in the band. Correct |
| Whole year stop | Screenshot and DuckDB | 159,970 events, 1,707,359,585, 66.2% matched, top four counties (V11). Correct |
| Drill-through to Beryl, unmatched and without a forecast | DAX | "Harris, TX lost 137,447,054 customer-hours over 255.25 hours [1]". The forecast title explains why there is no forecast. The peak check finds no shared jump. Correct |
| Drill-through to a 2025 event under 2 hours | DAX | Forecast title explains the 2-hour rule. Correct |
| Drill-through from Overview to Los Angeles | Screenshot and DAX | History collapses (A2) |
| Forecast with Ridge and hours to T90 | DAX with the page filter | "Ridge's p90 for hours to T90 held for 91.8% of clean 2025 outages". Correct |
| Forecast after a storm type click | DAX with the page filter | Storm type not named (B1) |

## F. Known open items

| ID | Item | Proposed fix | Rating |
|---|---|---|---|
| F1 | The 2024 season map draws the whole country | Turn on the shape map's auto zoom and give data only to counties in the stop's states, so it zooms to Texas for Beryl and to the Southeast for Helene. I would check each stop by screenshot | Should fix |
| F2 | The daily chart shows hours for short stops | Use a categorical axis on `Dates[Date]` with the format "mmm d" and a small minimum category width, so a 2-day stop shows 2 labelled days and Whole year still fits 366 days. I would check Debby and Whole year by screenshot | Should fix |
| F3 | Bin 4 contrast | `#E3722C` with dark text (D1) | Must fix |
| F4 | Crowded pair labels on Utilities | Label only the darker with-MED bar and move the without-MED value to the tooltip. The table below already shows it. A1 also changes which rows appear | Should fix |
| F5 | Empty space on Event detail | Give the peak check reason room so it is not cut (C4). Shrink the forecast table to its five rows. Use the freed space for the H10 card | Should fix |
| F6 | Load time | See below. Nothing passes 2 s | Nice to have |
| F7 | Ten checks from one command | See below | Should fix |

### F6. Load time

Desktop's Performance analyzer cannot be driven from outside, so I measured the engine side. I traced every query Desktop sent while I screenshotted all 22 pages, which gave 81 queries. Desktop served Overview, Event detail and some other visuals from its own cache. For those I wrote 10 queries that match their visuals. I ran all 91 queries with a cleared cache and then warm.

| Query | Cold ms | Warm ms |
|---|---|---|
| Utilities share chart | 1,455 | 1,372 |
| Utilities every-utility table | 1,364 | 1,260 |
| Forecast every-model table | 982 | 855 |
| Forecast grid | 471 | 380 |
| Overview timeline | 363 | 93 |
| Storm tooltip median | 235 | 110 |
| Every other query | under 200 | under 120 |

No visual's query passes 2 s. The two Utilities queries barely gain from the cache, because the peer median is worked out again on every call. Storing the peer median as a column would cut them (nice to have). These times leave out rendering, which only Performance analyzer can show.

### F7. One command for all ten checks

I ran all ten checks this way during the review, with no Power BI service involved.

- `powerbi/tools/run_checks.ps1` finds the one running Desktop engine, reads its port from its listening socket and loads the ADOMD client that ships with Desktop. It then runs every `.dax` in `powerbi/measure_checks/` and writes the results to `build/measure_checks/`.
- `powerbi/tools/compare_checks.py` compares each result with its expected CSV by position (numbers within 1e-9, text exact). It prints one line per check and exits with 1 on any difference.
- The PowerShell script calls the comparer at the end, so one command runs everything. It needs no new dependency. It only works on Windows with Desktop open, which is the only place the model runs anyway.

## G. Portfolio readiness

| ID | Finding | Rating |
|---|---|---|
| G1 | The README has no Power BI section. It shows no screenshot and lists no pages. It does not say how to open the report or that `ExportFolder` must point at the reader's clone (D-146) | Should fix |
| G2 | The README structure line calls `powerbi/` "semantic model, theme, page backgrounds and measure checks". It leaves out the report pages, the generator, the maps and the screenshots | Should fix |
| G3 | `review_notes.md` lists open items that this review settles or re-rates. It needs a refresh after the fixes | Should fix |

I would add a README section with the best pages first and one line per page. It would show three screenshots inline and link the rest. It would also cover how to open the pbip, the measure checks and the limits.

## H. New interactive views

| ID | View | Question it answers | Verdict |
|---|---|---|---|
| H1 | What to expect, a restoration calculator | A storm of this kind knocked out this many customers in my region. How long did outages like that last? | Build now |
| H2 | Seasons, small multiples and a calendar heatmap | When in the year does each region lose power, and which days did the damage? | Build now |
| H10 | Against similar outages, on Event detail | Was this outage unusual for its storm and size? | Build now, fills F5 |
| H3 | Compare two states | How does my state compare with another? | Later |
| H4 | Rank change 2022 to 2025 | Who got better or worse? | Later, with care |
| H11 | Utility SAIDI against SAIFI scatter | Do utilities fail often, or fail long? | Later |
| H5 | Drill-down region to state to county | Same as the Hardest hit page | Skip |
| H6 | Decomposition tree | Where do customer-hours come from? | Skip |
| H8 | Date range slider | Any date window | Skip |

### H1. What to expect (build now)

- **Placement.** A new page "What to expect" after Storms, in the navigation.
- **Build.** Chips for storm family, outage size (under 1,000, 1,000 to 10,000, 10,000 to 100,000, 100,000 or more customers at the peak) and region. Four cards show "1 in 10 ended within" (p10), "Half ended within" (p50), "9 in 10 ended within" (p90) and the median hours from the peak to 90% back (T90), with the number of past outages behind them. A column chart shows how the outages spread over duration bands. A table lists the ten longest similar outages, and it allows a drill-through to Event detail.
- **Model.** Columns `Outage Events[Size band]` and `[Duration band]` with their sort orders, and measures `P10 Restoration Hours`, a sentence and a headline. It uses the same usable-outage rule as Q4 (no possible frozen feed, no empty slots).
- **Data check.** Most picks have enough history. Picks with 30 or more outages are 27 of 35 under 1,000, 29 of 36 for 1,000 to 10,000, 23 of 36 for 10,000 to 100,000 and only 1 of 23 at 100,000 or more. Below 30 the cards say "fewer than 30 past outages, widen the pick" and show no numbers.
- **Examples from DuckDB on the exports.** Thunderstorm, 10,000 to 100,000, Midwest gives 395 outages with p10 13.45, p50 47.25, p90 113.50 and T90 26.75 hours. Snow and cold, 1,000 to 10,000, Northeast gives 783 outages with 0.75, 9.50, 46.70 and 4.00. Tropical, 100,000 or more, South gives 31 outages with 100.50, 176.00, 310.00 and 80.25.
- **How it gets checked.** Eight picks plus the all-outages row go into check 10, computed with DuckDB on the events export.
- **Decoration note.** No gauges or dials. The page says this is history, not a forecast. Duration means the county fell back under its event threshold, not that every customer had power back.

### H2. Seasons (build now)

- **Placement.** A new page "Seasons" after What to expect, in the navigation.
- **Build.** A column chart with one small panel per census region. The x axis is the month of the year, stacked by storm family. Each panel shows the share of that region's customer-hours, so the panels compare on one scale. Below it, a calendar heatmap for one picked year uses a matrix with months as rows and days 1 to 31 as columns. Cells are colored by customer-hours per day in bins with a key.
- **Model.** Measures for the region share, the day color and the headline, plus heat key rows for customer-hours per day.
- **What it shows, from DuckDB.** The South's largest month is September (31.2% of its customer-hours), the Northeast's December (20.5%), the West's January (20.7%), the Midwest's August (16.6%) and the Territory's September (50.2%).
- **How it gets checked.** Month shares per region and the picked year's top days go into check 10.
- **Decoration note.** Four years is a short record, so one storm can own a month. Events that started in Fiona's days, 2022-09-17 to 2022-09-30, hold 85.1% of the Territory's September customer-hours, for example. The subtitle must say so.

### H10. Against similar outages (build now, with F5)

One card on Event detail gives the share of usable outages with the same storm family and size band that ended sooner than this one. It reuses H1's size band. The default event and Los Angeles go into check 10.

### Later or skipped

- **H3 Compare two states** needs two disconnected state tables and about eight mirrored measures. It is worth doing, but after the fixes.
- **H4 Rank change** swings with which storms hit. The 2024 hurricanes move ranks far more than any grid change, so readers would likely misread it as reliability.
- **H11 Utility scatter** is crowded with more than 900 utilities unless filtered to one size band.
- **H5 Drill-down** hides behind drill buttons that readers rarely find. The Overview grouping chips already do this.
- **H6 Decomposition tree** mostly repeats Overview, and hours per 1,000 does not split additively.
- **H8 Date range slider** conflicts with the year chips and with events that cross a year boundary.

Two new pages make 11 navigation buttons. I would narrow the buttons to fit and check the strip by screenshot.

## Plan if approved

1. Model, in one transaction. Add the `Utility and state` column, set bin 4 to `#E3722C`, and fix the measures behind B1, B2, B6, A2 and C1. Add display names for the models and the H1, H2 and H10 columns and measures. Then Save as, check `PBI_ProTooling` in `model.tmdl` and rebuild the pages.
2. Generator, worst first. A1 chart key, A2 page setting, D2 alt text, B3 note, B4 grid ramp, B5 table bars, C fixes, D3, F1, F2, F4 and F5, then H1, H2 and H10 with help tooltips and navigation.
3. Checks. Rerun all ten, extend check 10 with the new numbers from DuckDB on the exports, and add F7.
4. Review loop per changed page, screenshots, docs, README section, decisions from D-156, tests, hygiene scan, commits and CI.

## After the fixes

I fixed all must fix and should fix items and built H1, H2 and H10. I also counted the map zoom (F1) and the day axis (F2) as should fix. The How long cards need 30 past outages before they show a range, and the check runner got a `tasks.py` target. Decisions D-156 to D-165 record the changes, and `powerbi/review_notes.md` has the scores before and after.

| ID | Outcome |
|---|---|
| A1 | Fixed. The chart ranks on `Utility and state`, so Appalachian Power Co in Virginia and West Virginia, Avista Corp and Indiana Michigan Power Co are back (D-156) |
| A2 | Fixed. The drill-through passes only the Event ID, and the history measure removes every other filter (D-157) |
| B1 | Fixed. The three headlines name the pick (D-158) |
| D1, F3 | Fixed. Bin 4 is `#E3722C`, 4.71 to 1 with dark text (D-159) |
| D2 | Fixed. The alt text says thunderstorms lead in the Midwest and the Territory, and the chart subtitle says most of the Territory's thunderstorm share is Fiona |
| B2 | Fixed. The headline starts "Of utilities with 100,000+ customers" |
| B3 | Fixed with the D2 subtitle |
| B4 | Fixed. The grid has its own teal ramp |
| B5 | Fixed. The forecast table has no bars |
| B6 | Fixed. The Overview subtitle names the fixed cohort, the event table title names the year, and the Storms headline skips unmatched outages. With median restoration hours picked, the heat key and the state tooltip read "Median restoration hours (15-minute steps)" (D-158) |
| C1 to C5, C8 | Fixed. Plain names for quartiles, models and storm types, decision IDs in footers, no cut text, and "Empty slots (2025 data)" (D-160) |
| C6, C7 | Not done (nice to have). The pills cannot be turned off, and the timeline labels are unchanged |
| D3 | Fixed. The storm name is dark, next to the colored icon |
| F1 | Fixed. The map zooms on the stop's states (D-165) |
| F2 | Fixed another way. A category axis keeps each day about 18 pixels wide, so Whole year needed a scroll bar. Two measures set the range of the date axis instead, padding short stops to a week so the axis labels days (D-165) |
| F4 | Fixed. Labels on the darker bar only |
| F5 | Fixed with H10 and a taller peak check table (D-163) |
| F6 | Redone for How long and Seasons. No query on either page passes 420 ms cold. The Utilities share chart now takes 1,883 to 2,050 ms cold with the same measures, so it sits at the 2 s line. The peer median column stays the fix |
| F7 | Built. Results go to `build/pbi_checks/`, and `uv run python tasks.py check-pbi` runs both scripts (D-164) |
| G1, G2 | Fixed. The README has a Power BI section and a full structure line |
| G3 | Fixed. `review_notes.md` is rewritten |
| H1 | Built as How long, since "What to expect" does not fit in a navigation button. Size is the "Outage size" column and the table lists 15 outages (D-161) |
| H2 | Built (D-162) |
| H10 | Built (D-163) |
| H3, H4, H11 | Later, as planned |

Check 10 grew from 65 to 187 rows. All ten checks match in 318 rows.

