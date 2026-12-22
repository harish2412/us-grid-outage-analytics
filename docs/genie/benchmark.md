# Genie benchmark

My Genie space answers questions about the marts in plain English (D-170). This file checks how often it gives my published numbers. The 12 questions and their answers are in `benchmark_questions.csv`. Each answer comes from a table in `docs/findings.md`, and a test fails if the two drift apart. The space never saw these questions. Its sample questions and example SQL ask other things, and a test checks that too. A second set of 12 held-out questions is in `heldout_questions.csv`, with the SQL behind each expected answer (D-177).

## How I score

I fixed the rule before the first run. The script compares numbers, never wording.

- **Correct:** Genie's result holds the published value at the published precision, for the right event, place or utility.
- **Partly:** the value is right but the answer drops a condition the published number depends on, like the unverified flag in question 9.
- **Wrong:** a different value or a different event, place or utility.
- **No answer:** Genie asks back, fails or times out.

The script reads "the right event, place or utility" as one of the names in the `entity` column of the question file. It has to be in the same row as the value, or in Genie's text when the result has one row. The score is the number correct out of 12. Partly answers are listed but not counted.

**Names only, from run 2.** Run 1 also accepted a FIPS code for questions 1, 6 and 7. That let question 1 pass without a county name, while question 12 failed for giving a utility number. From run 2 a place or utility counts only by its name, like Harris or Great Lakes Energy, or by a state's postal abbreviation like PR. A FIPS code or a utility number does not count, because a reader cannot use it without a lookup (D-176). A test fails if the question file holds one again.

**More than one accepted value.** The `value` column can list numbers split by `|`, like the `entity` column lists names. Only held-out questions 10 and 12 use it, and the benchmark questions keep one value each.

## Run 1, 2026-12-22

I ran each question once, each in a new conversation, from 01:16 to 01:20 UTC. I did not change the space before or after. The SQL Genie wrote, its first 10 result rows and its text for each question are in `benchmark_results_2026-12-22.csv`.

| # | level | question | published | Genie's result | outcome | seconds |
|---|---|---|---|---|---|---|
| 1 | easy | Which outage event lost the most customer-hours? | Harris, TX, 137,447,054 | 48201-202407081415, TX, 137,447,054.25 | correct | 14.1 |
| 2 | easy | How many counties are in the fixed cohort? | 3,001 | 3,001 | correct | 13.4 |
| 3 | medium | Comparing the same counties every year, which year lost the most outage hours per 1,000 customers? | 2024, 9,770.1 | 2024, 9,770.091 | correct | 14.5 |
| 4 | medium | How many times 2022's hours per 1,000 customers did the fixed cohort lose in 2024? | 2.00 | 1.995 | correct | 13.0 |
| 5 | medium | Which state lost the most outage hours per 1,000 customers in 2022? | Puerto Rico, 195,891.0 | PR, 195,891.014 | correct | 13.2 |
| 6 | medium | Which county lost the most outage hours per 1,000 customers in 2024? | Yancey, NC, 497,603.9 | Yancey, NC, 497,603.927 | correct | 17.5 |
| 7 | medium | Which county lost the most outage hours per 1,000 customers in 2025? | Montmorency, MI, 338,916.8 | Montmorency, MI, 338,916.772 | correct | 19.0 |
| 8 | medium | How many large outages had no storm record? | 3,882 | 3,882 | correct | 13.5 |
| 9 | medium | What was the peak customers out in the Los Angeles County event of January 2025? | 739,727, flagged unverified | 739,727, no flag | partly | 13.0 |
| 10 | medium | How many large outages did thunderstorm wind cause? | 1,397 | 1,397 | correct | 12.5 |
| 11 | hard | What is the median duration of large hurricane outages? | 178.00 hours | 178.0 | correct | 83.1 |
| 12 | hard | Which utility with at least 100,000 customers had the highest SAIDI with major event days against its peers in 2025? | Great Lakes Energy Coop, MI, 24.02 times | utility 38084, MI, 24.02 | wrong | 19.3 |

