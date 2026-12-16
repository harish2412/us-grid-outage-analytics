-- Forecast results on the test year (D-138). Every model is scored the same way on the same
-- events. The errors use p50 against the actual hours after the prediction moment. Coverage is
-- the share of events at or under p90, and inside p10 to p90, after the conformal shift of the
-- event's storm type (D-140). Single shift p90 coverage is the same share with one shift for all
-- events, as before D-140, and raw p90 coverage the share before any shift. Events cut off by the
-- end of the data, and events that never reached T90, have no actual hours, so they are left out
-- here.
--
-- all holds every test event. clean leaves out possible frozen feeds and events holding empty
-- slots (D-136). The storm and size parts show LightGBM, the main model, on clean events next to
-- the baseline error, so those tables leave the event set and model out. Storm types with fewer
-- than 100 clean events share one row, the same floor as forecast.min_type_events in
-- config/pipeline.yml. Each storm type's p90 coverage gets a 95% Wilson score interval, so a
-- type a little under 90% can be told apart from a real miss (D-147).
WITH scored AS (
    SELECT
        model,
        'remaining' AS predicts,
        is_suspect,
        storm_type_so_far,
        size_band,
        peak_so_far,
        actual_remaining_hours AS actual_hours,
        remaining_p10 AS p10,
        remaining_p50 AS p50,
        remaining_p90 AS p90,
        remaining_p90_raw AS p90_raw,
        remaining_p90_single_shift AS p90_single
    FROM workspace.outages_marts.fct_restoration_predictions
    WHERE remaining_observed
    UNION ALL
    SELECT
        model,
        't90' AS predicts,
        is_suspect,
        storm_type_so_far,
        size_band,
        peak_so_far,
        actual_hours_to_t90 AS actual_hours,
        t90_p10 AS p10,
        t90_p50 AS p50,
        t90_p90 AS p90,
        t90_p90_raw AS p90_raw,
        t90_p90_single_shift AS p90_single
    FROM workspace.outages_marts.fct_restoration_predictions
    WHERE t90_in_scope AND t90_observed
),

measured AS (
    SELECT
        model,
        predicts,
        is_suspect,
        storm_type_so_far,
        size_band,
        peak_so_far,
        ABS(p50 - actual_hours) AS abs_error,
        ABS(LN(p50) - LN(actual_hours)) AS abs_log_error,
        p90 - p10 AS width,
        -- Integer flags, because Databricks averages a 1.0 decimal to five places and the share
        -- is then rounded twice (D-149).
        CASE WHEN actual_hours <= p90 THEN 1 ELSE 0 END AS under_p90,
        CASE WHEN actual_hours BETWEEN p10 AND p90 THEN 1 ELSE 0 END AS inside,
        CASE WHEN actual_hours <= p90_raw THEN 1 ELSE 0 END AS under_raw_p90,
        CASE WHEN actual_hours <= p90_single THEN 1 ELSE 0 END AS under_single_p90,
        CASE model
            WHEN 'baseline' THEN 1
            WHEN 'ridge' THEN 2
            WHEN 'random_forest' THEN 3
            WHEN 'lightgbm' THEN 4
            WHEN 'xgboost_aft' THEN 5
        END AS model_order
    FROM scored
),

event_sets AS (
    SELECT
        'all' AS event_set,
        measured.*
    FROM measured
    UNION ALL
    SELECT
        'clean' AS event_set,
        measured.*
    FROM measured
    WHERE NOT is_suspect
),

overall AS (
    SELECT
        predicts,
        event_set,
        model,
        model_order,
        COUNT(*) AS events,
        MEDIAN(abs_error) AS median_abs_error,
        AVG(abs_log_error) AS mean_abs_log_error,
        100 * AVG(under_p90) AS p90_coverage,
        100 * AVG(under_single_p90) AS single_p90_coverage,
        100 * AVG(inside) AS interval_coverage,
        MEDIAN(width) AS median_width,
        100 * AVG(under_raw_p90) AS raw_p90_coverage
    FROM event_sets
    GROUP BY predicts, event_set, model, model_order
),

clean AS (
    SELECT *
    FROM measured
    WHERE NOT is_suspect
),

common_types AS (
    SELECT storm_type_so_far
    FROM clean
    WHERE model = 'lightgbm' AND predicts = 'remaining'
    GROUP BY storm_type_so_far
    HAVING COUNT(*) >= 100
),

typed AS (
    SELECT
        c.model,
        c.predicts,
        c.abs_error,
        c.abs_log_error,
        c.width,
        c.under_p90,
        c.under_single_p90,
        c.inside,
        COALESCE(t.storm_type_so_far, 'Other storm types') AS storm_type
    FROM clean AS c
    LEFT JOIN common_types AS t
        ON c.storm_type_so_far = t.storm_type_so_far
),

by_storm AS (
    SELECT
        predicts,
        storm_type,
        COUNT_IF(model = 'lightgbm') AS events,
        MEDIAN(CASE WHEN model = 'lightgbm' THEN abs_error END) AS median_abs_error,
        AVG(CASE WHEN model = 'lightgbm' THEN abs_log_error END) AS mean_abs_log_error,
        100 * AVG(CASE WHEN model = 'lightgbm' THEN under_p90 END) AS p90_coverage,
        100 * AVG(CASE WHEN model = 'lightgbm' THEN under_single_p90 END) AS single_p90_coverage,
        100 * AVG(CASE WHEN model = 'lightgbm' THEN inside END) AS interval_coverage,
        MEDIAN(CASE WHEN model = 'lightgbm' THEN width END) AS median_width,
        MEDIAN(CASE WHEN model = 'baseline' THEN abs_error END) AS baseline_median_abs_error
    FROM typed
    GROUP BY predicts, storm_type
),

