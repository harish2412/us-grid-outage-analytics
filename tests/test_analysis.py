"""The analysis queries and the findings check behind tasks.py check-findings (D-123).

The queries run here on the fixture marts in DuckDB. The real check runs them on Databricks.
"""

from __future__ import annotations

import shutil
from decimal import Decimal
from pathlib import Path

import duckdb
import pytest
from run_analysis import (
    ANALYSIS_DIR,
    FINDINGS,
    FORECAST_FILES,
    FORECAST_RESULTS,
    TABLE_START,
    Result,
    check_prose,
    check_tables,
    question,
    rendered,
    run_queries,
    svi_view,
    write_tables,
)

SVI_CFG = {"min_events_per_quartile": 10, "bootstrap_reps": 200, "bootstrap_seed": 2025}
# Planted forecasts for the fixture events. LightGBM gets every actual right and baseline doubles
# it, with p10 at half and p90 at one and a half times p50.
PLANTED_PREDICTIONS = """
CREATE TABLE workspace.outages_marts.fct_restoration_predictions AS
WITH events AS (
    SELECT
        f.event_id,
        f.storm_type_so_far,
        f.peak_so_far,
        CASE
            WHEN f.peak_so_far < 1000 THEN 'under 1,000'
            WHEN f.peak_so_far < 10000 THEN '1,000 to 9,999'
            ELSE '10,000 or more'
        END AS size_band,
        o.possible_frozen_feed OR o.empty_hours > 0 AS is_suspect,
        o.duration_hours - 2 AS actual_remaining_hours,
        TRUE AS remaining_observed,
        NOT o.t90_reached OR o.restored_at > f.prediction_at AS t90_in_scope,
        o.t90_reached AND o.restored_at > f.prediction_at AS t90_observed,
        CASE WHEN o.t90_reached AND o.restored_at > f.prediction_at
            THEN (epoch(o.restored_at) - epoch(f.prediction_at)) / 3600 END AS actual_hours_to_t90
    FROM workspace.outages_marts.fct_restoration_features AS f
    INNER JOIN workspace.outages_marts.fct_outage_events AS o
        ON f.event_id = o.event_id
    WHERE o.duration_hours > 2
)
SELECT
    e.*,
    m.model,
    e.actual_remaining_hours * m.factor / 2 AS remaining_p10,
    e.actual_remaining_hours * m.factor AS remaining_p50,
    e.actual_remaining_hours * m.factor * 1.5 AS remaining_p90,
    e.actual_remaining_hours * m.factor * 1.5 AS remaining_p90_raw,
    e.actual_remaining_hours * m.factor * 1.5 AS remaining_p90_single_shift,
    e.actual_hours_to_t90 * m.factor / 2 AS t90_p10,
    e.actual_hours_to_t90 * m.factor AS t90_p50,
    e.actual_hours_to_t90 * m.factor * 1.5 AS t90_p90,
    e.actual_hours_to_t90 * m.factor * 1.5 AS t90_p90_raw,
    e.actual_hours_to_t90 * m.factor * 1.5 AS t90_p90_single_shift
FROM events AS e
CROSS JOIN (VALUES ('baseline', 2.0), ('lightgbm', 1.0)) AS m (model, factor)
"""


@pytest.fixture(scope="module")
def results(dbt_marts, tmp_path_factory) -> dict[str, Result]:
    database, _, _ = dbt_marts
    # The forecast writes its predictions outside dbt, so a copy of the marts gets planted ones.
    copy = tmp_path_factory.mktemp("analysis") / "workspace.duckdb"
    shutil.copyfile(database, copy)
    with duckdb.connect(str(copy)) as con:
        con.execute(PLANTED_PREDICTIONS)
        return run_queries(con.cursor())


def rows_of(result: Result) -> list[dict]:
    return [dict(zip(result.columns, row, strict=True)) for row in result.rows]


def test_every_query_runs_on_the_fixture(results) -> None:
    assert set(results) == {question(p) for p in ANALYSIS_DIR.glob("*.sql")}
    assert all(result.rows for result in results.values())


def test_fixture_answers(results) -> None:
    q1 = rows_of(results["q1"])
    top = q1[0]
    assert (top["event_id"], top["customer_hours"]) == ("48201-202407081415", 137447054)
    # The fixture holds no Los Angeles event, so only the top 20 come back.
    assert [r["part"] for r in q1] == ["top"] * 20
    years = [r for r in rows_of(results["q2"]) if r["part"] == "year"]
    assert len(years) == 8
    q4 = rows_of(results["q4"])
    assert q4[-1]["storm_type"] == "All large outages"
    assert sum(r["events"] for r in q4[:-1]) == q4[-1]["events"]
    assert all(r["t90_events"] <= r["events_used"] for r in q4)
    share = [r for r in rows_of(results["q5"]) if r["part"] == "share"]
    assert [(r["year"], r["above_2x_with_med_pct"]) for r in share] == [(2024, Decimal("28.6"))]
    blackout = {
        r["measure"]: r["value"]
        for r in rows_of(results["footnotes"])
        if r["topic"] == "pr_blackout"
    }
    assert blackout == {
        "events": Decimal("6.00"),
        "customer_hours": Decimal("16701432.00"),
        "empty_hours": Decimal("15.00"),
    }


