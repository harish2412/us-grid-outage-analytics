"""Build the dbt marts on the fixture database with dbt-duckdb and reconcile them with gold (D-118).

dbt runs from its own environment in dbt/ (D-112), so this calls it through scripts/run_dbt.py the
way tasks.py does. The fixture database is written to a file named workspace.duckdb, which
dbt-duckdb opens as the catalog workspace, the same name the sources use on Databricks.
"""

from __future__ import annotations

import json
import tomllib
from pathlib import Path

import duckdb
import pytest
import run_log
import yaml
from conftest import build_fixture_database, fixture_config
from reconcile_marts import reconcile
from run_dbt import run_dbt
from run_log import RunLog
from sql_params import PROJECT_ROOT, load_config

# Rows per mart on the fixture.
MART_ROWS = {
    "dim_county": 32,
    "dim_state": 53,
    # 2022 to 2025. No fixture event ends in 2026, so the spine stops at 2025.
    "dim_date": 1461,
    "dim_event_type": 3,
    "dim_utility": 35,
    "fct_outage_events": 52,
    "fct_event_storm": 52,
    "fct_county_year": 52,
    "fct_state_year": 18,
    "fct_year_totals": 8,
    "fct_utility_reliability": 35,
}


def locked_version(lock: Path, package: str) -> str:
    packages = tomllib.loads(lock.read_text(encoding="utf-8"))["package"]
    return next(p["version"] for p in packages if p["name"] == package)


def test_dbt_vars_match_config() -> None:
    project = yaml.safe_load((PROJECT_ROOT / "dbt" / "dbt_project.yml").read_text(encoding="utf-8"))
    eaglei = load_config()["eaglei"]
    assert project["vars"] == {
        "ranking_min_customers": eaglei["cleaning"]["ranking_min_customers"],
        "flat_reading_flag_hours": eaglei["events"]["flat_reading_flag_hours"],
    }


def test_both_environments_lock_the_same_duckdb() -> None:
    # The two environments open the same database files, so they need the same storage version.
    main = locked_version(PROJECT_ROOT / "uv.lock", "duckdb")
    dbt = locked_version(PROJECT_ROOT / "dbt" / "uv.lock", "duckdb")
    assert main == dbt


@pytest.fixture(scope="module")
def dbt_marts(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, dict, RunLog]:
    tmp = tmp_path_factory.mktemp("dbt")
    database = tmp / "workspace.duckdb"
    build_fixture_database(fixture_config(tmp), database).close()
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(run_log, "LOG_DIR", tmp / "logs")
        log = RunLog("test_dbt")
    code = run_dbt("build", "duckdb", log, database, profiles_dir=tmp, artifacts_dir=tmp / "target")
    assert code == 0, "dbt build failed on the fixture, see the log above"
    manifest = json.loads((tmp / "target" / "manifest.json").read_text(encoding="utf-8"))
    return database, manifest, log


def test_dbt_build_passes_every_test(dbt_marts) -> None:
    database, manifest, _ = dbt_marts
    results = json.loads((database.parent / "target" / "run_results.json").read_text())
    statuses = {r["unique_id"]: r["status"] for r in results["results"]}
    tests = [node for node in manifest["nodes"].values() if node["resource_type"] == "test"]
    assert len(tests) > 0
    assert {statuses[node["unique_id"]] for node in tests} == {"pass"}


def test_mart_rows(dbt_marts) -> None:
    database, _, _ = dbt_marts
    with duckdb.connect(str(database), read_only=True) as con:
        rows = {
            name: con.execute(f"SELECT COUNT(*) FROM workspace.outages_marts.{name}").fetchone()[0]
            for name in MART_ROWS
        }
    assert rows == MART_ROWS


def test_marts_reconcile_with_gold(dbt_marts) -> None:
    database, manifest, log = dbt_marts
    with duckdb.connect(str(database), read_only=True) as con:
        assert reconcile(con.cursor(), manifest, log)
