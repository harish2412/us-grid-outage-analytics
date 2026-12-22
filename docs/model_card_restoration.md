# Model card: restoration-time forecast

## Purpose

Two hours after an outage event starts in a county, the forecast says how much longer the event will last and how long until 90% of its peak customers have power again. Each answer comes as a range, p10 to p90, with p50 as the middle guess. I built it to learn how far county outage data can go as an early warning, and to practise a forecast that is fair to its own test. It is a portfolio project, not an operational tool.

## What it predicts

- **Remaining hours.** The event's duration minus the two hours already gone. An event lasts until fewer customers are out than the county threshold (D-039, D-041), so this includes the long tail of the last customers.
- **Hours to T90.** Hours from the prediction moment until 90% of the event's peak customers have power again (D-131). It leaves the tail out.

Both are given as p10, p50 and p90. After calibration, p90 should sit at or above the actual hours for about 90% of events, and p10 at or below them for about 90%.

## Data

- Events come from the EAGLE-I county outage events of 2022 to 2025 (D-038 to D-044), through the `fct_outage_events` mart.
- Only events that last more than two hours and have a county customer count are in scope. Shorter events have already ended when the forecast would be made. That leaves 244,671 of 635,418 events.
- An event whose T90 came at or before the moment is in scope for remaining hours only.
- An event that never reaches T90, or that is cut off by the end of the data, has only a lower bound. It is left out of every error measure, and XGBoost AFT uses it as right censored.
- An event with a possible frozen feed or any empty slot is suspect (D-136). Suspect events take no part in training or calibration. The test results are shown with them and without them.

## Features

Every feature comes from `fct_restoration_features`, a dbt mart that uses only what was known at the moment (D-134). The prediction moment sees the eight readings stamped before it.

| group | features |
|---|---|
| readings so far | customers out at the start, an hour before the moment and at the last slot, growth over the last hour and since the start, peak so far and its share of the county's customers, last reading as a share of the peak, hours since the peak, readings so far, slots above the threshold, customer-hours so far |
| place | county customers, event threshold, census region, state, geography type |
| clock | month and UTC hour of the moment, as sine and cosine |
| storms | the most severe NOAA storm type matched to the county that began before the moment, and how many began |
| state | other counties in the state at or above their threshold at the last slot |
| history | the county's earlier events, their share longer than two hours, their mean log remaining hours and mean log T90, hours since the last one ended |

`tests/test_forecast_features.py` checks that no feature reads anything from the moment on (D-135). It rebuilds each input as it stood at each fixture event's moment and replays dbt's compiled SQL on it.

## Split

| part | events | used for |
|---|---|---|
| 2022 and 2023 | 119,413 | training every model |
| 2024, odd ISO weeks | 32,158 | tuning, which chooses settings and stops the boosted models |
| 2024, even ISO weeks | 29,833 | calibration, the conformal shifts |
| 2025 | 63,010 | the test, scored once by `forecast_restoration.py --final` |

Suspect events are left out of the first three parts. No model is refit after tuning, so the calibration events are new to every model. Events that never reach T90 drop out of training for every model but XGBoost AFT, so the T90 counts are smaller.

## Models

All five models predict the natural log of the hours, and all get the same calibration (D-137).

- **Baseline.** The 10th, 50th and 90th percentiles of the training hours for the event's storm type so far and census region. Thin groups fall back to the storm type alone, then to every event.
- **Ridge.** A linear model on standardized features. Missing values take the training median and a missing flag. Its p10 and p90 add the training residual percentiles to its p50.
- **Random forest.** The same inputs as Ridge. Its p10 and p90 add the out-of-bag residual percentiles.
- **LightGBM.** The main model. Three quantile models give p10, p50 and p90 directly, each with its own number of leaves and early stopping.
- **XGBoost AFT.** A survival model on hours after the moment, as if every event had already lasted two hours. It uses the censored events as lower bounds, and its quantiles come from its fitted distribution.

Calibration is one-sided split conformal on the log scale. On the calibration weeks, p90 moves up or down until it covers 90% of the events, and p10 until 90% of the events sit at or above it. p50 is not shifted. Each storm type so far with at least 100 calibration events gets its own pair of shifts, worked out on its own events. This is called Mondrian conformal. Thinner types take the shifts of all calibration events (D-140).

The LightGBM models also export to ONNX, so they can run outside Python (D-139). `docs/forecast/model_spec.json` lists their inputs in order.

## Results

The full tables are in [forecast_results.md](forecast_results.md). These are the clean 2025 events.

