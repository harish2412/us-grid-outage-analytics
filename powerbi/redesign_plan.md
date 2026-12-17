# Report redesign plan

This plan replaces the dark Night Grid report with a light, colorful and interactive one. Every number stays exactly as checked. The decisions in G are already worked into the sections below.

The report today has 8 visible pages and 2 tooltip pages. It is mostly grey, text heavy and every card has the same weight. Tables do the work of charts. The redesign keeps the data, the measures and the checks, and changes how the pages look and behave.

## Ideas I borrow

| Idea | Where it comes from | Where I use it |
|---|---|---|
| Hex tile map, one equal tile per state | Tableau Public hex tile maps, which give every state the same space so small states are not lost | Overview hero |
| Big numbers with a trend line and a change arrow | Tableau KPI tiles and the Power BI card visual with a trend axis | Overview KPI row |
| Annotated timeline with storm names on the peaks | Editorial charts in news graphics and Tableau Viz of the Day | Overview timeline |
| Highlight tables (heat colored cells and data bars) | Tableau highlight tables | Every ranking table |
| SVG image measures for icons inside tables | Power BI community SVG measures (Kerry Kolosko, the Quick Measures gallery) | Storm icons in tables |
| Button chips instead of dropdowns | Modern Power BI gallery reports | Every slicer |
| Story points with Previous and Next | Tableau Story points | New 2024 season page |
| A question mark that explains the page | Power BI gallery reports with help overlays | Every page |
| Calibration grid (forecast band against actual band) | Model evaluation dashboards | Forecast page |

## A. Theme and color

### Page and text

| Role | Color | Contrast |
|---|---|---|
| Page background, warm off-white | `#F6F4EF` | |
| Card, white with a soft shadow and 10 px corners | `#FFFFFF`, border `#E4E0D8` | |
| Main text, dark slate | `#1F2933` | 14.76 on white, 13.42 on page |
| Secondary text | `#52606D` | 6.46 on white, 5.87 on page |
| Footnote text | `#616E7C` | 5.21 on white, 4.74 on page |
| Gridlines | `#E9ECEF` | decoration only |

### Accent

One accent, deep teal `#0F766E` (5.47 on white). It marks the selected chip, the current page, the story stop and the one bar that matters on single-series charts (the worst year, the top state). Everything else on those charts is slate `#627D98` (4.28 on white). When a reader clicks, Power BI's own cross-highlight keeps the clicked item at full color and fades the rest.

Teal is free because no storm family uses it. Its closest clash in any colorblind simulation is 7.5 (CIELAB difference against the flood green under tritanopia), and the accent never shares a chart with storm colors.

### Storm families

27 NOAA storm types have events, plus the events with no storm record. No palette can tell 27 hues apart, so each type gets the color of its family. The family name, the icon and the type name always appear together, so color is never the only cue.

| Family | Storm types | Color | On white | Customer-hours 2022 to 2025 |
|---|---|---|---|---|
| Tropical | Hurricane (Typhoon), Tropical Storm, Tropical Depression, Storm Surge/Tide | `#EE3377` | 3.91 | 837,102,908.50 |
| Thunderstorm | Thunderstorm Wind, Hail, Lightning | `#332288` | 12.17 | 1,080,195,162.75 |
| Wind | High Wind, Strong Wind, Dust Storm | `#C68800` | 3.03 | 352,963,674.75 |
| Snow and cold | Winter Storm, Heavy Snow, Blizzard, Winter Weather, Lake-Effect Snow, Extreme Cold/Wind Chill, Cold/Wind Chill, Avalanche | `#2AA0CC` | 3.00 | 280,556,296.75 |
| Ice | Ice Storm | `#AA4499` | 5.26 | 142,030,911.00 |
| Flood and rain | Flash Flood, Flood, Coastal Flood, Lakeshore Flood, Heavy Rain, Debris Flow | `#228833` | 4.53 | 123,579,250.25 |
| Tornado | Tornado | `#882255` | 8.73 | 33,866,888.50 |
| Other | Volcanic Ashfall (1 event) | `#6B4E16` | 7.70 | 9,977.00 |
| Unmatched | No NOAA storm record | `#878F9C` | 3.26 | 1,541,754,411.25 |

