-- Silver layer: one typed, deduplicated outage table for all years, with the reading-level
-- cleaning flags from docs/decisions.md (D-017 to D-033), and one denominator per county.
--
-- Placeholders written as a dollar sign and a name in braces are filled from config/pipeline.yml
-- by scripts/sql_params.py before the file runs. The same rendered SQL runs on Databricks and, for testing, in DuckDB.
--
-- Rule order (D-031): normalize, dropouts, spikes, implausible, overcount. Flags never delete
-- or change a reading, and each reading gets at most one flag.

SET TIME ZONE 'UTC';

-- Stage: normalized readings plus the flags that do not depend on a denominator.
-- Dropouts (D-026) and the "10x both adjacent neighbours" half of the spike rule (D-027) are
-- computed once here. The denominator pre-pass (D-021 safeguard) and the final flags reuse them.
CREATE OR REPLACE TABLE workspace.outages.silver_outages_stage AS
WITH raw_readings AS (
    SELECT fips_code, county, state, customers_out, run_start_time,
           CAST(NULL AS STRING) AS total_customers, source_file
    FROM workspace.outages.bronze_eaglei_2022
    UNION ALL
    SELECT fips_code, county, state, sum AS customers_out, run_start_time,
           CAST(NULL AS STRING) AS total_customers, source_file
    FROM workspace.outages.bronze_eaglei_2023
    UNION ALL
    SELECT fips_code, county, state, customers_out, run_start_time,
           total_customers, source_file
    FROM workspace.outages.bronze_eaglei_2024
),
typed AS (
    SELECT
        LPAD(fips_code, 5, '0') AS fips_code,
        county,
        state,
        CAST(customers_out AS INT) AS customers_out,
        CAST(total_customers AS INT) AS total_customers,
        CAST(run_start_time AS TIMESTAMP) AS raw_time,
        source_file
    FROM raw_readings
),
floored AS (
    SELECT
        *,
        DATE_TRUNC('HOUR', raw_time)
            + INTERVAL '1' MINUTE * CAST(FLOOR(MINUTE(raw_time) / ${interval_minutes}) * ${interval_minutes} AS INT)
            AS reading_time
    FROM typed
),
-- D-032: when two rows share a county and slot, the later collection run wins.
deduped AS (
    SELECT *
    FROM floored
    QUALIFY ROW_NUMBER() OVER (
        PARTITION BY fips_code, reading_time
        ORDER BY raw_time DESC, customers_out DESC, source_file DESC
    ) = 1
),
-- Five following rows are enough: a low period of at most 60 minutes holds at most five
-- readings, so the recovery reading is at most the fifth row after the first low.
neighbours AS (
    SELECT
        fips_code,
        county,
        state,
        reading_time,
        customers_out,
        total_customers,
        source_file,
        LAG(customers_out) OVER w AS prev_value,
        LAG(reading_time) OVER w AS prev_time,
        LEAD(customers_out, 1) OVER w AS next1_value,
        LEAD(reading_time, 1) OVER w AS next1_time,
        LEAD(customers_out, 2) OVER w AS next2_value,
        LEAD(reading_time, 2) OVER w AS next2_time,
        LEAD(customers_out, 3) OVER w AS next3_value,
        LEAD(reading_time, 3) OVER w AS next3_time,
        LEAD(customers_out, 4) OVER w AS next4_value,
        LEAD(reading_time, 4) OVER w AS next4_time,
        LEAD(customers_out, 5) OVER w AS next5_value,
        LEAD(reading_time, 5) OVER w AS next5_time
    FROM deduped
    WINDOW w AS (PARTITION BY fips_code ORDER BY reading_time)
),
-- D-026: a first low reading falls more than 90% from a reading of 100+ in the slot before.
dropout_starts AS (
    SELECT *, prev_value AS pre_drop
    FROM neighbours
    WHERE prev_time = reading_time - INTERVAL '${interval_minutes}' MINUTE
      AND prev_value >= ${dropout_min_pre_drop}
      AND customers_out < ${dropout_max_fall_share} * prev_value
),
-- The low period runs until the first row back at 50% of the pre-drop value. Missing slots
-- are allowed inside it. recovery_pos is the row position of that first high reading.
dropout_recovery AS (
    SELECT
        *,
        CASE
            WHEN next1_time IS NULL OR next1_value >= ${dropout_min_recovery_share} * pre_drop THEN 1
            WHEN next2_time IS NULL OR next2_value >= ${dropout_min_recovery_share} * pre_drop THEN 2
            WHEN next3_time IS NULL OR next3_value >= ${dropout_min_recovery_share} * pre_drop THEN 3
            WHEN next4_time IS NULL OR next4_value >= ${dropout_min_recovery_share} * pre_drop THEN 4
            WHEN next5_time IS NULL OR next5_value >= ${dropout_min_recovery_share} * pre_drop THEN 5
        END AS recovery_pos
    FROM dropout_starts
),
dropout_runs AS (
    SELECT
        fips_code,
        reading_time AS start_time,
        recovery_pos,
        next1_time,
        next2_time,
        next3_time,
        next4_time,
        CASE recovery_pos
            WHEN 1 THEN reading_time
            WHEN 2 THEN next1_time
            WHEN 3 THEN next2_time
            WHEN 4 THEN next3_time
            WHEN 5 THEN next4_time
        END AS last_low_time,
        CASE recovery_pos
            WHEN 1 THEN next1_time
            WHEN 2 THEN next2_time
            WHEN 3 THEN next3_time
            WHEN 4 THEN next4_time
            WHEN 5 THEN next5_time
        END AS recovery_time
    FROM dropout_recovery
),
-- Low span at most 60 minutes, and the recovery must come in the slot right after the last low.
valid_dropouts AS (
    SELECT *
    FROM dropout_runs
    WHERE recovery_time IS NOT NULL
      AND last_low_time <= start_time + INTERVAL '${dropout_max_low_span_minutes}' MINUTE
      AND recovery_time = last_low_time + INTERVAL '${interval_minutes}' MINUTE
),
dropout_low_readings AS (
    SELECT fips_code, start_time AS reading_time FROM valid_dropouts
    UNION ALL
    SELECT fips_code, next1_time FROM valid_dropouts WHERE recovery_pos > 1
    UNION ALL
    SELECT fips_code, next2_time FROM valid_dropouts WHERE recovery_pos > 2
    UNION ALL
    SELECT fips_code, next3_time FROM valid_dropouts WHERE recovery_pos > 3
    UNION ALL
    SELECT fips_code, next4_time FROM valid_dropouts WHERE recovery_pos > 4
),
dropout_readings AS (
    SELECT DISTINCT fips_code, reading_time
    FROM dropout_low_readings
)
-- D-027: neighbours are the readings in the adjacent slots only. A missing slot or a dropout
-- reading there means no neighbour on that side, so the reading cannot be a spike. The first
-- and last reading of a county have no neighbour at all, and COALESCE makes that FALSE too.
SELECT
    n.fips_code,
    n.county,
    n.state,
    n.reading_time,
    n.customers_out,
    n.total_customers,
    YEAR(n.reading_time) AS year,
    n.source_file,
    d.fips_code IS NOT NULL AS is_dropout,
    COALESCE(
        d.fips_code IS NULL
        AND n.prev_time = n.reading_time - INTERVAL '${interval_minutes}' MINUTE
        AND n.next1_time = n.reading_time + INTERVAL '${interval_minutes}' MINUTE
        AND dp.fips_code IS NULL
        AND dn.fips_code IS NULL
        AND n.customers_out >= ${spike_min_jump_factor} * n.prev_value
        AND n.customers_out >= ${spike_min_jump_factor} * n.next1_value,
        FALSE
    ) AS is_jump
