# Restoration forecast results

These are the test results of the restoration forecast on 2025, scored once after every choice was fixed on 2022 to 2024. The [model card](model_card_restoration.md) explains what it predicts, how and its limits. The decisions are D-133 to D-139. The tables come from `sql/analysis/forecast_scope.sql`, `sql/analysis/forecast_metrics.sql` and the two CSVs in `docs/forecast/`, and `tasks.py check-findings` fails if any of them changes.

## Events in scope

<!-- table forecast_scope -->

| start year | events | in scope | suspect | T90 by the moment | T90 not reached | cut off |
|---|---|---|---|---|---|---|
| 2022 | 158,546 | 60,814 | 74 | 1,294 | 2,125 | 0 |
| 2023 | 153,106 | 58,755 | 82 | 1,306 | 2,194 | 0 |
| 2024 | 159,970 | 62,092 | 101 | 1,379 | 2,335 | 0 |
| 2025 | 163,796 | 63,010 | 948 | 1,317 | 2,575 | 10 |
| all | 635,418 | 244,671 | 1,205 | 5,296 | 9,229 | 10 |

<!-- end table -->

- 244,671 of 635,418 events last more than two hours and have a county customer count. The rest had already ended when a forecast would be made.
- 2025 holds 948 suspect events, most of them from the empty slots in the new EAGLE-I file. Earlier years have 74 to 101, all but 6 of them frozen feeds.
- 10 events are cut off by the end of the data, all in 2025. Their remaining hours are only a lower bound.

## All models on the same events

Errors compare p50 with the actual hours after the prediction moment. Coverage is the share of events at or under p90, and between p10 and p90, after the conformal shift. Raw p90 coverage is the same share before the shift. `all` holds every 2025 event and `clean` leaves out the suspect ones.

<!-- table forecast_metrics.overall -->

| predicts | event set | model | events | median abs error hours | mean abs log error | p90 coverage % | p10 p90 coverage % | median width hours | raw p90 coverage % |
|---|---|---|---|---|---|---|---|---|---|
| remaining | all | baseline | 63,000 | 1.50 | 0.968 | 91.6 | 90.3 | 8.50 | 89.8 |
| remaining | all | ridge | 63,000 | 1.41 | 0.890 | 91.7 | 81.1 | 7.58 | 92.1 |
| remaining | all | random_forest | 63,000 | 1.27 | 0.871 | 91.4 | 81.0 | 6.72 | 91.0 |
| remaining | all | lightgbm | 63,000 | 1.32 | 0.866 | 91.5 | 81.2 | 7.03 | 90.7 |
| remaining | all | xgboost_aft | 63,000 | 1.28 | 0.865 | 91.4 | 81.0 | 6.64 | 94.2 |
| remaining | clean | baseline | 62,052 | 1.25 | 0.960 | 92.0 | 90.6 | 8.50 | 90.2 |
| remaining | clean | ridge | 62,052 | 1.40 | 0.883 | 92.1 | 81.4 | 7.58 | 92.6 |
| remaining | clean | random_forest | 62,052 | 1.26 | 0.863 | 91.8 | 81.3 | 6.72 | 91.4 |
| remaining | clean | lightgbm | 62,052 | 1.31 | 0.858 | 92.0 | 81.5 | 7.03 | 91.1 |
| remaining | clean | xgboost_aft | 62,052 | 1.27 | 0.857 | 91.8 | 81.3 | 6.64 | 94.6 |
| t90 | all | baseline | 59,118 | 1.75 | 0.930 | 91.4 | 83.1 | 9.00 | 90.1 |
| t90 | all | ridge | 59,118 | 1.61 | 0.856 | 91.4 | 81.1 | 8.49 | 91.9 |
| t90 | all | random_forest | 59,118 | 1.50 | 0.842 | 91.1 | 81.1 | 7.76 | 90.9 |
| t90 | all | lightgbm | 59,118 | 1.57 | 0.836 | 91.2 | 80.8 | 7.87 | 90.4 |
| t90 | all | xgboost_aft | 59,118 | 1.55 | 0.837 | 91.2 | 80.9 | 7.79 | 92.1 |
| t90 | clean | baseline | 58,214 | 1.75 | 0.923 | 91.7 | 83.4 | 9.00 | 90.5 |
| t90 | clean | ridge | 58,214 | 1.60 | 0.849 | 91.8 | 81.4 | 8.50 | 92.3 |
| t90 | clean | random_forest | 58,214 | 1.49 | 0.834 | 91.5 | 81.4 | 7.77 | 91.3 |
| t90 | clean | lightgbm | 58,214 | 1.56 | 0.829 | 91.6 | 81.1 | 7.87 | 90.8 |
| t90 | clean | xgboost_aft | 58,214 | 1.54 | 0.830 | 91.5 | 81.2 | 7.79 | 92.5 |