I picked the seven family colors with a search over the Okabe-Ito and Paul Tol colorblind palettes. The search kept only colors with at least 3:1 contrast on white and maximized the smallest difference between any two of them under normal vision, deuteranopia, protanopia and tritanopia. The seven families and the unmatched grey stay at least 15.1 apart in all four views, and at least 12.3 with Other added. My first hand-picked set had pink snow turn into the unmatched grey for deuteranopia (1.9 apart). The set also follows the National Weather Service hazard colors where it can, with gold for wind, green for flood, purple for ice, dark red for tornado and blue for cold.

The family sums come from the live model. They add up to 4,392,059,480.75 customer-hours, which is the four years of check 01 (4,392,059,482 when each year is rounded to whole customer-hours).

### Heat scale for maps and heat tables

One sequential scale from pale blue (low) through amber to deep red-orange (high). Lightness drops at every step, so it reads as more and more even in grayscale.

| Bin | Color | Label color | Smallest step to the next bin, any colorblind view |
|---|---|---|---|
| No events or outside the selection | `#F2F3F5` with a `#D9DEE4` border | dark | 10.4 |
| 1 lowest | `#CFE3F4` | dark | 32.7 |
| 2 | `#F7D58A` | dark | 27.1 |
| 3 | `#EFA332` | dark | 17.9 |
| 4 | `#D5621C` | dark (3.93) | 18.5 |
| 5 | `#9E2F0A` | white (7.33) | 21.1 |
| 6 highest, hours per 1,000 only | `#5E1A06` | white | |

The bin edges are fixed per metric, so a color means the same thing in every year. I set them near the quintiles of all state-years and county-years in the model. Hours per 1,000 customers gets a sixth bin at 100,000 and over, so the extreme places stand out. That bin holds 2 state-years (Puerto Rico in 2022 and the Virgin Islands in 2024) and 76 rankable county-years, against 617 county-years between 25,000 and 100,000. The other metrics use bins 1 to 5.

| Metric | Bin edges | Spread in the data |
|---|---|---|
| Outage hours per 1,000 customers (states and counties) | 2,000, 5,000, 10,000, 25,000, 100,000 | states 1,749 / 2,808 / 4,722 / 8,348 at the 20/40/60/80th percentiles, counties 1,113 / 2,384 / 4,423 / 9,170 |
| Customer-hours lost (states) | 2.5 M, 5 M, 10 M, 25 M | 2.3 M / 5.1 M / 11.4 M / 23.9 M |
| Outage events (states) | 600, 1,500, 3,000, 5,000 | 597 / 1,509 / 3,144 / 4,990 |
| Median restoration hours (states) | 1.25, 1.50, 1.75, 2.00 | 1.25 / 1.50 / 1.50 / 1.75 |

Edges of 10,000, 50,000 and 100,000 alone would put at least 80% of county-years in the lowest bin, since the 80th percentile is 9,170. So the lower edges follow the data and 100,000 marks the extremes.

### Pairs, warnings and change

| Role | Color | Where |
|---|---|---|
| Pair, first series | `#334E68` (8.64) | with major event days, median hours, own calibration |
| Pair, second series | `#7A93AB` (3.19) | without major event days, hours to 90% back, one calibration for all |
| Warning | `#B54708` (5.43) | unverified, frozen feeds, empty slots. Always with a ⚠ glyph, never as a fill, so it does not read as the top heat bin |
| Better than last year | `#1A7F37` (5.08) | with ▼ and the word "better" |
| Worse than last year | `#B42318` (6.57) | with ▲ and the word "worse" |
| No good or bad direction | `#52606D` | storm-explained share |

### Type scale

Segoe UI everywhere.

| Use | Size | Weight | Color |
|---|---|---|---|
| Page title | 20 pt | Semibold | `#1F2933` |
| Page subtitle | 11 pt | Regular | `#52606D` |
| Card title | 12 pt | Semibold | `#1F2933` |
| Big number | 28 pt | Semibold | `#1F2933` |
| Second number | 14 pt | Semibold | `#1F2933` |
| Labels, axes, chips | 10 pt | Regular | `#52606D` |
| Footnote | 9 pt | Regular | `#616E7C` |

### Theme file and backgrounds

A new `powerbi/theme.json` named Daylight. It sets the page color, the card style (white, 10 px corners, soft shadow), text classes from the type scale, `dataColors` in family order and table, slicer and button styles. build.js registers it as `Daylight-<hash>.json` and removes the NightGrid file.

