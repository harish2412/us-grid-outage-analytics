# Findings

These are my answers to the six analysis questions, from four years of county outage data (2022 to 2025). Every table comes from a query in `sql/analysis/` that reads the dbt marts in `workspace.outages_marts`. `uv run python tasks.py check-findings` reruns every query and fails if a table or a number below no longer matches. D-123 in `docs/decisions.md` explains how.

A few terms. An outage event is one county's outage from its first reading at or above the county threshold to its last (D-039). Customer-hours add up every customer out for every hour. Hours per 1,000 customers divide that by the county's customers, so big and small places compare fairly. All times are UTC unless I say otherwise. The notes at the end cover the gaps behind several numbers.

## Q1. The largest outage events

<!-- table q1.top -->

| event rank | event id | county | state | event start | hours | peak out | peak share % | customer hours | storm type | overlap hours | running share % | notes |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 48201-202407081415 | Harris | TX | 2024-07-08 14:15 | 255.25 | 1,660,703 | 90.9 | 137,447,054 | unmatched |  | 3.13 | dropout skipped |
| 2 | 72097-202209171230 | Mayagüez | PR | 2022-09-17 12:30 | 786.00 | 219,197 | 100.0 | 69,990,356 | Thunderstorm Wind | 1.00 | 4.72 | Puerto Rico region, dropout skipped, feed gap inside |
| 3 | 12071-202209280630 | Lee | FL | 2022-09-28 06:30 | 560.00 | 456,573 | 72.6 | 66,587,415 | Hurricane (Typhoon) | 1.00 | 6.24 | customers from MCC, dropout skipped, feed gap inside |
| 4 | 72113-202209171915 | Ponce | PR | 2022-09-17 19:15 | 755.25 | 210,593 | 99.1 | 60,311,708 | Thunderstorm Wind | 1.00 | 7.61 | Puerto Rico region, dropout skipped, feed gap inside, possible frozen feed |
| 5 | 72025-202209170345 | Caguas | PR | 2022-09-17 03:45 | 620.75 | 243,802 | 97.3 | 51,625,402 | Flash Flood | 2.00 | 8.79 | Puerto Rico region, dropout skipped |
| 6 | 72013-202209170945 | Arecibo | PR | 2022-09-17 09:45 | 592.25 | 191,803 | 100.0 | 39,769,925 | Thunderstorm Wind | 0.13 | 9.69 | Puerto Rico region, dropout skipped |
| 7 | 12103-202410091145 | Pinellas | FL | 2024-10-09 11:45 | 238.50 | 449,310 | 78.8 | 39,215,051 | Hurricane (Typhoon) | 22.00 | 10.59 | feed gap inside |
| 8 | 12057-202410091730 | Hillsborough | FL | 2024-10-09 17:30 | 208.50 | 520,308 | 52.1 | 36,411,842 | Hurricane (Typhoon) | 19.50 | 11.42 | customers from MCC, dropout skipped, feed gap inside |
| 9 | 45045-202409270315 | Greenville | SC | 2024-09-27 03:15 | 310.00 | 270,050 | 89.4 | 33,813,040 | Tropical Storm | 8.00 | 12.18 |  |
| 10 | 48201-202405162315 | Harris | TX | 2024-05-16 23:15 | 179.00 | 502,077 | 27.5 | 29,732,815 | Thunderstorm Wind | 1.00 | 12.86 | dropout skipped, feed gap inside |
| 11 | 45083-202409270730 | Spartanburg | SC | 2024-09-27 07:30 | 297.00 | 183,816 | 71.7 | 25,640,818 | Tropical Storm | 8.00 | 13.45 |  |
| 12 | 37021-202409252200 | Buncombe | NC | 2024-09-25 22:00 | 554.25 | 223,578 | 100.0 | 23,640,771 | Tropical Storm | 8.00 | 13.98 | peak above customers, dropout skipped, feed gap inside |
| 13 | 53033-202411192315 | King | WA | 2024-11-19 23:15 | 162.25 | 518,386 | 52.7 | 22,254,451 | High Wind | 17.00 | 14.49 | dropout skipped |
| 14 | 12115-202209280600 | Sarasota | FL | 2022-09-28 06:00 | 237.00 | 257,410 | 82.9 | 21,431,179 | Hurricane (Typhoon) | 1.00 | 14.98 | customers from MCC, dropout skipped |
| 15 | 26163-202302222000 | Wayne | MI | 2023-02-22 20:00 | 205.50 | 311,048 | 39.6 | 20,913,023 | Ice Storm | 8.00 | 15.45 |  |
| 16 | 48339-202407081015 | Montgomery | TX | 2024-07-08 10:15 | 227.00 | 246,212 | 70.2 | 19,846,038 | unmatched |  | 15.91 |  |
| 17 | 06037-202501071930 | Los Angeles | CA | 2025-01-07 19:30 | 432.00 | 739,727 | 19.5 | 18,436,154 | High Wind | 95.00 | 16.33 | unverified peak, dropout skipped, empty slots inside |
| 18 | 12015-202209280230 | Charlotte | FL | 2022-09-28 02:30 | 258.00 | 125,744 | 96.8 | 16,797,913 | Hurricane (Typhoon) | 1.00 | 16.71 | customers from MCC, dropout skipped |
| 19 | 12021-202209280530 | Collier | FL | 2022-09-28 05:30 | 342.50 | 212,911 | 73.7 | 16,399,177 | Hurricane (Typhoon) | 8.00 | 17.08 | customers from MCC, possible frozen feed |
| 20 | 39035-202408062015 | Cuyahoga | OH | 2024-08-06 20:15 | 148.25 | 223,470 | 37.9 | 15,986,856 | Thunderstorm Wind | 1.02 | 17.45 |  |

