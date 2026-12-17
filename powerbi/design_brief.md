# Report design brief

This brief turns `dashboard_plan.md` into the eight pages I build in `us_grid_outages.Report`. It keeps the plan's theme, backgrounds and card positions (D-143 to D-145) and changes some visuals where a better chart answers the page's question. Every change from the plan is listed in the last section with the reason.

## Readers

- **A utility operations manager.** They want to act. Which storms and places cost the most hours, how long restoration takes, and whether a forecast range made two hours in can be trusted for crew planning.
- **A hiring manager with 90 seconds.** They open the Overview, read one headline, glance at two or three pages and judge whether the work is careful. Every page must say its finding in the title and show where the number comes from.

## Design identity

| item | choice |
|---|---|
| Tone | Industrial cockpit, as a night control room. Near-black wallpaper, dark card surfaces, high-contrast text, color kept for meaning. It follows the Night Grid theme already in `theme.json`. |
| Signature | Single amber accent. Amber #FFB000 marks one thing per visual, the number the title talks about. Everything else is grey, except storm types, which keep one color each on every page. A thin amber bar on the left of every header band (already in the SVGs) repeats the accent. |
| Second signature | Numbered footnote markers [1] to [4] in tables and cards, explained in a footnote strip at the bottom of every page that lists only the notes that apply to the current selection. |
| Numerals | Segoe UI digits are tabular, so numbers line up in tables without a special font. |

## Pages

Page names are short so they fit the page navigator. The descriptive part lives in each page's dynamic title.

### 1. Overview

| item | choice |
|---|---|
| Question | How much power did storms and outages cost the country, and which years and events were worst? |
| Archetype | Executive summary, variant A (hero). Four KPIs and one hero metric with a clear year story. |
| Main visual | Column chart of fixed cohort hours per 1,000 customers by year, 2024 in amber and the other years grey, with data labels. Four years are too few points for a line (chart selection says columns up to six periods), and highlight and grey makes the doubling obvious at a glance. |
| Other visuals | Four KPI cards. Top 10 events table. Metric by grouping bar (the two field parameters). Customer-hours by storm type bar in storm colors. |
| Slicers | Year tiles (multi-select, synced with Storms), Region dropdown (synced), Metric and Grouping dropdowns. Year and Region filter every visual except the cohort chart. The fixed cohort is national and covers every year by design, so I turn both interactions off for it and its subtitle says "Nationwide, all years". |
| Drillthrough and tooltips | Top events table drills through to Event detail. The table and the storm bar show the county tooltip page. The cohort chart tooltip adds the ratio to 2022. |
| Headline | "In 2024 the fixed cohort lost 9,770.1 hours per 1,000 customers, 2.00 times 2022." Source measure check 01 and findings Q2. |
| Other default numbers | Customer-hours 4,392,059,482 (sum of the four years in check 01). Events 635,418 (forecast_results scope table). Large outages median 11.50 hours with T90 4.50 (check 05, all large outages). Cohort columns 4,896.3, 5,210.7, 9,770.1 and 3,880.6 (check 01). Top 10 events as rows 1 to 10 of check 02. The four-year matched to storm share has no published value, so I check it year by year against check 01 (69.3, 66.7, 66.2, 52.7) and log the all-years value as unpublished. |

### 2. Hardest hit

| item | choice |
|---|---|
| Question | Which states and counties lose the most outage hours per 1,000 customers in a year? |
| Archetype | Analytical canvas, variant B (inline slicers). Only two slicers, and the map needs the full left half. |
| Main visual | Azure Map with a filled county layer, colored from the card color to amber by outage hours per 1,000 customers. The question is where, so geography carries the message. The state bar and county table beside it give exact ranks, which a choropleth cannot. |
| Other visuals | State bar, top 15, sorted, data labels on so the mainland states stay readable next to the territories. County table, top 15 rankable counties with customers, hours per 1,000, rank and a "customers from MCC" marker. |
| Slicers | Year tiles, single select, default 2024, on this page only. Ranks are per year (Q2), so one year at a time is the honest default. Region dropdown, synced. Both filter everything. Clicking a state filters the map and the table. |
| Drillthrough and tooltips | Map and county table show the county tooltip page. |
| Headline | "Yancey, NC lost 497,603.9 hours per 1,000 customers in 2024, the most of any county." Source check 04 and findings Q2. |
| Other default numbers | State bar 2024 top five VI 118,382.5, PR 81,264.3, SC 41,894.2, ME 34,710.3, GA 23,642.0 (check 03). County rows 1 to 5 as check 04 for 2024. |

### 3. Storms

