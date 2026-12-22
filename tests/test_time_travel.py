"""The restore demo writes only to its scratch schema, and the version compare renders whole (D-166)."""

from __future__ import annotations

from string import Template

import pytest
import time_travel


@pytest.mark.parametrize(
    "statement",
    [
        "DELETE FROM workspace.outages.gold_outage_events WHERE year = 2025",
        "RESTORE TABLE workspace.outages.gold_outage_events TO VERSION AS OF 3",
        "CREATE OR REPLACE TABLE workspace.outages.gold_outage_events DEEP CLONE workspace.outages_scratch.x",
        "DROP SCHEMA workspace.outages CASCADE",
        "UPDATE workspace.outages_scratch.gold_outage_events SET year = 1",
        "ALTER TABLE workspace.outages_scratch.gold_outage_events SET TBLPROPERTIES ('a' = 'b')",
    ],
)
def test_demo_refuses_other_writes(statement: str) -> None:
    with pytest.raises(SystemExit):
        time_travel.scratch_only(statement)


@pytest.mark.parametrize(
    "statement",
    [
        "CREATE SCHEMA IF NOT EXISTS workspace.outages_scratch COMMENT 'x'",
        "CREATE OR REPLACE TABLE workspace.outages_scratch.gold_outage_events DEEP CLONE workspace.outages.gold_outage_events",
        "DELETE FROM workspace.outages_scratch.gold_outage_events WHERE year = 2025",
        "RESTORE TABLE workspace.outages_scratch.gold_outage_events TO VERSION AS OF 0",
        "DROP SCHEMA IF EXISTS workspace.outages_scratch CASCADE",
        "SELECT COUNT(*) FROM workspace.outages.gold_outage_events",
    ],
)
def test_demo_allows_scratch_writes_and_reads(statement: str) -> None:
    time_travel.scratch_only(statement)


def test_names_default_to_the_pipeline_schema() -> None:
    assert time_travel.full_name("gold_year_totals") == "workspace.outages.gold_year_totals"
    assert (
        time_travel.full_name("outages_marts.fct_outage_events")
        == "workspace.outages_marts.fct_outage_events"
    )


def test_compare_sql_fills_every_placeholder() -> None:
    text = time_travel.COMPARE_SQL.read_text(encoding="utf-8")
    rendered = Template(text).substitute(
        history_table="workspace.outages.gold_year_totals",
        row_key="CONCAT_WS('|', year, county_set)",
        shared_columns="year, county_set",
        before_version=14,
        after_version=16,
        row_filter="TRUE",
    )
    assert "${" not in rendered
    assert "VERSION AS OF 14" in rendered and "VERSION AS OF 16" in rendered