New light SVG backgrounds on the same 12-column grid (32 px margins, 16 px gutters). They draw only the page color, a hairline under the header and a hairline over the footer. The cards themselves come from the visual containers, so a card and its shadow move with the visual. A small script in powerbi/tools writes the SVGs from the same layout constants as gen.js and prints the contrast of every text color on every surface it uses.

## B. Features

| # | Feature | How I build it | Native |
|---|---|---|---|
| 1 | Hex tile map hero on Overview | See below | yes, two stacked Shape maps |
| 2 | Storm icons | 9 small SVG icons (spiral, cloud with bolt, wind lines, snowflake, icicle, waves, funnel, dot, question mark) in each family's color, returned by a `Storm Icon` measure with data category Image URL. The `#` in colors is written as `%23` | yes in tables and tooltips |
| 3 | Button chips | `advancedSlicerVisual` for Year, Region, Metric, Grouping, Size band, Forecast model, Forecast target and the story stops. Selected chip in accent with white text | yes |
| 4 | Highlight and fade | Native cross-highlight on every chart, with interactions set by hand per page (list in C). Color measures put the accent on the item that matters | yes |
| 5 | KPI cards with trend and change | Card visual with a trend line on a small `Trend Years` table, plus a reference label measure such as "▲ 87.5% vs 2023, worse" colored by a rule | yes |
| 6 | Annotated 48-month timeline | Line and stacked column combo chart. Columns are customer-hours by month, stacked by storm family. An invisible line series carries custom labels from a `Month Label` measure | yes |
| 7 | Heat-colored tables | Data bars on hours and customer-hours, background color from the heat scale on rates and ratios, ⚠ in warning color on flagged rows | yes |
| 8 | Story bookmarks | New page "2024 season" with 6 stops, see below | yes |
| 9 | "How to read this page" help | A small "?" card in the header of every page. Hovering it opens a help tooltip page for that page | yes |
| 10a | Mini-chart tooltips | New state tooltip (4-year column chart of hours per 1,000) for the hex map and state bars. New storm tooltip (icon, events, median hours, 48-month mini timeline) for storm charts. County tooltip gets its own state and a 4-year chart | yes |
| 10b | Calibration grid on Forecast | Replaces the overplotted scatter. Rows are p50 forecast bands, columns are actual hour bands (under 1, 1 to 2, 2 to 4, 4 to 8, 8 to 16, 16 to 48, over 48). Cells count events and use the heat scale. The diagonal is "about right" | yes |
| 10c | Drillthrough everywhere | Every event list drills to Event detail by Event ID. The county map drills by county, and each Event detail visual keeps only the county's largest event (a Top 1 filter by customer-hours), so the page shows that event | yes, needs a click test |
| 10d | One footer per page | One short source line, the flag key and an ⓘ card that opens the full footnotes tooltip | yes |

### 1. Hex tile map

- **File.** A committed TopoJSON, `powerbi/maps/us-states-hex.json`, with one flat-top hexagon per state, DC, Puerto Rico and the Virgin Islands. Each hexagon is keyed by its 2-digit state FIPS code (`01` to `78`), which matches `States[State FIPS]`.
- **Layout.** The standard US hex tile layout. PR and VI sit as their own tiles off the Florida coast. The coordinates are a few degrees from the equator, so Mercator does not stretch them.
- **Script.** It is `powerbi/maps/build_hex.py` (run with `uv run`). It needs only matplotlib, which the project already has, to turn the state letters into outlines.
- **State letters.** Shape maps cannot show labels, so I stack two maps of the same size.
  - The top map is the interactive one. Each hexagon has its state letters cut out as holes.
  - The map underneath draws only the letters, from `us-states-hex-labels.json` keyed by state abbreviation, colored by a `Hex Label Color` measure. Letters are dark on bins 0 to 4 and white on bin 5.
  - Both files carry the same four tiny corner anchors, so both maps fit to the same bounds.
  - Clicks land on the top map. The letter map has interactions turned off.
- **Color.** A `Hex Color` measure bins the metric picked in the Metric chips. Its edges come from the `Heat Legend` table, so the map and the legend can never disagree. States outside the Region chips are white with a border.
- **Click and hover.** A click cross-highlights the page. Hover opens the state tooltip.
- **Fallback.** If the two maps do not line up on screen, I drop the letter map and keep the hexagons with the state tooltip, and the bar beside the map names the states.

