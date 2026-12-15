"""Rules the SQL files must keep so DuckDB and Databricks agree."""

from __future__ import annotations

import re

import build_job_sql
from run_databricks import outside_schema
from sql_params import PROJECT_ROOT

QUALITY_SQL = PROJECT_ROOT / "sql" / "databricks" / "90_quality_checks.sql"
GATES = ["gate_bronze.sql", "gate_silver.sql", "gate_gold.sql"]


def test_every_count_if_has_a_zero_default() -> None:
    # DuckDB returns NULL from COUNT_IF on empty or all-NULL input, where Databricks returns 0 (D-095).
    text = QUALITY_SQL.read_text(encoding="utf-8")
    bare = re.findall(r"(?<!COALESCE\()COUNT_IF\(", text)
    assert not bare, f"{len(bare)} COUNT_IF calls in 90_quality_checks.sql lack COALESCE(..., 0)"


def test_job_sql_renders_inside_the_schema(cfg: dict) -> None:
    files = build_job_sql.job_files(cfg)
    schema = cfg["databricks"]["schema"]
    assert sorted(files) == sorted([*build_job_sql.BUILD_FILES, *GATES])
    for name, statements in files.items():
        for stmt in statements:
            assert "${" not in stmt, name
            assert not outside_schema(stmt, schema), name
    # Every gate statement that reads or writes results is tied to the job's run time (D-098).
    for name in GATES:
        stamped = [
            stmt
            for stmt in files[name]
            if "gold_quality_results" in stmt and not stmt.startswith(("CREATE", "COMMENT"))
        ]
        assert stamped and all(":run_started_at" in stmt for stmt in stamped), name
        assert "RAISE_ERROR" in files[name][-1], name
