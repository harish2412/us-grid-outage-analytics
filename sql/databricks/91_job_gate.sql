-- Quality gate statements for the Databricks job (D-098).
--
-- scripts/build_job_sql.py writes one gate file per layer. It holds the setup section of
-- 90_quality_checks.sql for bronze only, then the reset section below, then that layer's
-- sections of 90_quality_checks.sql, then the check section below. In the job, run_started_at is
-- the job's start time, passed to every gate task as a parameter, so all three gates of one run
-- share it. scripts/run_databricks.py does not use this file. Its gate is quality.gate().
--
-- Placeholders written as a dollar sign and a name in braces are filled by scripts/sql_params.py.
-- The runner splits files on semicolons, so none appears in this file.

-- section reset

-- A retried or repaired gate task writes its checks again. Removing this run's rows for the layer
-- first keeps one row per check.
DELETE FROM workspace.outages.gold_quality_results
WHERE run_started_at = ${run_started_at} AND layer = '${layer}';

-- section check

-- RAISE_ERROR fails the statement, which fails the task, so the job stops before the next layer.
WITH layer_results AS (
    SELECT passed
    FROM workspace.outages.gold_quality_results
    WHERE run_started_at = ${run_started_at} AND layer = '${layer}'
),
summary AS (
    SELECT
        COUNT(*) AS checks,
        COALESCE(COUNT_IF(NOT passed), 0) AS failed
    FROM layer_results
)
SELECT
    CASE
        WHEN checks = 0 THEN RAISE_ERROR(
            CONCAT('No quality results were written for the ${layer} layer at ', CAST(${run_started_at} AS STRING))
        )
        WHEN failed > 0 THEN RAISE_ERROR(
            CONCAT(
                'QUALITY GATE FAILED after the ${layer} layer. ', CAST(failed AS STRING), ' of ',
                CAST(checks AS STRING), ' checks failed. Read gold_quality_results WHERE run_started_at = ',
                CAST(${run_started_at} AS STRING)
            )
        )
        ELSE CONCAT('The ${layer} gate passed ', CAST(checks AS STRING), ' checks')
    END AS gate_result
FROM summary;