| item | choice |
|---|---|
| Question | Which storm types take longest to restore power, and how much of an outage is the slow tail? |
| Archetype | Comparative benchmark, variant C (rank first). Sixteen storm types ranked on one metric. |
| Main visual | Ranked bar per storm type with two bars each, median hours in grey and median T90 in amber, large outages only, sorted by median hours. The gap between the two bars is the tail. A dumbbell would show it too but Power BI has no native one, and paired bars keep exact labels. |
| Other visuals | Large outage count by storm type in storm colors, so a reader sees that hurricanes are rare but long and thunderstorm wind is common and shorter. Census region table (events, customer-hours, median hours, T90, matched to storm share). The Q4 table (events, usable events, median, p90, median T90, p90 T90). |
| Slicers | Year tiles (synced with Overview) and Region (synced). Both filter everything. |
| Drillthrough and tooltips | Bar tooltips add usable events and p90 hours. |
| Headline | "Large Hurricane (Typhoon) outages ran a median 178.00 hours, with 90% back in 111.75." Source check 05 and findings Q4. |
| Other default numbers | Every row of the bar and the Q4 table as check 05, except the "All large outages" row, which is on the Overview card. Storm types with fewer than 10 usable large outages are left out, as in Q4. |

### 4. Event detail

| item | choice |
|---|---|
| Question | What happened in this one event, and can its numbers be trusted? |
| Archetype | Operational monitor, variant C (incident first). One incident, a status strip, its flags and its timeline. |
| Main visual | A multi-row card of every data quality flag with the unverified reason in full. For the operations manager the first thing after the size of an event is whether to believe it. |
| Other visuals | Six status cards (county, start in UTC, hours with T90, peak, customer-hours, storm with overlap hours). Monthly customer-hours in the same county over all four years, with the months of this event in amber. Forecast range table by model (P10, P50, P90 against what happened). |
| Slicers | None. Drillthrough field Outage Events[Event ID], keep all filters off, so the county history is not cut to the source page's year. The page is saved with Beryl as its drillthrough value. A Back button sits in the filter strip. |
| Drillthrough and tooltips | Target of the Overview top events table. |
| Headline | "Harris, TX lost 137,447,054 customer-hours over 255.25 hours [1]." Source check 02 and findings Q1. |
| Note | Beryl starts in 2024, so its forecast table is empty and its title says why. To see the table and marker [2] on screen I take one extra review pass with the Los Angeles event 06037-202501071930 as the saved value, then put Beryl back. |

### 5. Utilities

| item | choice |
|---|---|
| Question | Which large utilities fall furthest behind their peers, and is it storms or every day? |
| Archetype | Comparative benchmark, variant B (paired). Each utility is a pair, with major event days against without. |
| Main visual | Paired bars for the ten utilities with 100,000 or more customers furthest above their peer median SAIDI, ratio with major event days in amber and without in light grey, and a dashed line at 2 times. Great Lakes Energy Coop dropping from 24.02 to 3.22 says "storms" in one glance, and PREPA staying high says "every day". |
| Other visuals | Share of utilities above twice their peer median by year, with and without major event days, same two colors. Utility table with SAIDI and both ratios, a warning icon and amber text when a ratio is above 2. |
| Slicers | Year tiles, single select, default 2025, on this page only. Region dropdown, synced. Size band dropdown on this page only. The share chart shows every year, so I turn the year interaction off for it and its subtitle says "All years". |
| Drillthrough and tooltips | Bar tooltips add customers, reporting standard and size band. |
| Headline | "Great Lakes Energy Coop hit 24.02 times peer SAIDI in 2025, 3.22 without major event days." Source check 07 and findings Q5. |
| Other default numbers | Hero rows as check 07. Share chart 27.2 and 19.2, 27.5 and 21.3, 27.8 and 20.6, 25.9 and 20.7 (check 06). |

### 6. Forecast

| item | choice |
|---|---|
| Question | Two hours into an outage, can a planner trust the forecast range? |
| Archetype | Comparative benchmark, variant A (side by side). Every model and storm type is judged against one baseline, the 90% target. |
| Main visual | Column chart of p90 coverage by storm type so far, with each type's own calibration in light grey, one calibration for all in dark grey, and the 90% target as an amber dashed line. It shows at a glance where the range holds and where it falls short, which is what a planner needs. Events with no storm yet are on the KPI cards and left out of this chart, since "none" is not a storm type. |
| Other visuals | Four KPI cards (p90 coverage with the one-shift value as subtitle, median error, mean log error, events). Scatter of p50 against actual hours on log axes with symmetry shading for the y equals x line, for the 3,500 largest events. Model table with all five models. Feature importance bar for the picked target. |
| Slicers | Model dropdown, single select, default lightgbm. Target tiles, single select, default Remaining hours. No year or region slicer. A page filter keeps Is suspect false. The model table shows all models, so the Model slicer does not filter it. The importance table has no relationship, so its subtitle says "LightGBM". The page subtitle says "2025 test set, clean events, predictions made 2 hours into each outage". |
| Drillthrough and tooltips | Scatter tooltip shows the event ID, county and storm type. |
| Headline | "Two hours into a 2025 outage, the LightGBM p90 held for 92.0% of clean events." Source check 08 and forecast_results. |
| Other default numbers | Cards 92.0% (one shift 92.1%), 1.30 hours, 0.858, 62,052 (check 08). Model table as the five remaining-hours rows of check 08. Storm bars as the remaining-hours rows of check 09 without "none". |

