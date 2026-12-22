"""Run the project's tasks the same way on Windows, macOS and Linux (D-087).

Usage:
    uv run python tasks.py <target> [<target> ...]

Targets run in the order given and the run stops at the first failure.
    setup     check the locked environments, the main one and dbt's (D-112), and that .env
              exists
    download  download every raw source into data/raw/ and skip files already there
    profile   refresh the data profiles in docs/
    test      run the ruff lint and format checks, sqlfluff and the fast pytest suite, as CI
              does. With --real, also make the Parquet copies and run the slow tests that
              rebuild the DuckDB test database
    quality   run the quality gates on the DuckDB test database
    pipeline  run the pipeline on Databricks with its quality gates and compare step. With
              --incremental, load only the newest year into bronze and silver (D-107)
    job-deploy
              render the job SQL from config, then validate and deploy the Databricks jobs in
              databricks.yml (D-097)
    job-run   trigger one run of the deployed full job, show each task, then run the compare
              step. With --incremental, run the incremental job instead
    export    write the Power BI exports to data/gold_exports/ and their manifest (D-142)
    dbt-build build and test the dbt marts on Databricks, then reconcile them with gold (D-117)
    dbt-docs  write the dbt docs site to dbt/target/static_index.html and the data dictionary in
              docs/data_dictionary.md
    forecast  train the restoration forecast, score the test year and write the predictions
              mart and docs/forecast/ (D-133 to D-139)
    catalog   write the dbt descriptions and meta tags of the gold tables and marts to Unity
              Catalog, then check the catalog against them (D-168)
    check-findings
              rerun the analysis queries on the marts and fail if a table or number in
              docs/findings.md, docs/case_study.md, the forecast docs or the README findings has
              changed (D-123, D-138)
    check-pbi run the ten Power BI measure checks on the model open in Power BI Desktop and
              compare each with its CSV (D-164). It needs Windows and an open Desktop, so CI
              does not run it
    all       setup, download, test, pipeline, dbt-build, forecast, catalog, export and
              check-findings
    clean     delete git-ignored caches. With --raw, also delete data/raw/, which holds every
              download, the Parquet copies and the DuckDB test database
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent
SCRIPTS = PROJECT_ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))

from run_log import RunLog
from sql_params import load_config

TARGETS = [
    "setup",
    "download",
    "profile",
    "test",
    "quality",
    "pipeline",
    "job-deploy",
    "job-run",
    "export",
    "dbt-build",
    "dbt-docs",
    "forecast",
    "catalog",
    "check-findings",
    "check-pbi",
    "all",
    "clean",
]
ALL = [
    "setup",
    "download",
    "test",
    "pipeline",
    "dbt-build",
    "forecast",
    "catalog",
    "export",
    "check-findings",
]
SOURCES = ["eaglei", "noaa_storms", "nws_zones", "eia861", "oe417"]
MB = 1_000_000


def script(name: str, *args: str) -> list[str]:
    return [sys.executable, str(SCRIPTS / name), *args]


def module(name: str, *args: str) -> list[str]:
    return [sys.executable, "-m", name, *args]


# The Parquet copies feed the source profile and the real tests, as well as Databricks.
CONVERT = script("run_databricks.py", "--steps", "convert")
# The same checks as .github/workflows/ci.yml.
LINT = [
    module("ruff", "check", "."),
    module("ruff", "format", "--check", "."),
    module("sqlfluff", "lint", "sql/databricks", "sql/analysis"),
]


def bundle(action: str) -> list[str]:
    job = load_config()["databricks"]["job"]
    target = ["-t", job["bundle_target"], "--profile", job["cli_profile"]]
    if action == "validate":
        return ["databricks", "bundle", "validate", "--strict", *target]
    return ["databricks", "bundle", action, *target]


def commands(target: str, real: bool, incremental: bool) -> list[list[str]]:
    if target == "setup":
        return [["uv", "sync", "--locked"], ["uv", "sync", "--locked", "--directory", "dbt"]]
    if target == "download":
        return [script(f"download_{source}.py") for source in SOURCES]
    if target == "profile":
        return [script("profile_eaglei.py"), CONVERT, script("profile_sources.py")]
    if target == "test" and real:
        return [CONVERT, *LINT, module("pytest")]
    if target == "test":
        return [*LINT, module("pytest", "-m", "not slow")]
    if target == "quality":
        return [script("quality.py")]
    if target == "dbt-build":
        return [script("run_dbt.py", "build"), script("reconcile_marts.py")]
    if target == "dbt-docs":
        return [script("run_dbt.py", "docs"), script("data_dictionary.py")]
    if target == "export":
        return [script("export_gold.py")]
    if target == "forecast":
        return [script("forecast_restoration.py", "--final")]
    if target == "catalog":
        return [script("run_dbt.py", "parse"), script("catalog_docs.py")]
    if target == "check-findings":
        return [script("run_analysis.py")]
    if target == "check-pbi":
        runner = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File"]
        return [
            [*runner, "powerbi/tools/run_checks.ps1"],
            [sys.executable, "powerbi/tools/compare_checks.py"],
        ]
    if target == "job-deploy":
        return [script("build_job_sql.py"), bundle("validate"), bundle("deploy")]
    load = ["--incremental"] if incremental else []
    if target == "job-run":
        return [script("run_job.py", *load), script("run_databricks.py", "--steps", "compare")]
    return [script("run_databricks.py", *(["--load", "incremental"] if incremental else []))]


def command_name(command: list[str]) -> str:
    if command[0] == sys.executable and command[1] == "-m":
        return " ".join(command[2:])
    if command[0] == sys.executable:
        return " ".join([Path(command[1]).name, *command[2:]])
    return " ".join(command)


def run(command: list[str], log: RunLog) -> None:
    name = command_name(command)
    env = {**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUNBUFFERED": "1"}
    with log.step(name):
        with subprocess.Popen(
            command,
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
            log.info(f"{name} failed with exit code {process.returncode}, so the run stops here.")
            sys.exit(process.returncode)


def check_env(log: RunLog) -> None:
    if (PROJECT_ROOT / ".env").exists():
        log.info(".env found. The pipeline target reads the Databricks connection from it.")
    else:
        log.info(
            ".env is missing. Copy .env.example to .env and fill in the Databricks connection "
            "before the pipeline target."
        )


def build_outputs(raw: bool) -> list[Path]:
    names = [
        ".pytest_cache",
        ".ruff_cache",
        "dbt/target",
        "dbt/dbt_packages",
        "dbt/logs",
        "__pycache__",
        "scripts/__pycache__",
        "tests/__pycache__",
    ]
    paths = [PROJECT_ROOT / name for name in names]
    # The Parquet copies and the DuckDB test database take minutes to rebuild, so they go
    # only with --raw, together with the downloads.
    if raw:
        cfg = load_config()
        raw_dir = PROJECT_ROOT / "data" / "raw"
        rebuilt = [
            PROJECT_ROOT / cfg["duckdb"]["temp_directory"],
            PROJECT_ROOT / cfg["databricks"]["parquet_dir"],
            PROJECT_ROOT / cfg["databricks"]["eia861_parquet_dir"],
            PROJECT_ROOT / cfg["databricks"]["oe417_parquet_dir"],
        ]
        paths += [path for path in rebuilt if not path.is_relative_to(raw_dir)] + [raw_dir]
    return [path for path in paths if path.exists()]


def is_ignored(path: Path) -> bool:
    found = subprocess.run(
        ["git", "check-ignore", "-q", str(path)],
        cwd=PROJECT_ROOT,
        capture_output=True,
        check=False,
    )
    return found.returncode == 0


def size_mb(path: Path) -> float:
    files = [path] if path.is_file() else [p for p in path.rglob("*") if p.is_file()]
    return sum(p.stat().st_size for p in files) / MB


def clean(raw: bool, dry_run: bool, log: RunLog) -> None:
    with log.step("clean") as step:
        removed = 0
        total = 0.0
        for path in build_outputs(raw):
            name = path.relative_to(PROJECT_ROOT).as_posix()
            # Git is the last word on what is a build output. Anything it tracks or would
            # track stays, even if it is in the list above.
            if not is_ignored(path):
                log.info(f"  {'kept':<12} {name}, git does not ignore it")
                continue
            mb = size_mb(path)
            if dry_run:
                pass
            elif path.is_dir():
                shutil.rmtree(path)
            else:
                path.unlink()
            log.info(f"  {'would delete' if dry_run else 'deleted':<12} {name}  {mb:,.1f} MB")
            removed += 1
            total += mb
        verb = "Would free" if dry_run else "Freed"
        log.info(f"{verb} {total:,.1f} MB in {removed} paths. logs/ and .venv/ are never deleted.")
        step.rows = removed


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__.splitlines()[0],
        epilog="\n".join(__doc__.splitlines()[5:]),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("targets", nargs="+", choices=TARGETS, metavar="target")
    parser.add_argument(
        "--real", action="store_true", help="test: also run the slow tests on the full data"
    )
    parser.add_argument(
        "--raw",
        action="store_true",
        help="clean: also delete data/raw/, the Parquet copies and the DuckDB test database",
    )
    parser.add_argument(
        "--dry-run", action="store_true", help="clean: list what would go and delete nothing"
    )
    parser.add_argument(
        "--incremental",
        action="store_true",
        help="pipeline and job-run: load only the newest year into bronze and silver",
    )
    # Flags may sit between targets, like: test --real quality
    args = parser.parse_intermixed_args()
    targets = [t for target in args.targets for t in (ALL if target == "all" else [target])]
    if (args.raw or args.dry_run) and "clean" not in targets:
        parser.error("--raw and --dry-run only apply to the clean target")
    if args.real and "test" not in targets:
        parser.error("--real only applies to the test target")
    if args.incremental and not {"pipeline", "job-run"} & set(targets):
        parser.error("--incremental only applies to the pipeline and job-run targets")
    if "check-pbi" in targets and sys.platform != "win32":
        parser.error(
            "check-pbi queries the model open in Power BI Desktop, which runs only on Windows. "
            "Run it on Windows with powerbi/us_grid_outages.pbip open."
        )

    log = RunLog("tasks")
    try:
        for target in targets:
            log.info(f"== {target} ==")
            if target == "clean":
                clean(args.raw, args.dry_run, log)
            else:
                for command in commands(target, args.real, args.incremental):
                    run(command, log)
                if target == "setup":
                    check_env(log)
    finally:
        log.summary()
    return 0


if __name__ == "__main__":
    sys.exit(main())