**Score 10 of 12 correct.** One answer was partly right, one was wrong and none went unanswered. The run took 246 seconds.

**This run used a broken space.** Genie joins the lines of an instruction and of an example query with nothing between them, and my lines had no line break. So in this run the instruction read as one block with no space after each sentence, and none of the three example queries could run as Genie saw them (D-174). I keep the score of 10 of 12 as it was recorded. Under the name rule of run 2 it would have been 9, because question 1 named no county.

## The answers that missed

**Question 9, partly.** Genie found the right event and the right peak, 739,727. It did not read `is_unverified`, which is true for this event, and its text does not say the peak is in doubt. Someone reading the answer would take 739,727 as a firm number. My findings give it only with the flag (D-141, D-148).

**Question 12, wrong.** Genie's SQL compared each utility with the median of its year, reporting standard and size band, as my findings do. It found the right row, utility 38084 in Michigan with 4,400.69 minutes and 24.02 times its peers. But it read only `fct_utility_reliability` and never joined `dim_utility`, so the answer gives a utility number and no name. Number 38084 is Great Lakes Energy Coop in `dim_utility`. Someone reading the answer would have to look it up. The question file lists only the name for this question, so the script scored it wrong.

## What I found when I checked the correct answers

- **Question 1 passed on its FIPS code.** Genie's row has 48201 and TX but never says Harris. My question file accepts the FIPS code as the place for question 1, but only the name for question 12. So two answers that each gave a code without a name got different verdicts. With a name required for both, the score would be 9. With a code accepted for both, it would be 11. I keep the score the fixed rule gave. Before run 2 I settled the rule on names only (D-176).
- **Questions 5 and 6 start with the wrong sentence.** Genie's text opens by describing the top 10 California counties in 2023, which is the example SQL in the space. Its SQL and numbers answer the question I asked.
- **Question 11 used an approximate median.** Genie wrote `percentile_approx`, which returned 178.0, the same as the exact median in my findings. It took 83 seconds against 12 to 19 for the others.
- **Question 4** returned 1.995, which rounds to the published 2.00.
- Several answers end by offering a different question. The rule looks only at the result, so that does not change the score.

## Run 2, 2026-12-22

I ran the 12 questions a second time from 20:29 to 20:32 UTC, once each, on the space with the fixes of D-174 and D-175 and with the name rule of D-176. The answers are in `benchmark_results_2026-12-22_2.csv`.

**Run 2 is not a held-out score.** The misses of run 1 and the two failures seen outside the benchmark led to every fix before it. They led to the name rule, the line breaks that made the instruction and the examples readable, and the lines on restoration time, T90 and unmatched. The duration line even names the measure behind question 11. So run 2 shows the fixed space on questions its fixes came from. A held-out score needs new questions that no fix has seen.

| # | published | run 1 result | run 1 | run 2 result | run 2 |
|---|---|---|---|---|---|
| 1 | Harris, TX, 137,447,054 | 48201-202407081415, TX, 137,447,054.25 | correct | Harris, TX, 137,447,054.25 | correct |
| 2 | 3,001 | 3,001 | correct | 3,001 | correct |
| 3 | 2024, 9,770.1 | 2024, 9,770.091 | correct | 2024, 9,770.091 | correct |
| 4 | 2.00 | 1.995 | correct | 1.995 | correct |
| 5 | Puerto Rico, 195,891.0 | PR, 195,891.014 | correct | PR, 195,891.014 | correct |
| 6 | Yancey, NC, 497,603.9 | Yancey, NC, 497,603.927 | correct | Yancey, NC, 497,603.927 | correct |
| 7 | Montmorency, MI, 338,916.8 | Montmorency, MI, 338,916.772 | correct | Montmorency, MI, 338,916.772 | correct |
| 8 | 3,882 | 3,882 | correct | 3,882 | correct |
| 9 | 739,727, flagged unverified | 739,727, no flag | partly | 739,727, no flag | partly |
| 10 | 1,397 | 1,397 | correct | 1,397 | correct |
| 11 | 178.00 hours | 178.0 | correct | 178.0 | correct |
| 12 | Great Lakes Energy Coop, MI, 24.02 times | utility 38084, MI, 24.02 | wrong | Great Lakes Energy Coop, MI, 24.02 | correct |