### 5. KPI cards and the fixed cohort

Years compare fairly only on the fixed cohort of 3,001 counties (D-108). The trend line and the change arrow therefore use the cohort, and the big number uses the published measure.

| Card | Big number (default 2024) | Trend and change | Good direction |
|---|---|---|---|
| Hours per 1,000 customers | 9,770.1, fixed cohort | 4,896.3 / 5,210.7 / 9,770.1 / 3,880.6, ▲ 87.5% vs 2023 | down |
| Customer-hours lost | 1,707,359,585, every event | cohort customer-hours, ▲ 87.5% vs 2023 | down |
| Outage events | 159,970, every event | cohort events, ▲ 4.4% vs 2023 | down |
| Explained by a NOAA storm | 66.2% | 69.3 / 66.7 / 66.2 / 52.7, ▼ 0.5 points vs 2023 | none, neutral grey |

The cohort trend follows the Region chips. I checked in the live model that summing `County Years` rows with `In fixed cohort` gives exactly the `Year Totals` cohort values in all four years (customer-hours, customers and events). So a regional cohort line is a true subset of the published national one. The year-over-year values (+6.4%, +87.5%, -60.3%) are new numbers on screen. They go into a new check 10, computed separately from the exports with DuckDB.

### 6. Timeline labels

Months at or above 125 million customer-hours get a label, and so does Elliott. That is 8 months plus December 2022.

| Month | Customer-hours | Label |
|---|---|---|
| 2022-09 | 499.72 M | Fiona and Ian |
| 2022-12 | 94.04 M | Elliott (asked for, under the threshold) |
| 2023-02 | 129.80 M | Michigan ice storm |
| 2023-06 | 153.39 M | worst county, Tulsa, OK |
| 2024-05 | 160.14 M | worst county, Harris, TX |
| 2024-07 | 284.26 M | Beryl |
| 2024-08 | 139.88 M | worst county, Cuyahoga, OH |
| 2024-09 | 467.90 M | Helene |
| 2024-10 | 217.97 M | Milton |

These monthly totals come from the live model by event start month. Each year's months add up to its check 01 total (for example 1,707.36 M in 2024 and 703.14 M in 2025). Storm names appear only where the month's worst event is in that storm's path. Other labelled months name their worst county from the data. The worst single event of December 2022 is Moore, NC on 4 December (3,158,278.25 customer-hours), not Elliott. But events that started from 22 to 26 December hold 52,281,625.25 of the month's 94,044,395 customer-hours, more than half, so the Elliott label stands.

A line under the timeline says "Unmatched means NOAA filed no storm record, not that there was no storm. Beryl is unmatched." Beryl's July 2024 is 84% unmatched because the Houston office filed no NOAA events that month.

I stack the columns by storm family instead of painting each month in its one leading color. Unmatched events lead in more than half of the 48 months, so a single leading color would paint most of the timeline grey. Beryl's July 2024 (84% unmatched, since the Houston office filed no NOAA events) would look the same as a quiet month. Stacked columns still show the leading family as the biggest block, and they show the mix.

### 8. The 2024 season story

A new visible page after Overview with six stops. A small disconnected `Story Stops` table holds one row per stop and state, with the window, the caption and the order.

Each stop's states come from the data. A state joins a stop when it holds at least 5% of the customer-hours that NOAA matched to a tropical storm record (Hurricane, Tropical Storm, Tropical Depression, Storm Surge/Tide) in the stop's window. Beryl has no NOAA record, so its stop ranks all events instead. Ranking all events would not work for the other stops. Debby's window is 56.2% Ohio, from the separate Cleveland area storm of 6 August, and Francine's picks up 7.3% from Puerto Rico. Days are event start dates in UTC.

| Stop | Events that started | States picked | Their share | Next state, left out |
|---|---|---|---|---|
| 1 Beryl | 8 to 9 July 2024 | TX | 98.4% of all customer-hours in the window | LA 0.4% |
| 2 Debby | 5 to 9 August | FL, GA | 71.7% and 24.4% of tropical-matched | SC 3.7% |
| 3 Francine | 11 to 12 September | LA | 98.2% of tropical-matched | MS 1.8% |
| 4 Helene | 26 to 28 September | SC, GA, NC, FL | 40.8%, 33.1%, 19.1% and 7.0% of tropical-matched | AL 0.0% |
| 5 Milton | 9 to 11 October | FL | 100% of tropical-matched (rounded) | GA 0.0% |
| 6 The whole year | all of 2024 | all | | |