<!-- end table -->

- Every model lands near its coverage target on 2025, with p90 above the actual hours for 91.1% to 92.1% of events. Calibrating on 2024 carried over to a new year.
- The learned models beat the baseline on log error for both targets. For remaining hours on clean events the baseline scores 0.960 and the models 0.857 to 0.883. LightGBM and XGBoost AFT are level, 0.858 and 0.857.
- The baseline's ranges are the widest, a median 8.50 hours for remaining hours against 6.64 to 7.58 for the models.
- Raw p90 coverage shows why the shift matters. XGBoost AFT's own p90 covered 94.6% of clean events, so the shift pulled it in. The baseline's covered 90.2% and needed little.
- Leaving out suspect events changes the scores only a little, except the baseline's median miss in hours, which moves from 1.50 to 1.25 because its guesses sit on 15-minute steps.

## LightGBM by storm type

Clean events only. The baseline column gives the baseline's median error on the same events.

<!-- table forecast_metrics.storm -->

| predicts | storm type | events | median abs error hours | mean abs log error | p90 coverage % | p10 p90 coverage % | median width hours | baseline median abs error hours |
|---|---|---|---|---|---|---|---|---|
| remaining | none | 53,657 | 1.21 | 0.863 | 92.0 | 81.7 | 6.50 | 1.25 |
| remaining | Thunderstorm Wind | 4,165 | 3.24 | 0.712 | 92.3 | 81.7 | 17.22 | 4.75 |
| remaining | High Wind | 788 | 4.02 | 0.957 | 87.9 | 76.5 | 20.10 | 6.25 |
| remaining | Winter Storm | 638 | 4.39 | 1.076 | 86.1 | 76.0 | 23.74 | 5.75 |
| remaining | Flash Flood | 574 | 2.09 | 0.890 | 93.7 | 81.0 | 13.08 | 2.25 |
| remaining | Strong Wind | 315 | 3.04 | 0.832 | 94.3 | 81.9 | 18.21 | 5.00 |
| remaining | Winter Weather | 300 | 1.86 | 0.966 | 95.3 | 79.7 | 12.71 | 2.25 |
| remaining | Flood | 276 | 1.55 | 0.909 | 94.2 | 83.0 | 11.45 | 1.50 |
| remaining | Heavy Snow | 272 | 2.36 | 0.938 | 93.4 | 84.2 | 15.38 | 3.25 |
| remaining | Hail | 265 | 1.68 | 0.793 | 95.5 | 82.6 | 10.94 | 2.00 |
| remaining | Tornado | 227 | 4.42 | 0.852 | 85.0 | 75.3 | 19.75 | 7.00 |
| remaining | Blizzard | 143 | 5.40 | 1.020 | 88.8 | 83.9 | 31.17 | 4.25 |
| remaining | Other storm types | 432 | 1.82 | 0.988 | 94.2 | 80.3 | 14.01 | 2.50 |
| t90 | none | 50,355 | 1.45 | 0.837 | 91.6 | 81.2 | 7.31 | 1.50 |
| t90 | Thunderstorm Wind | 3,940 | 3.39 | 0.706 | 92.1 | 81.5 | 16.24 | 4.25 |
| t90 | High Wind | 743 | 3.99 | 0.877 | 88.3 | 76.0 | 19.37 | 6.00 |
| t90 | Winter Storm | 588 | 4.30 | 0.991 | 87.1 | 74.8 | 24.70 | 5.25 |
| t90 | Flash Flood | 513 | 2.45 | 0.758 | 92.2 | 81.5 | 14.50 | 2.50 |
| t90 | Strong Wind | 293 | 3.32 | 0.739 | 93.9 | 84.3 | 17.39 | 4.50 |
| t90 | Winter Weather | 279 | 2.10 | 0.903 | 95.3 | 78.5 | 13.04 | 2.75 |
| t90 | Flood | 252 | 2.36 | 0.832 | 89.3 | 79.8 | 11.34 | 2.00 |
| t90 | Heavy Snow | 251 | 2.61 | 0.864 | 94.8 | 85.3 | 16.60 | 3.75 |
| t90 | Hail | 246 | 2.09 | 0.721 | 93.5 | 82.1 | 11.19 | 2.25 |
| t90 | Tornado | 212 | 4.55 | 0.771 | 86.3 | 77.4 | 19.42 | 5.25 |
| t90 | Blizzard | 140 | 6.04 | 0.954 | 91.4 | 85.0 | 33.45 | 4.63 |
| t90 | Other storm types | 402 | 2.06 | 0.932 | 93.3 | 80.1 | 13.69 | 2.50 |

