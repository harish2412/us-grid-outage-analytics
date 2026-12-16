# Restoration forecast results

These are the test results of the restoration forecast on 2025. I scored it once after every choice was fixed on 2022 to 2024, and once more after adding a conformal shift per storm type (D-140), which I fixed on 2024 before the rescore. The plateau rule of D-148 later changed some 2025 readings, so I scored 2025 a third time with the same models and shifts. The last section says what moved. The [model card](model_card_restoration.md) explains what it predicts, how and its limits. The decisions are D-133 to D-140. The tables come from `sql/analysis/forecast_scope.sql`, `sql/analysis/forecast_metrics.sql` and the CSVs in `docs/forecast/`, and `tasks.py check-findings` fails if any of them changes.

## Events in scope

<!-- table forecast_scope -->

| start year | events | in scope | suspect | T90 by the moment | T90 not reached | cut off |
|---|---|---|---|---|---|---|
| 2022 | 158,546 | 60,814 | 74 | 1,294 | 2,125 | 0 |
| 2023 | 153,106 | 58,755 | 82 | 1,306 | 2,194 | 0 |
| 2024 | 159,970 | 62,092 | 101 | 1,379 | 2,335 | 0 |
| 2025 | 163,796 | 63,010 | 948 | 1,316 | 2,575 | 10 |
| all | 635,418 | 244,671 | 1,205 | 5,295 | 9,229 | 10 |

<!-- end table -->

- 244,671 of 635,418 events last more than two hours and have a county customer count. The rest had already ended when a forecast would be made.
- 2025 holds 948 suspect events, most of them from the empty slots in the new EAGLE-I file. Earlier years have 74 to 101, all but 6 of them frozen feeds.
- 10 events are cut off by the end of the data, all in 2025. Their remaining hours are only a lower bound.

## All models on the same events

Errors compare p50 with the actual hours after the prediction moment. Coverage is the share of events at or under p90, and between p10 and p90, after the conformal shift of the event's storm type. Single shift p90 coverage uses one shift for all events, as the first scoring did. Raw p90 coverage is the share before any shift. `all` holds every 2025 event and `clean` leaves out the suspect ones.

<!-- table forecast_metrics.overall -->

| predicts | event set | model | events | median abs error hours | mean abs log error | p90 coverage % | single shift p90 coverage % | p10 p90 coverage % | median width hours | raw p90 coverage % |
|---|---|---|---|---|---|---|---|---|---|---|
| remaining | all | baseline | 63,000 | 1.50 | 0.968 | 91.5 | 91.6 | 90.1 | 8.30 | 89.8 |
| remaining | all | ridge | 63,000 | 1.41 | 0.890 | 91.6 | 91.7 | 80.9 | 7.51 | 92.1 |
| remaining | all | random_forest | 63,000 | 1.28 | 0.871 | 91.2 | 91.3 | 80.7 | 6.63 | 90.9 |
| remaining | all | lightgbm | 63,000 | 1.31 | 0.866 | 91.5 | 91.7 | 81.0 | 6.90 | 90.7 |
| remaining | all | xgboost_aft | 63,000 | 1.28 | 0.865 | 91.3 | 91.3 | 80.8 | 6.58 | 94.3 |
| remaining | clean | baseline | 62,052 | 1.25 | 0.960 | 91.9 | 92.0 | 90.4 | 8.30 | 90.2 |
| remaining | clean | ridge | 62,052 | 1.40 | 0.883 | 92.0 | 92.1 | 81.3 | 7.51 | 92.6 |
| remaining | clean | random_forest | 62,052 | 1.27 | 0.863 | 91.7 | 91.8 | 81.0 | 6.63 | 91.3 |
| remaining | clean | lightgbm | 62,052 | 1.30 | 0.858 | 92.0 | 92.1 | 81.3 | 6.90 | 91.1 |
| remaining | clean | xgboost_aft | 62,052 | 1.27 | 0.857 | 91.7 | 91.8 | 81.1 | 6.58 | 94.6 |
| t90 | all | baseline | 59,119 | 1.75 | 0.930 | 91.2 | 91.4 | 82.9 | 8.78 | 90.1 |
| t90 | all | ridge | 59,119 | 1.61 | 0.856 | 91.4 | 91.4 | 81.1 | 8.43 | 91.9 |
| t90 | all | random_forest | 59,119 | 1.50 | 0.842 | 90.9 | 91.0 | 80.7 | 7.64 | 90.9 |
| t90 | all | lightgbm | 59,119 | 1.57 | 0.836 | 91.3 | 91.2 | 80.7 | 7.79 | 90.4 |
| t90 | all | xgboost_aft | 59,119 | 1.56 | 0.837 | 91.1 | 91.2 | 80.8 | 7.75 | 92.3 |
| t90 | clean | baseline | 58,215 | 1.75 | 0.923 | 91.5 | 91.7 | 83.2 | 8.78 | 90.5 |
| t90 | clean | ridge | 58,215 | 1.60 | 0.849 | 91.8 | 91.8 | 81.4 | 8.43 | 92.3 |
| t90 | clean | random_forest | 58,215 | 1.49 | 0.835 | 91.3 | 91.4 | 81.0 | 7.64 | 91.3 |
| t90 | clean | lightgbm | 58,215 | 1.56 | 0.829 | 91.6 | 91.6 | 81.0 | 7.79 | 90.8 |
| t90 | clean | xgboost_aft | 58,215 | 1.54 | 0.830 | 91.5 | 91.5 | 81.1 | 7.75 | 92.7 |