A stop's numbers count every event that started in its states and days, matched or not. Inland Helene outages that NOAA filed as floods or wind still count. Captions state only numbers that check 10 confirms.

- **Measures.** Story measures apply the selected stop's window and states with `DATESBETWEEN` and `TREATAS`. The bookmarks then only need to set one single-select chip, the same kind of state the Reset bookmark already stores.
- **Previous and Next.** Each bookmark also hides and shows buttons. Twelve Previous and Next buttons are stacked in one spot, and each stop shows only its own pair. This uses the documented `display.mode: "hidden"` state.
- **Captions.** They come from a measure, so no text boxes have to be hidden.
- **Fallback.** The stop chips always work on their own, even if the bookmarks need a click.
- **Numbers.** Every stop number goes into check 10, computed separately with DuckDB from the exports.
- **Whole-year stop.** It must equal check 01 (1,707,359,585 customer-hours and 159,970 events in 2024).

### B. Legends

Wherever color, size or line style carries meaning, the page has a legend or direct labels. Color is never the only cue.

| Legend | Where it sits | How it is built |
|---|---|---|
| Heat scale on both map pages | Inside the map card, bottom left, the same spot on Overview, Hardest hit and 2024 season | A small table on the `Heat Legend` table, filtered to the picked metric. One row per bin with its real range ("Under 2,000", "2,000 to 5,000", "5,000 to 10,000", "10,000 to 25,000", "25,000 to 100,000", "100,000 or more") and the cell in the bin color. A last row is the "No events or outside selection" swatch. The header names the metric, for example "Hours per 1,000 customers". The Shape map cannot draw a gradient legend, so this replaces it |
| Storm families | Right half of the filter strip (x 1232 to 1888, y 92 to 140), on every page that colors by storm. Overview, 2024 season and Storms | One static SVG image with each family's icon, color swatch and name in two rows, written by build.js from the same color constants as the theme, so the colors match exactly |
| Paired bars | Top left of the chart, under its title | Native legend with plain names ("With major event days", "Without major event days"), plus direct data labels on each bar |
| Highlight hint | The first line of the subtitle on every chart that cross-highlights | Text such as "Click any bar or state to highlight it" |
| Flags and markers | Right side of the footer on every page | A short key, "⚠ flagged event. [1] Beryl has no NOAA record. [2] peak not trusted. [3] Puerto Rico capped at the island total. [4] Connecticut planning regions." The ⓘ card opens the full notes |
| None | Single-series charts, and charts whose title or axis already names the series | |

The help tooltip names every color on its page.

## C. Page by page

The canvas stays 1920 by 1080. Every page follows the same frame.

```
y 0-84     header   title + subtitle (x 32-1100)       page navigator (x 1104-1824)   ? help (x 1840)
y 92-140   filter strip   chips on the left            storm legend on the right when the page uses storm colors
y 152-1016 content
y 1024-1064 footer  source line (x 32-1220)             flag key (x 1232-1836)          ⓘ notes (x 1848)
```

Titles get shorter. Each states one finding with a real number and stays on one line, for example "2024 was the worst year, 9,770.1 hours per 1,000 customers". The subtitle says what the page covers in one line.

### Overview

- **Changes.**
  - The hex map hero replaces the cohort chart.
  - The 48-month timeline is new.
  - The KPI cards get trends and change arrows.
  - The metric-by-grouping bar keeps its chips.
  - Bar labels lose the "bn" units. Customer-hours show in millions with the unit in the subtitle ("millions of customer-hours").
  - The top 10 events table gets storm icons, data bars and ⚠ on flagged rows.
- **Year.** The Year chips become single select with 2024 as the default, so every card has one year to compare. Region stays multi select.
- **Headline.** "2024 was the worst year, 9,770.1 hours per 1,000 customers, 2.00 times 2022" (check 01).
- **Interactions.** Year chips do not filter the timeline (it always shows 48 months). Region filters everything. The hex map and bars cross-highlight each other. The KPI cards are filtered, not highlighted.