<!-- end table -->

![The 20 largest outage events](images/top_events.png)

- Hurricane Beryl in Harris County, Texas, is the largest event by far. It cost 137,447,054 customer-hours over 255.25 hours, close to twice the next event. NOAA has no storm record for it, nor for Beryl's event in Montgomery County[^beryl].
- The top 20 events hold 17.45% of all customer-hours in the four years. Six of them are Hurricane Ian or Milton in Florida, and four are Hurricane Fiona in Puerto Rico regions. The Fiona events match Thunderstorm Wind and Flash Flood because NOAA filed no hurricane record for Puerto Rico in 2022[^pr].
- Los Angeles in January 2025 ranks 17th with 18,436,154 customer-hours. Its peak of 739,727 comes from two readings I do not trust[^la], so I flag the event as unverified, like five other Southern California events that month. The table below shows the event with and without them.

<!-- table q1.la -->

| readings kept | event rank | event id | county | state | event start | hours | peak out | peak share % | customer hours | readings left out |
|---|---|---|---|---|---|---|---|---|---|---|
| all | 17 | 06037-202501071930 | Los Angeles | CA | 2025-01-07 19:30 | 432.00 | 739,727 | 19.5 | 18,436,154 |  |
| all but the two | 17 | 06037-202501071930 | Los Angeles | CA | 2025-01-07 19:30 | 432.00 | 398,901 | 10.5 | 18,066,472 | 2 |

<!-- end table -->

## Q2. Outage hours per 1,000 customers

States, top five each year.

<!-- table q2.state -->

| year | place | code | name | counties | customers | events | customer hours | hours per 1,000 |
|---|---|---|---|---|---|---|---|---|
| 2022 | 1 | PR | Puerto Rico | 7 | 1,485,249 | 3,221 | 290,946,933 | 195,891.0 |
| 2022 | 2 | VI | U.S. Virgin Islands | 3 | 56,307 | 359 | 2,392,709 | 42,494.0 |
| 2022 | 3 | ME | Maine | 16 | 886,513 | 1,769 | 17,536,833 | 19,781.8 |
| 2022 | 4 | FL | Florida | 67 | 11,627,878 | 7,017 | 221,879,143 | 19,081.7 |
| 2022 | 5 | WV | West Virginia | 55 | 993,116 | 3,986 | 16,741,771 | 16,857.8 |
| 2023 | 1 | VI | U.S. Virgin Islands | 3 | 56,307 | 364 | 2,246,598 | 39,899.1 |
| 2023 | 2 | ME | Maine | 16 | 886,513 | 1,697 | 31,410,637 | 35,431.7 |
| 2023 | 3 | PR | Puerto Rico | 6 | 1,485,249 | 3,196 | 46,509,829 | 31,314.5 |
| 2023 | 4 | MI | Michigan | 83 | 5,307,102 | 4,563 | 121,511,901 | 22,896.1 |
| 2023 | 5 | KY | Kentucky | 120 | 2,445,600 | 4,780 | 32,802,888 | 13,413.0 |
| 2024 | 1 | VI | U.S. Virgin Islands | 3 | 56,307 | 545 | 6,665,766 | 118,382.5 |
| 2024 | 2 | PR | Puerto Rico | 6 | 1,485,249 | 3,357 | 120,697,708 | 81,264.3 |
| 2024 | 3 | SC | South Carolina | 46 | 3,339,926 | 3,232 | 139,923,518 | 41,894.2 |
| 2024 | 4 | ME | Maine | 16 | 886,513 | 1,839 | 30,771,150 | 34,710.3 |
| 2024 | 5 | GA | Georgia | 159 | 5,358,681 | 9,224 | 126,690,177 | 23,642.0 |
| 2025 | 1 | VI | U.S. Virgin Islands | 3 | 56,307 | 490 | 4,747,482 | 84,314.2 |
| 2025 | 2 | PR | Puerto Rico | 6 | 1,485,249 | 3,144 | 70,299,399 | 47,331.7 |
| 2025 | 3 | WV | West Virginia | 55 | 993,116 | 4,271 | 16,537,565 | 16,652.2 |
| 2025 | 4 | MI | Michigan | 83 | 5,307,102 | 4,992 | 56,411,361 | 10,629.4 |
| 2025 | 5 | AK | Alaska | 7 | 267,310 | 500 | 2,697,995 | 10,093.1 |