<!-- end table -->

- Every model lands near its coverage target on 2025, with p90 above the actual hours for 90.9% to 92.0% of events. Calibrating on 2024 carried over to a new year.
- The learned models beat the baseline on log error for both targets. For remaining hours on clean events the baseline scores 0.960 and the models 0.857 to 0.883. LightGBM and XGBoost AFT are level, 0.858 and 0.857.
- The baseline's ranges are the widest, a median 8.30 hours for remaining hours against 6.58 to 7.51 for the models.
- Raw p90 coverage shows why the shift matters. XGBoost AFT's own p90 covered 94.6% of clean events, so the shift pulled it in. The baseline's covered 90.2% and needed little.
- Leaving out suspect events changes the scores only a little, except the baseline's median miss in hours, which moves from 1.50 to 1.25 because its guesses sit on 15-minute steps.

## LightGBM by storm type

Clean events only. The baseline column gives the baseline's median error on the same events. The low and high columns give a 95% Wilson score interval for p90 coverage, since some types have only a few hundred test events.

<!-- table forecast_metrics.storm -->

| predicts | storm type | events | median abs error hours | mean abs log error | p90 coverage % | p90 coverage low % | p90 coverage high % | single shift p90 coverage % | p10 p90 coverage % | median width hours | baseline median abs error hours |
|---|---|---|---|---|---|---|---|---|---|---|---|
| remaining | none | 53,657 | 1.20 | 0.862 | 91.7 | 91.5 | 92.0 | 92.1 | 81.2 | 6.39 | 1.25 |
| remaining | Thunderstorm Wind | 4,165 | 3.30 | 0.716 | 94.0 | 93.3 | 94.7 | 92.8 | 82.0 | 18.94 | 4.75 |
| remaining | High Wind | 788 | 4.22 | 0.964 | 95.1 | 93.3 | 96.4 | 87.7 | 84.0 | 36.66 | 6.25 |
| remaining | Winter Storm | 638 | 4.23 | 1.074 | 93.9 | 91.8 | 95.5 | 86.7 | 83.4 | 45.67 | 5.75 |
| remaining | Flash Flood | 574 | 2.16 | 0.892 | 92.5 | 90.1 | 94.4 | 93.2 | 82.6 | 12.60 | 2.25 |
| remaining | Strong Wind | 315 | 2.91 | 0.826 | 89.5 | 85.7 | 92.4 | 94.3 | 78.4 | 13.79 | 5.00 |
| remaining | Winter Weather | 300 | 1.89 | 0.963 | 96.7 | 94.0 | 98.2 | 95.0 | 83.3 | 17.79 | 2.25 |
| remaining | Flood | 276 | 1.56 | 0.907 | 93.8 | 90.4 | 96.1 | 94.2 | 87.3 | 10.62 | 1.50 |
| remaining | Heavy Snow | 272 | 2.29 | 0.940 | 89.3 | 85.1 | 92.5 | 94.1 | 79.4 | 10.30 | 3.25 |
| remaining | Hail | 265 | 1.69 | 0.787 | 90.2 | 86.0 | 93.2 | 95.5 | 78.9 | 8.95 | 2.00 |
| remaining | Tornado | 227 | 4.32 | 0.842 | 93.8 | 89.9 | 96.3 | 86.8 | 74.4 | 32.41 | 7.00 |
| remaining | Blizzard | 143 | 5.56 | 1.047 | 90.9 | 85.1 | 94.6 | 90.9 | 86.0 | 34.63 | 4.25 |
| remaining | Other storm types | 432 | 1.80 | 0.978 | 93.8 | 91.1 | 95.7 | 93.8 | 78.5 | 14.16 | 2.50 |
| t90 | none | 50,356 | 1.44 | 0.836 | 91.4 | 91.2 | 91.7 | 91.7 | 81.0 | 7.23 | 1.50 |
| t90 | Thunderstorm Wind | 3,940 | 3.38 | 0.706 | 93.1 | 92.3 | 93.9 | 91.9 | 81.5 | 17.02 | 4.25 |
| t90 | High Wind | 743 | 4.15 | 0.877 | 93.1 | 91.1 | 94.7 | 88.6 | 80.6 | 29.61 | 6.00 |
| t90 | Winter Storm | 588 | 4.20 | 0.982 | 94.4 | 92.2 | 96.0 | 87.8 | 78.6 | 41.17 | 5.25 |
| t90 | Flash Flood | 513 | 2.39 | 0.765 | 91.8 | 89.1 | 93.9 | 92.0 | 82.3 | 13.86 | 2.50 |
| t90 | Strong Wind | 293 | 3.09 | 0.735 | 90.4 | 86.5 | 93.3 | 93.5 | 80.9 | 13.15 | 4.50 |
| t90 | Winter Weather | 279 | 2.09 | 0.897 | 97.5 | 94.9 | 98.8 | 95.3 | 83.9 | 16.34 | 2.75 |
| t90 | Flood | 252 | 2.52 | 0.838 | 92.5 | 88.5 | 95.1 | 89.3 | 86.9 | 15.01 | 2.00 |
| t90 | Heavy Snow | 251 | 2.73 | 0.866 | 86.9 | 82.1 | 90.5 | 94.4 | 77.7 | 10.85 | 3.75 |
| t90 | Hail | 246 | 2.08 | 0.706 | 94.7 | 91.2 | 96.9 | 94.7 | 84.1 | 11.41 | 2.25 |
| t90 | Tornado | 212 | 4.71 | 0.772 | 95.8 | 92.1 | 97.8 | 85.8 | 79.7 | 31.52 | 5.25 |
| t90 | Blizzard | 140 | 5.62 | 0.932 | 92.1 | 86.5 | 95.6 | 92.1 | 85.7 | 32.00 | 4.63 |
| t90 | Other storm types | 402 | 2.18 | 0.932 | 93.0 | 90.1 | 95.1 | 93.0 | 78.9 | 13.99 | 2.50 |

