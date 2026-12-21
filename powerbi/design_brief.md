# Report design brief

This brief describes the report as built in `us_grid_outages.Report`. It covers who the pages are for, the colors, the type, the grid and how a reader moves around. `dashboard_plan.md` has the position of every visual and `review_notes.md` the scores and what is left. The decisions behind it are D-151 to D-155, and D-156 to D-165 for the fixes from the independent review in `review_16d.md` and the two newest pages.

## Readers

- **A utility operations director.** They open the report once a week and want to act. Which storms and places cost the most hours, how long restoration takes, and whether a forecast range made two hours in can be trusted for crew planning.
- **A hiring manager with 90 seconds.** They read the Overview headline, glance at two or three pages and judge whether the work is careful. Every page says its finding in the title and shows where the number comes from.

## Design identity

| item | choice |
|---|---|
| Tone | Calm and light, like a printed briefing. A warm off-white page, white cards with a soft shadow and dark slate text. Color appears only where it means something. |
| Signature | One teal accent. It marks the selected chip, the current page and the one bar a chart's title talks about. Everything else on a single series chart is slate. |
| Second signature | Storm families. Every storm type takes its family's color, and the color always comes with the family's icon and name. |
| Footnotes | Markers [1] to [4] in tables and cards, a flag key in every footer and an ⓘ that opens the full notes for the current selection. |
| Numerals | Segoe UI digits are tabular, so numbers line up in tables without a special font. |

## Pages

Each page answers one question. The title gives the answer with a real number, the cards or chips come next, then the main chart, then the detail. The titles below are the defaults when the report opens.

| Page | Question | Title on open | Main visual |
|---|---|---|---|
| Overview | How bad were outages, and which year and events were worst? | 2024 was the worst year, 9,770.1 hours per 1,000 customers, 2.00 times 2022 | Hex tile map of the states, colored by the picked metric |
| 2024 season | What did each storm of 2024 cost, and where? | In Beryl's days Texas lost 207,912,606 customer-hours | County map of the stop's states, with daily customer-hours by storm family |
| Hardest hit | Which counties and states lose the most power per customer? | Yancey, NC lost the most, 497,603.9 hours per 1,000 customers in 2024 | County map with Alaska and Hawaii insets |
| Storms | Which storm types take longest to restore? | Hurricane (Typhoon) outages last longest, 178.00 hours at the median | Paired bars of median hours and hours until 90% are back, by storm type |
| How long | How long did past outages like this one last? | Half of 634,019 past outages ended within 1.50 hours | Four cards for the 10th percentile, median, 90th percentile and T90, over duration bands and the 15 longest outages |
| Seasons | When in the year does each region lose power, and which days did the damage? | Each region has its own season, Midwest August, Northeast December, South September, Territory September, West January | One panel of monthly shares per region, over a calendar of one year |
| Event detail | What happened in one event, and can its numbers be trusted? | Allegheny, PA lost 14,412,368 customer-hours over 195.75 hours | Trust cards for each data quality flag, beside the county's 48 months, with a card that compares the event with similar outages |
| Utilities | Which utilities run far above their peers on SAIDI? | Of utilities with 100,000+ customers, Great Lakes Energy Coop (MI) ran 24.02 times its peers' SAIDI in 2025 | Paired bars with and without major event days, one per utility and state |
| Forecast | Can a forecast made 2 hours in be trusted? | LightGBM's p90 held for 92.0% of clean 2025 outages | p90 coverage by storm type against the 90% target |
| Equity | Do more vulnerable counties wait longer? | No consistent link to vulnerability, the most vulnerable quarter of counties restores at 0.95 times the least (0.88 to 1.00) | Share of outages longer than typical by SVI quartile, in two views |
| Data quality | Can the pipeline's numbers be trusted? | All 138 checks with limits passed in the latest gate run, 194 checks in all | Counties with a customer count each year against the fixed cohort |

Hidden pages are the county, state, storm and footnotes tooltips, and one help tooltip for each visible page.

## Color plan

### Page and text

| Role | Color | Contrast |
|---|---|---|
| Page background | #F6F4EF | |
| Card | #FFFFFF with border #E4E0D8 | |
| Main text | #1F2933 | 14.76 on white, 13.42 on the page |
| Labels and subtitles | #52606D | 6.46 on white, 5.87 on the page |
| Footnotes | #616E7C | 5.21 on white, 4.74 on the page |
| Gridlines | #E9ECEF | decoration only |
| Accent | #0F766E | 5.47 on white |
| Other bars on single series charts | #627D98 | 4.28 on white |

### Storm families