```
y 92   [2022][2023][2024][2025]  [Northeast][Midwest][South][West][Territory]  (Reset)      | storm legend, two rows |
y 152  [ KPI hours per 1k ~~ ]  [ KPI customer-hours ~~ ]  [ KPI events ~~ ]  [ KPI storm explained ~~ ]
y 288  +-- Hex map hero (x 32, w 1076, h 412) ----------------+  +-- Metric by grouping (x 1124, w 764) ---+
       | [Hours per 1k][Customer-hours][Events][Median hours] |  | [State][Region][Storm type]            |
       |      hex tiles with state letters                    |  | ranked bars, top item in accent        |
       | heat legend table (bottom left)                      |  | "Click a bar to highlight it"          |
       +------------------------------------------------------+  +----------------------------------------+
y 716  +-- 48-month timeline, stacked by family (w 1240) ------+  +-- Top 10 events (x 1288, w 600) -------+
       |   Fiona and Ian     Beryl    Helene  Milton          |  | icon, county, start, data bar, ⚠ [n]    |
       +------------------------------------------------------+  +----------------------------------------+
y 1024 source line                                              flag key                              ⓘ
```

### 2024 season (new)

- **Headline.** It comes from the story caption measure.
- **Checks.** Beryl in Harris is 137,447,054 customer-hours (check 02). The whole year must equal check 01.
- **Interactions.** The stop chips filter everything through the story measures. The map and the table cross-highlight each other.

```
y 92   [1 Beryl][2 Debby][3 Francine][4 Helene][5 Milton][6 Whole year]  (< Previous)(Next >)   | storm legend |
y 152  [ caption card, one or two sentences for the stop, full width                                      ]
y 248  [ KPI customer-hours ]  [ KPI events ]  [ KPI largest event ]  [ KPI NOAA explained ]
y 384  +-- County map, window hours per 1k (w 1076, h 632) ---+  +-- Daily customer-hours by family -------+
       |                                                      |  +----------------------------------------+
       | heat legend table (bottom left)                      |  +-- Top counties in the window, heat -----+
       +------------------------------------------------------+  +----------------------------------------+
```

### Hardest hit

- **Changes.**
  - The county map and the Alaska and Hawaii insets move to the new scale, with the legend table in the map card.
  - The footnote is no longer cut off, because the long source text moves into the ⓘ tooltip.
  - The state bar puts the top state in accent.
  - The county table gets a heat background on hours per 1,000 and data bars on customers.
- **Headline.** "Yancey County, NC lost 497,603.9 hours per 1,000 customers in 2024" (check 04). States come from check 03.
- **Interactions.** Year chips are single select (default 2024) and Region is multi select. Map, bar and table cross-highlight.

```
y 92   [2022][2023][2024][2025]  [Northeast][Midwest][South][West][Territory]  (Reset)
y 152  +-- County map lower 48 (w 1076, h 600) ---------------+  +-- States, top 15 (x 1124, w 764, h 420) -+
       | heat legend table (bottom left)                      |  +----------------------------------------+
y 768  +-- Alaska (w 620, h 248) --+ +-- Hawaii (w 440) -----+  +-- Counties, top 15, heat table (h 428) --+
```

### Storms

- **Changes.**
  - The duplication goes. Today the clustered bar and the Q4 table show the same restoration hours, and the counts bar repeats the table's event counts.
  - The Q4 table stays as the one table, with icons, data bars and heat on the hours columns.
  - The region table becomes a 100% stacked bar of customer-hours by census region and storm family. That answers the regional question (Northeast winter storms, Gulf hurricanes, Texas cold snaps) in storm colors.
  - The counts bar goes, since counts are in the table.
- **Headline.** "Hurricanes take longest, 178.00 hours median, 111.75 to get 90% back" (check 05).
- **Interactions.** Year and Region are multi select. The restoration chart and the region bar cross-highlight.

```
y 92   [2022][2023][2024][2025]  [Northeast][Midwest][South][West][Territory]  (Reset)      | storm legend |
y 152  +-- Restoration by storm type, paired bars (w 1076) ---+  +-- Customer-hours by region and family ---+
       | legend top left, direct labels                       |  | 100% stacked bars, storm colors         |
y 616  +-- Q4 table, icons, data bars, heat (w 1856, h 400) ---------------------------------------------------+
```

### Event detail

