# Report review notes

I reviewed the report twice. The first review came after the redesign (D-151). The second was an independent review that started from a skeptical read of every page and every number, in `powerbi/review_16d.md`. These notes describe the report after the fixes from that second review and the two new pages, How long and Seasons.

For each new or changed page I reloaded the report from the files in Power BI Desktop, took a screenshot and scored it from two seats. One is an operations director who opens it every Monday. The other is a hiring manager who gives it 90 seconds. Scores run from 1 to 5. Anything under 4 was fixed before the next pass, with at most three passes per page. Review screenshots live under `build/pbi_review/16d/<page>/pass_<n>.png` and are not committed. The final crops are the files in `powerbi/screenshots/`.

## Scores

Before is the page as the independent review found it. After is the final pass.

| Page | Before (clarity, design, interactivity, accuracy, accessibility) | After | Passes | Screenshot |
|---|---|---|---|---|
| Overview | 4, 4, 4, 3, 3 | 5, 5, 4, 5, 4 | 3 | `screenshots/01_overview.png` |
| 2024 season | 3, 3, 4, 5, 3 | 5, 5, 4, 5, 4 | 3 | `screenshots/02_2024_season.png` |
| Hardest hit | 4, 4, 4, 3, 3 | 5, 5, 4, 5, 4 | 2 | `screenshots/03_hardest_hit.png` |
| Storms | 3, 4, 4, 3, 2 | 5, 4, 4, 5, 4 | 2 | `screenshots/04_storms.png` |
| How long (new) | n/a | 5, 4, 4, 5, 4 | 2 | `screenshots/05_how_long.png` |
| Seasons (new) | n/a | 4, 4, 4, 5, 4 | 3 | `screenshots/06_seasons.png` |
| Event detail | 3, 3, 2, 3, 3 | 5, 4, 4, 5, 4 | 3 | `screenshots/07_event_detail.png` |
| Utilities | 3, 3, 4, 2, 3 | 5, 4, 4, 5, 4 | 3 | `screenshots/08_utilities.png` |
| Forecast | 3, 3, 4, 3, 3 | 5, 5, 4, 5, 4 | 2 | `screenshots/09_forecast.png` |
| Equity | 3, 4, 4, 5, 4 | 5, 4, 4, 5, 4 | 2 | `screenshots/10_equity.png` |
| Data quality | 4, 4, 4, 5, 4 | 5, 5, 4, 5, 4 | 2 | `screenshots/11_data_quality.png` |

Overview needed a third pass only because the second capture came out blank before the visuals drew. The tooltip pages keep their scores from the first review. The only change there is the metric name on the state tooltip, described below. The help tooltips changed text only and I rendered each one again.

Interactivity stays at 4 because I could not click buttons or drill through from a screenshot. I tested each click another way, listed below. Accessibility stays at 4 because the alt texts describe the default view and do not follow the chips, and the chip frames take tab stops of their own. Every text and fill pair now reaches its contrast target, which `node powerbi/tools/backgrounds.js` prints.

Utilities moved from 4 to 5 for clarity in a third pass. Its every-utility table now uses the chart's names with their state, such as "Great Lakes Energy Coop (MI)", in place of the EIA names as filed.

Seasons keeps a 4 for clarity. The calendar is dense at 31 columns and reads best at full size.

With median restoration hours picked, the Overview heat key and the state tooltip read "Median restoration hours (15-minute steps)", since those times move in steps of 15 minutes (D-158). I rendered both with that chip picked. The map still colors every state and the label fits on one line.

## Headline numbers and the check behind each

| Page | Headline number | Check that confirms it |
|---|---|---|
| Overview | 9,770.1 outage hours per 1,000 customers in 2024, 2.00 times 2022 | measure check 01 |
| 2024 season | Beryl 207,912,606 customer-hours | check 10, story stop rows |
| Hardest hit | Yancey, NC 497,603.9 hours per 1,000 customers in 2024 | measure check 04 |
| Storms | Hurricanes take a median 178.00 hours to restore | measure check 05 |
| How long | Half of 634,019 past outages ended within 1.50 hours | check 10, how long rows |
| Seasons | Midwest August, Northeast December, South September, Territory September, West January | check 10, season peak rows |
| Event detail | Allegheny, PA 14,412,368 customer-hours over 195.75 hours, longer than 72.1% of 111 similar outages | check 10, default event and similar rows |
| Utilities | Of utilities with 100,000+ customers, Great Lakes Energy Coop ran 24.02 times its peers' SAIDI in 2025 | measure check 07 and check 10, utility worst rows |
| Forecast | LightGBM p90 covers 92.0% of 2025 outages | measure check 08 |
| Equity | 0.95 (0.88 to 1.00) | `docs/findings.md`, question 6 table |
| Data quality | All 138 checks with limits passed, 194 checks in all | gate counts in D-148 |

