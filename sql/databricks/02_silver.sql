-- Silver layer: one typed, deduplicated outage table for all years, with the reading-level
-- cleaning flags from docs/decisions.md (D-017 to D-033), one denominator per county, and the
-- county slots whose readings were all empty (D-103).
--
-- Placeholders written as a dollar sign and a name in braces are filled from config/pipeline.yml
-- by scripts/sql_params.py before the file runs. The same rendered SQL runs on Databricks and, for testing, in DuckDB.
--
-- Rule order (D-031): normalize, dropouts, spikes, implausible, plateaus (D-148), overcount.
-- Flags never delete or change a reading, and each reading gets at most one flag.
--
-- D-107: a line "-- section <name>" starts each section, and the runners pick sections by load.
-- A full load runs setup, source_full, stage, dim_full, dim_additions, views, write_full and
-- finish, and rebuilds silver from every bronze year. An incremental load runs setup,
-- source_incremental, stage, dim_additions, views, write_incremental and finish. It reads only
-- the newest bronze year plus the silver rows of the hours before it, and replaces silver from
-- the start of its rewrite window on. Both loads share every rule below.

-- section setup

SET TIME ZONE 'UTC';

-- Every bronze EAGLE-I year under one set of column names, typed, with each reading floored to
-- its slot. A new year adds one branch here.
CREATE OR REPLACE VIEW workspace.outages.silver_bronze_view AS
WITH raw_readings AS (
    SELECT 2022 AS file_year, fips_code, county, state, customers_out, run_start_time,
           CAST(NULL AS STRING) AS total_customers, source_file
    FROM workspace.outages.bronze_eaglei_2022
    UNION ALL
    SELECT 2023, fips_code, county, state, sum, run_start_time,
           CAST(NULL AS STRING), source_file
    FROM workspace.outages.bronze_eaglei_2023
    UNION ALL
    SELECT 2024, fips_code, county, state, customers_out, run_start_time,
           total_customers, source_file
    FROM workspace.outages.bronze_eaglei_2024
    UNION ALL
    SELECT 2025, fips_code, county, state, customers_out, run_start_time,
           CAST(NULL AS STRING), source_file
    FROM workspace.outages.bronze_eaglei_2025
),
typed AS (
    SELECT
        file_year,
        county,
        state,
        source_file,
        CAST(customers_out AS INT) AS customers_out,
        CAST(total_customers AS INT) AS total_customers,
        CAST(run_start_time AS TIMESTAMP) AS raw_time,
        LPAD(fips_code, 5, '0') AS fips_code
    FROM raw_readings
)
SELECT
    *,
    DATE_TRUNC('HOUR', raw_time)
        + INTERVAL '1' MINUTE * CAST(FLOOR(MINUTE(raw_time) / ${interval_minutes}) * ${interval_minutes} AS INT)
        AS reading_time
FROM typed;

-- section source_full

CREATE OR REPLACE VIEW workspace.outages.silver_source_view AS
SELECT
    fips_code,
    county,
    state,
    customers_out,
    total_customers,
    raw_time,
    reading_time,
    source_file,
    FALSE AS is_context
FROM workspace.outages.silver_bronze_view;

-- section source_incremental

-- The newest bronze year, plus the silver rows of the hours before it. A reading late in the
-- year before can become a dropout or lose a spike neighbour once the new year's readings
-- follow it, so silver is rewritten from the start of the rewrite window. Older rows are
-- context only. They give the rewritten rows their neighbours and are never written.
CREATE OR REPLACE VIEW workspace.outages.silver_source_view AS
SELECT
    fips_code,
    county,
    state,
    customers_out,
    total_customers,
    reading_time AS raw_time,
    reading_time,
    source_file,
    reading_time < ${silver_rewrite_from} AS is_context
FROM workspace.outages.silver_outages
WHERE year >= YEAR(${silver_context_from})
  AND reading_time >= ${silver_context_from}
  AND reading_time < ${load_year_start}
UNION ALL
SELECT
    fips_code,
    county,
    state,
    customers_out,
    total_customers,
    raw_time,
    reading_time,
    source_file,
    FALSE
FROM workspace.outages.silver_bronze_view
WHERE file_year = ${load_year};

-- section stage

