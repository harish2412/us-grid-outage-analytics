"""The analysis queries and the findings check behind tasks.py check-findings (D-123).

The queries run here on the fixture marts in DuckDB. The real check runs them on Databricks.
"""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

import duckdb
import pytest
from run_analysis import (
    ANALYSIS_DIR,
    FINDINGS,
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


@pytest.fixture(scope="module")
def results(dbt_marts) -> dict[str, Result]:
    database, _, _ = dbt_marts
    with duckdb.connect(str(database), read_only=True) as con:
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


def test_every_findings_table_has_a_query() -> None:
    names = {question(p) for p in ANALYSIS_DIR.glob("*.sql")}
    markers = TABLE_START.findall(FINDINGS.read_text(encoding="utf-8"))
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
    written = write_tables(text, tables)
    assert "| 2024 | 137,447,054 |" in written
    assert check_tables(written, tables) == []
    changed = written.replace("137,447,054", "137,447,055")
    assert check_tables(changed, tables) == ["findings.md table q1 differs from a fresh run"]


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