### 7. Equity

| item | choice |
|---|---|
| Question | Do more socially vulnerable counties wait longer for power after comparable storms? |
| Archetype | Narrative story, variant A. One argument, a null result, told with an anchor chart and a short annotation. |
| Main visual | Share of outages longer than typical for their storm and size, by SVI quartile, for both views, with 95% error bars and an amber line at 50%. Points sitting on the 50% line with overlapping bars is the null result, and it is easier to trust than a sentence. |
| Other visuals | Thesis text box with the two contrasts. Q4 against Q1 bars with error bars and an amber line at 1. Strata table of the eight largest storm type and size groups. |
| Slicers | None. Results are fixed outputs of Q6 over all years and all states, and the subtitle says so. |
| Drillthrough and tooltips | None. |
| Headline | "No consistent link between social vulnerability and restoration time, Q4 runs 0.95 times Q1 (0.88 to 1.00)." Source findings Q6. |
| Other default numbers | Longer shares per quartile and both contrasts (1.06, 0.95 to 1.12) as findings Q6. |

### 8. Data quality

| item | choice |
|---|---|
| Question | Can I trust these numbers, and what does the data leave out? |
| Archetype | Operational monitor, variant A (status tiles). A health check with a freshness stamp. |
| Main visual | The four status cards. A reader should know in five seconds that every check passed and how many events carry a warning. |
| Other visuals | Counties reporting each year, all counties in grey and the fixed cohort in amber. A heat strip matrix of flagged events by flag and year with amber shading and the counts printed. The checks table of the latest run with a pass icon and text. A caveat text box on the plateau rule and its known misses. |
| Slicers | None. Quality Checks has no relationship, and the year breakdowns are already in the charts. The subtitle says "Latest run" with its UTC time, all years, all states. |
| Drillthrough and tooltips | Unverified card tooltip lists the six reasons. |
| Headline | "All 138 quality checks with limits passed in the latest run, 42 bronze, 34 silver and 62 gold." Source `data/gold_exports/summary/quality_results.csv` and D-148. |
| Other default numbers | Fixed cohort 3,001 counties, all counties 3,049, 3,051, 3,053 and 3,028 (findings Q2). Possible frozen feeds 333 events, 74, 82, 95 and 82 by year (findings note). Unverified events 6 (D-141). |

### Tooltip page (hidden)

County tooltip at 480 by 270 on `09_county_tooltip.svg`. County and state, hours per 1,000 customers and events for the hovered selection, and a small amber line of monthly customer-hours. Set explicitly on the map, the county table, the top events table and the storm bar.

## Color plan

| role | color | use |
|---|---|---|
| Wallpaper | #0B0F14 | page background behind the SVG |
| Header and filter strip | #10161D | drawn by the SVGs |
| Card surface | #151B23 | drawn by the SVGs, visual backgrounds stay off |
| Primary text | #E8EDF2 | values, titles (14.7 to 1 on cards) |
| Secondary text | #9AA5B1 | labels, subtitles, footnotes (6.9 to 1) |
| Accent | #FFB000 | the one number each visual is about (9.5 to 1) |
| Comparison series | #9AA5B1 or #6E7A88 | the second bar of a pair |
| Gridlines | #2A333E | value axis only, category gridlines off |
| Sequential ramp | #151B23 to #FFB000 | map and heat strip |
| Pass and fail | #0AAC23 and #DC3C3D | quality table only, always with an icon and the word |

Storm colors stay as in the plan. Thunderstorm Wind #338CED, Hurricane (Typhoon) #E76624, Winter Storm #00A888, High Wind #9887EF, Tropical Storm #E24D8B, Ice Storm #0AAC23. Other types #6E7A88. One change, unmatched moves from #4A5562 to #9AA5B1, because #4A5562 has only 2.3 to 1 contrast on the card color and fails the 3 to 1 rule for chart marks. On charts where storm type is an axis but there are two series (Storms hero, Forecast hero), color follows the series and not the storm, and the storm names sit on the axis.

Color map for measures that appear more than once.

