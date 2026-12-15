"""Shared fixtures. The fixture database runs the real SQL files on the samples in tests/fixtures/."""

from __future__ import annotations

import copy
import gzip
import json
import shutil
from pathlib import Path

import duckdb
import pytest
import quality
import run_log
from run_dbt import run_dbt
from run_log import RunLog
from sql_params import PROJECT_ROOT, load_config
from test_gold_events_duckdb import run_gold
from test_gold_storms_reliability_duckdb import run_gold_storms
from test_silver_duckdb import (
    YEAR_COLUMNS,
    connect,
    load_reference_bronze,
    load_source_bronze,
    load_year_bronze,
    run_silver,
    sql_path,
)
from test_sources_duckdb import run_sources

FIXTURES = PROJECT_ROOT / "tests" / "fixtures"
RUN_STARTED_AT = "2026-01-01 00:00:00"
# Rows per table on the fixtures. The quality gates must match them exactly.
FIXTURE_ROWS = {
    "bronze": {
        "bronze_eaglei_2022": 306,
        "bronze_eaglei_2023": 190,
        "bronze_eaglei_2024": 5742,
        "bronze_eaglei_2025": 3578,
        "bronze_mcc": 24,
        "bronze_state_regions": 53,
        "bronze_noaa_storm_events": 9,
        "bronze_nws_zone_counties": 44,
        "bronze_eia861_reliability": 35,
        "bronze_eia861_sales": 69,
        "bronze_oe417_2022": 1,
        "bronze_oe417_2023": 1,
        "bronze_oe417_2024": 7,
        "bronze_oe417_2025": 2,
        "bronze_pr_municipio_regions": 78,
        "bronze_oe417_event_types": 28,
        "bronze_oe417_utility_states": 13,
        "bronze_ct_planning_regions": 19,
        "bronze_county_svi": 3144,
    },
    "silver": {
        "silver_outages": 9282,
        "silver_empty_slots": 534,
        "dim_county_customers": 33,
        "silver_storm_events": 10,
        "silver_storm_events_excluded": 1,
        "silver_utility_reliability": 35,
        "silver_oe417": 14,
    },
    "gold": {
        # Every slot from the first sample reading to the last, most of them feed gaps.
        "gold_collection_runs": 84672,
        "gold_event_thresholds": 33,
        "gold_outage_events": 52,
        "gold_event_storm_match": 52,
        "gold_event_restoration": 52,
        "gold_county_reliability": 52,
        "gold_state_reliability": 18,
        "gold_year_totals": 8,
        "gold_utility_reliability": 35,
        "gold_oe417_check": 5,
    },
}


def isolated_config(tmp_path: Path) -> dict:
    """The pipeline config with DuckDB's spill folder moved out of data/raw."""
    cfg = copy.deepcopy(load_config())
    cfg["duckdb"]["temp_directory"] = str(tmp_path / "duckdb_tmp")
    return cfg


@pytest.fixture
def cfg(tmp_path: Path) -> dict:
    return isolated_config(tmp_path)


def stage_sources(staged: Path) -> None:
    """Put the NOAA, EIA-861 and OE-417 samples in the format the bronze loaders read.

    The samples are committed as plain CSV so they can be read in a diff. The real NOAA files are
    gzipped and the EIA-861 and OE-417 workbooks are read from text-only Parquet copies.
    """
    for path in (FIXTURES / "noaa_storms").glob("*/*.csv"):
        target = staged / "noaa_storms" / path.parent.name / (path.name + ".gz")
        target.parent.mkdir(parents=True, exist_ok=True)
        with path.open("rb") as source, gzip.open(target, "wb") as gz:
            shutil.copyfileobj(source, gz)
    con = duckdb.connect()
    for source in ("eia861", "oe417"):
        for path in (FIXTURES / source).glob("*/*.csv"):
            target = (
                staged / f"{source}_parquet" / path.parent.name / path.with_suffix(".parquet").name
            )
            target.parent.mkdir(parents=True, exist_ok=True)
            con.execute(
                f"""
                COPY (SELECT * FROM read_csv({sql_path(path)}, header = true, all_varchar = true))
                TO {sql_path(target)} (FORMAT parquet)
                """
            )
    con.close()


def fixture_config(tmp_path: Path) -> dict:
    cfg = isolated_config(tmp_path)
    staged = tmp_path / "staged"
    stage_sources(staged)
    cfg["eaglei"]["raw_dir"] = str(FIXTURES / "eaglei")
    cfg["sources"]["noaa_storms"]["raw_dir"] = str(staged / "noaa_storms")
    cfg["sources"]["nws_zones"]["raw_dir"] = str(FIXTURES / "nws_zones")
    cfg["databricks"]["eia861_parquet_dir"] = str(staged / "eia861_parquet")
    cfg["databricks"]["oe417_parquet_dir"] = str(staged / "oe417_parquet")
    cfg["quality"]["row_count_tolerance"] = 0
    cfg["quality"]["expected_rows"] = FIXTURE_ROWS
    return cfg


def build_fixture_database(cfg: dict, database: Path | None = None) -> duckdb.DuckDBPyConnection:
    """Build every layer in the order scripts/run_databricks.py does, with the gates in between.

    The database lives in memory unless a file is given, which another process like dbt can open.
    """
    con = connect(cfg, database)
    checks = quality.sections(cfg, RUN_STARTED_AT)
    raw = PROJECT_ROOT / cfg["eaglei"]["raw_dir"]
    load_reference_bronze(con, raw / "metadata" / "MCC.csv")
    load_source_bronze(con, cfg)
    for year in YEAR_COLUMNS:
        path = raw / str(year) / cfg["eaglei"]["outage_file_pattern"].format(year=year)
        load_year_bronze(con, year, path, "")
    for stmt in checks["setup"] + checks["bronze"]:
        con.execute(stmt)
    run_silver(con, cfg, verbose=False)
    run_sources(con, cfg, verbose=False)
    for stmt in checks["silver"]:
        con.execute(stmt)
    run_gold(con, cfg)
    run_gold_storms(con, cfg)
    for stmt in checks["gold"] + checks["footnotes"]:
        con.execute(stmt)
    return con


@pytest.fixture(scope="session")
def fixture_db(tmp_path_factory: pytest.TempPathFactory) -> duckdb.DuckDBPyConnection:
    cfg = fixture_config(tmp_path_factory.mktemp("fixture_db"))
    con = build_fixture_database(cfg)
    yield con
    con.close()


@pytest.fixture(scope="session")
def dbt_marts(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, dict, RunLog]:
    """The fixture database written to a file, with the dbt marts built on it (D-118).

    dbt-duckdb opens a file named workspace.duckdb as the catalog workspace, the same name the
    sources and the analysis queries use on Databricks.
    """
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