<!-- end table -->

Counties, top five each year. Counties under 1,000 customers and Puerto Rico regions are not ranked.

<!-- table q2.county -->

| year | place | code | name | customers | events | customer hours | hours per 1,000 | customers from |
|---|---|---|---|---|---|---|---|---|
| 2022 | 1 | 12015 | Charlotte, FL | 129,889 | 128 | 16,955,768 | 130,540.4 | mcc_referee |
| 2022 | 2 | 51620 | Franklin, VA | 5,533 | 92 | 635,563 | 114,867.6 | eaglei_evidence |
| 2022 | 3 | 12071 | Lee, FL | 628,635 | 134 | 68,303,540 | 108,653.7 | mcc_referee |
| 2022 | 4 | 12027 | DeSoto, FL | 21,129 | 72 | 2,013,759 | 95,307.8 | mcc_referee |
| 2022 | 5 | 26001 | Alcona, MI | 6,071 | 51 | 529,641 | 87,241.1 | eaglei_2024 |
| 2023 | 1 | 48015 | Austin, TX | 10,181 | 609 | 1,196,317 | 117,504.8 | eaglei_2024 |
| 2023 | 2 | 48315 | Marion, TX | 7,743 | 56 | 897,842 | 115,955.3 | eaglei_2024 |
| 2023 | 3 | 06051 | Mono, CA | 5,586 | 68 | 644,830 | 115,436.9 | eaglei_2024 |
| 2023 | 4 | 06015 | Del Norte, CA | 16,211 | 50 | 1,738,846 | 107,263.4 | eaglei_2024 |
| 2023 | 5 | 12079 | Madison, FL | 13,727 | 68 | 1,386,518 | 101,006.6 | eaglei_evidence |
| 2024 | 1 | 37199 | Yancey, NC | 7,907 | 27 | 3,934,554 | 497,603.9 | eaglei_2024 |
| 2024 | 2 | 37121 | Mitchell, NC | 8,839 | 60 | 3,426,911 | 387,703.4 | eaglei_2024 |
| 2024 | 3 | 13003 | Atkinson, GA | 4,952 | 44 | 1,745,861 | 352,556.8 | eaglei_2024 |
| 2024 | 4 | 13161 | Jeff Davis, GA | 8,564 | 45 | 2,612,163 | 305,016.7 | eaglei_2024 |
| 2024 | 5 | 13001 | Appling, GA | 12,491 | 49 | 2,827,231 | 226,341.4 | eaglei_2024 |
| 2025 | 1 | 26119 | Montmorency, MI | 7,909 | 38 | 2,680,493 | 338,916.8 | eaglei_2024 |
| 2025 | 2 | 26135 | Oscoda, MI | 5,072 | 58 | 1,333,866 | 262,986.1 | eaglei_2024 |
| 2025 | 3 | 26141 | Presque Isle, MI | 9,040 | 32 | 1,882,531 | 208,244.6 | eaglei_2024 |
| 2025 | 4 | 26137 | Otsego, MI | 22,615 | 69 | 3,750,191 | 165,827.6 | eaglei_2024 |
| 2025 | 5 | 26031 | Cheboygan, MI | 23,978 | 65 | 3,842,011 | 160,230.7 | eaglei_2024 |

<!-- end table -->

Year totals. The fixed cohort holds the same counties and customers in every year, so it is the line to compare years on[^coverage].

<!-- table q2.year -->

| year | code | counties | customers | events | customer hours | hours per 1,000 | times 2022 |
|---|---|---|---|---|---|---|---|
| 2022 | all_counties | 3,049 | 164,123,542 | 155,325 | 797,038,455 | 4,856.3 | 1.00 |
| 2022 | fixed_cohort | 3,001 | 162,105,680 | 154,507 | 793,724,729 | 4,896.3 | 1.00 |
| 2023 | all_counties | 3,051 | 164,138,637 | 149,910 | 847,729,925 | 5,164.7 | 1.06 |
| 2023 | fixed_cohort | 3,001 | 162,105,680 | 149,108 | 844,677,209 | 5,210.7 | 1.06 |
| 2024 | all_counties | 3,053 | 164,221,943 | 156,613 | 1,586,818,712 | 9,662.6 | 1.99 |
| 2024 | fixed_cohort | 3,001 | 162,105,680 | 155,712 | 1,583,787,281 | 9,770.1 | 2.00 |
| 2025 | all_counties | 3,028 | 163,921,879 | 160,652 | 632,852,533 | 3,860.7 | 0.79 |
| 2025 | fixed_cohort | 3,001 | 162,105,680 | 159,584 | 629,069,906 | 3,880.6 | 0.79 |

