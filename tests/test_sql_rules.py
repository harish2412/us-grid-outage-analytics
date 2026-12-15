"""Rules the SQL files must keep so DuckDB and Databricks agree."""

from __future__ import annotations

import re

from sql_params import PROJECT_ROOT

QUALITY_SQL = PROJECT_ROOT / "sql" / "databricks" / "90_quality_checks.sql"


def test_every_count_if_has_a_zero_default() -> None:
    # DuckDB returns NULL from COUNT_IF on empty or all-NULL input, where Databricks returns 0 (D-095).
    text = QUALITY_SQL.read_text(encoding="utf-8")
    bare = re.findall(r"(?<!COALESCE\()COUNT_IF\(", text)
    assert not bare, f"{len(bare)} COUNT_IF calls in 90_quality_checks.sql lack COALESCE(..., 0)"