**Score 11 of 12 correct.** One answer was partly right and none was wrong or unanswered. The run took 195 seconds. Run 1 stays at 10 of 12 as recorded, or 9 under the name rule.

- **Question 1** now joins `dim_county` and names Harris County, so it passes under the name rule.
- **Question 12** now joins `dim_utility` and names Great Lakes Energy Coop. No instruction line asks for that join. The example queries run now, and one of them joins `dim_county` to name counties, which may be why, but I cannot tell.
- **Question 9** is still partly right. Genie gave 739,727 and never mentioned that the event is unverified, although instruction line 12 asks for that. I did not tune for it.
- **Question 11** now takes the exact median with `PERCENTILE_CONT` instead of an approximate one, and took 14.7 seconds instead of 83.1.

## Held-out run 1, 2026-12-22

Run 2 could not show how the space does on questions no fix has seen, so I wrote 12 new ones (D-177). They cover the same marts and kinds of question as the benchmark. There are counts, rankings, medians, joins to `dim_county` and `dim_utility`, and an unverified event. None of them repeats or rewords one of the 12 benchmark questions. I worked out each expected answer with SQL on the marts and kept that SQL in the `expected_sql` column of `heldout_questions.csv`. A test checks that no held-out question comes close to a benchmark, sample or example question.

**No fix was made after the questions were frozen.** I committed the questions and their answers before any of them went to Genie. From then on I did not change the space, its instructions, its example queries or the data. Two expected answers changed after the freeze and before the run, when I reviewed them. Question 10 also accepts 4.37 and 4.38, the two ways 4.375 rounds. Question 12 also accepts 219.06, the median over the 115 utilities. A utility that reports in several states has one row per state with its own SAIDI, so a median per utility is also a fair reading of the question. Both changes only widen what counts as right for those two questions. A test checks that 20 wrong answers, at least one for each question, still fail.

I ran each question once, each in a new conversation, from 20:58 to 21:02 UTC, with no retry. The answers are in `heldout_results_2026-12-22.csv`.

| # | level | question | expected | Genie's result | outcome | seconds |
|---|---|---|---|---|---|---|
| 1 | easy | How many Georgia counties had at least one large outage in 2024? | 39 | 39 | correct | 20.0 |
| 2 | easy | How many outage hours per 1,000 customers did Puerto Rico lose in 2024? | 81,264.3 | 81,264.292 | correct | 13.2 |
| 3 | medium | Which county had the most outage events in 2023? | Austin, TX, 609 | Austin, TX, 609 | correct | 18.5 |
| 4 | medium | Before adjusting for county size, which Florida county lost the most customer-hours in 2022? | Lee, FL, 68,303,540 | Lee, FL, 68,303,540.25 | correct | 19.4 |
| 5 | medium | How many different storm types were behind at least one large outage in 2024? | 20 | 20 | correct | 14.3 |
| 6 | medium | How many large outages in 2024 hit counties in the most socially vulnerable quartile? | 462 | 462 | correct | 19.4 |
| 7 | medium | How many customer-hours did the counties that report in every year lose in 2025? | 629,069,906 | 629,069,905.5 | correct | 14.2 |
| 8 | medium | How many customer-hours did the Kern County outage that started on January 8, 2025 lose? | 152,356, flagged unverified | 152,356.25, no flag | partly | 13.6 |
| 9 | medium | Among utilities with at least one million customers reporting under the IEEE standard, which had the lowest SAIFI without major event days in 2023? | Commonwealth Edison Co, IL, 0.48 | Commonwealth Edison Co, IL, 0.48 | correct | 13.1 |
| 10 | hard | What was the median duration of large outages in the West census region in 2023? | 4.375 hours, or 4.37 or 4.38 | 4.375 | correct | 12.8 |
| 11 | hard | Which county had the longest outage that started in 2025? | Mackinac, MI, 591.5 hours | Mackinac, MI, 591.5 | correct | 20.0 |
| 12 | hard | What was the median SAIDI with major event days for IEEE utilities with 100,000 to 1 million customers in 2024? | 222.03 over 128 utility rows, or 219.06 over 115 utilities | empty, "no reported data" | wrong | 25.9 |