<!-- end table -->

![Outage hours per 1,000 customers in the fixed cohort](images/cohort_hours_per_1000.png)

- 2024 was the worst year. The fixed cohort lost 9,770.1 hours per 1,000 customers, 2.00 times 2022. Every county reporting gives 1.99 times, so the jump is real outages and not wider coverage. Beryl, Helene and Milton all fell in 2024. 2025 was the mildest year at 0.79 times 2022.
- The territories lead the state ranking every year. Puerto Rico lost 195,891.0 hours per 1,000 customers in the Fiona year, and the Virgin Islands lead 2023 to 2025. Maine is the mainland state that shows up most often, in the top five from 2022 to 2024.
- The worst counties follow single storms. Yancey County, North Carolina lost 497,603.9 hours per 1,000 customers in 2024 after Helene. That means the average customer there was out for about three weeks. All five of the worst counties in 2025 are in northern Michigan, hit by the ice storm of March 2025. Three of the 2022 top five are Florida counties whose customer counts come from MCC[^mcc].

## Q3. Regional patterns

<!-- table q3.scenario -->

| name | events | counties | peak out | customer hours | median hours | p90 hours | longest hours | median peak share % | suspect events | OE-417 incidents | OE-417 major |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Northeast winter storms | 1,890 | 210 | 105,529 | 90,483,446 | 3.75 | 40.50 | 139.00 | 1.3 | 9 | 27 | 26 |
| Gulf Coast hurricanes | 509 | 121 | 520,308 | 448,211,325 | 9.25 | 123.95 | 560.00 | 3.2 | 1 | 22 | 18 |
| Texas cold snaps | 580 | 152 | 185,025 | 28,880,996 | 2.75 | 26.85 | 181.50 | 1.6 | 0 | 7 | 6 |
| SoCal wind and fires, January 2025 | 60 | 6 | 739,727 | 42,591,691 | 1.50 | 35.70 | 432.00 | 0.4 | 7 | 4 | 3 |

<!-- end table -->

![Outage length in four regional patterns](images/regional_scenarios.png)

Southern California counties in January 2025, checked against OE-417 and the utilities.

<!-- table q3.county -->

| name | events | customers | peak out | peak share % | customer hours | longest hours | suspect events | OE-417 incidents | OE-417 major | OE-417 customers |
|---|---|---|---|---|---|---|---|---|---|---|
| Los Angeles, CA | 3 | 3,799,750 | 739,727 | 19.5 | 21,946,713 | 432.00 | 1 | 3 | 2 | 50,000 |
| Ventura, CA | 9 | 319,506 | 507,301 | 158.8 | 4,667,312 | 98.75 | 1 | 0 | 0 |  |
| San Bernardino, CA | 11 | 845,358 | 251,913 | 29.8 | 6,506,136 | 220.50 | 2 | 0 | 0 |  |
| Riverside, CA | 9 | 863,065 | 105,557 | 12.2 | 7,135,043 | 201.00 | 2 | 0 | 0 |  |
| Orange, CA | 18 | 1,270,187 | 53,326 | 4.2 | 397,623 | 29.00 | 1 | 0 | 0 |  |
| San Diego, CA | 10 | 1,384,956 | 20,253 | 1.5 | 1,938,864 | 89.50 | 0 | 0 | 0 |  |

<!-- end table -->

- Gulf Coast hurricanes are rare but huge. 509 events cost 448,211,325 customer-hours, about five times the 1,890 Northeast winter storm events. One hurricane event in ten lasted more than 123.95 hours, against 40.50 hours for Northeast winter storms and 26.85 hours for Texas cold snaps.
- Northeast winter storms and Texas cold snaps are frequent and mostly short. Their medians are 3.75 and 2.75 hours. Utilities filed 27 OE-417 weather incidents near the Northeast events and 7 near the Texas ones.
- The January 2025 fires show what this data cannot see. EAGLE-I counts customers out but not why. It cannot split a planned shutoff from wind damage or fire damage. NOAA files the Santa Ana winds as High Wind and files wildfires as records that span weeks, which I leave out of matching (D-069). OE-417 has 3 weather incidents that name Los Angeles County. Two of them are major, but both give 50,000 customers, the reporting line itself and not a count.
- The utilities' own reports tell the rest. SCE shut off power to 363,196 customers from 2025-01-02 to 2025-01-17 and to 152,393 more from 2025-01-17 to 2025-01-27. At 16:00 PST on January 8, SCE had 413,639 customers out across its whole territory, 183,186 of them from shutoffs. LADWP had 155,092 out at 13:00 PST that day, and about 40% of its outages came from circuits it cut on purpose. EAGLE-I's peak for Los Angeles County alone is 739,727, more than both utilities' figures added together[^la]. Ventura reads 158.8% of its customers at peak, in the same two readings. These EAGLE-I peaks are not usable for this event.

