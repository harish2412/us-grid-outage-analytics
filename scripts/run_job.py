"""Trigger a Databricks job of databricks.yml, wait for it and show each task (D-097).

The jobs must be deployed first with: uv run python tasks.py job-deploy
The CLI profile in config databricks.job.cli_profile signs in to start the job. No token is
printed.

--incremental runs the incremental job, which loads only the newest year into bronze and silver
(D-107). The earlier years are then hashed before and after the run as scripts/run_databricks.py
does, through the SQL warehouse with the connection values in .env.

Usage:
    uv run python scripts/run_job.py
    uv run python scripts/run_job.py --incremental
    uv run python scripts/run_job.py --run-id <id>    show a run that already happened
"""

from __future__ import annotations

import argparse
import contextlib
import json
import subprocess
import sys
from datetime import UTC, datetime, timedelta

from databricks import sql
from databricks.sdk import WorkspaceClient
from databricks.sdk.errors import OperationFailed
from run_databricks import connection_values, earlier_parts, prove_earlier_years
from run_log import RunLog, format_table
from sql_params import PROJECT_ROOT, load_config

JOB_KEYS = {False: "outage_pipeline", True: "outage_pipeline_incremental"}
TASK_HEADERS = ["task", "result", "attempt", "started UTC", "seconds", "message"]


def deployed_job_id(job: dict, key: str) -> int:
    summary = subprocess.run(
        [
            "databricks",
            "bundle",
            "summary",
            "-o",
            "json",
            "-t",
            job["bundle_target"],
            "--profile",
            job["cli_profile"],
        ],
        cwd=PROJECT_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    if summary.returncode:
        sys.exit(f"databricks bundle summary failed.\n{summary.stderr}")
    found = json.loads(summary.stdout)["resources"]["jobs"][key].get("id")
    if not found:
        sys.exit("The job is not deployed yet. Run: uv run python tasks.py job-deploy")
    return int(found)


def clock(epoch_ms: int) -> str:
    return datetime.fromtimestamp(epoch_ms / 1000, UTC).strftime("%H:%M:%S")


def task_rows(run) -> list[tuple]:
    rows = []
    for task in sorted(run.tasks, key=lambda t: t.start_time or 0):
        state = task.state
        result = state.result_state.value if state.result_state else state.life_cycle_state.value
        seconds = (
            round((task.end_time - task.start_time) / 1000, 1)
            if task.end_time and task.start_time
            else None
        )
        started = clock(task.start_time) if task.start_time else ""
        message = (state.state_message or "")[:70]
        rows.append((task.task_key, result, task.attempt_number, started, seconds, message))
    return rows


def run_job(workspace: WorkspaceClient, job: dict, args: argparse.Namespace, log: RunLog) -> bool:
    with log.step("job run") as step:
        run_id = args.run_id
        if run_id is None:
            job_id = deployed_job_id(job, JOB_KEYS[args.incremental])
            waiter = workspace.jobs.run_now(job_id=job_id)
            run_id = waiter.run_id
            log.info(f"Started run {run_id} of job {job_id}. Waiting for it to finish.")
            # A failed run raises here. Its tasks are still shown below.
            with contextlib.suppress(OperationFailed):
                waiter.result(timeout=timedelta(seconds=int(job["task_timeout_seconds"]) * 2))
        run = workspace.jobs.get_run(run_id)
        log.info(f"Run page {run.run_page_url}")
        rows = task_rows(run)
        log.info(format_table(TASK_HEADERS, rows))
        result = run.state.result_state.value if run.state.result_state else "RUNNING"
        total = (run.end_time - run.start_time) / 1000 if run.end_time else None
        log.info(f"Run {run_id} finished with {result}" + (f" in {total:.0f}s" if total else ""))
        step.rows = len(rows)
        if result != "SUCCESS":
            step.status = "failed"
            return False
    return True


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--run-id", type=int, help="show this run instead of starting one")
    parser.add_argument(
        "--incremental", action="store_true", help="run the incremental job and prove the result"
    )
    args = parser.parse_args()
    if args.incremental and args.run_id:
        parser.error("--incremental starts a run, so it cannot show an old one")
    cfg = load_config()
    job = cfg["databricks"]["job"]
    workspace = WorkspaceClient(profile=job["cli_profile"])

    log = RunLog("run_job")
    try:
        if not args.incremental:
            return 0 if run_job(workspace, job, args, log) else 1
        host, http_path, token = connection_values()
        with (
            sql.connect(server_hostname=host, http_path=http_path, access_token=token) as conn,
            conn.cursor() as cursor,
        ):
            before = earlier_parts(cursor, cfg)
            if not run_job(workspace, job, args, log):
                return 1
            with log.step("prove earlier years"):
                if not prove_earlier_years(before, earlier_parts(cursor, cfg), log):
                    return 1
    finally:
        log.summary()
    return 0


if __name__ == "__main__":
    sys.exit(main())