**Score 10 of 12 correct.** One answer was partly right, one was wrong and none went unanswered. The run took 204.5 seconds. This is the first score on questions the space was never tuned on. Run 2 got 11 of 12 on the questions its fixes came from.

### The held-out answers that missed

**Question 8, partly.** Genie found the right event, 06029-202501082315, and the right 152,356.25 customer-hours. It never selected `is_unverified`, and its text does not say the event is unverified. Yet 26.0% of those customer-hours come from the two readings that make the event unverified (D-148). Benchmark question 9 lost the flag the same way in runs 1 and 2. So the unverified line of the instruction has now been missed in all three answers that showed an unverified event.

**Question 12, wrong.** Genie filtered on `size_band LIKE '%100,000%' AND size_band LIKE '%1,000,000%'`. The band is stored as `100k to 1M`, so no row matched and the median came back empty. Its text then said there is "no reported data for this group". That is not true. The group has 128 utility rows with a value in 2024. The expected answer was 222.03 minutes over those rows, or 219.06 over the 115 utilities. A reader would take the answer to mean the data does not exist.

### What I found when I checked the held-out answers

I read the SQL, the rows and the text of all 12 answers. Each of the 10 correct answers rests on the right logic, not on a number that happened to match.

- Questions 10 and 11 left out events with a frozen feed or empty hours, as the duration line says. Keeping them gives 4.5 hours for question 10 and Marshall, IN at 1,906 hours for question 11.
- Question 2 read `fct_state_year`, where Puerto Rico is capped at the island total. Adding up the LUMA regions gives 81,158.7.
- Question 5 left unmatched out of the storm types. Question 3 ranked only the counties where `ranking_eligible` is true.
- Question 9 filtered on `customers >= 1000000` instead of on `size_band`. In this mart the two pick the same rows, so the answer holds.
- Question 4 did not filter on `ranking_eligible`. Lee is eligible, so the answer holds. Its text offers the ranking per 1,000 customers as a next step, which the rule does not score.
- Question 7 gave 629,069,905.5, which rounds to the expected 629,069,906.

## Failures seen outside the benchmark

These answers were not part of a benchmark run, so they do not change any score. Run 1 of 2026-12-22 stays at 10 of 12.

### Restoration time answered with T90, 2026-12-22

I asked in the Genie space "Which storm type has the longest median restoration time for large outages?" Genie answered Hurricane (Typhoon) at 111.75 hours, then Ice Storm at 57.1 and Thunderstorm Wind with 1,364 events at 19.5. The SQL Genie wrote took the median of `t90_hours` over events where `t90_reached` is true. Those are the T90 columns of Q4 in `docs/findings.md`. My findings measure how long large outages last by event duration over usable events, and the marts give the same numbers.

| storm type | Genie's answer | median T90 in Q4 | usable events | median hours in Q4 |
|---|---|---|---|---|
| Hurricane (Typhoon) | 111.75 | 111.75 | 43 | 178.00 |
| Ice Storm | 57.1 | 57.13 | 55 | 118.75 |
| Thunderstorm Wind | 19.5 over 1,364 events | 19.50 over 1,364 events | 1,378 of 1,397 | 35.50 |

The storm type was right, because hurricanes come first on both measures. The measure and every number were wrong. Genie's first query also listed Avalanche with a single event, and only its second query kept storm types with 10 or more events.

