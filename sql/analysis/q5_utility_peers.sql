-- Q5. Utility SAIDI and SAIFI against the median of their peers (D-126). Peers report in the same
-- year, under the same standard and in the same size band (D-063, D-074). A ratio of 2.00 means
-- twice the peer median. EAGLE-I is county-level, so utility comparisons come only from EIA-861.
--   part peers   the peer medians of the latest year
--   part worst   the ten utilities with 100,000 or more customers whose SAIDI with major event
--                days stands furthest above their peers in the latest year
--   part share   per year, the share of utilities more than twice their peer median, with and
--                without major event days
-- A peer group needs at least five utilities with a value. A median of 0 gives no ratio.
WITH utility_rows AS (
    SELECT
        f.year,
        f.reporting_standard,
        f.size_band,
        f.size_band_rank,
        f.utility_number,
        u.utility_name,
        f.state_abbr,
        f.customers,
        f.saidi_with_med,
        f.saidi_without_med,
        f.saifi_with_med,
        f.saifi_without_med
    FROM workspace.outages_marts.fct_utility_reliability AS f
    INNER JOIN workspace.outages_marts.dim_utility AS u
        ON f.utility_number = u.utility_number
    WHERE f.size_band IS NOT NULL AND f.reporting_standard IS NOT NULL
),

peers AS (
    SELECT
        year,
        reporting_standard,
        size_band,
        MIN(size_band_rank) AS size_band_rank,
        COUNT(saidi_with_med) AS utilities,
        PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY saidi_with_med) AS saidi_with_med,
        PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY saidi_without_med) AS saidi_without_med,
        PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY saifi_with_med) AS saifi_with_med,
        PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY saifi_without_med) AS saifi_without_med
    FROM utility_rows
    GROUP BY year, reporting_standard, size_band
    HAVING COUNT(saidi_with_med) >= 5
),

ratios AS (
    SELECT
        r.*,
        r.saidi_with_med / NULLIF(p.saidi_with_med, 0) AS saidi_with_med_ratio,
        r.saidi_without_med / NULLIF(p.saidi_without_med, 0) AS saidi_without_med_ratio,
        r.saifi_with_med / NULLIF(p.saifi_with_med, 0) AS saifi_with_med_ratio,
        r.saifi_without_med / NULLIF(p.saifi_without_med, 0) AS saifi_without_med_ratio
    FROM utility_rows AS r
    INNER JOIN peers AS p
        ON
            r.year = p.year
            AND r.reporting_standard = p.reporting_standard
            AND r.size_band = p.size_band
),

latest AS (
    SELECT MAX(year) AS year FROM ratios
),

peer_rows AS (
    SELECT
        'peers' AS part,
        p.year,
        p.size_band_rank AS row_order,
        p.reporting_standard AS standard,
        p.size_band,
        CAST(NULL AS STRING) AS utility,
        CAST(NULL AS STRING) AS state,
        CAST(NULL AS BIGINT) AS customers,
        p.utilities,
        CAST(p.saidi_with_med AS DECIMAL(10, 1)) AS saidi_with_med,
        CAST(NULL AS DECIMAL(10, 2)) AS saidi_with_med_ratio,
        CAST(p.saidi_without_med AS DECIMAL(10, 1)) AS saidi_without_med,
        CAST(NULL AS DECIMAL(10, 2)) AS saidi_without_med_ratio,
        CAST(p.saifi_with_med AS DECIMAL(10, 2)) AS saifi_with_med,
        CAST(p.saifi_without_med AS DECIMAL(10, 2)) AS saifi_without_med,
        CAST(NULL AS DECIMAL(10, 1)) AS above_2x_with_med_pct,
        CAST(NULL AS DECIMAL(10, 1)) AS above_2x_without_med_pct
    FROM peers AS p
    INNER JOIN latest AS l
        ON p.year = l.year
),

worst_ranked AS (
    SELECT
        r.*,
        ROW_NUMBER() OVER (ORDER BY r.saidi_with_med_ratio DESC, r.utility_number ASC, r.state_abbr ASC) AS place
    FROM ratios AS r
    INNER JOIN latest AS l
        ON r.year = l.year
    WHERE r.customers >= 100000 AND r.saidi_with_med_ratio IS NOT NULL
),

worst_rows AS (
    SELECT
        'worst' AS part,
        year,
        place AS row_order,
        reporting_standard AS standard,
        size_band,
        utility_name AS utility,
        state_abbr AS state,
        customers,
        CAST(NULL AS BIGINT) AS utilities,
        CAST(saidi_with_med AS DECIMAL(10, 1)) AS saidi_with_med,
        CAST(saidi_with_med_ratio AS DECIMAL(10, 2)) AS saidi_with_med_ratio,
        CAST(saidi_without_med AS DECIMAL(10, 1)) AS saidi_without_med,
        CAST(saidi_without_med_ratio AS DECIMAL(10, 2)) AS saidi_without_med_ratio,
        CAST(saifi_with_med AS DECIMAL(10, 2)) AS saifi_with_med,
        CAST(saifi_without_med AS DECIMAL(10, 2)) AS saifi_without_med,
        CAST(NULL AS DECIMAL(10, 1)) AS above_2x_with_med_pct,
        CAST(NULL AS DECIMAL(10, 1)) AS above_2x_without_med_pct
    FROM worst_ranked
    WHERE place <= 10
),

share_rows AS (
    SELECT
        'share' AS part,
        year,
        CAST(NULL AS BIGINT) AS row_order,
        CAST(NULL AS STRING) AS standard,
        CAST(NULL AS STRING) AS size_band,
        CAST(NULL AS STRING) AS utility,
        CAST(NULL AS STRING) AS state,
        CAST(NULL AS BIGINT) AS customers,
        COUNT(saidi_with_med_ratio) AS utilities,
        CAST(NULL AS DECIMAL(10, 1)) AS saidi_with_med,
        CAST(NULL AS DECIMAL(10, 2)) AS saidi_with_med_ratio,
        CAST(NULL AS DECIMAL(10, 1)) AS saidi_without_med,
        CAST(NULL AS DECIMAL(10, 2)) AS saidi_without_med_ratio,
        CAST(NULL AS DECIMAL(10, 2)) AS saifi_with_med,
        CAST(NULL AS DECIMAL(10, 2)) AS saifi_without_med,
        CAST(
            100.0 * SUM(CASE WHEN saidi_with_med_ratio > 2 THEN 1 ELSE 0 END)
            / NULLIF(COUNT(saidi_with_med_ratio), 0)
            AS DECIMAL(10, 1)
        ) AS above_2x_with_med_pct,
        CAST(
            100.0 * SUM(CASE WHEN saidi_without_med_ratio > 2 THEN 1 ELSE 0 END)
            / NULLIF(COUNT(saidi_without_med_ratio), 0)
            AS DECIMAL(10, 1)
        ) AS above_2x_without_med_pct
    FROM ratios
    GROUP BY year
)

SELECT * FROM peer_rows
UNION ALL
SELECT * FROM worst_rows
UNION ALL
SELECT * FROM share_rows
ORDER BY part, year, row_order, standard