- **Default.** The page opens on Allegheny, PA 42003-202504292015, the largest 2025 event with a forecast that is neither unverified nor suspect. It started 2025-04-29 20:15 UTC, lasted 195.75 hours, peaked at 270,977 customers out and cost 14,412,368 customer-hours (Thunderstorm Wind). It spans a feed dropout, so one flag shows. Its numbers are not in any check yet, so they go into check 10.
- **Drill-through example.** Los Angeles 06037-202501071930 (18,436,154 customer-hours, checks 01 and 02) shows every flag and a suspect forecast. The help tooltip and the page subtitle point to it in the Overview top events for 2025.
- **County card.** It shows "Allegheny, PA" on one line and the full event ID on the next.
- **Flags.** They become a short list with ⚠ in warning color on the flags that are set.
- **Forecast panel.** It shows p10 to p90 as a range bar per model with the actual hours as a line, using native error bars. The fallback is the current table with data bars.
- **Interactions.** Back button, drillthrough by Event ID or by county (Top 1 rule).

```
y 92   (< Back)  "Opens on Allegheny, April 2025. Right-click any event, for example Los Angeles in January 2025, to see it here"
y 152  [ Allegheny, PA / 42003-202504292015 ][ Start ][ Hours ][ Peak ][ Customer-hours ][ storm icon + name ]
y 288  +-- Flags, ⚠ list (w 600) ---+  +-- Customer-hours in this county by month, event months in accent ----+
y 704  +-- Unverified reason -------+  +-- Forecast p10 to p90 by model, actual as a line ----------------------+
```

### Forecast

- **Changes.**
  - The calibration grid replaces the scatter.
  - A plain-words strip explains the ranges. "p50 is the middle guess, half of outages end sooner. p90 is the careful guess, 9 in 10 should be back by then. p10 is the hopeful edge, only 1 in 10 end sooner."
  - The coverage chart keeps both calibrations as dots against the 90% line.
  - The model table gets data bars on errors.
- **Headline.** "LightGBM's p90 held for 92.0% of clean 2025 outages" for remaining hours (check 08). Storm types come from check 09.
- **Interactions.** Model and Target chips. Model chips do not filter the model table.

```
y 92   [baseline][lightgbm][random_forest][ridge][xgboost_aft]  [Remaining hours][Hours to T90]  (Reset)
y 152  [ KPI p90 coverage ][ KPI median miss ][ KPI mean log error ][ KPI events ]
y 288  [ plain words for p10, p50 and p90, full width, one line ]
y 344  +-- p90 coverage by storm type, dots (w 1076) ---------+  +-- Calibration grid (w 764) -------------+
y 760  +-- Every model on the same events, data bars ---------+  +-- What LightGBM relies on -------------+
```

### Utilities

- **Changes.**
  - A plain-words line explains the terms. "SAIDI is the average minutes a customer went without power in the year. Major event days are the worst storm days a utility may leave out."
  - The ratio chart uses the pair colors with a legend.
  - The table gets a heat background on both ratios (pale blue under 1, deep red-orange at 4 and over) and data bars on customers.
  - Size band chips are ordered by size.
- **Headline.** "Great Lakes Energy Coop ran 24.02 times its peers in 2025" (check 07). The share comes from check 06.

### Equity

- **Changes.**
  - A plain-words line explains SVI. "The CDC Social Vulnerability Index ranks counties by how hard a disaster would hit the people there, from income, age, disability, language, housing and transport. Quartile 4 is the most vulnerable quarter."
  - The interval charts use the pair colors.
  - The strata table gets heat on the median hours.
- **Headline.** The null result, 0.95 (0.88 to 1.00) by size and 1.06 (0.95 to 1.12) by share (findings Q6).

### Data quality

- **Changes.**
  - KPI cards get ✓ and ⚠ icons.
  - The flags pivot gets heat on counts.
  - The checks table shows ✓ or ✗ with color and words.
  - The plateau caveat stays.
- **Headline.** Checks passed in the latest run, and the 3,001-county cohort.

### Tooltips and the county tooltip check

The county tooltip already reads `Counties[State]` for the hovered county. In review I will hover a real county (Yancey, NC) and confirm it shows Yancey and North Carolina, then log it in review_notes.md.

## D. Model changes

All of these go in one model transaction. After it I use File, Save as and confirm the TMDL files changed before any reload. Then I rerun the nine measure checks.

