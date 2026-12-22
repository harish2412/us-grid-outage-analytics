"""Run dbt from its own uv environment in dbt/ (D-112), on Databricks or on a DuckDB file.

dbt reads its connection from environment variables, as dbt/profiles.yml.example shows. For
Databricks this script fills them from .env with the same three values scripts/run_databricks.py
uses, and never prints them. The first run copies profiles.yml.example to profiles.yml.

Usage:
    uv run python scripts/run_dbt.py build
    uv run python scripts/run_dbt.py docs
    uv run python scripts/run_dbt.py parse
    uv run python scripts/run_dbt.py build --target duckdb --duckdb-path <dir>/workspace.duckdb
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

from run_databricks import connection_values
from run_log import RunLog
from sql_params import PROJECT_ROOT

DBT_DIR = PROJECT_ROOT / "dbt"
COMMANDS = {
    "build": ["build"],
    # Parse writes manifest.json from the yml files without reading or building any table.
    "parse": ["parse"],
    # The static page holds the manifest and catalog, so it opens from disk without a server.
    "docs": ["docs", "generate", "--static"],
}


def dbt_env(target: str, duckdb_path: Path | None) -> dict[str, str]:
    env = {**os.environ, "PYTHONIOENCODING": "utf-8", "DO_NOT_TRACK": "1"}
    # The main environment's VIRTUAL_ENV would make uv warn that it ignores it for dbt/.
    env.pop("VIRTUAL_ENV", None)
    if target == "databricks":
        host, http_path, token = connection_values()
        env["DATABRICKS_SERVER_HOSTNAME"] = host
        env["DATABRICKS_HTTP_PATH"] = http_path
        env["DATABRICKS_TOKEN"] = token
    else:
        # dbt-duckdb names the catalog after the file, so workspace.duckdb gives workspace,
        # the catalog the sources name on Databricks.
        if duckdb_path is None or duckdb_path.name != "workspace.duckdb":
            sys.exit("The duckdb target needs --duckdb-path to a file named workspace.duckdb")
        env["DBT_DUCKDB_PATH"] = str(duckdb_path.resolve())
    return env


def dbt_command(
    command: str, target: str, profiles_dir: Path, artifacts_dir: Path | None
) -> list[str]:
    args = ["uv", "run", "--directory", str(DBT_DIR), "--locked", "dbt", *COMMANDS[command]]
    args += ["--target", target, "--profiles-dir", str(profiles_dir), "--no-use-colors"]
    if artifacts_dir is not None:
        args += ["--target-path", str(artifacts_dir), "--log-path", str(artifacts_dir / "logs")]
    return args


def run_dbt(
    command: str,
    target: str,
    log: RunLog,
    duckdb_path: Path | None = None,
    profiles_dir: Path = DBT_DIR,
    artifacts_dir: Path | None = None,
) -> int:
    profile = profiles_dir / "profiles.yml"
    if not profile.exists():
        shutil.copyfile(DBT_DIR / "profiles.yml.example", profile)
        log.info(f"Copied profiles.yml.example to {profile}")
    env = dbt_env(target, duckdb_path)
    with log.step(f"dbt {command} on {target}") as step:
        with subprocess.Popen(
            dbt_command(command, target, profiles_dir, artifacts_dir),
            cwd=PROJECT_ROOT,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
        ) as process:
            for line in process.stdout:
                log.info(line.rstrip("\n"))
        if process.returncode:
            step.status = "failed"
    return process.returncode


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("command", choices=COMMANDS)
    parser.add_argument("--target", choices=["databricks", "duckdb"], default="databricks")
    parser.add_argument("--duckdb-path", type=Path, help="duckdb target: the workspace.duckdb file")
    args = parser.parse_args()
    log = RunLog("run_dbt")
    try:
        return run_dbt(args.command, args.target, log, args.duckdb_path)
    finally:
        log.summary()


if __name__ == "__main__":
    sys.exit(main())
