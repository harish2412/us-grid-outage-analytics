# Genie benchmark

My Genie space answers questions about the marts in plain English (D-170). This file checks how often it gives my published numbers. The 12 questions and their answers are in `benchmark_questions.csv`. Each answer comes from a table in `docs/findings.md`, and a test fails if the two drift apart. The space never saw these questions. Its sample questions and example SQL ask other things, and a test checks that too.

## How I score

I fixed the rule before the first run. The script compares numbers, never wording.

- **Correct:** Genie's result holds the published value at the published precision, for the right event, place or utility.
- **Partly:** the value is right but the answer drops a condition the published number depends on, like the unverified flag in question 9.
- **Wrong:** a different value or a different event, place or utility.
- **No answer:** Genie asks back, fails or times out.

The script reads "the right event, place or utility" as one of the names or codes in the `entity` column of the question file. It has to be in the same row as the value, or in Genie's text when the result has one row. The score is the number correct out of 12. Partly answers are listed but not counted.

## Run of 2026-12-22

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

## The answers that missed

**Question 9, partly.** Genie found the right event and the right peak, 739,727. It did not read `is_unverified`, which is true for this event, and its text does not say the peak is in doubt. Someone reading the answer would take 739,727 as a firm number. My findings give it only with the flag (D-141, D-148).

**Question 12, wrong.** Genie's SQL compared each utility with the median of its year, reporting standard and size band, as my findings do. It found the right row, utility 38084 in Michigan with 4,400.69 minutes and 24.02 times its peers. But it read only `fct_utility_reliability` and never joined `dim_utility`, so the answer gives a utility number and no name. Number 38084 is Great Lakes Energy Coop in `dim_utility`. Someone reading the answer would have to look it up. The question file lists only the name for this question, so the script scored it wrong.

## What I found when I checked the correct answers

- **Question 1 passed on its FIPS code.** Genie's row has 48201 and TX but never says Harris. My question file accepts the FIPS code as the place for question 1, but only the name for question 12. So two answers that each gave a code without a name got different verdicts. With a name required for both, the score would be 9. With a code accepted for both, it would be 11. I keep the score the fixed rule gave and settle the rule before the next run.
- **Questions 5 and 6 start with the wrong sentence.** Genie's text opens by describing the top 10 California counties in 2023, which is the example SQL in the space. Its SQL and numbers answer the question I asked.
- **Question 11 used an approximate median.** Genie wrote `percentile_approx`, which returned 178.0, the same as the exact median in my findings. It took 83 seconds against 12 to 19 for the others.
- **Question 4** returned 1.995, which rounds to the published 2.00.
- Several answers end by offering a different question. The rule looks only at the result, so that does not change the score.

## Run it again

The space has to be deployed first, with `uv run python tasks.py job-deploy`. Then

```
uv run python scripts/genie_benchmark.py
```

It writes a new `benchmark_results_<date>.csv` and logs the score. Genie can answer differently on another day, so I compare runs by date and do not overwrite an old file.