| Change | What |
|---|---|
| Storm Types | Calculated columns `Storm family` and `Family order`, family sorted by order |
| Trend Years | Calculated table of the four years, not related to anything, for the KPI trend axis |
| Story Stops | Calculated table (stop order, stop, state, start, end, caption), not related, stop sorted by order |
| Heat Legend | Calculated table (metric, bin, order, label, color, label color), the single source of the bin edges |
| Forecast Band, Actual Band | Two calculated tables of hour bands for the calibration grid |
| Data category | `Storm Icon` as Image URL |
| Title measures | Shorter text for the 8 page titles, same numbers |

No column of an imported table changes, the exports and the ExportFolder parameter stay untouched, and no relationship is added.

### New measures

| Group | Measures |
|---|---|
| Color and icons | Storm Color, Storm Icon, Accent Top Color, Accent Year Color, Heat Bin, Hex Color, Hex Label Color, County Heat Color, Legend Label, Legend Color, Flag Icon, Check Status Icon |
| Hex map | Map Metric Value |
| Fixed cohort by region | Cohort Hours per 1k, Cohort Customer Hours, Cohort Events |
| KPI cards | four Trend measures, four Change label measures, one Change Color measure |
| Timeline | Month Label, Month Label Anchor |
| Story | Story Caption, Story Customer Hours, Story Events, Story Largest Event, Story Matched %, Story Hours per 1k, Story Title |
| Forecast | Forecast Grid Count, Forecast Grid Color, Forecast Range Words |
| Event | Event County Line, Event ID Line |
| Page furniture | Help Icon, Info Icon, Source Line |

That is about 45 measures. They follow the existing style (Metrics table, display folders, a one-line description each, format strings where needed).

## E. What does not work natively, and the fallback

| Item | Risk | Fallback |
|---|---|---|
| Letters on the hex map | Two stacked Shape maps must line up exactly | Hexes without letters, state tooltip, the bar beside names the states |
| SVG icons in cards or chips | Cards render SVG measures unevenly, and chips take one image per visual, not per value | Icons only in tables, tooltips and the legend image. Chips stay text |
| Card trend line on a disconnected axis | Not yet seen on screen | A tiny line chart next to the number |
| Custom labels on the combo chart line series | Not yet seen on screen | Text boxes over the named months (the 48 months never move) |
| Previous and Next by hidden buttons | Bookmark display state must apply as documented | Stop chips alone |
| Drillthrough by county from the map | Desktop may keep the old Event ID filter | No drill from the map, the tooltip says to use the event table |
| Error bars for the forecast range | Formatting not yet seen on screen | Table with data bars |
| Gradient legend on the Shape map | Not supported | The heat legend table, which is the plan anyway |
| Navigation buttons in Desktop | Desktop needs Ctrl+click on buttons and the page navigator | Every help tooltip says so |

## F. Review

Each page goes through status, reload and a screenshot to `build/pbi_review/redesign/<page>/pass_<n>.png`. I score it 1 to 5 on clarity, visual design, interactivity, accuracy and accessibility. Clarity also means every color on the page is explained by a legend, a direct label or the help tooltip. I review as an operations manager and as a hiring manager, and against common report design mistakes such as clutter, unexplained colors and charts without a question. Anything under 4 gets fixed, at most three passes per page. What is left goes into `powerbi/review_notes.md` with the click that would show it.

## G. Decisions

I settled eight questions before building. Five answers changed from my first draft, marked below.

1. Storm families. Yes, 7 families plus Other and Unmatched.
2. Overview and Hardest hit Year chips are single select with 2024 as the default. Storms keeps all years.
3. The hex map defaults to hours per 1,000 customers.
4. Heat bins follow the data, with a sixth, darkest bin at 100,000 and over for hours per 1,000 (changed from the draft). Both map legends show it.
5. The timeline is stacked by storm family with labels at 125 million customer-hours plus Elliott, and a line explains that unmatched means NOAA filed no storm record (changed from the draft).
6. The 2024 season page is added, with each stop's states picked from the data (changed from the draft, see section B).
7. The calibration grid replaces the scatter.
8. `scripts/powerbi_backgrounds.py` is deleted in its own commit once nothing refers to it (changed from the draft). Today the runbook, `powerbi/dashboard_plan.md`, `powerbi/design_brief.md` and decision D-145 name it, and tasks.py and the tests do not. The three living docs move to the new background script in Step 4. D-145 is a record of what I did then, so it stays and gets a pointer to the new decision. Then the script goes.

Event detail opens on the largest clean 2025 event with a forecast, with Los Angeles as the drill-through example (changed from the draft).
