"""Render the SQL of the Databricks jobs in databricks.yml from config/pipeline.yml (D-097).

The jobs run SQL files from the workspace, so they must hold real values, not ${name}
placeholders. This script writes one file per job task into databricks.job.build_dir, which git
ignores, and refuses any statement on an object outside the project schema. It also writes the
job settings from config into the bundle's variable overrides, which the CLI reads on deploy.
The incremental job has its own bronze and silver files with the incremental sections (D-107).

Usage:
    uv run python scripts/build_job_sql.py
"""

from __future__ import annotations

import json
import shutil
import sys

import quality
from run_databricks import SQL_DIR, outside_schema
from sql_params import PROJECT_ROOT, file_statements, load_config, render_sql, split_sections

# Gate tasks get the job's start time as the named parameter run_started_at.
JOB_RUN_STARTED_AT = "CAST(:run_started_at AS TIMESTAMP)"
GATE_SQL = SQL_DIR / "91_job_gate.sql"
# Each task file: the load it renders and the source files it joins.
BUILD_FILES = {
    "01_bronze.sql": ("full", ["01_bronze.sql"]),
    "01_bronze_incremental.sql": ("incremental", ["01_bronze.sql"]),
    "02_silver.sql": ("full", ["02_silver.sql", "04_silver_sources.sql"]),
    "02_silver_incremental.sql": ("incremental", ["02_silver.sql", "04_silver_sources.sql"]),
    "03_gold_events.sql": ("full", ["03_gold_events.sql"]),
    "05_gold_storms_reliability.sql": ("full", ["05_gold_storms_reliability.sql"]),
}


def gate_statements(cfg: dict, layer: str) -> list[str]:
    checks = split_sections(render_sql(quality.QUALITY_SQL, cfg, run_started_at=JOB_RUN_STARTED_AT))
    gate = split_sections(render_sql(GATE_SQL, cfg, run_started_at=JOB_RUN_STARTED_AT, layer=layer))
    setup = checks["setup"] if layer == "bronze" else []
    layer_checks = [stmt for name in quality.LAYER_SECTIONS[layer] for stmt in checks[name]]
    return setup + gate["reset"] + layer_checks + gate["check"]


def job_files(cfg: dict) -> dict[str, list[str]]:
    files = {
        name: [stmt for source in sources for stmt in file_statements(SQL_DIR / source, cfg, load)]
        for name, (load, sources) in BUILD_FILES.items()
    }
    for layer in quality.LAYER_SECTIONS:
        files[f"gate_{layer}.sql"] = gate_statements(cfg, layer)
    return files


def variable_overrides(cfg: dict) -> dict[str, str | int]:
    job = cfg["databricks"]["job"]
    return {
        "schedule_cron": job["schedule_cron"],
        "schedule_timezone": job["schedule_timezone"],
        "schedule_pause_status": job["schedule_pause_status"],
        "max_retries": int(job["max_retries"]),
        "min_retry_interval_millis": int(job["min_retry_interval_seconds"]) * 1000,
        "task_timeout_seconds": int(job["task_timeout_seconds"]),
    }


def main() -> int:
    cfg = load_config()
    schema = cfg["databricks"]["schema"]
    job = cfg["databricks"]["job"]
    files = job_files(cfg)
    for name, statements in files.items():
        for stmt in statements:
            if outside := outside_schema(stmt, schema):
                sys.exit(
                    f"Refusing {name}, a statement names {outside[0]} outside {schema}.\n{stmt}"
                )
            if "${" in stmt:
                sys.exit(f"Refusing {name}, a placeholder was left unfilled.\n{stmt}")

    build_dir = PROJECT_ROOT / job["build_dir"]
    # The folder holds only output of this script, so stale files from an older build go first.
    if build_dir.exists():
        shutil.rmtree(build_dir)
    build_dir.mkdir(parents=True)
    for name, statements in files.items():
        header = "-- Rendered from sql/databricks/ by scripts/build_job_sql.py. Do not edit.\n\n"
        (build_dir / name).write_text(
            header + ";\n\n".join(statements) + ";\n", encoding="utf-8", newline="\n"
        )
        print(
            f"  wrote {build_dir.relative_to(PROJECT_ROOT).as_posix()}/{name}  {len(statements)} statements"
        )

    overrides = (
        PROJECT_ROOT / ".databricks" / "bundle" / job["bundle_target"] / "variable-overrides.json"
    )
    overrides.parent.mkdir(parents=True, exist_ok=True)
    overrides.write_text(json.dumps(variable_overrides(cfg), indent=2) + "\n", encoding="utf-8")
    print(f"  wrote {overrides.relative_to(PROJECT_ROOT).as_posix()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