- **Remaining hours.** LightGBM misses by a median 1.30 hours, with a mean absolute log error of 0.858 against the baseline's 0.960. Its p10 to p90 range has a median width of 6.90 hours, against 8.30 for the baseline. XGBoost AFT matches it on log error at 0.857 with narrower ranges, 6.58 hours.
- **Hours to T90.** LightGBM misses by a median 1.56 hours against the baseline's 1.75, with a log error of 0.829 against 0.923.
- **Coverage.** p90 covers 92.0% of remaining hours and 91.6% of hours to T90 for LightGBM, a little above the 90% it aims for. p10 to p90 holds 81.3% and 81.0%, close to the 80% that two one-sided bounds give.
- **Coverage by storm type.** The shift per storm type lifts the worst covered types. For remaining hours High Wind goes from 87.7% to 95.1%, Winter Storm from 86.7% to 93.9% and Tornado from 86.8% to 93.8%. Their ranges get wider in return.
- **Where it helps.** The gain is largest where the stakes are. For Thunderstorm Wind events the median miss on remaining hours falls from 4.75 hours with the baseline to 3.30, and for peaks of 10,000 or more customers from 6.50 to 4.44. For events with no storm, which are most of them, it barely moves, 1.25 to 1.20.
- **What it relies on.** Customers out at the last slot and the number of other counties out in the state matter most, followed by customers out at the start, the hour of day and the storms so far. The storm type itself adds little once those are known.
- **After the plateau rule.** D-148 skips shared runs of 2025 readings in four Southern California counties, so I rescored 2025 with the same models and shifts. The Los Angeles and San Bernardino targets for hours to T90 grew, because a false run had set each event's peak and made the event look quick to restore. Their p90 stayed the same, so two of LightGBM's all-events T90 rows flipped from covered to missed. Every later 2025 event in those counties got a new prediction, because the model reads the county's past T90 hours. Tulare's event of 2025-01-10 now starts after the run, so it moved into the T90 scope and out of the 10,000 or more band. [forecast_results.md](forecast_results.md) explains each change.
- **The baseline in hours.** On clean events the baseline's median miss is 1.25 hours for remaining hours, lower than every model's. The hours move in 15-minute steps and the baseline's guesses sit on those steps, so its median miss lands on a step. The log error, which weighs every event, puts it last.

## Limits

- It is tested on one year, 2025. That year also holds the empty slots of the new EAGLE-I file, which make 948 of its events suspect.
- Coverage holds over all events, not inside every group. The shifts per storm type help the worst types but not all. Heavy Snow drops to 89.3% for remaining hours and 86.9% for hours to T90. A storm type's calibration events come from a few storms, so its shift is noisy. The Heavy Snow shortfall for remaining hours is within sampling noise. Its 272 test events give a 95% interval of 85.1% to 92.5%, which includes the 90% target. Its T90 shortfall is also within sampling noise, but only just, with 251 test events and an interval of 82.1% to 90.5%. For blizzards LightGBM misses by more than the baseline, 5.56 hours against 4.25, on 143 events.
- The misses grow with the outage. For peaks of 10,000 or more customers the p10 to p90 range has a median width of 21.52 hours.
- Events that never reach T90 have no actual T90, so they drop out of the T90 scores. That is 2,575 events in 2025, and they are likely the slow ones.
- The storm features come from NOAA records that are filed after the event. The model assumes a storm is known from its begin time, which a real forecaster would only know from warnings and reports.
- The county's past events come from the cleaned pipeline, whose dropout rule can look up to eight hours ahead and whose plateau rule up to four. The county customer count is fixed from 2024 (D-021).
- The hour of day is UTC, so the same hour means a different local time in each time zone.
- It knows nothing about crews, mutual aid, the utility or the damage itself. EAGLE-I is county level and misses outages under 15 minutes.
- Events of two hours or less are out of scope, and the prediction moment is fixed at two hours.

## What it must not be used for

- Telling a household when its power will return. It forecasts a county's event, not a single customer.
- Any decision about health or safety, like when to move someone who relies on medical equipment.
- Judging or ranking utilities. It has no utility in its inputs, and the county data cannot say who caused a delay.
- Live use. It was built and tested on a historical file, never on a live feed.
- Places or years outside its data, like counties EAGLE-I does not cover or years before 2022.

## The predictions table

`workspace.outages_marts.fct_restoration_predictions` holds one row per 2025 event in scope and model.

| column | meaning |
|---|---|
| event_id, fips_code, state_abbr, year, event_start | the event, as in `fct_outage_events` |
| prediction_at | event start plus two hours |
| model | baseline, ridge, random_forest, lightgbm or xgboost_aft |
| is_suspect | possible frozen feed or any empty slot |
| storm_type_so_far, census_region, peak_so_far, size_band | inputs used to slice the results. The size band uses the peak so far |
| remaining_p10, remaining_p50, remaining_p90 | calibrated remaining hours, with the shifts of the event's storm type |
| remaining_p10_raw, remaining_p90_raw | the same before the conformal shift |
| remaining_p10_single_shift, remaining_p90_single_shift | the same with one shift for all events, as before D-140 |
| actual_remaining_hours, remaining_observed | what happened. Not observed means cut off by the end of the data, so the value is a lower bound |
| t90_in_scope | false when T90 came at or before the moment. The T90 columns are then empty |
| t90_p10, t90_p50, t90_p90, t90_p10_raw, t90_p90_raw, t90_p10_single_shift, t90_p90_single_shift | the same for hours to T90 |
| actual_hours_to_t90, t90_observed | what happened. Not observed means T90 never came, so the value is a lower bound |