| measure | color |
|---|---|
| Fixed Cohort Hours per 1k (worst year) | #FFB000, other years #6E7A88 |
| T90 Hours | #FFB000 |
| Median Restoration Hours (beside T90) | #6E7A88 |
| SAIDI ratio and share with major event days | #FFB000 |
| SAIDI ratio and share without major event days | #9AA5B1 |
| Forecast p90 Coverage | #E8EDF2 |
| Forecast p90 Coverage One Shift | #6E7A88 |
| Outage Hours per 1k Customers | ramp to #FFB000 |

## Type scale

Four sizes, all Segoe UI.

| size | weight | use |
|---|---|---|
| 32 pt | Semibold | KPI values |
| 20 pt | Semibold | page title |
| 14 pt | Semibold | visual titles, thesis text |
| 10 pt | Regular | labels, axes, tables, slicers, subtitles, footnotes |

## Grid and layout

- Canvas 1920 by 1080. Margin 32, a 12 column grid of 140 pixel columns with 16 pixel gutters, as drawn by `scripts/powerbi_backgrounds.py`.
- Header band 0 to 96. The page title card at 32, 16, 984, 40. The subtitle card (years, region and page scope) at 32, 60, 984, 24. The page navigator at 1040, 32, 848, 32.
- Filter strip 104 to 152. Each slicer is 40 high with its header off and a 10 pt label text box to its left, so the selection is always visible. The reset button sits at 1736, 112, 136, 32.
- Content 168 to 1024. Every visual sits exactly on its SVG card, at the positions in `dashboard_plan.md`.
- Footnote strip 1032 to 1072. Line one is the page's fixed source and caveat. Line two is the dynamic list of the markers that apply.
- The card positions are multiples of 4, not all of 8 (for example 452 and 1076), because the grid is built from 140 pixel columns. I keep them so visuals match the drawn cards exactly.

## Navigation

- One page navigator visual in every header with the eight visible pages (Overview, Hardest hit, Storms, Event detail, Utilities, Forecast, Equity, Data quality). The current page shows in amber. The tooltip page is hidden.
- One bookmark, Reset filters, data only, all pages, current page off. It puts every slicer back to its default, including 2024 on Hardest hit, 2025 on Utilities and LightGBM with remaining hours on Forecast. The Reset button runs it on every page that has slicers.
- Sync groups. Years syncs Overview and Storms. Region syncs Overview, Hardest hit, Storms and Utilities. The single-year slicers on Hardest hit and Utilities stay local, because those pages rank within one year.
- Event detail has a Back button in its filter strip.
- Tab order follows reading order on every page. Header, filter strip, KPIs from the left, then visuals top left to bottom right, then the footnote strip.

## Caveats on screen

| caveat | where it shows |
|---|---|
| Years compare only on the fixed cohort of 3,001 counties (D-108) | Overview cohort chart subtitle and footnote, Data quality coverage chart and footnote |
| Six unverified events whose peak is not trusted (D-141) | marker [2] in tables and cards that hold one, Event detail flag card with the full reason, Data quality unverified card with the six reasons in its tooltip |
| The plateau rule and its known misses (D-148) | marker [2] note text, Data quality caveat text box naming the 2025-01-09 Southern California jump and the two Indiana clusters of September 2024 |
| Beryl unmatched by NOAA | marker [1] on Overview, Storms footnote, Event detail |
| Puerto Rico by LUMA region, capped at the island total, not ranked as counties | marker [3], Hardest hit footnote and map caption |
| Connecticut planning regions from 2025, counted once | marker [4], Hardest hit footnote and map caption |
| 2025 empty readings add time but no customer-hours (D-103, D-104) | Storms footnote, Event detail empty hours flag, Data quality heat strip row and caveat |
| The forecast is a prediction made 2 hours into an event, scored on 2025 | Forecast subtitle and footnote, Event detail forecast table title |

## Model additions through MCP

The pages need these measures. Each is short, none changes a table or an existing measure, and each default value is checked against the source above before I use it.