-- Stage 1: normalized readings, one per county and slot, with the readings before and after
-- them. Dropouts (D-026) and spikes (D-027) both work from these neighbours. D-103: an empty
-- customers_out value carries no reading, so it is left out here like a missing slot.
-- D-032: when two rows share a county and slot, a reading taken on the 15-minute mark wins over
-- an off-grid one (D-111). Among the rest the later collection run wins.
CREATE OR REPLACE TABLE workspace.outages.silver_readings_stage AS
WITH deduped AS (
    SELECT *
    FROM workspace.outages.silver_source_view
    WHERE customers_out IS NOT NULL
    QUALIFY ROW_NUMBER() OVER (
        PARTITION BY fips_code, reading_time
        ORDER BY (raw_time = reading_time) DESC, raw_time DESC, customers_out DESC, source_file DESC
    ) = 1
)
SELECT
    fips_code,
    county,
    state,
    reading_time,
    customers_out,
    total_customers,
    source_file,
    is_context,
    LAG(customers_out) OVER w AS prev_value,
    LAG(reading_time) OVER w AS prev_time,
    LEAD(customers_out) OVER w AS next_value,
    LEAD(reading_time) OVER w AS next_time
FROM deduped
WINDOW w AS (PARTITION BY fips_code ORDER BY reading_time);

-- Stage 2: D-026 dropout readings. They get a table of their own so the three joins in stage 3
-- see their real size. As a CTE the size is overestimated many times over, and DuckDB then
-- builds those joins on the readings instead and runs out of memory.
CREATE OR REPLACE TABLE workspace.outages.silver_dropouts_stage AS
-- A first low reading falls more than 90% from a reading of 100+ in the slot before. A drop
-- from a large reading may stay low for the longer span.
WITH dropout_starts AS (
    SELECT
        fips_code,
        reading_time AS start_time,
        prev_value AS pre_drop,
        CASE
            WHEN prev_value >= ${dropout_long_min_pre_drop} THEN ${dropout_long_max_low_span_minutes}
            ELSE ${dropout_max_low_span_minutes}
        END AS max_span_minutes
    FROM workspace.outages.silver_readings_stage
    WHERE prev_time = reading_time - INTERVAL '${interval_minutes}' MINUTE
      AND prev_value >= ${dropout_min_pre_drop}
      AND customers_out < ${dropout_max_fall_share} * prev_value
),
-- Every slot from the first low to one slot past the longest low span allowed, so the
-- recovery reading of a valid dropout always falls in one of them.
dropout_slots AS (
    SELECT
        fips_code,
        start_time,
        pre_drop,
        EXPLODE(SEQUENCE(
            start_time,
            start_time + INTERVAL '1' MINUTE * (max_span_minutes + ${interval_minutes}),
            INTERVAL '${interval_minutes}' MINUTE
        )) AS slot_time
    FROM dropout_starts
),
-- The county's readings in those slots. Missing slots are allowed inside the low period.
dropout_window AS (
    SELECT w.fips_code, w.start_time, w.pre_drop, r.reading_time, r.customers_out
    FROM dropout_slots AS w
    INNER JOIN workspace.outages.silver_readings_stage AS r
        ON w.fips_code = r.fips_code AND w.slot_time = r.reading_time
),
-- The low period runs until the first reading back at 50% of the pre-drop value.
dropout_recovery AS (
    SELECT fips_code, start_time, MIN(reading_time) AS recovery_time
    FROM dropout_window
    WHERE reading_time > start_time
      AND customers_out >= ${dropout_min_recovery_share} * pre_drop
    GROUP BY fips_code, start_time
),
dropout_lows AS (
    SELECT w.fips_code, w.start_time, w.pre_drop, w.reading_time, w.customers_out, r.recovery_time
    FROM dropout_window AS w
    INNER JOIN dropout_recovery AS r
        ON w.fips_code = r.fips_code AND w.start_time = r.start_time
    WHERE w.reading_time < r.recovery_time
),
-- The recovery must come in the slot right after the last low. A low period longer than the
-- D-026 span only counts when every low reading stays below the first fall (D-078). A feed
-- that stops reporting leaves a small steady remainder, while real restorations move around.
valid_dropouts AS (
    SELECT fips_code, start_time
    FROM dropout_lows
    GROUP BY fips_code, start_time, pre_drop, recovery_time
    HAVING MAX(reading_time) = recovery_time - INTERVAL '${interval_minutes}' MINUTE
       AND (
           MAX(reading_time) <= start_time + INTERVAL '${dropout_max_low_span_minutes}' MINUTE
           OR MAX(customers_out) < ${dropout_max_fall_share} * pre_drop
       )
)
SELECT DISTINCT l.fips_code, l.reading_time
FROM dropout_lows AS l
INNER JOIN valid_dropouts AS v
    ON l.fips_code = v.fips_code AND l.start_time = v.start_time;

