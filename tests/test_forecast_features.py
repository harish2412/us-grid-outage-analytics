"""No forecast feature reads data from the prediction moment on (D-135).

For every fixture event, each table the features model reads is rebuilt as it stood at that
event's prediction moment, then dbt's compiled SQL for fct_restoration_features runs on the copies.
The event's features must come out exactly as in the full build. The copies drop every reading
stamped at or after the moment, every storm that had not begun and every event that had not
started. They blank the dropout and spike flags, which look ahead, storm end times still to come
and the damage figures NOAA adds later, and the outcome of every event still running, the event
itself included. Three leaky queries run through the same check and must be caught.
"""

from __future__ import annotations

import math
from pathlib import Path

import duckdb
import pytest

MODEL = "fct_restoration_features"
# Stands for a storm end that is still to come at the prediction moment.
FAR_FUTURE = "TIMESTAMP '2999-12-31 00:00:00'"
# Known when an event starts. Every other column of fct_outage_events is an outcome.
KNOWN_AT_START = {
    "event_id",
    "fips_code",
    "state_abbr",
    "year",
    "event_start_date",
    "event_start",
    "county_customers",
    "event_threshold",
    "ranking_eligible",
}
T90_COLUMNS = {"restored_at", "t90_hours", "t90_reached", "t90_search_end"}
STORM_LATER_FIGURES = [
    "damage_property_usd",
    "damage_crops_usd",
    "deaths_direct",
    "deaths_indirect",
    "injuries_direct",
    "injuries_indirect",
]
STATIC_TABLES = [
    "outages.gold_event_thresholds",
    "outages_marts.dim_county",
    "outages_marts.dim_event_type",
]
LEAKY_QUERIES = {
    "the event's own duration": """
        SELECT event_id, duration_hours AS value
        FROM workspace.outages_marts.fct_outage_events
    """,
    "the reading at the prediction moment": """
        SELECT e.event_id, s.customers_out AS value
        FROM workspace.outages_marts.fct_outage_events AS e
        LEFT JOIN workspace.outages.silver_outages AS s
            ON e.fips_code = s.fips_code
           AND s.reading_time = e.event_start + INTERVAL 2 HOUR
    """,
    "the dropout flags inside the window": """
        SELECT e.event_id, COUNT_IF(s.is_dropout) AS value
        FROM workspace.outages_marts.fct_outage_events AS e
        LEFT JOIN workspace.outages.silver_outages AS s
            ON e.fips_code = s.fips_code
           AND s.reading_time >= e.event_start
           AND s.reading_time < e.event_start + INTERVAL 2 HOUR
        GROUP BY e.event_id
    """,
}


def compiled_features(manifest: dict) -> str:
    node = next(n for n in manifest["nodes"].values() if n["name"] == MODEL)
    return node["compiled_code"]


def columns(con: duckdb.DuckDBPyConnection, table: str) -> list[str]:
    return [row[0] for row in con.execute(f"DESCRIBE src.{table}").fetchall()]


def as_of(con: duckdb.DuckDBPyConnection, event_id: str, moment: str) -> None:
    """Rebuild every input of the features model as it stood at the moment, in workspace."""
    at = f"TIMESTAMP '{moment}'"
    for table in STATIC_TABLES:
        con.execute(f"CREATE OR REPLACE TABLE workspace.{table} AS SELECT * FROM src.{table}")
    con.execute(
        f"""
        CREATE OR REPLACE TABLE workspace.outages.silver_outages AS
        SELECT * REPLACE (
            CAST(NULL AS BOOLEAN) AS is_dropout,
            CAST(NULL AS BOOLEAN) AS is_spike,
            CAST(NULL AS BOOLEAN) AS is_plateau
        )
        FROM src.outages.silver_outages
        WHERE reading_time < {at}
        """
    )
    later = ", ".join(f"NULL AS {c}" for c in STORM_LATER_FIGURES)
    con.execute(
        f"""
        CREATE OR REPLACE TABLE workspace.outages.silver_storm_events AS
        SELECT * REPLACE (CASE WHEN end_utc < {at} THEN end_utc ELSE {FAR_FUTURE} END AS end_utc, {later})
        FROM src.outages.silver_storm_events
        WHERE begin_utc < {at}
        """
    )
    still_running = f"event_end > {at} OR event_id = '{event_id}'"
    t90_unknown = f"COALESCE(restored_at, t90_search_end) > {at}"
    picks = []
    for column in columns(con, "outages_marts.fct_outage_events"):
        if column in KNOWN_AT_START:
            picks.append(column)
        elif column in T90_COLUMNS:
            picks.append(
                f"CASE WHEN {still_running} OR {t90_unknown} THEN NULL ELSE {column} END AS {column}"
            )
        else:
            picks.append(f"CASE WHEN {still_running} THEN NULL ELSE {column} END AS {column}")
    con.execute(
        f"""
        CREATE OR REPLACE TABLE workspace.outages_marts.fct_outage_events AS
        SELECT {", ".join(picks)}
        FROM src.outages_marts.fct_outage_events
        WHERE event_start < {at}
        """
    )


def on_source(query: str) -> str:
    return query.replace('"workspace".', '"src".').replace("workspace.", "src.")


def same(a: object, b: object) -> bool:
    if isinstance(a, float) and isinstance(b, float):
        return (math.isnan(a) and math.isnan(b)) or math.isclose(a, b, rel_tol=1e-12)
    return a == b


@pytest.fixture(scope="module")
def checker(dbt_marts):
    database, manifest, _ = dbt_marts
    con = duckdb.connect()
    con.execute(f"ATTACH '{Path(database).as_posix()}' AS src (READ_ONLY)")
    con.execute("ATTACH ':memory:' AS workspace")
    con.execute("CREATE SCHEMA workspace.outages")
    con.execute("CREATE SCHEMA workspace.outages_marts")
    moments = con.execute(
        "SELECT event_id, CAST(prediction_at AS VARCHAR) "
        "FROM src.outages_marts.fct_restoration_features ORDER BY event_id"
    ).fetchall()

    def leaked_events(query: str) -> list[str]:
        """Events whose row differs between the full inputs and the inputs as of their moment."""
        full = con.execute(on_source(query)).fetchall()
        names = [d[0] for d in con.description]
        full_rows = {row[0]: row for row in full}
        leaked = []
        for event_id, moment in moments:
            as_of(con, event_id, moment)
            row = con.execute(f"SELECT * FROM ({query}) WHERE event_id = ?", [event_id]).fetchone()
            assert [d[0] for d in con.description] == names
            if not all(same(a, b) for a, b in zip(row, full_rows[event_id], strict=True)):
                leaked.append(event_id)
        return leaked

    yield compiled_features(manifest), leaked_events, len(moments)
    con.close()


def test_features_read_nothing_after_the_prediction_moment(checker) -> None:
    features, leaked_events, events = checker
    assert events > 0
    assert leaked_events(features) == []


@pytest.mark.parametrize("leak", sorted(LEAKY_QUERIES))
def test_the_check_catches_a_leak(checker, leak: str) -> None:
    _, leaked_events, _ = checker
    assert leaked_events(LEAKY_QUERIES[leak]) != []