FROM neighbours AS n
LEFT JOIN dropout_readings AS d
    ON d.fips_code = n.fips_code AND d.reading_time = n.reading_time
LEFT JOIN dropout_readings AS dp
    ON dp.fips_code = n.fips_code AND dp.reading_time = n.prev_time
LEFT JOIN dropout_readings AS dn
    ON dn.fips_code = n.fips_code AND dn.reading_time = n.next1_time;

-- D-021, D-022, D-029: one denominator per county for all years, plus the Puerto Rico island
-- total under FIPS 72000 (D-033). D-058 adds EIA-861 as a referee between the two sources.
CREATE OR REPLACE TABLE workspace.outages.dim_county_customers AS
WITH county_2024 AS (
    SELECT fips_code, MAX(total_customers) AS customers_2024
    FROM workspace.outages.silver_outages_stage
    WHERE year = 2024
    GROUP BY fips_code
),
mcc AS (
    SELECT LPAD(county_fips, 5, '0') AS fips_code, CAST(customers AS INT) AS mcc_customers
    FROM workspace.outages.bronze_mcc
    WHERE TRY_CAST(county_fips AS INT) IS NOT NULL
),
-- Safeguard: evidence must be a clean reading, with the flags run against the 2024 value.
-- For a reading above that value, the spike rule reduces to is_jump, and implausible means
-- above ${implausible_factor}x the value, so clean means neither. The largest clean reading
-- serves both directions of the evidence rule.
clean_peak AS (
    SELECT s.fips_code, MAX(s.customers_out) AS peak
    FROM workspace.outages.silver_outages_stage AS s
    INNER JOIN county_2024 AS c
        ON c.fips_code = s.fips_code
    WHERE NOT s.is_dropout
      AND NOT s.is_jump
      AND s.customers_out <= ${implausible_factor} * c.customers_2024
    GROUP BY s.fips_code
),
-- EIA customers are Parts A, B and D without Behind the Meter owners, as the sheet footnote
-- says. Adjustment rows have no owner and stay in (D-059).
eia_states AS (
    SELECT state AS state_abbr, SUM(TRY_CAST(total_customers AS BIGINT)) AS eia_customers
    FROM workspace.outages.bronze_eia861_sales
    WHERE data_year = '2024'
      AND part IN ('A', 'B', 'D')
      AND COALESCE(ownership, '') <> 'Behind the Meter'
    GROUP BY state
),
eaglei_states AS (
    SELECT SUBSTR(fips_code, 1, 2) AS state_fips, SUM(customers_2024) AS eaglei_customers
    FROM county_2024
    GROUP BY SUBSTR(fips_code, 1, 2)
),
mcc_states AS (
    SELECT SUBSTR(fips_code, 1, 2) AS state_fips, SUM(mcc_customers) AS mcc_customers
    FROM mcc
    GROUP BY SUBSTR(fips_code, 1, 2)
),
-- A state starts from MCC when its 2024 total is too high against EIA and MCC is closer.
-- Puerto Rico rows are LUMA regions, not municipios like MCC, so the referee leaves it alone.
referee_states AS (
    SELECT r.state_fips
    FROM workspace.outages.bronze_state_regions AS r
    INNER JOIN eia_states AS e
        ON e.state_abbr = r.state_abbr
    INNER JOIN eaglei_states AS g
        ON g.state_fips = r.state_fips
    INNER JOIN mcc_states AS m
        ON m.state_fips = r.state_fips
    WHERE r.state_fips <> '72'
      AND g.eaglei_customers > (1 + ${referee_max_excess}) * e.eia_customers
      AND ABS(m.mcc_customers - e.eia_customers) < ABS(g.eaglei_customers - e.eia_customers)
),
outage_counties AS (
    SELECT DISTINCT fips_code
    FROM workspace.outages.silver_outages_stage
),
-- In a referee state the evidence rule runs the other way. A county keeps its 2024 value
-- when that value is larger and a clean reading is above MCC.
county_denominators AS (
    SELECT
        o.fips_code,
        CASE
            WHEN rs.state_fips IS NULL THEN
                CASE
                    WHEN c.customers_2024 IS NOT NULL AND m.mcc_customers > c.customers_2024
                         AND p.peak > c.customers_2024 THEN 'mcc_evidence'
                    WHEN c.customers_2024 IS NOT NULL THEN 'eaglei_2024'
                    WHEN m.mcc_customers IS NOT NULL THEN 'mcc_fallback'
                    ELSE 'none'
                END
            WHEN m.mcc_customers IS NOT NULL AND c.customers_2024 > m.mcc_customers
                 AND p.peak > m.mcc_customers THEN 'eaglei_evidence'
            WHEN m.mcc_customers IS NOT NULL THEN 'mcc_referee'
            WHEN c.customers_2024 IS NOT NULL THEN 'eaglei_fallback'
            ELSE 'none'
        END AS denominator_source,
        c.customers_2024,
        m.mcc_customers
    FROM outage_counties AS o
    LEFT JOIN county_2024 AS c
        ON c.fips_code = o.fips_code
    LEFT JOIN mcc AS m
        ON m.fips_code = o.fips_code
    LEFT JOIN clean_peak AS p
        ON p.fips_code = o.fips_code
    LEFT JOIN referee_states AS rs
        ON rs.state_fips = SUBSTR(o.fips_code, 1, 2)
),
pr_2024 AS (
    SELECT SUM(customers_2024) AS customers
    FROM county_2024
    WHERE SUBSTR(fips_code, 1, 2) = '72'
),
pr_mcc AS (
    SELECT SUM(mcc_customers) AS customers
    FROM mcc
    WHERE SUBSTR(fips_code, 1, 2) = '72'
),
pr_island AS (
    SELECT
        '72000' AS fips_code,
        COALESCE(p.customers, m.customers) AS customers,
        CASE
            WHEN p.customers IS NOT NULL THEN 'pr_island_2024'
            WHEN m.customers IS NOT NULL THEN 'pr_island_mcc'
            ELSE 'none'
        END AS denominator_source
    FROM pr_2024 AS p
    CROSS JOIN pr_mcc AS m
),
all_denominators AS (
    SELECT
        fips_code,
        CASE
            WHEN denominator_source IN ('mcc_evidence', 'mcc_fallback', 'mcc_referee') THEN mcc_customers
            WHEN denominator_source IN ('eaglei_2024', 'eaglei_evidence', 'eaglei_fallback') THEN customers_2024
        END AS customers,
        denominator_source
    FROM county_denominators
    UNION ALL
    SELECT fips_code, customers, denominator_source
    FROM pr_island
)
SELECT
    fips_code,
    customers,
    denominator_source,
    customers IS NOT NULL AS has_denominator