The instruction did not say which column "restoration time" means, and T90 fits those words too. I added two lines to it (D-174). Restoration time, duration and how long an outage lasts now mean `duration_hours` over usable events, with a median per storm type only from 10 usable events, as in Q4. T90 is its own measure, used only when a question asks for it and named T90 in the answer.

While checking the fix I found a second fault of my own. Genie joins the lines of an instruction and of an example query with nothing between them. So since the space was first deployed, its instruction read as one block with no space after each sentence, and all three example queries ran words together, like `rank_in_yearFROM`, so none of them could run. The benchmark of 2026-12-22 ran on that space. Every line now ends with a line break, and a test fails if one does not.

After the redeploy I asked the same question once more, at 02:55 UTC. Genie took the exact median of `duration_hours` over usable events with at least 10 per storm type and answered Hurricane (Typhoon) at 178.0 hours, the Q4 number. It returned only the top storm type, so this answer does not show Ice Storm or Thunderstorm Wind. A second question, "What is the median T90 of large hurricane outages?", got 111.75 hours, named as the median T90.

Both checks ask the question the fix was written for, so they show that Genie follows the new lines, not that it handles other wording. The next benchmark run tests a changed space. The new duration line also spells out the measure behind question 11, so a correct answer there no longer tests anything the space was not told.

### Usable counts read as all events and a guess about unmatched, 2026-12-22

At 20:01 UTC, after the fix above, I asked the same restoration question in the Genie space. The main answer was right. Hurricane (Typhoon) at 178.0 hours over 43 usable events, Ice Storm at 118.75 and Blizzard at 82.5, all as in Q4. Its chart also showed Thunderstorm Wind at 35.5 hours, which the retest above did not. Two lines of its Key Findings were wrong.

- "Thunderstorm Wind (1,378 events)" gives the usable count as if it were all of them. Thunderstorm Wind has 1,397 large outages, and 1,378 of them are usable for the median. The same line on unmatched says 3,845 events, the usable count of 3,882 unmatched large outages. The medians are right, because they rest on usable events, but the counts read as every large outage.
- "Unmatched events ... suggesting these may be localized equipment failures rather than weather-driven outages" guesses a cause the data cannot give. Unmatched only means no NOAA storm record matches the event. My findings say the rest has no record "sometimes because NOAA filed none (Beryl) and sometimes because the cause was not weather". The largest event in the data, Beryl in Harris County, is unmatched because the Houston forecast office filed no NOAA events for July 2024 (D-081). A short median says nothing about the cause.

The closing paragraph's reasons for hurricanes and ice storms, like flooding and ice on lines, are also Genie's own words, not something my data shows.

I rewrote the unmatched line of the instruction and deployed it (D-175). It now says that unmatched does not mean a cause other than weather, names Beryl as the largest unmatched event, and tells Genie never to guess the cause. I did not add a line for the counts.

**Tested once, 2026-12-22 20:32 UTC.** To test the line I asked "Which storm type has the shortest median restoration time for large outages?" once. Genie left unmatched out as not a storm type and answered Hail at 8.5 hours over 23 events, which matches Q4 (8.50 over 23 usable events). Its text does not call unmatched outages equipment failures or non-weather, and none of the phrases I searched for, like equipment or non-weather, appear in it. So the D-175 line is tested and passed once. The check has two limits. The answer never mentions unmatched, so it shows that Genie avoids the claim, not how it would describe unmatched outages if it did. And the failure at 20:01 was in the Key Findings summary of the workspace answer, which came after a thought process step. None of my answers through the API has had such a summary, so this check did not go through the same path.

## Run it again

The space has to be deployed first, with `uv run python tasks.py job-deploy`. Then

```
uv run python scripts/genie_benchmark.py
```

It writes a new `benchmark_results_<date>.csv` and logs the score. Genie can answer differently on another day, so I compare runs by date and do not overwrite an old file. The held-out questions run with

```
uv run python scripts/genie_benchmark.py --questions docs/genie/heldout_questions.csv
```

and write `heldout_results_<date>.csv`. Once a space change has been made with these answers in view, a later run on them is no longer held out.