## Q4. How long large outages last

Large outages peak at 10,000 or more customers out. Hours run from the first reading at or above the county threshold until fewer customers are out than that threshold. So they include the long tail, the slow last hours while crews reach the final customers. T90 leaves the tail out. It runs from the peak until 90% of the peak customers have power again, and it is shown for the usable events that reach it (D-131). Possible frozen feeds and events with empty 2025 slots are counted but left out of the percentiles[^frozen][^empty].

<!-- table q4 -->

| storm type | events | frozen feed | empty slots | events used | median hours | p90 hours | median hours per customer | T90 events | median T90 hours | p90 T90 hours |
|---|---|---|---|---|---|---|---|---|---|---|
| Hurricane (Typhoon) | 45 | 2 | 0 | 43 | 178.00 | 342.30 | 66.31 | 43 | 111.75 | 228.20 |
| Ice Storm | 55 | 0 | 0 | 55 | 118.75 | 317.05 | 41.69 | 54 | 57.13 | 165.10 |
| Blizzard | 17 | 0 | 0 | 17 | 82.50 | 209.15 | 26.74 | 17 | 47.75 | 101.50 |
| Tropical Storm | 208 | 3 | 0 | 205 | 77.25 | 319.30 | 22.67 | 205 | 37.75 | 181.90 |
| Winter Storm | 202 | 0 | 2 | 200 | 59.75 | 129.95 | 19.86 | 193 | 31.00 | 69.60 |
| High Wind | 382 | 1 | 12 | 369 | 49.50 | 131.50 | 14.11 | 363 | 25.75 | 71.90 |
| Heavy Snow | 81 | 0 | 0 | 81 | 42.50 | 102.50 | 11.80 | 80 | 21.63 | 56.25 |
| Coastal Flood | 13 | 0 | 0 | 13 | 40.00 | 50.30 | 10.88 | 13 | 16.75 | 28.85 |
| Tornado | 46 | 0 | 0 | 46 | 38.63 | 98.88 | 11.74 | 45 | 21.50 | 47.75 |
| Thunderstorm Wind | 1,397 | 2 | 17 | 1,378 | 35.50 | 102.65 | 9.34 | 1,364 | 19.50 | 55.68 |
| Strong Wind | 58 | 0 | 1 | 57 | 30.25 | 79.20 | 8.05 | 57 | 14.00 | 37.05 |
| Winter Weather | 30 | 0 | 0 | 30 | 24.25 | 61.15 | 7.03 | 30 | 9.00 | 31.25 |
| Flash Flood | 112 | 0 | 1 | 111 | 20.75 | 72.75 | 5.08 | 110 | 5.13 | 26.63 |
| Flood | 63 | 1 | 1 | 61 | 16.75 | 62.50 | 4.63 | 58 | 5.88 | 29.30 |
| Debris Flow | 13 | 0 | 0 | 13 | 14.75 | 43.45 | 3.03 | 13 | 1.50 | 3.80 |
| Cold/Wind Chill | 12 | 0 | 0 | 12 | 12.88 | 38.78 | 6.15 | 12 | 6.75 | 10.75 |
| Hail | 23 | 0 | 0 | 23 | 8.50 | 22.75 | 3.42 | 22 | 6.00 | 17.60 |
| unmatched | 3,882 | 4 | 33 | 3,845 | 3.75 | 24.75 | 1.52 | 3,811 | 1.50 | 10.50 |
| Other storm types | 28 | 0 | 1 | 27 | 16.75 | 55.20 | 4.37 | 26 | 7.25 | 19.63 |
| All large outages | 6,667 | 13 | 68 | 6,586 | 11.50 | 81.63 | 3.74 | 6,516 | 4.50 | 44.38 |

<!-- end table -->

![How long large outages last, by storm type](images/restoration_by_storm.png)