<!-- end table -->

- The model helps most for storm events. For Thunderstorm Wind the median miss falls from 4.75 to 3.30 hours, for High Wind from 6.25 to 4.22 and for Tornado from 7.00 to 4.32.
- Blizzards are the exception. LightGBM misses by 5.56 hours against the baseline's 4.25, on only 143 events.
- One shift for all events left some storm types short. For remaining hours it covered 86.7% of Winter Storm, 87.7% of High Wind and 86.8% of Tornado events. A shift per storm type lifts them to 93.9%, 95.1% and 93.8%.
- The price is width. Those types had raw p90s that sat too low, so their own shifts push p90 up and their ranges widen to a median 45.67, 36.66 and 32.41 hours.
- It does not fix every type. Heavy Snow falls from 94.1% to 89.3% and Strong Wind from 94.3% to 89.5% for remaining hours, and Heavy Snow T90 from 94.4% to 86.9%. The 2024 tuning weeks showed the same mix. A storm type's calibration events come from a few storms, since one storm's events fall in one week, so its shift partly learns those storms.
- The Heavy Snow shortfall for remaining hours is within sampling noise. It has 272 test events, and its 95% interval runs from 85.1% to 92.5%, which includes the 90% target.
- The Heavy Snow T90 shortfall is also within sampling noise, but only just. It has 251 test events, and its 95% interval runs from 82.1% to 90.5%.
- Over all events nothing moves. Clean p90 coverage for remaining hours is 92.0% with the shifts per storm type and 92.1% with one shift. Blizzard and the other thin types have fewer than 100 calibration events, so they keep the overall shift and their coverage stays the same.