All ten checks run from one command, `uv run python tasks.py check-pbi` (D-164). The last run matched in 318 rows.

## What is left

- **Sort and filter pills on tables.** Desktop shows small sort and filter pills over tables and matrices in edit view. No report property hides them, so they show in the screenshots. They do not show in reading view or in the service.
- **Selected chip color.** Desktop draws a selected chip in the first theme color made darker, so the teal `#19C5B7` in `theme.json` turns into the accent `#0F766E`. A theme change would change the selected chips too.
- **Tooltip pages seen on their own.** A tooltip page rendered without a hover shows the first item in sort order, for example Abbeville County. That is expected and is why I proved the hovers with queries instead.
- **Load time.** After the fixes I timed every query the How long and Seasons pages send, each alone after a cleared cache. None passed 420 ms. The slowest were the T90 card at 416 ms and the table of the 15 longest outages at 410 ms, and on Seasons the month chart at 176 ms. The Utilities share chart is the one query near 2 s. It took 1,883 and 2,050 ms cold and 1,916 ms warm, and 2,638 ms while the whole page loaded at once. The independent review measured 1,455 ms with the same measures, so the gap comes from the machine and not the report. The chart works out a peer median for every utility row in each year, which the cache does not save. A peer median column would make it fast and waits for a later model change. Only Performance analyzer can show render time. To check, open View, Performance analyzer, Start recording, then Refresh visuals on each page.
- **Schema check.** The report check could not reach the published schemas for `report.json` 3.5.0 and the bookmarks 2.3.0, so it gave two warnings. Desktop loads both files.
- **Save as adds a tool name back.** Each Save as after a model change writes a second value into `PBI_ProTooling` in `model.tmdl`. I set it back to `["DevMode"]` by hand before each commit.
- **Later views.** A side-by-side compare page, and the other ideas the review rated nice to have, wait for a later round.

## Interactions I did not see working

Buttons need Ctrl and click in Desktop, which a screenshot cannot do. Hovers need a pointer. For each one I checked the result another way and name the click that shows it.

| Interaction | Page | The click that shows it | What I checked instead |
|---|---|---|---|
| Page navigation buttons | every page | Ctrl and click a page name at the top | Each of the 11 buttons points at its page in the files |
| Reset | every page with chips | Ctrl and click Reset after changing chips | The Reset bookmark holds the default chips |
| Previous and Next | 2024 season | Ctrl and click Next, Debby | I set Debby and Whole year as the default, rendered them and saw the map zoom and the day axis. Check 10 holds every stop |
| Drill through | Overview, How long | Right-click an event row and pick Drill through, Event detail | The page now takes only the Event ID. A query with a filter on the event start still returns 48 months for Los Angeles |
| Back | Event detail | Ctrl and click Back after a drill through | The button uses the Back action |
| Long texts on Event detail | Event detail | Drill into San Bernardino 06071-202501072330 or Harris 48201-202407081415 | I set each as the default event and rendered it. The seven-line peak check reason and the longest similar text both fit |
| Storm, size and region chips | How long | Pick Thunderstorm, 10,000 to 100,000 and Midwest | Check 10 holds four picks, including one under 30 that shows "Too few past outages to estimate" |
| Region and year chips | Seasons | Pick South, then 2022 | Check 10 holds each region's worst month and the worst day of every year |
| County tooltip | Hardest hit | Hover Yancey, NC on the 2024 map | A query in the tooltip's context returns 497,603.9 and 27 events |
| State tooltip | Overview | Hover the Texas hex | A query in that context returns 20,795.5, and the headline now reads "in Texas" |
| Storm tooltip | Storms | Hover the Hurricane bar | A query returns the Tropical family, 45 events and 178.00 hours, the same as check 05 |
| Footnotes and help tooltips | every page | Hover the ⓘ or the ? | I rendered every tooltip page and saw each line in full |
| Metric and grouping chips | Overview | Click a metric chip, then a grouping chip | The field parameters return every metric and grouping in queries |
| Model and target chips | Forecast | Click XGBoost AFT, then Hours to T90 | Measure check 08 covers every model and target |