storm_shares AS (
    SELECT
        *,
        p90_coverage / 100 AS coverage_share,
        1.96 * 1.96 / events AS z_squared_over_n
    FROM by_storm
),

storm_intervals AS (
    SELECT
        *,
        100 * (
            coverage_share + z_squared_over_n / 2
            - 1.96 * SQRT(coverage_share * (1 - coverage_share) / events + z_squared_over_n / (4 * events))
        ) / (1 + z_squared_over_n) AS p90_coverage_low,
        100 * (
            coverage_share + z_squared_over_n / 2
            + 1.96 * SQRT(coverage_share * (1 - coverage_share) / events + z_squared_over_n / (4 * events))
        ) / (1 + z_squared_over_n) AS p90_coverage_high
    FROM storm_shares
),

by_size AS (
    SELECT
        predicts,
        size_band,
        MIN(peak_so_far) AS band_floor,
        COUNT_IF(model = 'lightgbm') AS events,
        MEDIAN(CASE WHEN model = 'lightgbm' THEN abs_error END) AS median_abs_error,
        AVG(CASE WHEN model = 'lightgbm' THEN abs_log_error END) AS mean_abs_log_error,
        100 * AVG(CASE WHEN model = 'lightgbm' THEN under_p90 END) AS p90_coverage,
        100 * AVG(CASE WHEN model = 'lightgbm' THEN under_single_p90 END) AS single_p90_coverage,
        100 * AVG(CASE WHEN model = 'lightgbm' THEN inside END) AS interval_coverage,
        MEDIAN(CASE WHEN model = 'lightgbm' THEN width END) AS median_width,
        MEDIAN(CASE WHEN model = 'baseline' THEN abs_error END) AS baseline_median_abs_error
    FROM clean
    GROUP BY predicts, size_band
)

SELECT
    'overall' AS part,
    ROW_NUMBER() OVER (ORDER BY predicts ASC, event_set ASC, model_order ASC) AS row_order,
    predicts,
    event_set,
    model,
    CAST(NULL AS STRING) AS storm_type,
    CAST(NULL AS STRING) AS size_band,
    events,
    CAST(median_abs_error AS DECIMAL(10, 2)) AS median_abs_error_hours,
    CAST(mean_abs_log_error AS DECIMAL(10, 3)) AS mean_abs_log_error,
    CAST(p90_coverage AS DECIMAL(10, 1)) AS p90_coverage_pct,
    CAST(NULL AS DECIMAL(10, 1)) AS p90_coverage_low_pct,
    CAST(NULL AS DECIMAL(10, 1)) AS p90_coverage_high_pct,
    CAST(single_p90_coverage AS DECIMAL(10, 1)) AS single_shift_p90_coverage_pct,
    CAST(interval_coverage AS DECIMAL(10, 1)) AS p10_p90_coverage_pct,
    CAST(median_width AS DECIMAL(10, 2)) AS median_width_hours,
    CAST(raw_p90_coverage AS DECIMAL(10, 1)) AS raw_p90_coverage_pct,
    CAST(NULL AS DECIMAL(10, 2)) AS baseline_median_abs_error_hours
FROM overall
UNION ALL
SELECT
    'storm' AS part,
    ROW_NUMBER() OVER (ORDER BY predicts ASC, storm_type = 'Other storm types' ASC, events DESC)
        AS row_order,
    predicts,
    NULL AS event_set,
    NULL AS model,
    storm_type,
    NULL AS size_band,
    events,
    CAST(median_abs_error AS DECIMAL(10, 2)) AS median_abs_error_hours,
    CAST(mean_abs_log_error AS DECIMAL(10, 3)) AS mean_abs_log_error,
    CAST(p90_coverage AS DECIMAL(10, 1)) AS p90_coverage_pct,
    CAST(p90_coverage_low AS DECIMAL(10, 1)) AS p90_coverage_low_pct,
    CAST(p90_coverage_high AS DECIMAL(10, 1)) AS p90_coverage_high_pct,
    CAST(single_p90_coverage AS DECIMAL(10, 1)) AS single_shift_p90_coverage_pct,
    CAST(interval_coverage AS DECIMAL(10, 1)) AS p10_p90_coverage_pct,
    CAST(median_width AS DECIMAL(10, 2)) AS median_width_hours,
    NULL AS raw_p90_coverage_pct,
    CAST(baseline_median_abs_error AS DECIMAL(10, 2)) AS baseline_median_abs_error_hours
FROM storm_intervals
UNION ALL
SELECT
    'size' AS part,
    ROW_NUMBER() OVER (ORDER BY predicts ASC, band_floor ASC) AS row_order,
    predicts,
    NULL AS event_set,
    NULL AS model,
    NULL AS storm_type,
    size_band,
    events,
    CAST(median_abs_error AS DECIMAL(10, 2)) AS median_abs_error_hours,
    CAST(mean_abs_log_error AS DECIMAL(10, 3)) AS mean_abs_log_error,
    CAST(p90_coverage AS DECIMAL(10, 1)) AS p90_coverage_pct,
    CAST(NULL AS DECIMAL(10, 1)) AS p90_coverage_low_pct,
    CAST(NULL AS DECIMAL(10, 1)) AS p90_coverage_high_pct,
    CAST(single_p90_coverage AS DECIMAL(10, 1)) AS single_shift_p90_coverage_pct,
    CAST(interval_coverage AS DECIMAL(10, 1)) AS p10_p90_coverage_pct,
    CAST(median_width AS DECIMAL(10, 2)) AS median_width_hours,
    NULL AS raw_p90_coverage_pct,
    CAST(baseline_median_abs_error AS DECIMAL(10, 2)) AS baseline_median_abs_error_hours
FROM by_size
ORDER BY part ASC, row_order ASC