<!-- end table -->

- The model helps most for storm events. For Thunderstorm Wind the median miss falls from 4.75 to 3.24 hours, for High Wind from 6.25 to 4.02 and for Tornado from 7.00 to 4.42.
- Blizzards are the exception. LightGBM misses by 5.40 hours against the baseline's 4.25, on only 143 events.
- Coverage is not even across types. p90 covers 86.1% of Winter Storm and 85.0% of Tornado events, below the 90% it reaches over all events.

## LightGBM by outage size

The size band uses the peak so far, the most customers out in the eight readings before the moment.

<!-- table forecast_metrics.size -->

| predicts | size band | events | median abs error hours | mean abs log error | p90 coverage % | p10 p90 coverage % | median width hours | baseline median abs error hours |
|---|---|---|---|---|---|---|---|---|
| remaining | under 1,000 | 44,926 | 1.20 | 0.864 | 92.1 | 81.8 | 6.51 | 1.25 |
| remaining | 1,000 to 9,999 | 16,403 | 1.73 | 0.850 | 91.8 | 80.8 | 9.28 | 1.50 |
| remaining | 10,000 or more | 723 | 4.34 | 0.704 | 89.9 | 81.3 | 20.57 | 6.50 |
| t90 | under 1,000 | 42,564 | 1.49 | 0.828 | 91.6 | 81.2 | 7.45 | 1.50 |
| t90 | 1,000 to 9,999 | 15,002 | 1.81 | 0.837 | 91.6 | 80.5 | 9.46 | 1.75 |
| t90 | 10,000 or more | 648 | 3.43 | 0.706 | 93.2 | 84.3 | 19.01 | 4.50 |

<!-- end table -->

- Misses grow with the outage. Events with 10,000 or more out by the moment have a median miss of 4.34 hours and ranges 20.57 hours wide.
- They are also where the model gains most over the baseline, which misses them by 6.50 hours.

## What LightGBM relies on

Each input is shuffled across the clean 2025 events, five times, and the table gives how much the mean absolute error of log hours rises. Inputs that move together, like the county's customers and its threshold, are shuffled together.

Remaining hours

<!-- table importance.remaining -->

| feature | log error rise | log error rise sd |
|---|---|---|
| out at the last slot | 0.0719 | 0.0012 |
| other counties out | 0.0392 | 0.0005 |
| out at start | 0.0194 | 0.0002 |
| hour of day | 0.0191 | 0.0004 |
| storms so far | 0.0188 | 0.0006 |
| peak so far | 0.0135 | 0.0003 |
| past events | 0.0082 | 0.0004 |
| past T90 hours | 0.0054 | 0.0005 |
| state | 0.0053 | 0.0003 |
| out an hour before | 0.0045 | 0.0002 |
| hours since peak | 0.0044 | 0.0001 |
| census region | 0.0043 | 0.0002 |
| storm type so far | 0.0033 | 0.0002 |
| past remaining hours | 0.0029 | 0.0003 |
| county size | 0.0024 | 0.0002 |
| last share of peak | 0.0012 | 0.0002 |
| month | 0.0009 | 0.0001 |
| customer-hours so far | 0.0008 | 0.0002 |
| slots above threshold | 0.0005 | 0.0000 |
| hours since last event | 0.0003 | 0.0001 |
| readings so far | 0.0000 | 0.0000 |
| geography type | 0.0000 | 0.0000 |