| folder | measures |
|---|---|
| Titles | Title Overview, Title Hardest Hit, Title Storms, Title Event, Title Utilities, Title Forecast, Title Equity, Title Quality, Subtitle Quality (latest run time), Title Forecast Range (Event detail table title) |
| Footnotes | Footnote Line, a one-line version of Footnote Text that fits the strip when all four notes apply |
| Colors | Cohort Bar Color (amber for the worst year in the selection), Event Month Color (amber for the months of the drilled event) |
| Outages | County Customer Hours All Events (the drilled county over every event and year), County Count Source ("MCC" when the county's customers come from MCC) |
| Forecast | Forecast P50 Hours and Forecast Actual Hours (follow the picked model and target, for the scatter), Forecast Importance Rise (follows the picked target) |
| Quality | Checks Passed Text, Events Spans Dropout, Events Spans Feed Gap, Events Frozen Feed, Events Implausible, Events Empty Slots |

## Changes from dashboard_plan.md

| plan | brief | why |
|---|---|---|
| Overview trend as a line | columns with the worst year in amber | four points, and the doubling should be visible in one glance |
| Overview decomposition tree | customer-hours by storm type bar | the tree opens as one bar until clicked, and the bar answers "which storms" on load |
| Overview KPI for the fixed cohort | KPI for matched to storm share | the cohort value already sits on the hero chart, and a card that repeats it adds nothing |
| Hardest hit filled map | Azure Map filled layer | the legacy filled map is deprecated and the authoring CLI warns on it |
| One year slicer synced everywhere | multi-year synced on Overview and Storms, single year local on Hardest hit and Utilities | ranks are per year, and the published numbers are per year |
| Storms small multiples by year | large outage count by storm type | per-year cells are thin, 2025 has no hurricane, and blank tiles would mislead |
| Utilities scatter as hero | paired bars as hero, scatter dropped | the with and without major event day pair is the finding, and bars show it exactly |
| Forecast key influencers | model table | key influencers fits its own model and cannot be checked, the table matches check 08 |
| Forecast model and target slicers in a card slot | in the filter strip, with a fourth KPI for mean log error | slicers belong in the strip on every page |
| Event detail keeps all filters | keep all filters off | the county history should show all four years whatever page it came from |
| Eight hand-made navigation buttons | one page navigator | it marks the current page on its own and stays right when pages change |
| Story bookmarks 1 to 6 | not built now | they add seven states to keep in step, and Reset covers what this build needs |
| Unmatched #4A5562 | #9AA5B1 | contrast on the card color |
| Visual titles 14 pt and subtitles 11 pt | four sizes, 32, 20, 14 and 10 | the pre-flight checklist allows four |

## How I build and check

- I edit the PBIR files with `powerbi-report-author` and validate after every batch.
- Reload and screenshots go through `powerbi-report-author preview --host desktop`, which drives the same Desktop Bridge and refuses to reload over unsaved changes. I run its status check before every reload.
- Screenshots go to `build/pbi_review/<page>/pass_<n>.png`, which `.gitignore` already covers. At most three passes per page. Anything still wrong goes to `powerbi/review_notes.md`.

## Canonical design contract

```yaml
Design Brief:
  tool: powerbi-report-cli
  contract_version: 1
  mode: brownfield
  design_identity:
    tone: industrial cockpit, night control room (Night Grid theme kept)
    signature: single amber accent per visual plus numbered footnote markers
    current_tone: Night Grid theme defined, no pages built
    current_signature: amber header bar in the SVG backgrounds
  archetype: mixed
  navigation_model: page_navigator
  canvas: { width: 1920, height: 1080, margin: 32, gutter: 16, snap: 4 }
  theme:
    base: powerbi/theme.json registered as the custom theme
    user_overrides: keep palette and backgrounds, add textbox and cardVisual zero padding, hide visual headers on cards, textboxes, slicers and buttons, keep them on charts and tables
  color_map:
    - { measure: "Metrics[Fixed Cohort Hours per 1k]", color: "#FFB000", strategy: highlight_and_grey }
    - { measure: "Metrics[T90 Hours]", color: "#FFB000" }
    - { measure: "Metrics[Median Restoration Hours]", color: "#6E7A88" }
    - { measure: "Metrics[Utility SAIDI vs Peer Median]", color: "#FFB000" }
    - { measure: "Metrics[Utility SAIDI vs Peer Median without MED]", color: "#9AA5B1" }
    - { measure: "Metrics[Share Above Twice Peer Median]", color: "#FFB000" }
    - { measure: "Metrics[Share Above Twice Peer Median without MED]", color: "#9AA5B1" }
    - { measure: "Metrics[Forecast p90 Coverage]", color: "#E8EDF2" }
    - { measure: "Metrics[Forecast p90 Coverage One Shift]", color: "#6E7A88" }
    - { measure: "Metrics[Outage Hours per 1k Customers]", color: "#FFB000", tint: "#151B23", strategy: gradient }
  shared_placements:
    page_title: { kind: cardVisual, xywh: [32, 16, 984, 40], font: 20 }
    page_subtitle: { kind: cardVisual, xywh: [32, 60, 984, 24], font: 10 }
    navigator: { kind: pageNavigator, xywh: [1040, 32, 848, 32] }
    reset: { kind: actionButton, action: Bookmark, target: Reset filters, xywh: [1736, 112, 136, 32] }
    footnote_fixed: { kind: textbox, xywh: [32, 1032, 1856, 20], font: 10 }
    footnote_dynamic: { kind: cardVisual, field: "Metrics[Footnote Line]", xywh: [32, 1052, 1856, 20], font: 10 }
  pages:
    - name: Overview
      role: landing
      archetype: Executive
      layout_variant: A
      variant_rationale: four KPIs and one hero metric (fixed cohort by year) with a clear story
      title_measure: "Metrics[Title Overview]"
      slicers:
        - { field: "Years[Year]", type: tile, multi: true, sync: years }
        - { field: "States[Census region]", type: dropdown, sync: region }
        - { field: "Metric[Metric]", type: dropdown }
        - { field: "Grouping[Grouping]", type: dropdown }
      placements:
        - { id: kpi_hours, kind: cardVisual, xywh: [32, 168, 452, 128], value: "Customer Hours Lost", reference: "Worst Event, Footnote Markers" }
        - { id: kpi_events, kind: cardVisual, xywh: [500, 168, 452, 128], value: Events }
        - { id: kpi_matched, kind: cardVisual, xywh: [968, 168, 452, 128], value: "Matched to Storm %" }
        - { id: kpi_large, kind: cardVisual, xywh: [1436, 168, 452, 128], value: "Median Restoration Hours", reference: "T90 Hours", filter: "Peak customers out >= 10000" }
        - { id: cohort_columns, kind: columnChart, xywh: [32, 312, 920, 336], purpose: "how did the comparable cohort change by year", category: "Years[Year]", y: "Fixed Cohort Hours per 1k", color: "Cohort Bar Color", interactions_off_from: [year, region] }
        - { id: top_events, kind: tableEx, xywh: [968, 312, 920, 336], purpose: "which events cost the most", columns: [Event ID, County, State abbr, Event start, Customer Hours Lost, Storm type, Footnote Markers], top_n: 10, drillthrough: Event detail }
        - { id: metric_by_grouping, kind: barChart, xywh: [32, 664, 1076, 360], purpose: "the picked metric by the picked grouping", category: "Grouping", y: "Metric", top_n: 15, sort_policy: value_desc, title: "Title Metric by Grouping" }
        - { id: storm_hours, kind: barChart, xywh: [1124, 664, 764, 360], purpose: "which storms cost the most hours", category: "Storm Types[Storm type]", y: "Customer Hours Lost", top_n: 8, sort_policy: value_desc, color_strategy: storm_identity }
      space_audit: { content_cell_count: 132, placed_cell_count: 132, empty_cell_pct: 4, unplaced_regions: [], largest_region: { name: metric_by_grouping, pct_of_content: 24 }, balance_rationale: "gutters only, every SVG card holds a visual" }
    - name: Hardest hit
      role: detail
      archetype: Analytical
      layout_variant: B
      variant_rationale: two slicers, the map needs full height
      title_measure: "Metrics[Title Hardest Hit]"
      slicers:
        - { field: "Years[Year]", type: tile, single: true, default: 2024 }
        - { field: "States[Census region]", type: dropdown, sync: region }
      placements:
        - { id: county_map, kind: azureMap, layer: filled, xywh: [32, 168, 1076, 856], location: "Counties[Map location]", color: "Outage Hours per 1k Customers", tooltip_page: County tooltip }
        - { id: state_bar, kind: barChart, xywh: [1124, 168, 764, 420], category: "States[State]", y: "Outage Hours per 1k Customers", top_n: 15, sort_policy: value_desc }
        - { id: county_table, kind: tableEx, xywh: [1124, 604, 764, 420], columns: [County, State abbr, Customers, Outage Hours per 1k Customers, Rank in year, County Count Source], filter: "County Years[Ranking eligible] = true", top_n: 15 }
      space_audit: { content_cell_count: 132, placed_cell_count: 132, empty_cell_pct: 3, unplaced_regions: [], largest_region: { name: county_map, pct_of_content: 58 }, balance_rationale: "the map is the hero of a where question, the ranks stay readable at 764 wide" }
    - name: Storms
      role: detail
      archetype: Comparative
      layout_variant: C
      variant_rationale: sixteen storm types ranked on one metric
      title_measure: "Metrics[Title Storms]"
      slicers:
        - { field: "Years[Year]", type: tile, multi: true, sync: years }
        - { field: "States[Census region]", type: dropdown, sync: region }
      placements:
        - { id: duration_pairs, kind: clusteredBarChart, xywh: [32, 168, 1232, 500], category: "Storm Types[Storm type]", y: [Median Restoration Hours, T90 Hours], filter: "Peak >= 10000, Usable Events >= 10", sort_policy: value_desc }
        - { id: large_counts, kind: barChart, xywh: [1280, 168, 608, 500], category: "Storm Types[Storm type]", y: Usable Events, color_strategy: storm_identity, sort_policy: value_desc }
        - { id: region_table, kind: tableEx, xywh: [32, 684, 764, 340], columns: [Census region, Events, Customer Hours Lost, Median Restoration Hours, T90 Hours, Matched to Storm %] }
        - { id: q4_table, kind: tableEx, xywh: [812, 684, 1076, 340], columns: [Storm type, Events, Usable Events, Median Restoration Hours, P90 Restoration Hours, T90 Hours, P90 T90 Hours], totals: false }
      space_audit: { content_cell_count: 132, placed_cell_count: 132, empty_cell_pct: 4, unplaced_regions: [], largest_region: { name: duration_pairs, pct_of_content: 39 }, balance_rationale: "hero ranked pair on top, two evidence tables below" }
    - name: Event detail
      role: drillthrough
      archetype: Operational
      layout_variant: C
      variant_rationale: one incident, status strip plus its flags and timeline
      title_measure: "Metrics[Title Event]"
      drillthrough: { field: "Outage Events[Event ID]", keep_all_filters: false, saved_value: "48201-202407081415" }
      navigation: [{ element: button, action: Back, label: Back, xywh: [32, 112, 120, 32] }]
      placements:
        - { id: status_cards, kind: cardVisual, count: 6, xywh_first: [32, 168, 296, 128], step_x: 312 }
        - { id: flags, kind: multiRowCard, xywh: [32, 312, 608, 712] }
        - { id: county_history, kind: columnChart, xywh: [656, 312, 1232, 348], y: "County Customer Hours All Events", color: "Event Month Color" }
        - { id: forecast_range, kind: tableEx, xywh: [656, 676, 1232, 348], columns: [Model, Prediction at, Remaining P10, Remaining P50, Remaining P90, Actual remaining hours], title: "Title Forecast Range" }
      space_audit: { content_cell_count: 132, placed_cell_count: 132, empty_cell_pct: 4, unplaced_regions: [], largest_region: { name: flags, pct_of_content: 27 }, balance_rationale: "trust first, then shape, then forecast" }
    - name: Utilities
      role: detail
      archetype: Comparative
      layout_variant: B
      variant_rationale: each utility is a pair, with against without major event days
      title_measure: "Metrics[Title Utilities]"
      slicers:
        - { field: "Years[Year]", type: tile, single: true, default: 2025 }
        - { field: "States[Census region]", type: dropdown, sync: region }
        - { field: "Utility Reliability[Size band]", type: dropdown }
      placements:
        - { id: ratio_pairs, kind: clusteredBarChart, xywh: [32, 168, 1232, 520], category: [Utility name, State abbr], y: [Utility SAIDI vs Peer Median, Utility SAIDI vs Peer Median without MED], filter: "Customers >= 100000", top_n: 10, constant_line: 2, sort_policy: value_desc }
        - { id: share_by_year, kind: clusteredColumnChart, xywh: [1280, 168, 608, 520], category: "Years[Year]", y: [Share Above Twice Peer Median, Share Above Twice Peer Median without MED], interactions_off_from: [year] }
        - { id: utility_table, kind: tableEx, xywh: [32, 704, 1856, 320], sort_policy: value_desc, conditional: "icon and amber text when ratio > 2" }
      space_audit: { content_cell_count: 132, placed_cell_count: 132, empty_cell_pct: 4, unplaced_regions: [], largest_region: { name: ratio_pairs, pct_of_content: 40 }, balance_rationale: "the pair is the finding, the table is the lookup" }
    - name: Forecast
      role: detail
      archetype: Comparative
      layout_variant: A
      variant_rationale: models and storm types against one baseline, the 90% target
      title_measure: "Metrics[Title Forecast]"
      page_filter: "Forecasts[Is suspect] = false"
      slicers:
        - { field: "Forecasts[Model]", type: dropdown, single: true, default: lightgbm }
        - { field: "Forecast Target[Target]", type: tile, single: true, default: Remaining hours }
      placements:
        - { id: kpi_coverage, kind: cardVisual, xywh: [32, 168, 452, 128], value: "Forecast p90 Coverage", reference: "Forecast p90 Coverage One Shift" }
        - { id: kpi_error, kind: cardVisual, xywh: [500, 168, 452, 128], value: "Forecast Median Error" }
        - { id: kpi_log, kind: cardVisual, xywh: [968, 168, 452, 128], value: "Forecast Mean Log Error" }
        - { id: kpi_events, kind: cardVisual, xywh: [1436, 168, 452, 128], value: "Forecast Events" }
        - { id: coverage_by_storm, kind: clusteredColumnChart, xywh: [32, 312, 1232, 400], category: "Forecasts[Storm type so far]", y: [Forecast p90 Coverage, Forecast p90 Coverage One Shift], filter: "Storm type so far <> none", constant_line: 0.9 }
        - { id: pred_vs_actual, kind: scatterChart, xywh: [1280, 312, 608, 400], x: "Forecast P50 Hours", y: "Forecast Actual Hours", details: "Forecasts[Event ID]", top_n: 3500, log_axes: true, symmetry_shading: true }
        - { id: model_table, kind: tableEx, xywh: [32, 728, 1232, 296], rows: "Forecasts[Model]", interactions_off_from: [model] }
        - { id: importance, kind: barChart, xywh: [1280, 728, 608, 296], category: "Forecast Importance[Feature]", y: "Forecast Importance Rise", top_n: 10, sort_policy: value_desc }
      space_audit: { content_cell_count: 132, placed_cell_count: 132, empty_cell_pct: 4, unplaced_regions: [], largest_region: { name: coverage_by_storm, pct_of_content: 31 }, balance_rationale: "coverage against target is the question, the rest explains error and inputs" }
    - name: Equity
      role: detail
      archetype: Narrative
      layout_variant: A
      variant_rationale: one argument with a null result, anchor chart plus annotation
      title_measure: "Metrics[Title Equity]"
      placements:
        - { id: thesis, kind: textbox, xywh: [32, 168, 1856, 128], font: 14 }
        - { id: quartile_longer, kind: lineChart, xywh: [32, 312, 920, 400], category: "SVI Restoration[SVI quartile]", series: View, y: "Longer %", error_bars: [Longer low, Longer high], constant_line: 50, filter: "Part = quartile" }
        - { id: q4_vs_q1, kind: barChart, xywh: [968, 312, 920, 400], category: View, y: "Q4 vs Q1", error_bars: [Q4 vs Q1 low, Q4 vs Q1 high], constant_line: 1, filter: "Part = contrast" }
        - { id: strata, kind: tableEx, xywh: [32, 728, 1856, 296], filter: "Part = strata" }
      space_audit: { content_cell_count: 132, placed_cell_count: 132, empty_cell_pct: 4, unplaced_regions: [], largest_region: { name: quartile_longer, pct_of_content: 23 }, balance_rationale: "thesis, two pieces of evidence, the detail" }
    - name: Data quality
      role: detail
      archetype: Operational
      layout_variant: A
      variant_rationale: desk health check, four status tiles and a freshness stamp
      title_measure: "Metrics[Title Quality]"
      placements:
        - { id: kpi_checks, kind: cardVisual, xywh: [32, 168, 452, 128], value: "Checks Passed Text" }
        - { id: kpi_cohort, kind: cardVisual, xywh: [500, 168, 452, 128], value: "Year Totals[Counties reporting]", filter: "County set = fixed_cohort, one year" }
        - { id: kpi_frozen, kind: cardVisual, xywh: [968, 168, 452, 128], value: "Events Frozen Feed" }
        - { id: kpi_unverified, kind: cardVisual, xywh: [1436, 168, 452, 128], value: "Events", filter: "Is unverified = true" }
        - { id: coverage, kind: clusteredColumnChart, xywh: [32, 312, 920, 340], category: "Years[Year]", series: "Year Totals[County set]", y: "Counties reporting" }
        - { id: flag_strip, kind: pivotTable, xywh: [968, 312, 920, 340], columns: "Years[Year]", values_on_rows: [Events Spans Dropout, Events Spans Feed Gap, Events Frozen Feed, Events Implausible, Events Empty Slots], conditional: "amber background gradient" }
        - { id: checks_table, kind: tableEx, xywh: [32, 668, 1856, 300], filter: "Passed is not blank" }
        - { id: plateau_caveat, kind: textbox, xywh: [48, 976, 1824, 40], font: 10 }
      space_audit: { content_cell_count: 132, placed_cell_count: 132, empty_cell_pct: 4, unplaced_regions: [], largest_region: { name: checks_table, pct_of_content: 30 }, balance_rationale: "status first, then coverage and flags, then the evidence" }
    - name: County tooltip
      role: tooltip
      canvas: { width: 480, height: 270 }
      placements:
        - { id: tt_title, kind: cardVisual, xywh: [16, 12, 448, 28] }
        - { id: tt_hours, kind: cardVisual, xywh: [16, 44, 220, 56], value: "Outage Hours per 1k Customers" }
        - { id: tt_events, kind: cardVisual, xywh: [244, 44, 220, 56], value: Events }
        - { id: tt_line, kind: lineChart, xywh: [16, 112, 448, 142], y: "Customer Hours Lost", color: "#FFB000" }
  interaction_pattern:
    drill_targets: [Event detail]
    cross_filter_rules: "Filter by default. Off for year and region to the Overview cohort chart, year to the Utilities share chart, model to the Forecast model table."
  accessibility:
    alt_text_strategy: "headline and trend where the visual does not follow slicers, chart structure and how to read it where it does"
    contrast_notes: "all text 6.9 to 1 or better on cards, chart marks 3.9 to 1 or better, unmatched moved off #4A5562"
```