| Family | Storm types | Color | Icon |
|---|---|---|---|
| Tropical | Hurricane (Typhoon), Tropical Storm, Tropical Depression, Storm Surge/Tide | #EE3377 | spiral |
| Thunderstorm | Thunderstorm Wind, Hail, Lightning | #332288 | cloud with a bolt |
| Wind | High Wind, Strong Wind, Dust Storm | #C68800 | wind lines |
| Snow and cold | Winter Storm, Heavy Snow, Blizzard, Winter Weather, Lake-Effect Snow, Extreme Cold/Wind Chill, Cold/Wind Chill, Avalanche | #2AA0CC | snowflake |
| Ice | Ice Storm | #AA4499 | icicles |
| Flood and rain | Flash Flood, Flood, Coastal Flood, Lakeshore Flood, Heavy Rain, Debris Flow | #228833 | waves |
| Tornado | Tornado | #882255 | funnel |
| Other | Volcanic Ashfall | #6B4E16 | dot |
| Unmatched | no NOAA storm record | #878F9C | question mark |

The seven family colors come from a search over the Okabe-Ito and Paul Tol palettes. They stay apart under normal vision and the three common color blindness types (D-151).

### Heat scale

Maps, heat tables and their legends read one table, Heat Legend, so a color and its legend always agree. Lightness drops at every step, so the scale also reads in grayscale. The numbers after a text color are its contrast on that bin.

| Bin | Color | Text on it | Hours per 1,000 | Customer-hours | Events | Median hours | Times peer SAIDI | Customer-hours per day |
|---|---|---|---|---|---|---|---|---|
| 0 | #F2F3F5 | dark, 13.29 | no events | no events | no events | no events | no SAIDI | no outages |
| 1 | #CFE3F4 | dark, 11.20 | under 2,000 | under 2.5 M | under 600 | under 1.25 | under 1 | under 1 M |
| 2 | #F7D58A | dark, 10.43 | 2,000 to 5,000 | 2.5 to 5 M | 600 to 1,500 | 1.25 to 1.50 | 1 to 2 | 1 to 2.5 M |
| 3 | #EFA332 | dark, 6.99 | 5,000 to 10,000 | 5 to 10 M | 1,500 to 3,000 | 1.50 to 1.75 | 2 to 4 | 2.5 to 5 M |
| 4 | #E3722C | dark, 4.71 | 10,000 to 25,000 | 10 to 25 M | 3,000 to 5,000 | 1.75 to 2.00 | 4 or more | 5 to 10 M |
| 5 | #9E2F0A | white, 7.33 | 25,000 to 100,000 | 25 M or more | 5,000 or more | 2.00 or more | | 10 to 25 M |
| 6 | #5E1A06 | white, 12.91 | 100,000 or more | | | | | 25 M or more |

The forecast grid has its own teal ramp, because on that grid the darkest cells are where the forecast was right. Its bins for the share of a forecast row are no events `#F2F3F5`, under 10% `#D3EEEA`, 10% to 20% `#8ED3CA`, 20% to 30% `#3BA99C` and 30% or more `#0F766E`. Dark text reaches 13.29, 12.08, 8.66 and 5.16 on the first four, and white 5.47 on the last.

### Pairs, warnings and change

| Role | Color | Where |
|---|---|---|
| First of a pair | #334E68 | with major event days, median hours, each storm type calibrated on its own |
| Second of a pair | #7A93AB | without major event days, hours until 90% are back, one calibration for all |
| Warning | #B54708 | always with ⚠ or the word Yes, never as a fill, so it does not read as a heat bin |
| Better than last year | #1A7F37 | with ▼ and the word better |
| Worse than last year | #B42318 | with ▲ and the word worse |
| No good or bad direction | #52606D | the share explained by a NOAA storm |

## Type scale

Segoe UI everywhere.

| Use | Size | Weight | Color |
|---|---|---|---|
| Page title | 20 pt | Semibold | #1F2933 |
| Page subtitle | 11 pt | Regular | #52606D |
| Card and chart title | 12 pt | Semibold | #1F2933 |
| Big number | 28 pt | Semibold | #1F2933 |
| Second number | 14 to 16 pt | Semibold | #1F2933 |
| Labels, axes and chips | 10 pt | Regular | #52606D |
| Footnotes | 9 pt | Regular | #616E7C |

## Grid and layout

