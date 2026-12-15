# Case study. Where outage hours come from, 2022 to 2025

## The problem

Storms decide most of a utility's worst days, but they are hard to compare. A storm that cuts power to half of a rural county and one that cuts a tenth of a big city can lose the same customer-hours. Utility reliability reports leave out the storm days by design, so they hide the days that matter most for crews and planning.

I built a pipeline that turns the DOE EAGLE-I county outage feed, read every 15 minutes, into outage events for every US county from 2022 to 2025. It matches each event with the NOAA storm that caused it and compares places per 1,000 customers. It also compares each utility's EIA-861 reliability with the median of its same-size peers. The full results and their footnotes are in `docs/findings.md`.

## What I found

1. **A few storms make much of the loss.** The 20 largest events out of four years hold 17.45% of all customer-hours. Hurricane Beryl in Harris County, Texas, cost 137,447,054 customer-hours on its own.
2. **2024 was twice as bad as 2022.** The same 3,001 counties lost 9,770.1 hours per 1,000 customers in 2024, 2.00 times 2022. Beryl, Helene and Milton all fell that year. 2025 was the mildest year, at 0.79 times 2022.
3. **Hurricanes and ice storms set the restoration bar.** Among outages with 10,000 or more customers out, the median hurricane outage lasted 178.00 hours and the median ice storm 118.75 hours. One large hurricane outage in ten lasted more than 342.30 hours, and one ice storm outage in ten more than 317.05 hours.
4. **Storm days explain part of the gap between utilities, not all of it.** Each year 25.9% to 27.8% of utilities report SAIDI more than twice the median of their same-size peers. Without major event days it is still 19.2% to 21.3%, so about one utility in five trails its peers on ordinary days too.
5. **Vulnerable counties do not wait consistently longer.** Across 48,925 storm outages compared within the same storm type and size, the most socially vulnerable counties' median restoration time was 0.95 or 1.06 times the least vulnerable counties', depending on how size is measured. Neither result shows a consistent gap.

![How long large outages last, by storm type](images/restoration_by_storm.png)

## Recommendations

1. **Plan crews and mutual aid for the long tail, not the median.** The median large outage lasts 11.50 hours, but the 90th percentile is 81.63 hours and far higher for hurricanes and ice storms. Restoration estimates and staging plans should start from the 90th percentile of the storm type ahead.
2. **Benchmark reliability against same-size peers, with and without major event days.** A utility more than twice its peer median without major event days has an everyday problem, like vegetation, aging equipment or staffing. One that is high only with them has a storm problem, which calls for hardening and faster restoration.
3. **Report planned shutoffs apart from damage outages, and audit the outage feed in big events.** In January 2025, several Southern California counties jumped to many times their usual readings in exactly the same slots and fell back together. A cleaning rule now skips those runs (D-148), but a shorter jump stays, and it gives Los Angeles County a peak of 739,727 customers, more than the two utilities there reported together. Ventura read 158.8% of its customers. Public outage data cannot split a shutoff from fire or wind damage. A separate shutoff count in the feed would let regulators and planners see both.

## Limitations

- EAGLE-I misses outages shorter than 15 minutes and is less reliable for small and rural utilities. It is county-level, so utility comparisons come only from EIA-861, which utilities report themselves.
- An event's hours end when few customers are left out, not when the last one is back. So durations understate the wait for the last customers.
- NOAA storm records explain 69.3% of customer-hours in 2022 and 52.7% in 2025. Some large events, including Beryl, have no storm record.
- The vulnerability result is an association across counties. It does not show a cause, and a county average can hide neighborhoods that wait much longer.