- Hurricanes and ice storms take the longest. The median large hurricane outage lasted 178.00 hours and the median ice storm 118.75. Ice storms outlast blizzards at 82.50 hours and other winter storms at 59.75, because ice brings down lines and trees across a wide area.
- Thunderstorm wind causes the most large outages, 1,397 of them, with a median of 35.50 hours. Tornadoes cut more deeply in one place but resolve in a similar time, 38.63 hours.
- Most of an event is tail. The median large outage got 90% of its peak customers back in 4.50 hours but lasted 11.50 hours in all. Even hurricanes reach T90 in a median 111.75 hours against 178.00 to fall under the threshold. Ice storms reach T90 in less than half their full hours, 57.13 against 118.75.
- 3,882 of the 6,667 large outages have no storm record. Their median is 3.75 hours and the average peak customer was out for 1.52 hours. No storm record only means no NOAA record matches. Some are weather that NOAA did not file, like Beryl, and some are not weather, and the data cannot tell which.

## Q5. Utility reliability against peers

SAIDI is the minutes without power per customer in a year, and SAIFI the number of interruptions. Each utility is compared with the median of its peers, which report in the same year, under the same standard and in the same size band. A ratio of two means twice the peer median. Major event days (MED) are the storm days a utility may leave out under its standard.

Share of utilities more than twice their peer median.

<!-- table q5.share -->

| year | utilities | above 2x with MED % | above 2x without MED % |
|---|---|---|---|
| 2022 | 953 | 27.2 | 19.2 |
| 2023 | 961 | 27.5 | 21.3 |
| 2024 | 966 | 27.8 | 20.6 |
| 2025 | 965 | 25.9 | 20.7 |

<!-- end table -->

![Utilities with SAIDI more than twice their peer median](images/utility_peer_share.png)

Peer medians in the latest year.

<!-- table q5.peers -->

| year | standard | size band | utilities | SAIDI with MED | SAIDI without MED | SAIFI with MED | SAIFI without MED |
|---|---|---|---|---|---|---|---|
| 2025 | IEEE | Under 10k | 90 | 111.9 | 65.2 | 0.95 | 0.75 |
| 2025 | Other | Under 10k | 49 | 83.0 | 71.9 | 0.91 | 0.60 |
| 2025 | IEEE | 10k to 100k | 494 | 181.6 | 114.4 | 1.54 | 1.20 |
| 2025 | Other | 10k to 100k | 136 | 157.3 | 105.3 | 1.42 | 1.15 |
| 2025 | IEEE | 100k to 1M | 132 | 183.2 | 98.1 | 1.26 | 0.98 |
| 2025 | Other | 100k to 1M | 22 | 160.1 | 109.0 | 1.41 | 1.08 |
| 2025 | IEEE | 1M and over | 37 | 216.6 | 116.4 | 1.18 | 0.94 |
| 2025 | Other | 1M and over | 5 | 232.1 | 66.6 | 1.55 | 0.76 |

<!-- end table -->

Utilities with at least a hundred thousand customers that sit furthest above their peers in the latest year.

<!-- table q5.worst -->

| year | standard | size band | utility | state | customers | SAIDI with MED | SAIDI with MED ratio | SAIDI without MED | SAIDI without MED ratio | SAIFI with MED | SAIFI without MED |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 2025 | IEEE | 100k to 1M | Great Lakes Energy Coop | MI | 133,028 | 4,400.7 | 24.02 | 315.4 | 3.22 | 4.09 | 2.07 |
| 2025 | IEEE | 1M and over | Puerto Rico Electric Pwr Authority | PR | 1,468,223 | 3,547.3 | 16.38 | 2,151.1 | 18.48 | 17.17 | 15.50 |
| 2025 | IEEE | 100k to 1M | City Utilities of Springfield - (MO) | MO | 127,805 | 1,287.8 | 7.03 | 79.5 | 0.81 | 2.27 | 1.01 |
| 2025 | IEEE | 100k to 1M | Monongahela Power Co | WV | 391,428 | 1,250.4 | 6.83 | 553.3 | 5.64 | 3.72 | 2.83 |
| 2025 | IEEE | 100k to 1M | Appalachian Power Co | VA | 553,079 | 1,115.5 | 6.09 | 327.6 | 3.34 | 2.36 | 1.62 |
| 2025 | IEEE | 100k to 1M | Appalachian Power Co | WV | 417,331 | 1,034.5 | 5.65 | 546.3 | 5.57 | 2.98 | 2.48 |
| 2025 | Other | 100k to 1M | Duquesne Light Co | PA | 617,922 | 856.0 | 5.35 | 103.0 | 0.94 | 1.27 | 0.84 |
| 2025 | IEEE | 100k to 1M | Avista Corp | ID | 148,201 | 973.0 | 5.31 | 208.0 | 2.12 | 1.89 | 1.20 |
| 2025 | IEEE | 100k to 1M | Southern Indiana Gas & Elec Co | IN | 156,503 | 948.5 | 5.18 | 82.6 | 0.84 | 1.59 | 0.78 |
| 2025 | IEEE | 100k to 1M | Indiana Michigan Power Co | MI | 132,525 | 931.8 | 5.09 | 141.9 | 1.45 | 1.83 | 1.11 |

