# Report review notes

I reviewed every page of the redesigned report in Power BI Desktop after a reload from the files. I took a screenshot of each page on each build and scored it from two seats. One is an operations director who opens it every Monday. The other is a hiring manager who gives it 90 seconds. Scores run from 1 to 5. Anything under 4 was fixed before the next build.

Pass numbers count whole-report builds, not fix rounds for one page. Most builds changed only a few pages. Pass 10 is the final build, and its crops are the files in `powerbi/screenshots/`. Review screenshots live under `build/pbi_review/redesign/` and are not committed.

## Scores

| Page | Clarity | Visual design | Interactivity | Accuracy | Accessibility | Screenshot |
|---|---|---|---|---|---|---|
| Overview | 5 | 5 | 4 | 5 | 4 | `screenshots/01_overview.png` |
| 2024 season | 5 | 4 | 4 | 5 | 4 | `screenshots/02_2024_season.png` |
| Hardest hit | 5 | 5 | 4 | 5 | 4 | `screenshots/03_hardest_hit.png` |
| Storms | 5 | 4 | 4 | 5 | 4 | `screenshots/04_storms.png` |
| Event detail | 5 | 4 | 4 | 5 | 4 | `screenshots/05_event_detail.png` |
| Utilities | 4 | 4 | 4 | 5 | 4 | `screenshots/06_utilities.png` |
| Forecast | 4 | 5 | 4 | 5 | 4 | `screenshots/07_forecast.png` |
| Equity | 5 | 4 | 4 | 5 | 4 | `screenshots/08_equity.png` |
| Data quality | 5 | 5 | 4 | 5 | 4 | `screenshots/09_data_quality.png` |
| County tooltip | 5 | 4 | 4 | 5 | 4 | not cropped |
| State tooltip | 5 | 4 | 4 | 5 | 4 | not cropped |
| Storm tooltip | 5 | 4 | 4 | 5 | 4 | not cropped |
| Footnotes tooltip | 5 | 4 | n/a | 5 | 4 | not cropped |

Interactivity stays at 4 everywhere because I saw chips, cross filters and tooltips work but could not click buttons through a screenshot. Accessibility stays at 4 because one color of the heat scale is below 4.5 to 1 with text on it. Both are explained below.

## Headline numbers and the check behind each

| Page | Headline number | Check that confirms it |
|---|---|---|
| Overview | 9,770.1 outage hours per 1,000 customers in 2024, 2.00 times 2022 | measure check 01 |
| 2024 season | Beryl 207,912,606 customer-hours | check 10, story stop rows |
| Hardest hit | Yancey, NC 497,603.9 hours per 1,000 customers in 2024 | measure check 04 |
| Storms | Hurricanes take a median 178.00 hours to restore | measure check 05 |
| Event detail | Allegheny, PA 14,412,368 customer-hours over 195.75 hours | check 10, default event rows |
| Utilities | Great Lakes Energy Coop ran 24.02 times its peers' SAIDI in 2025 | measure check 07 |
| Forecast | LightGBM p90 covers 92.0% of 2025 outages | measure check 08 |
| Equity | 0.95 (0.88 to 1.00) | `docs/findings.md`, question 6 table |
| Data quality | All 138 checks with limits passed, 194 checks in all | gate counts in D-148 |

Each headline comes from a measure that the nine measure checks or check 10 test. The last run of all ten matched in 196 rows.

## What is left

- **Sort and filter pills on tables.** Desktop shows small sort and filter pills over tables and matrices in edit view. No report property hides them, so they show in the screenshots. They do not show in reading view or in the service. I moved every legend from a table to a bar chart so legends never carry them.
- **Hour ticks on the 2024 season daily chart.** For short stops like Debby the date axis shows hour ticks such as "Jul 08, 12". A text axis would fix that but would crowd the whole-year stop with 366 labels.
- **Orange heat bin contrast.** Text on the fourth heat bin `#D5621C` reaches 3.93 to 1 in dark text and 3.75 to 1 in white, below the 4.5 target. It shows in hex map letters, heat table cells, the Utilities ratio of 4 or more and the forecast grid at 30% or more. Every such cell also carries its number, and every other text and fill pair passes.
- **Selected chip color.** Desktop draws a selected chip in the first theme color made darker, so the teal `#19C5B7` in `theme.json` turns into the accent `#0F766E`. A theme change would change the selected chips too. No chart reads the first theme color, which I checked by pixel count on every page.
- **Tooltip pages seen on their own.** A tooltip page rendered without a hover shows the first item in sort order, for example Abbeville County or Avalanche. That is expected and is why I proved the hovers with queries instead.
- **White space on Event detail.** The peak check card stays empty when the event is verified. Hiding it would move the cards next to it, so I left the space.
- **Dense labels on Utilities.** The paired bars for each region carry two labels each. They stay readable at full size but crowd in a small window.
- **Load time not measured.** The target is about 2 seconds per visual. I did not run Performance analyzer on the redesigned pages. To check, open View, Performance analyzer, Start recording, then Refresh visuals on each page.
- **Schema check.** The report check could not reach the published schemas for `report.json` 3.5.0 and the bookmarks 2.3.0, so it gave two warnings. Desktop loads both files.

## Interactions I did not see working

Buttons need Ctrl and click in Desktop, which a screenshot cannot do. Hovers need a pointer. For each one I checked the result another way and name the click that shows it.

| Interaction | Page | The click that shows it | What I checked instead |
|---|---|---|---|
| Page navigation buttons | every page | Ctrl and click a page name at the top | Each button points at its page in the files |
| Reset | every page with chips | Ctrl and click Reset after changing chips | The Reset bookmark holds the default chips |
| Previous and Next | 2024 season | Ctrl and click Next, Debby | I set each stop as the default, rendered it and compared it with check 10 (all five agree) |
| Back | Event detail | Ctrl and click Back after a drill through | The button uses the Back action |
| Drill through | Overview | Pick 2025, right-click Los Angeles, 7 January 2025, the first row of the event table, and pick Drill through, Event detail | The page filter takes the event ID, and the default event renders |
| County tooltip | Hardest hit | Hover Yancey, NC on the 2024 map | A query in the tooltip's context returns Yancey County, North Carolina, 497,603.9 and 27 events. Harris, TX gives 93,849.9 and 179 |
| State tooltip | Overview | Hover the Texas hex | A query in that context returns 20,795.5 |
| Storm tooltip | Storms | Hover the Hurricane bar | A query returns the Tropical family, 45 events and 178.00 hours, the same as check 05 |
| Footnotes tooltip | every page | Hover the ⓘ at the bottom right | I rendered the tooltip page and saw all four notes in full |
| Help tooltips | every page | Hover the ? at the top right | I rendered all nine help pages and saw every line in full |
| Cross highlight | Overview, 2024 season, Hardest hit | Click a bar or a map shape | Legends are set to ignore it in the files, and so is the Overview timeline for the year chip |
| Metric and grouping chips | Overview | Click a metric chip, then a grouping chip | The field parameters return every metric and grouping in queries, and no color measure returns a blank |
| Model and target chips | Forecast | Click xgboost_aft, then Hours to T90 | Measure check 08 covers every model and target |