## LightGBM by outage size

The size band uses the peak so far, the most customers out in the eight readings before the moment.

<!-- table forecast_metrics.size -->

| predicts | size band | events | median abs error hours | mean abs log error | p90 coverage % | single shift p90 coverage % | p10 p90 coverage % | median width hours | baseline median abs error hours |
|---|---|---|---|---|---|---|---|---|---|
| remaining | under 1,000 | 44,926 | 1.19 | 0.863 | 91.9 | 92.2 | 81.6 | 6.41 | 1.25 |
| remaining | 1,000 to 9,999 | 16,404 | 1.73 | 0.850 | 92.1 | 92.0 | 80.3 | 9.18 | 1.50 |
| remaining | 10,000 or more | 722 | 4.44 | 0.713 | 92.1 | 90.6 | 82.1 | 21.52 | 6.50 |
| t90 | under 1,000 | 42,564 | 1.48 | 0.828 | 91.6 | 91.6 | 81.1 | 7.38 | 1.50 |
| t90 | 1,000 to 9,999 | 15,003 | 1.81 | 0.836 | 91.8 | 91.6 | 80.6 | 9.34 | 1.75 |
| t90 | 10,000 or more | 648 | 3.59 | 0.701 | 93.7 | 92.7 | 83.6 | 19.49 | 4.50 |

<!-- end table -->

- Misses grow with the outage. Events with 10,000 or more out by the moment have a median miss of 4.44 hours and ranges 21.52 hours wide.
- They are also where the model gains most over the baseline, which misses them by 6.50 hours.

## What LightGBM relies on

Each input is shuffled across the clean 2025 events, five times, and the table gives how much the mean absolute error of log hours rises. Inputs that move together, like the county's customers and its threshold, are shuffled together.

Remaining hours

<!-- table importance.remaining -->

| feature | log error rise | log error rise sd |
|---|---|---|
| out at the last slot | 0.0767 | 0.0010 |
| other counties out | 0.0380 | 0.0009 |
| out at start | 0.0202 | 0.0005 |
| storms so far | 0.0185 | 0.0005 |
| hour of day | 0.0180 | 0.0002 |
| peak so far | 0.0122 | 0.0004 |
| past events | 0.0081 | 0.0003 |
| past T90 hours | 0.0058 | 0.0004 |
| state | 0.0052 | 0.0002 |
| census region | 0.0047 | 0.0003 |
| out an hour before | 0.0042 | 0.0003 |
| hours since peak | 0.0041 | 0.0002 |
| past remaining hours | 0.0034 | 0.0002 |
| storm type so far | 0.0032 | 0.0001 |
| county size | 0.0022 | 0.0003 |
| last share of peak | 0.0014 | 0.0002 |
| month | 0.0007 | 0.0001 |
| customer-hours so far | 0.0006 | 0.0002 |
| hours since last event | 0.0005 | 0.0001 |
| slots above threshold | 0.0004 | 0.0001 |
| readings so far | 0.0000 | 0.0000 |
| geography type | 0.0000 | 0.0000 |

<!-- end table -->

Hours to T90

<!-- table importance.t90 -->

| feature | log error rise | log error rise sd |
|---|---|---|
| other counties out | 0.0491 | 0.0010 |
| out at the last slot | 0.0355 | 0.0003 |
| hour of day | 0.0201 | 0.0005 |
| out at start | 0.0192 | 0.0004 |
| storms so far | 0.0190 | 0.0007 |
| past T90 hours | 0.0122 | 0.0005 |
| out an hour before | 0.0072 | 0.0004 |
| state | 0.0068 | 0.0002 |
| hours since peak | 0.0062 | 0.0002 |
| past remaining hours | 0.0049 | 0.0002 |
| peak so far | 0.0048 | 0.0002 |
| census region | 0.0047 | 0.0002 |
| past events | 0.0040 | 0.0002 |
| storm type so far | 0.0031 | 0.0001 |
| last share of peak | 0.0028 | 0.0003 |
| county size | 0.0027 | 0.0001 |
| hours since last event | 0.0020 | 0.0001 |
| month | 0.0009 | 0.0002 |
| customer-hours so far | 0.0001 | 0.0001 |
| readings so far | 0.0001 | 0.0001 |
| slots above threshold | 0.0000 | 0.0000 |
| geography type | 0.0000 | 0.0000 |

<!-- end table -->