FROM all_denominators;

COMMENT ON TABLE workspace.outages.dim_county_customers IS
    'One denominator per county for all years (D-021), with EIA-861 state totals as referee (D-058). FIPS 72000 is the Puerto Rico island total, for state-level metrics only (D-029, D-033).';

-- Final flags against the final denominator, in the D-031 order. Each flag only looks at
-- readings that no earlier rule has flagged. Liquid clustering on year and state (D-050).
CREATE OR REPLACE TABLE workspace.outages.silver_outages
CLUSTER BY (year, state_abbr)
AS
WITH regions AS (
    SELECT
        state_fips,
        state_abbr,
        census_region,
        census_division,
        CAST(fema_region AS INT) AS fema_region
    FROM workspace.outages.bronze_state_regions
),
with_denominator AS (
    SELECT s.*, d.customers AS denominator
    FROM workspace.outages.silver_outages_stage AS s
    LEFT JOIN workspace.outages.dim_county_customers AS d
        ON d.fips_code = s.fips_code
),
spike_flags AS (
    SELECT
        *,
        COALESCE(NOT is_dropout AND is_jump AND customers_out > denominator, FALSE) AS is_spike
    FROM with_denominator
),
implausible_flags AS (
    SELECT
        *,
        COALESCE(
            NOT is_dropout AND NOT is_spike
            AND customers_out > ${implausible_factor} * denominator,
            FALSE
        ) AS is_implausible
    FROM spike_flags
),
overcount_flags AS (
    SELECT
        *,
        COALESCE(
            NOT is_dropout AND NOT is_spike AND NOT is_implausible
            AND customers_out > denominator,
            FALSE
        ) AS is_overcount
    FROM implausible_flags
)
SELECT
    f.fips_code,
    f.county,
    f.state,
    r.state_abbr,
    r.census_region,
    r.census_division,
    r.fema_region,
    CASE WHEN SUBSTR(f.fips_code, 1, 2) = '72' THEN f.county END AS pr_region,
    f.reading_time,
    f.customers_out,
    f.total_customers,
    f.year,
    f.source_file,
    f.is_dropout,
    f.is_spike,
    f.is_implausible,
    f.is_overcount
FROM overcount_flags AS f
LEFT JOIN regions AS r
    ON r.state_fips = SUBSTR(f.fips_code, 1, 2);

COMMENT ON TABLE workspace.outages.silver_outages IS
    'EAGLE-I county readings, all years, typed and deduplicated, with cleaning flags (D-017 to D-033). Raw values are never changed.';

COMMENT ON COLUMN workspace.outages.silver_outages.reading_time IS
    'UTC start of the 15-minute collection run, floored to the slot (D-017, D-020).';

-- A write this small can skip clustering, so cluster the files now.
OPTIMIZE workspace.outages.silver_outages;

DROP TABLE IF EXISTS workspace.outages.silver_outages_stage;