<!-- end table -->

Hours to T90

<!-- table importance.t90 -->

| feature | log error rise | log error rise sd |
|---|---|---|
| other counties out | 0.0489 | 0.0006 |
| out at the last slot | 0.0381 | 0.0009 |
| hour of day | 0.0201 | 0.0005 |
| out at start | 0.0189 | 0.0003 |
| storms so far | 0.0179 | 0.0001 |
| past T90 hours | 0.0113 | 0.0005 |
| state | 0.0071 | 0.0003 |
| out an hour before | 0.0067 | 0.0003 |
| hours since peak | 0.0059 | 0.0003 |
| peak so far | 0.0054 | 0.0002 |
| census region | 0.0047 | 0.0001 |
| past remaining hours | 0.0046 | 0.0002 |
| past events | 0.0039 | 0.0001 |
| storm type so far | 0.0032 | 0.0002 |
| last share of peak | 0.0031 | 0.0001 |
| county size | 0.0027 | 0.0002 |
| hours since last event | 0.0021 | 0.0002 |
| month | 0.0007 | 0.0001 |
| readings so far | 0.0001 | 0.0001 |
| slots above threshold | 0.0001 | 0.0000 |
| geography type | 0.0000 | 0.0000 |
| customer-hours so far | -0.0002 | 0.0001 |

<!-- end table -->

- How many are out right now and how many other counties in the state are out lead both lists. The second is the clearest sign of a wide storm, and it matters most for T90.
- The hour of day comes next. I read that as crews working in daylight, but the data cannot show it. The storm type adds little once the readings and the storm count are known.
- Readings so far, slots above the threshold and geography type add almost nothing.

## Settings and conformal shifts

The settings are the ones the tuning weeks chose. The factors multiply p10 and p90 to reach the coverage on the calibration weeks.

Remaining hours

<!-- table training.remaining -->

| model | setting | train events | tune events | calibration events | p10 factor | p90 factor |
|---|---|---|---|---|---|---|
| baseline | min 30 events per group | 119,413 | 32,158 | 29,833 | 1.000 | 1.129 |
| ridge | alpha=10 | 119,413 | 32,158 | 29,833 | 0.929 | 0.973 |
| random_forest | min_samples_leaf=5 | 119,413 | 32,158 | 29,833 | 0.974 | 1.031 |
| lightgbm | p10 num_leaves=15 rounds=480, p50 num_leaves=127 rounds=296, p90 num_leaves=31 rounds=405 | 119,413 | 32,158 | 29,833 | 0.994 | 1.054 |
| xgboost_aft | normal scale=1.2 rounds=454 | 119,413 | 32,158 | 29,833 | 0.978 | 0.812 |

<!-- end table -->

Hours to T90

<!-- table training.t90 -->

| model | setting | train events | tune events | calibration events | p10 factor | p90 factor |
|---|---|---|---|---|---|---|
| baseline | min 30 events per group | 112,494 | 30,243 | 28,036 | 1.000 | 1.086 |
| ridge | alpha=100 | 112,494 | 30,243 | 28,036 | 0.922 | 0.971 |
| random_forest | min_samples_leaf=5 | 112,494 | 30,243 | 28,036 | 0.950 | 1.012 |
| lightgbm | p10 num_leaves=15 rounds=558, p50 num_leaves=31 rounds=762, p90 num_leaves=15 rounds=445 | 112,494 | 30,243 | 28,036 | 0.935 | 1.044 |
| xgboost_aft | normal scale=1.0 rounds=433 | 116,813 | 31,452 | 28,036 | 0.749 | 0.942 |

<!-- end table -->

- A p90 factor under 1 pulls p90 down, because the model's own p90 sat too high on the calibration weeks. A p10 factor under 1 pushes p10 down, because its own p10 sat too high, so the range widens. XGBoost AFT's T90 p10 moved most, to 0.749 times its raw value.
- XGBoost AFT trains on more T90 events than the others, because it keeps the ones that never reached T90 as lower bounds.