def test_forecast_scores(results) -> None:
    overall = {
        (r["predicts"], r["event_set"], r["model"]): r
        for r in rows_of(results["forecast_metrics"])
        if r["part"] == "overall"
    }
    assert {k[2] for k in overall} == {"baseline", "lightgbm"}
    best = overall[("remaining", "all", "lightgbm")]
    assert best["median_abs_error_hours"] == 0
    assert best["mean_abs_log_error"] == 0
    assert best["p90_coverage_pct"] == best["p10_p90_coverage_pct"] == 100
    doubled = overall[("t90", "clean", "baseline")]
    assert doubled["mean_abs_log_error"] == Decimal("0.693")
    assert doubled["p10_p90_coverage_pct"] == 100
    sizes = [r for r in rows_of(results["forecast_metrics"]) if r["part"] == "size"]
    assert (
        sum(r["events"] for r in sizes if r["predicts"] == "remaining")
        == (overall[("remaining", "clean", "lightgbm")]["events"])
    )


@pytest.mark.parametrize("doc", [FINDINGS, FORECAST_RESULTS])
def test_every_table_marker_has_a_result(doc: Path) -> None:
    names = {question(p) for p in ANALYSIS_DIR.glob("*.sql")} | set(FORECAST_FILES)
    markers = TABLE_START.findall(doc.read_text(encoding="utf-8"))
    assert markers
    assert {m.split(".")[0] for m in markers} <= names


def svi_rows(quartile_factor: dict[int, float], events_per_county: int = 3) -> list[dict]:
    rows = []
    for q, factor in quartile_factor.items():
        for county in range(20):
            for i in range(events_per_county):
                rows.append(
                    {
                        "storm_type": "Ice Storm",
                        "size_band": "1,000 to 9,999",
                        "svi_quartile": q,
                        "fips_code": f"{q}{county:04d}",
                        "duration_hours": (2 + 2 * i) * factor * (1 + 0.1 * (county % 5)),
                    }
                )
    return rows


def test_svi_view_finds_a_planted_gap() -> None:
    rows = svi_rows({1: 1.0, 2: 1.0, 3: 1.0, 4: 2.0})
    # A second stratum with too few events in quartile 2 must be left out.
    rows += [{**r, "storm_type": "Hail"} for r in svi_rows({1: 1.0, 2: 1.0, 3: 1.0, 4: 1.0}, 1)]
    rows = [r for r in rows if not (r["storm_type"] == "Hail" and r["svi_quartile"] == 2)]
    quartiles, strata, contrast = svi_view(rows, "size_band", SVI_CFG)
    assert [q[0] for q in quartiles] == [1, 2, 3, 4]
    assert [s[0] for s in strata] == [("Ice Storm", "1,000 to 9,999")]
    assert contrast["events"] == 240
    assert contrast["ratio"] > Decimal("1.5")
    assert contrast["ratio_low"] > 1
    assert contrast["gap_low"] > 0


def test_svi_view_is_repeatable() -> None:
    rows = svi_rows({1: 1.0, 2: 1.2, 3: 0.9, 4: 1.1})
    assert svi_view(rows, "size_band", SVI_CFG) == svi_view(rows, "size_band", SVI_CFG)


def test_svi_view_stops_without_a_full_stratum() -> None:
    rows = svi_rows({1: 1.0, 2: 1.0, 3: 1.0})
    with pytest.raises(SystemExit):
        svi_view(rows, "size_band", SVI_CFG)


def test_tables_are_written_and_checked() -> None:
    result = Result(["year", "customer_hours"], [(2024, Decimal("137447054"))])
    tables = rendered({"q1": result})
    text = "## Q1. Top\n\n<!-- table q1 -->\n<!-- end table -->\n"
    written = write_tables(text, tables, "findings.md")
    assert "| 2024 | 137,447,054 |" in written
    assert check_tables(written, tables, "findings.md") == []
    changed = written.replace("137,447,054", "137,447,055")
    assert check_tables(changed, tables, "findings.md") == [
        "findings.md table q1 differs from a fresh run"
    ]


def test_prose_check_flags_only_changed_numbers(tmp_path: Path) -> None:
    doc = tmp_path / "findings.md"
    doc.write_text(
        "## Q1. Top\n\n"
        "Beryl cost 137,447,054 customer-hours from 2024-07-08 at 14:15 (D-039, Q4)[^1].\n"
        "`run 2 tasks` and [a link](https://example.com/3) hold no numbers.\n"
        "Beryl lasted 255.30 hours.\n\n"
        "<!-- table q1 -->\n| 999 |\n<!-- end table -->\n\n"
        "## Notes\n\nThe top 20 hold 17.53%.\n",
        encoding="utf-8",
    )
    allowed = {
        "q1": {Decimal("137447054"), Decimal("255.25")},
        "all": {Decimal("137447054"), Decimal("255.25"), Decimal("20"), Decimal("17.53")},
    }
    assert check_prose(doc, allowed) == [
        "findings.md line 5: 255.30 is not in the results of q1",
    ]


def test_prose_check_reads_only_the_named_readme_sections(tmp_path: Path) -> None:
    readme = tmp_path / "README.md"
    readme.write_text(
        "## Setup\n\nInstall uv 0.9 and run 3 commands.\n\n"
        "## Key Findings\n\n2024 lost 9,770.1 hours per 1,000 customers, not 9,999.\n",
        encoding="utf-8",
    )
    allowed = {"all": {Decimal("2024"), Decimal("9770.1"), Decimal("1000")}}
    assert check_prose(readme, allowed, ["Key Findings"]) == [
        "README.md line 7: 9,999 is not in the results of any query",
    ]