<!-- end table -->

- Storms widen the gap between utilities. With major event days, 25.9% to 27.8% of utilities run more than twice their peer median each year. Without them it is 19.2% to 21.3%. So about one utility in five is far behind its peers even on ordinary days.
- Among large utilities, Great Lakes Energy Coop in Michigan had the worst 2025, at 4,400.7 minutes, 24.02 times its peers. Without major event days it is 3.22 times. This is most likely the same March 2025 ice storm behind the Michigan counties in Q2, seen from the utility side.
- Some utilities are behind on ordinary days too. The Puerto Rico Electric Power Authority is 18.48 times its peers without major event days. City Utilities of Springfield and Duquesne Light look bad only because of storms, at 0.81 and 0.94 times their peers without major event days.

## Q6. Social vulnerability and restoration time

This is my own question. Do counties with higher social vulnerability wait longer for power after comparable storms? I used the CDC/ATSDR Social Vulnerability Index (SVI) 2022, the edition closest to the study years, by county (D-121). Quartile 1 is the least vulnerable quarter of US counties and quartile 4 the most.

Each outage is compared only with outages of the same storm type and size. I take the median duration of each group and ask how often an outage runs longer than its group's median. With no link to SVI, every quartile sits near half. Size is measured two ways, as customers out at peak and as the share of the county's customers out. The intervals come from resampling counties, because outages in one county are not independent (D-127).

<!-- table q6.quartile -->

| view | SVI quartile | counties | events | median relative | median low | median high | longer % | longer low | longer high |
|---|---|---|---|---|---|---|---|---|---|
| size | 1 | 698 | 10,154 | 1.00 | 1.00 | 1.07 | 49.4 | 47.7 | 51.1 |
| size | 2 | 720 | 12,662 | 1.02 | 1.00 | 1.09 | 50.2 | 48.2 | 52.0 |
| size | 3 | 734 | 13,027 | 1.00 | 0.98 | 1.07 | 49.4 | 47.4 | 51.3 |
| size | 4 | 738 | 13,082 | 0.95 | 0.90 | 1.00 | 47.4 | 45.3 | 49.5 |
| share | 1 | 694 | 9,982 | 0.95 | 0.89 | 1.00 | 46.6 | 44.8 | 48.3 |
| share | 2 | 716 | 12,638 | 1.05 | 1.00 | 1.11 | 50.6 | 48.9 | 52.3 |
| share | 3 | 730 | 12,997 | 1.00 | 1.00 | 1.08 | 50.0 | 48.3 | 51.7 |
| share | 4 | 736 | 13,036 | 1.00 | 0.92 | 1.02 | 48.2 | 46.3 | 50.1 |

<!-- end table -->

<!-- table q6.contrast -->

| view | events | strata | q4 vs q1 | q4 vs q1 low | q4 vs q1 high | longer gap | longer gap low | longer gap high |
|---|---|---|---|---|---|---|---|---|
| size | 48,925 | 38 | 0.95 | 0.88 | 1.00 | -1.9 | -4.7 | 0.8 |
| share | 48,653 | 41 | 1.06 | 0.95 | 1.12 | 1.7 | -0.8 | 4.3 |

<!-- end table -->

![Outages longer than the typical one for their storm and size](images/svi_restoration.png)

The largest groups, with the median hours in each quartile.

<!-- table q6.strata -->

| view | events | storm type | size | q1 median hours | q2 median hours | q3 median hours | q4 median hours |
|---|---|---|---|---|---|---|---|
| size | 10,811 | Thunderstorm Wind | 1,000 to 9,999 | 11.25 | 10.25 | 10.75 | 10.75 |
| size | 9,175 | Thunderstorm Wind | 100 to 999 | 3.75 | 4.00 | 4.00 | 3.75 |
| size | 2,713 | Winter Storm | 100 to 999 | 2.50 | 2.25 | 2.50 | 2.50 |
| size | 2,098 | High Wind | 1,000 to 9,999 | 14.88 | 13.00 | 11.50 | 6.25 |
| size | 1,811 | High Wind | 100 to 999 | 2.75 | 3.00 | 2.75 | 3.00 |
| size | 1,681 | Winter Weather | 100 to 999 | 2.00 | 2.50 | 2.25 | 2.00 |
| size | 1,674 | Heavy Snow | 100 to 999 | 2.25 | 2.75 | 2.25 | 2.00 |
| size | 1,590 | Flash Flood | 100 to 999 | 2.50 | 2.88 | 2.75 | 3.00 |