- The canvas is 1920 by 1080 with 32 pixel margins and 16 pixel gutters.
- The header runs from 0 to 84. The title spans the width at 32, 8, 1856 by 40. Under it the subtitle takes 32, 52, 904 by 28, the page navigator 952, 48, 876 by 32 and the ? for help 1840, 48, 48 by 32. Eleven page buttons fit in the navigator at about 72 pixels each.
- The chip strip runs from 92 to 140. Chips and Reset sit on the left. The storm key sits on the right at 1232 to 1888 on every page that colors by storm. How long needs a second row of chips at 152, so its content starts lower.
- Content runs from 152 to 1016. The footer runs from 1024 to 1068 with the source line, the flag key and the ⓘ.
- The background image `daylight.svg` draws only the page color and two hairlines. Cards come from the visual containers, so a card and its shadow move with the visual.

## Navigation and interaction

- **Pages.** A page navigator in every header. The current page is filled teal. In Desktop a page button needs Ctrl and click, and every help tooltip says so.
- **Chips.** Button slicers for year, region, metric, grouping, size band, storm family, outage size, model, target and the story stops. Overview and Hardest hit pick one year and share it, with 2024 as the default. Storms takes any years. Utilities picks one year, 2025 by default. The Seasons calendar picks one year, 2024 by default. How long picks one storm family and one outage size, or none for all. Regions are shared across Overview, Hardest hit, Storms, How long, Seasons and Utilities.
- **Reset.** One bookmark puts every chip back to its default. The Reset button runs it on every page with chips.
- **Story stops.** Six bookmarks on 2024 season, one for each stop. Each sets the stop chip and shows only that stop's Previous and Next buttons. The chips work on their own too.
- **Highlight.** A click on a bar, a state tile or a county highlights it across the page. Legends ignore clicks. On Overview the timeline ignores the year chip, so all 48 months stay in view. On Utilities the share chart ignores it, and on Forecast the model table ignores the model chip.
- **Drill through.** Event detail takes an event ID, so the Overview table of the ten largest events and the How long table of the 15 longest drill to it. Right-click an event and pick Drill through. Only the event ID passes, so the year chip or the event start of the source row never narrows the county history (D-157). Event detail has a Back button.
- **Tooltips.** Hover a county for its four years, a state tile or state bar for its four years and the picked metric, and a storm bar for its family, events, median hours and 48 months. The ? opens the page's help, and the ⓘ opens the footnotes for the selection.

## Caveats on screen

| caveat | where it shows |
|---|---|
| Years compare only on the fixed cohort of 3,001 counties (D-108) | Overview subtitle, cards and footer, Data quality coverage chart and footer |
| Six unverified events whose peak is not trusted (D-141) | marker [2] and ⚠ in event tables, Event detail flag card and peak check, Data quality card |
| The plateau rule and its known misses (D-148) | Data quality note under the checks table |
| Beryl has no NOAA record | marker [1], the Overview timeline note, the Storms footer |
| Puerto Rico regions capped at the island total and not ranked | marker [3], Hardest hit table subtitle and footer |
| Connecticut planning regions from 2025 | marker [4], Hardest hit footer |
| 2025 empty readings add time but no customer-hours (D-103, D-104) | Storms footer, Event detail empty hours card, Data quality footer |
| The forecast is made 2 hours into an outage and scored on 2025 | Forecast subtitle and footer, Event detail forecast table |
| SVI is an association across counties, not a cause | Equity footer |
| How long describes past outages, not a forecast for one outage, and shows a range only with 30 or more past outages (D-161) | How long subtitle, cards, count line and footer |
| NOAA filed Hurricane Fiona for Puerto Rico as Thunderstorm Wind | Storms region chart subtitle, Seasons panel subtitle |
| Similar outages need 30 or more peers (D-163) | Event detail similar card and footer |

## Accessibility

- Text has at least 4.5 to 1 contrast on its background. `node tools/backgrounds.js` prints every text and fill pair and how many fall under their target, which is none.
- Color is never the only cue. Storm colors come with an icon and name, flags with ⚠ or Yes, change with ▲ or ▼ and a word, and heat colors with a legend of real ranges.
- Every chart, map, card and tooltip card has alt text. The alt texts describe the default view. Tab order follows the reading order, header, chips, cards, main chart, then detail.
- The target is about 2 seconds per visual. The independent review timed every query the pages send, and none passed 2 seconds (`review_16d.md`, F6). Render time needs Performance analyzer, which I have not run.

## How I build and check

- `tools/gen.js` holds every page and `tools/build.js` writes them (D-155). Model changes go through the model in Desktop and a File, Save as, never by hand in the page files.
- After a build I reload the report in Desktop, but only when Desktop has no unsaved changes, and take a screenshot of each page.
- I score each page from 1 to 5 on clarity, visual design, interactivity, accuracy and accessibility. The scores and what is left are in `review_notes.md`.
- The nine measure checks and check 10 in `measure_checks/` prove the numbers on screen. `uv run python tasks.py check-pbi` runs all ten against the model open in Desktop (D-164).