-- Stage 3: readings plus the flags that do not depend on a denominator, the dropout flag and
-- the "10x both adjacent neighbours" half of the spike rule (D-027). The denominator pre-pass
-- (D-021 safeguard) and the final flags reuse them.
-- D-027: neighbours are the readings in the adjacent slots only. A missing slot or a dropout
-- reading there means no neighbour on that side, so the reading cannot be a spike. The first
-- and last reading of a county have no neighbour at all, and COALESCE makes that FALSE too.
CREATE OR REPLACE TABLE workspace.outages.silver_outages_stage AS
SELECT
    r.fips_code,
    r.county,
    r.state,
    r.reading_time,
    r.customers_out,
    r.total_customers,
    YEAR(r.reading_time) AS year,
    r.source_file,
    r.is_context,
    d.fips_code IS NOT NULL AS is_dropout,
    COALESCE(
        d.fips_code IS NULL
        AND r.prev_time = r.reading_time - INTERVAL '${interval_minutes}' MINUTE
        AND r.next_time = r.reading_time + INTERVAL '${interval_minutes}' MINUTE
        AND dp.fips_code IS NULL
        AND dn.fips_code IS NULL
        AND r.customers_out >= ${spike_min_jump_factor} * r.prev_value
        AND r.customers_out >= ${spike_min_jump_factor} * r.next_value,
        FALSE
    ) AS is_jump
FROM workspace.outages.silver_readings_stage AS r
LEFT JOIN workspace.outages.silver_dropouts_stage AS d
    ON r.fips_code = d.fips_code AND r.reading_time = d.reading_time
LEFT JOIN workspace.outages.silver_dropouts_stage AS dp
    ON r.fips_code = dp.fips_code AND r.prev_time = dp.reading_time
LEFT JOIN workspace.outages.silver_dropouts_stage AS dn
    ON r.fips_code = dn.fips_code AND r.next_time = dn.reading_time;