<!-- end table -->

- I find no consistent link between social vulnerability and restoration time. With size as customers out, the most vulnerable quartile's median is 0.95 times the least vulnerable one's (95% interval 0.88 to 1.00). With size as a share of customers, it is 1.06 times (0.95 to 1.12). The two views point in opposite directions, and each interval includes no difference or sits at its edge.
- The comparison is large. It covers 48,925 outage events in 38 groups of storm type and size, with 698 to 738 counties in each quartile. Across both views the intervals run from 0.88 to 1.12. A gap larger than that is unlikely, but a smaller one could hide inside them.
- Single groups can mislead. High Wind outages of 1,000 to 9,999 customers last a median 14.88 hours in quartile 1 but 6.25 hours in quartile 4. High wind in the West and on the Plains hits different utilities and terrain than in the East, so the place drives this gap more than vulnerability does. These results describe an association across counties. They do not show that vulnerability causes faster or slower restoration, and a county average can hide neighborhoods that wait much longer.

## Notes

[^beryl]: Beryl in Harris and Montgomery counties has no storm record because the Houston forecast office filed no NOAA events for July 2024 in the file I use (D-071, D-081). So Beryl counts as unmatched in Q1 and Q4.

[^la]: On 2025-01-08 from 21:00 to 22:30 UTC (13:00 to 14:30 PST), Los Angeles, San Bernardino and Orange read several times the hour before and after, for seven readings in exactly the same slots. Ventura does the same with readings above twice its customers. PowerOutage.us showed a similar short jump to more than 1.5 million in Southern California at 13:45 PST. Los Angeles, San Bernardino and Tulare do it again on 2025-01-10 from 01:00 to 02:00 UTC. Real outages in neighboring counties do not start and end in the same quarter hour and stay flat in between, so a cleaning rule now skips such runs like spikes (D-148). A shorter jump on 2025-01-09 at 02:45 and 03:00 UTC stays in the data, because too few counties rise far enough for the rule. It sets the peaks of Los Angeles, Ventura, Kern and Orange, and a second step on 2025-01-10 at 02:15 and 02:30 UTC sets those of San Bernardino and Tulare. I flag those six events as unverified (D-141). The Los Angeles peak of 739,727 is more than the two utilities reported together. Without those two readings the event keeps 18,066,472 customer-hours and still ranks 17th, and its peak falls to 398,901 (D-130).

[^pr]: Puerto Rico reports by its six LUMA regions, not by municipio. They count in state totals against the island total and are not ranked as counties (D-033, D-073). In the island blackout of 2025-04-16, all 6 regions went dark together. The 6 events hold 16,701,432 customer-hours, and each holds 15 hours of empty readings (D-104). OE-417 has no Puerto Rico incident that day.

[^coverage]: EAGLE-I covers more or fewer counties from year to year, 3,049 to 3,053 with a customer count in 2022 to 2024 and 3,028 in 2025. The fixed cohort is the 3,001 counties that report in every year (D-108).

[^mcc]: These counties take their customer count from the EAGLE-I MCC file after the EIA check in D-058, so their rank depends on that choice.

[^frozen]: A possible frozen feed repeats the same reading for more than 24 hours (D-044). There are 74, 82, 95 and 82 such events in 2022 to 2025.

[^empty]: The 2025 EAGLE-I file has empty readings. Runs of up to 24 hours stay inside an event and add time but no customer-hours (D-103, D-104). 1,091 events hold 1,308.75 empty hours in all. Connecticut switched from 8 old counties to 9 planning regions on 2025-05-29. Both sets stay out of the 2025 county ranks, and the old counties have no SVI rank (D-105).

## What this data cannot show

- EAGLE-I misses outages shorter than 15 minutes and is less reliable for small and rural utilities. An event's hours end when the county drops below its threshold, not when the last customer is back.
- EAGLE-I is county-level. Utility comparisons come only from EIA-861, which utilities report themselves.
- The plateau rule catches a feed fault only when at least three counties of one state share it in full, with a reading in the hour before and after (D-148). It misses the shorter Southern California jump of 2025-01-09 and two clusters in northern Indiana in September 2024, which stay in the data.
- NOAA records explain 69.3%, 66.7%, 66.2% and 52.7% of customer-hours in 2022 to 2025. The rest has no storm record, sometimes because NOAA filed none (Beryl) and sometimes because the cause was not weather.
- OE-417 depends on utilities filing it. Its customer counts often give the 50,000 reporting line instead of a real count.
- SVI 2022 ranks 3,010 of the rankable counties. It has no rank for 12, the old Connecticut counties, the Virgin Islands and Valdez-Cordova, Alaska.