- How many are out right now and how many other counties in the state are out lead both lists. The second is the clearest sign of a wide storm, and it matters most for T90.
- The hour of day and the storms so far come next. I read the hour as crews working in daylight, but the data cannot show it. The storm type adds little once the readings and the storm count are known.
- Readings so far, slots above the threshold and geography type add almost nothing.

## Settings and conformal shifts

The settings are the ones the tuning weeks chose. The factors multiply p10 and p90 to reach the coverage on the calibration weeks.

Remaining hours

<!-- table training.remaining -->

| model | setting | train events | tune events | calibration events | p10 factor | p90 factor |
|---|---|---|---|---|---|---|
| baseline | min 30 events per group | 119,413 | 32,158 | 29,833 | 1.000 | 1.129 |
| ridge | alpha=10 | 119,413 | 32,158 | 29,833 | 0.929 | 0.973 |
| random_forest | min_samples_leaf=5 | 119,413 | 32,158 | 29,833 | 0.978 | 1.027 |
| lightgbm | p10 num_leaves=31 rounds=432, p50 num_leaves=127 rounds=217, p90 num_leaves=31 rounds=416 | 119,413 | 32,158 | 29,833 | 0.970 | 1.056 |
| xgboost_aft | normal scale=1.2 rounds=425 | 119,413 | 32,158 | 29,833 | 0.971 | 0.811 |

<!-- end table -->

Hours to T90

<!-- table training.t90 -->

| model | setting | train events | tune events | calibration events | p10 factor | p90 factor |
|---|---|---|---|---|---|---|
| baseline | min 30 events per group | 112,494 | 30,243 | 28,036 | 1.000 | 1.086 |
| ridge | alpha=100 | 112,494 | 30,243 | 28,036 | 0.922 | 0.971 |
| random_forest | min_samples_leaf=5 | 112,494 | 30,243 | 28,036 | 0.955 | 1.007 |
| lightgbm | p10 num_leaves=15 rounds=429, p50 num_leaves=63 rounds=431, p90 num_leaves=15 rounds=516 | 112,494 | 30,243 | 28,036 | 0.943 | 1.046 |
| xgboost_aft | normal scale=1.0 rounds=296 | 116,813 | 31,452 | 28,036 | 0.743 | 0.936 |

<!-- end table -->

- A p90 factor under 1 pulls p90 down, because the model's own p90 sat too high on the calibration weeks. A p10 factor under 1 pushes p10 down, because its own p10 sat too high, so the range widens. XGBoost AFT's T90 p10 moved most, to 0.743 times its raw value.
- XGBoost AFT trains on more T90 events than the others, because it keeps the ones that never reached T90 as lower bounds.
- These factors are the overall shifts. Each storm type with at least 100 calibration events has its own pair in `docs/forecast/group_shifts.csv`. For LightGBM's remaining hours, Winter Storm's p90 factor is 1.980 and High Wind's 1.838, against 1.056 for all events.

## After the plateau rule

The plateau rule of D-148 skips runs of 2025 readings that Los Angeles, San Bernardino, Orange and Tulare share in exactly the same slots. Every one falls in the test year, so the training data, the tuned settings and the shifts above did not change. Only the 2025 scores did, and only a little.

- The Los Angeles and San Bernardino targets for hours to T90 grew. A false run had set each event's peak, and soon after it the readings fell under a tenth of that peak. So T90 came within hours of the run, and the event looked quick to restore. Without the run the peak is lower, and T90 waits until 90% of that lower peak is back. The predictions for these two events did not move, since the readings before the moment are the same.
- So two rows of LightGBM's all-events T90 test flipped from covered to missed, Los Angeles and San Bernardino. The actual hours now pass their p90. Both events are suspect, so the clean scores do not hold them. Ridge, the random forest and XGBoost AFT each lose two such rows as well, and the baseline none.
- Every later 2025 event in scope in those four counties got a new prediction. The model reads the county's past T90 hours, and that history now holds the new targets. D-148 gives the counts. The changes are small, and the importance values above moved a little with them.
- Tulare's event of 2025-01-10 now starts after the run and peaks under 10,000. Before, its peak fell inside the run and T90 came before the moment, so it counted for remaining hours only and sat in the 10,000 or more band. Now it is in scope for hours to T90 and its p90 covers it. That is why the T90 tables hold one more event, the 1,000 to 9,999 band one more and the 10,000 or more band one fewer.