-- Stage 4: D-148 shared-slot plateaus. A county run is a block of readings in consecutive slots
-- that stays flat and whose lowest reading stands far above the highest reading in the hour
-- before and the hour after. Both hours need a reading. Runs count only when enough counties of
-- one state share exactly the same first and last slot. Dropout readings are left out first, so
-- a dropout inside a block splits it like a missing slot. Spike and implausible readings still
-- count here and keep their own flag in the view.
CREATE OR REPLACE TABLE workspace.outages.silver_plateaus_stage AS
-- Every reading of a qualifying run is at least the jump in customers, so smaller readings can
-- never be part of one. Islands number the blocks of consecutive slots among the rest.
WITH high AS (
    SELECT
        fips_code,
        SUBSTR(fips_code, 1, 2) AS state_fips,
        reading_time,
        customers_out,
        CAST(FLOOR(UNIX_SECONDS(reading_time) / (60 * ${interval_minutes})) AS BIGINT) AS slot
    FROM workspace.outages.silver_outages_stage
    WHERE NOT is_dropout
      AND customers_out >= ${plateau_min_jump_customers}
      AND SUBSTR(fips_code, 1, 2) NOT IN (${plateau_excluded_states})
),
islands AS (
    SELECT
        *,
        slot - ROW_NUMBER() OVER (PARTITION BY fips_code ORDER BY slot) AS island
    FROM high
),
-- The hour before and after comes from exact slot joins for these few readings. A window over
-- every reading would sort the whole table again and take many times longer.
baseline_steps AS (
    SELECT
        fips_code,
        reading_time,
        EXPLODE(SEQUENCE(1, ${plateau_baseline_slots}, 1)) AS step
    FROM high
),
baselines AS (
    SELECT
        s.fips_code,
        s.reading_time,
        MAX(b.customers_out) AS before_max,
        MAX(a.customers_out) AS after_max
    FROM baseline_steps AS s
    LEFT JOIN workspace.outages.silver_outages_stage AS b
        ON
            s.fips_code = b.fips_code
            AND b.reading_time = s.reading_time - INTERVAL '${interval_minutes}' MINUTE * s.step
            AND NOT b.is_dropout
    LEFT JOIN workspace.outages.silver_outages_stage AS a
        ON
            s.fips_code = a.fips_code
            AND a.reading_time = s.reading_time + INTERVAL '${interval_minutes}' MINUTE * s.step
            AND NOT a.is_dropout
    GROUP BY s.fips_code, s.reading_time
),
framed AS (
    SELECT
        i.*,
        b.before_max,
        b.after_max
    FROM islands AS i
    INNER JOIN baselines AS b
        ON i.fips_code = b.fips_code AND i.reading_time = b.reading_time
),
run_starts AS (
    SELECT fips_code, state_fips, island, slot, before_max
    FROM framed
    WHERE customers_out >= ${plateau_min_jump_factor} * before_max
      AND customers_out - before_max >= ${plateau_min_jump_customers}
),
run_ends AS (
    SELECT fips_code, island, slot, after_max
    FROM framed
    WHERE customers_out >= ${plateau_min_jump_factor} * after_max
      AND customers_out - after_max >= ${plateau_min_jump_customers}
),
run_pairs AS (
    SELECT
        s.fips_code,
        s.state_fips,
        s.slot AS start_slot,
        e.slot AS end_slot,
        GREATEST(s.before_max, e.after_max) AS baseline
    FROM run_starts AS s
    INNER JOIN run_ends AS e
        ON
            s.fips_code = e.fips_code
            AND s.island = e.island
            AND e.slot BETWEEN s.slot + ${plateau_min_slots} - 1 AND s.slot + ${plateau_max_slots} - 1
),
county_runs AS (
    SELECT p.fips_code, p.state_fips, p.start_slot, p.end_slot
    FROM run_pairs AS p
    INNER JOIN islands AS h
        ON p.fips_code = h.fips_code AND h.slot BETWEEN p.start_slot AND p.end_slot
    GROUP BY p.fips_code, p.state_fips, p.start_slot, p.end_slot, p.baseline
    HAVING
        MIN(h.customers_out) >= ${plateau_min_jump_factor} * p.baseline
        AND MIN(h.customers_out) - p.baseline >= ${plateau_min_jump_customers}
        AND MAX(h.customers_out) - MIN(h.customers_out) <= ${plateau_max_flat_share} * MAX(h.customers_out)
),
shared_runs AS (
    SELECT state_fips, start_slot, end_slot
    FROM county_runs
    GROUP BY state_fips, start_slot, end_slot
    HAVING COUNT(*) >= ${plateau_min_counties}
)
SELECT DISTINCT
    h.fips_code,
    h.reading_time
FROM county_runs AS r
INNER JOIN shared_runs AS c
    ON r.state_fips = c.state_fips AND r.start_slot = c.start_slot AND r.end_slot = c.end_slot
INNER JOIN islands AS h
    ON r.fips_code = h.fips_code AND h.slot BETWEEN r.start_slot AND r.end_slot;

-- section dim_full

-- D-021, D-022, D-029: one denominator per county for all years, plus the Puerto Rico island
-- total under FIPS 72000 (D-033). D-058 adds EIA-861 as a referee between the two sources.
-- D-106: only the counties and readings of the evidence years count here, so a later year never
-- moves a denominator. dim_additions adds the counties first seen after them.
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
        ON s.fips_code = c.fips_code
    WHERE s.year <= ${denominator_evidence_last_year}
      AND NOT s.is_dropout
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
        ON r.state_abbr = e.state_abbr
    INNER JOIN eaglei_states AS g
        ON r.state_fips = g.state_fips
    INNER JOIN mcc_states AS m
        ON r.state_fips = m.state_fips
    WHERE r.state_fips <> '72'
      AND g.eaglei_customers > (1 + ${referee_max_excess}) * e.eia_customers
      AND ABS(m.mcc_customers - e.eia_customers) < ABS(g.eaglei_customers - e.eia_customers)
),
outage_counties AS (
    SELECT DISTINCT fips_code
    FROM workspace.outages.silver_outages_stage
    WHERE year <= ${denominator_evidence_last_year}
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
        ON o.fips_code = c.fips_code
    LEFT JOIN mcc AS m
        ON o.fips_code = m.fips_code
    LEFT JOIN clean_peak AS p
        ON o.fips_code = p.fips_code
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

-- section dim_additions

-- D-105, D-106: counties first seen after the evidence years. A Connecticut planning region
-- takes the population shares of the old counties it overlaps, times their denominators. Any
-- other new county takes MCC, as a county without a 2024 value always has (D-021). In a
-- referee state that is the referee branch. A state is a referee state when its counties
-- carry one of the referee branches. Counties already in the dim never change.
MERGE INTO workspace.outages.dim_county_customers AS d
USING (
    WITH mcc AS (
        SELECT LPAD(county_fips, 5, '0') AS fips_code, CAST(customers AS INT) AS mcc_customers
        FROM workspace.outages.bronze_mcc
        WHERE TRY_CAST(county_fips AS INT) IS NOT NULL
    ),
    referee_states AS (
        SELECT DISTINCT SUBSTR(fips_code, 1, 2) AS state_fips
        FROM workspace.outages.dim_county_customers
        WHERE denominator_source IN ('mcc_referee', 'eaglei_evidence', 'eaglei_fallback')
    ),
    ct_regions AS (
        SELECT
            x.region_fips AS fips_code,
            CAST(ROUND(SUM(c.customers * CAST(x.old_county_share AS DOUBLE))) AS INT) AS customers
        FROM workspace.outages.bronze_ct_planning_regions AS x
        INNER JOIN workspace.outages.dim_county_customers AS c
            ON x.old_county_fips = c.fips_code
        GROUP BY x.region_fips
    ),
    stage_counties AS (
        SELECT DISTINCT fips_code
        FROM workspace.outages.silver_outages_stage
    ),
    placed AS (
        SELECT
            s.fips_code,
            COALESCE(r.customers, m.mcc_customers) AS customers,
            CASE
                WHEN r.fips_code IS NOT NULL THEN 'ct_crosswalk'
                WHEN m.mcc_customers IS NULL THEN 'none'
                WHEN rs.state_fips IS NOT NULL THEN 'mcc_referee'
                ELSE 'mcc_fallback'
            END AS denominator_source
        FROM stage_counties AS s
        LEFT JOIN ct_regions AS r
            ON s.fips_code = r.fips_code
        LEFT JOIN mcc AS m
            ON s.fips_code = m.fips_code
        LEFT JOIN referee_states AS rs
            ON rs.state_fips = SUBSTR(s.fips_code, 1, 2)
    )
    SELECT fips_code, customers, denominator_source, customers IS NOT NULL AS has_denominator
    FROM placed
) AS a
    ON d.fips_code = a.fips_code
WHEN NOT MATCHED THEN
    INSERT (fips_code, customers, denominator_source, has_denominator)
    VALUES (a.fips_code, a.customers, a.denominator_source, a.has_denominator);

-- section views

-- Final flags against the final denominator, in the D-031 order. Each flag only looks at
-- readings that no earlier rule has flagged. Context rows are not written.
CREATE OR REPLACE VIEW workspace.outages.silver_flagged_view AS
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
        ON s.fips_code = d.fips_code
    WHERE NOT s.is_context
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
plateau_flags AS (
    SELECT
        i.*,
        NOT i.is_dropout AND NOT i.is_spike AND NOT i.is_implausible
        AND p.fips_code IS NOT NULL AS is_plateau
    FROM implausible_flags AS i
    LEFT JOIN workspace.outages.silver_plateaus_stage AS p
        ON i.fips_code = p.fips_code AND i.reading_time = p.reading_time
),
overcount_flags AS (
    SELECT
        *,
        CASE WHEN SUBSTR(fips_code, 1, 2) = '72' THEN county END AS pr_region,
        COALESCE(
            NOT is_dropout AND NOT is_spike AND NOT is_implausible AND NOT is_plateau
            AND customers_out > denominator,
            FALSE
        ) AS is_overcount
    FROM plateau_flags
)
SELECT
    f.fips_code,
    f.county,
    f.state,
    r.state_abbr,
    r.census_region,
    r.census_division,
    r.fema_region,
    f.pr_region,
    f.reading_time,
    f.customers_out,
    f.total_customers,
    f.year,
    f.source_file,
    f.is_dropout,
    f.is_spike,
    f.is_implausible,
    f.is_plateau,
    f.is_overcount
FROM overcount_flags AS f
LEFT JOIN regions AS r
    ON r.state_fips = SUBSTR(f.fips_code, 1, 2);

-- D-103: county slots whose rows all had an empty customers_out value. Gold skips short runs
-- of them like feed gaps (D-104).
CREATE OR REPLACE VIEW workspace.outages.silver_empty_view AS
WITH empty_rows AS (
    SELECT fips_code, reading_time, YEAR(reading_time) AS year, MAX(source_file) AS source_file
    FROM workspace.outages.silver_source_view
    WHERE customers_out IS NULL
      AND NOT is_context
    GROUP BY fips_code, reading_time
)
SELECT
    e.fips_code,
    r.state_abbr,
    e.reading_time,
    e.year,
    e.source_file
FROM empty_rows AS e
LEFT JOIN workspace.outages.silver_readings_stage AS s
    ON e.fips_code = s.fips_code AND e.reading_time = s.reading_time
LEFT JOIN workspace.outages.bronze_state_regions AS r
    ON r.state_fips = SUBSTR(e.fips_code, 1, 2)
WHERE s.fips_code IS NULL;

-- section write_full

-- Liquid clustering on year and state (D-050). The views hold the column lists, so the
-- linter cannot count the columns of the writes below.
-- noqa: disable=AM04
CREATE OR REPLACE TABLE workspace.outages.silver_outages
CLUSTER BY (year, state_abbr)
AS
SELECT * FROM workspace.outages.silver_flagged_view;

CREATE OR REPLACE TABLE workspace.outages.silver_empty_slots
CLUSTER BY (year, state_abbr)
AS
SELECT * FROM workspace.outages.silver_empty_view;

-- section write_incremental

-- D-107: REPLACE WHERE swaps exactly the rows its predicate covers, so every row before the
-- rewrite window keeps its place. Empty slots never depend on later readings, so they are
-- replaced from the start of the new year only. The linter reads REPLACE WHERE as a WHERE
-- clause out of place.
-- noqa: disable=LT14
-- The first incremental load after D-103 finds no empty-slot table yet.
CREATE TABLE IF NOT EXISTS workspace.outages.silver_empty_slots
CLUSTER BY (year, state_abbr)
AS
SELECT * FROM workspace.outages.silver_empty_view
WHERE FALSE;

INSERT INTO workspace.outages.silver_outages
REPLACE WHERE reading_time >= ${silver_rewrite_from}
SELECT * FROM workspace.outages.silver_flagged_view;

INSERT INTO workspace.outages.silver_empty_slots
REPLACE WHERE reading_time >= ${load_year_start}
SELECT * FROM workspace.outages.silver_empty_view;

-- noqa: enable=AM04,LT14

-- section finish

COMMENT ON TABLE workspace.outages.silver_outages IS
    'EAGLE-I county readings, all years, typed and deduplicated, with cleaning flags (D-017 to D-033). Raw values are never changed.';

COMMENT ON COLUMN workspace.outages.silver_outages.reading_time IS
    'UTC start of the 15-minute collection run, floored to the slot (D-017, D-020).';

COMMENT ON TABLE workspace.outages.silver_empty_slots IS
    'County slots where every row had an empty customers_out value, from 2025 on (D-103). They carry no reading.';

-- A write this small can skip clustering, so cluster the files now.
OPTIMIZE workspace.outages.silver_outages;

OPTIMIZE workspace.outages.silver_empty_slots;

DROP VIEW IF EXISTS workspace.outages.silver_flagged_view;

DROP VIEW IF EXISTS workspace.outages.silver_empty_view;

DROP VIEW IF EXISTS workspace.outages.silver_source_view;

DROP VIEW IF EXISTS workspace.outages.silver_bronze_view;

DROP TABLE IF EXISTS workspace.outages.silver_readings_stage;

DROP TABLE IF EXISTS workspace.outages.silver_dropouts_stage;

DROP TABLE IF EXISTS workspace.outages.silver_plateaus_stage;

DROP TABLE IF EXISTS workspace.outages.silver_outages_stage;
