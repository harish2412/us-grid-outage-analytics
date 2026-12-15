"""Run the analysis queries in sql/analysis/ on the dbt marts, then check or refresh the findings.

Every number in docs/findings.md, docs/case_study.md and the findings part of README.md comes from
these queries (D-123). The forecast docs also draw on the two CSVs the forecast writes to
docs/forecast/ (D-138). The default run checks two things and exits with 1 if either fails.
  1. Each result table between a pair of table markers in findings.md and forecast_results.md
     matches a fresh run.
  2. Each number in the prose of a question's section is in that question's results, the
     footnote numbers, data/reference/public_reports.csv or a few fixed values from config.
     Outside a question's section, any of those numbers is allowed.
--write rewrites the tables between the markers and draws the charts in docs/images/ instead.
Prose is never rewritten, so a changed number has to be fixed by hand.

Usage:
    uv run python scripts/run_analysis.py
    uv run python scripts/run_analysis.py --write
    uv run python scripts/run_analysis.py --duckdb-path <dir>/workspace.duckdb --show
"""

from __future__ import annotations

import argparse
import csv
import re
import sys
from collections import defaultdict
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import NamedTuple

import duckdb
import numpy as np
from databricks import sql
from run_databricks import connection_values
from run_log import RunLog
from sql_params import PROJECT_ROOT, load_config

ANALYSIS_DIR = PROJECT_ROOT / "sql" / "analysis"
FINDINGS = PROJECT_ROOT / "docs" / "findings.md"
CASE_STUDY = PROJECT_ROOT / "docs" / "case_study.md"
README = PROJECT_ROOT / "README.md"
FORECAST_RESULTS = PROJECT_ROOT / "docs" / "forecast_results.md"
MODEL_CARD = PROJECT_ROOT / "docs" / "model_card_restoration.md"
TABLE_DOCS = [FINDINGS, FORECAST_RESULTS]
# Written by scripts/forecast_restoration.py --final, which runs the models outside SQL.
FORECAST_FILES = {
    "importance": PROJECT_ROOT / "docs" / "forecast" / "permutation_importance.csv",
    "training": PROJECT_ROOT / "docs" / "forecast" / "training_summary.csv",
    "groups": PROJECT_ROOT / "docs" / "forecast" / "group_shifts.csv",
}
PUBLIC_REPORTS = PROJECT_ROOT / "data" / "reference" / "public_reports.csv"
# Only these README sections report findings. The rest describe how the project runs.
README_SECTIONS = ["Key Findings", "Known Limitations"]
# Columns that split a result into tables, the first one present, which then stays out of them.
SPLIT_COLUMNS = ("part", "level", "predicts")
HIDDEN_COLUMNS = {"part", "level", "row_order"}
HEADER_WORDS = {
    "saidi": "SAIDI",
    "saifi": "SAIFI",
    "med": "MED",
    "oe417": "OE-417",
    "svi": "SVI",
    "pct": "%",
    "t90": "T90",
}
TABLE_START = re.compile(r"<!-- table (\S+) -->")
TABLE_END = "<!-- end table -->"
NUMBER = re.compile(
    r"(?<![\w.,/-])\d{1,3}(?:,\d{3})+(?:\.\d+)?(?![\w-])|(?<![\w.,/-])\d+(?:\.\d+)?(?![\w-])"
)
# Text that holds digits but no published number, like inline code, links, dates, times, decision and
# question labels and footnote marks.
NOT_NUMBERS = re.compile(
    r"`[^`]*`|\]\([^)]*\)|https?://\S+|\d{4}-\d{2}-\d{2}|\d{1,2}:\d{2}|D-\d+|Q\d|\[\^\d+\]"
)


class Result(NamedTuple):
    columns: list[str]
    rows: list[tuple]


def question(path: Path) -> str:
    """q1 for q1_top_events.sql. Files outside the six questions keep their whole name."""
    match = re.match(r"q\d+", path.stem)
    return match.group(0) if match else path.stem


def run_queries(cursor) -> dict[str, Result]:
    results = {}
    for path in sorted(ANALYSIS_DIR.glob("*.sql")):
        cursor.execute(path.read_text(encoding="utf-8"))
        columns = [d[0] for d in cursor.description]
        results[question(path)] = Result(columns, [tuple(row) for row in cursor.fetchall()])
    return results


def csv_value(text: str) -> object:
    if re.fullmatch(r"-?\d+", text):
        return int(text)
    if re.fullmatch(r"-?\d+\.\d+", text):
        return Decimal(text)
    return text


def read_forecast_files() -> dict[str, Result]:
    results = {}
    for name, path in FORECAST_FILES.items():
        with path.open(encoding="utf-8", newline="") as fh:
            rows = list(csv.reader(fh))
        results[name] = Result(rows[0], [tuple(csv_value(v) for v in row) for row in rows[1:]])
    return results


def as_decimal(value: float, places: int) -> Decimal:
    return Decimal(str(round(float(value), places))).quantize(Decimal(1).scaleb(-places))


def weighted_median(values: np.ndarray, weights: np.ndarray) -> float:
    """Median of values sorted ascending, each counted weight times."""
    cumulative = np.cumsum(weights)
    return float(values[np.searchsorted(cumulative, cumulative[-1] / 2)])


def svi_view(rows: list[dict], band: str, cfg: dict) -> tuple[list[tuple], list[tuple], dict]:
    """Q6 for one way of banding outage size (D-127).

    Each event is compared with the median duration of its stratum, the events of the same
    storm type and band. A stratum counts only when every quartile has enough events in it.
    Counties are resampled within each quartile, because outages in one county are not
    independent.
    """
    min_events = int(cfg["min_events_per_quartile"])
    strata = defaultdict(list)
    for row in rows:
        strata[(row["storm_type"], row[band])].append(row)
    kept = []
    stratum_rows = []
    for key, events in strata.items():
        per_quartile = [sum(1 for e in events if e["svi_quartile"] == q) for q in (1, 2, 3, 4)]
        if min(per_quartile) < min_events:
            continue
        median = float(np.median([e["duration_hours"] for e in events]))
        quartile_medians = [
            float(np.median([e["duration_hours"] for e in events if e["svi_quartile"] == q]))
            for q in (1, 2, 3, 4)
        ]
        stratum_rows.append((key, len(events), quartile_medians))
        for e in events:
            kept.append((e["svi_quartile"], e["fips_code"], e["duration_hours"] / median))
    if not kept:
        sys.exit(f"Q6 has no stratum with {min_events} events in every SVI quartile")

    rng = np.random.default_rng(int(cfg["bootstrap_seed"]))
    reps = int(cfg["bootstrap_reps"])
    summary = {}
    draws = {}
    for q in (1, 2, 3, 4):
        events = sorted((rel, fips) for quartile, fips, rel in kept if quartile == q)
        rel = np.array([e[0] for e in events])
        counties = sorted({e[1] for e in events})
        county_index = {fips: i for i, fips in enumerate(counties)}
        event_county = np.array([county_index[e[1]] for e in events])
        longer = rel > 1
        medians, shares = [], []
        for _ in range(reps):
            picks = np.bincount(
                rng.integers(0, len(counties), len(counties)), minlength=len(counties)
            )
            weights = picks[event_county]
            medians.append(weighted_median(rel, weights))
            shares.append(100 * float(weights[longer].sum()) / float(weights.sum()))
        draws[q] = (np.array(medians), np.array(shares))
        summary[q] = (
            len(counties),
            len(events),
            float(np.median(rel)),
            float(np.percentile(medians, 2.5)),
            float(np.percentile(medians, 97.5)),
            100 * float(longer.mean()),
            float(np.percentile(shares, 2.5)),
            float(np.percentile(shares, 97.5)),
        )

    quartile_rows = [
        (
            q,
            counties,
            events,
            as_decimal(median, 2),
            as_decimal(low, 2),
            as_decimal(high, 2),
            as_decimal(share, 1),
            as_decimal(share_low, 1),
            as_decimal(share_high, 1),
        )
        for q, (
            counties,
            events,
            median,
            low,
            high,
            share,
            share_low,
            share_high,
        ) in summary.items()
    ]
    ratio = draws[4][0] / draws[1][0]
    gap = draws[4][1] - draws[1][1]
    contrast = {
        "strata": len(stratum_rows),
        "events": len(kept),
        "ratio": as_decimal(summary[4][2] / summary[1][2], 2),
        "ratio_low": as_decimal(np.percentile(ratio, 2.5), 2),
        "ratio_high": as_decimal(np.percentile(ratio, 97.5), 2),
        "gap": as_decimal(summary[4][5] - summary[1][5], 1),
        "gap_low": as_decimal(np.percentile(gap, 2.5), 1),
        "gap_high": as_decimal(np.percentile(gap, 97.5), 1),
    }
    return quartile_rows, sorted(stratum_rows, key=lambda s: (-s[1], s[0])), contrast


def svi_summary(result: Result, cfg: dict) -> Result:
    """The Q6 tables, built from the event rows of q6_svi_restoration.sql."""
    rows = [dict(zip(result.columns, row, strict=True)) for row in result.rows]
    for row in rows:
        row["duration_hours"] = float(row["duration_hours"])
    columns = [
        "part",
        "view",
        "svi_quartile",
        "counties",
        "events",
        "median_relative",
        "median_low",
        "median_high",
        "longer_pct",
        "longer_low",
        "longer_high",
        "storm_type",
        "size",
        "q1_median_hours",
        "q2_median_hours",
        "q3_median_hours",
        "q4_median_hours",
        "strata",
        "q4_vs_q1",
        "q4_vs_q1_low",
        "q4_vs_q1_high",
        "longer_gap",
        "longer_gap_low",
        "longer_gap_high",
    ]
    out = []
    blank = dict.fromkeys(columns)
    for view, band in [("size", "size_band"), ("share", "share_band")]:
        quartile_rows, strata, contrast = svi_view(rows, band, cfg["analysis"])
        for values in quartile_rows:
            row = {**blank, "part": "quartile", "view": view}
            row.update(zip(columns[2:11], values, strict=True))
            out.append(row)
        out.append(
            {
                **blank,
                "part": "contrast",
                "view": view,
                "events": contrast["events"],
                "strata": contrast["strata"],
                "q4_vs_q1": contrast["ratio"],
                "q4_vs_q1_low": contrast["ratio_low"],
                "q4_vs_q1_high": contrast["ratio_high"],
                "longer_gap": contrast["gap"],
                "longer_gap_low": contrast["gap_low"],
                "longer_gap_high": contrast["gap_high"],
            }
        )
        if view == "size":
            for (storm_type, size), events, medians in strata[:8]:
                row = {**blank, "part": "strata", "view": view, "storm_type": storm_type}
                row.update({"size": size, "events": events})
                for q, median in zip((1, 2, 3, 4), medians, strict=True):
                    row[f"q{q}_median_hours"] = as_decimal(median, 2)
                out.append(row)
    return Result(columns, [tuple(row[c] for c in columns) for row in out])


def fmt(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, int):
        return f"{value:,}"
    if isinstance(value, Decimal):
        places = max(0, -value.as_tuple().exponent)
        return f"{value:,.{places}f}"
    if isinstance(value, float):
        return f"{value:,.2f}"
    if isinstance(value, datetime):
        return value.strftime("%Y-%m-%d %H:%M")
    if isinstance(value, date):
        return value.isoformat()
    return str(value).replace("|", "/")


def header(column: str) -> str:
    words = [HEADER_WORDS.get(word, word) for word in column.split("_")]
    return " ".join(words).replace("per 1000", "per 1,000")


def blocks(results: dict[str, Result]) -> dict[str, list[tuple[list[str], list[tuple]]]]:
    """Each result split into its tables, keyed q1, q2.state, q3.county and so on."""
    out = {}
    for name, result in results.items():
        split = next((c for c in SPLIT_COLUMNS if c in result.columns), None)
        groups = defaultdict(list)
        for row in result.rows:
            key = f"{name}.{row[result.columns.index(split)]}" if split else name
            groups[key].append(row)
        for key, rows in groups.items():
            keep = [
                i
                for i, column in enumerate(result.columns)
                if column not in HIDDEN_COLUMNS
                and column != split
                and any(row[i] is not None for row in rows)
            ]
            out[key] = [
                ([result.columns[i] for i in keep], [tuple(r[i] for i in keep) for r in rows])
            ]
    return out


def cell(column: str, value: object) -> str:
    # A year is a label, not an amount, so it gets no thousands separator.
    return str(value) if column == "year" and value is not None else fmt(value)


def markdown(columns: list[str], rows: list[tuple]) -> str:
    lines = ["| " + " | ".join(header(c) for c in columns) + " |"]
    lines.append("|" + "|".join("---" for _ in columns) + "|")
    lines += [
        "| " + " | ".join(cell(c, v) for c, v in zip(columns, row, strict=True)) + " |"
        for row in rows
    ]
    return "\n".join(lines)


def rendered(results: dict[str, Result]) -> dict[str, str]:
    return {key: markdown(*tables[0]) for key, tables in blocks(results).items()}


def table_spans(text: str) -> list[tuple[str, int, int]]:
    """Name, start and end of the content between each pair of table markers."""
    spans = []
    for match in TABLE_START.finditer(text):
        end = text.index(TABLE_END, match.end())
        spans.append((match.group(1), match.end(), end))
    return spans


def write_tables(text: str, tables: dict[str, str], doc: str) -> str:
    for name, start, end in reversed(table_spans(text)):
        if name not in tables:
            sys.exit(f"{doc} has a table marker for {name}, which no query returns")
        text = text[:start] + "\n\n" + tables[name] + "\n\n" + text[end:]
    return text


def numbers_in(value: object) -> set[Decimal]:
    if value is None or isinstance(value, bool):
        return set()
    if isinstance(value, int | Decimal):
        return {Decimal(value)}
    if isinstance(value, float):
        return {Decimal(str(value))}
    return {Decimal(n.replace(",", "")) for n in NUMBER.findall(NOT_NUMBERS.sub(" ", fmt(value)))}


def fixed_numbers(cfg: dict) -> set[Decimal]:
    """Values the prose may state without a query, all of them rules from config."""
    events = cfg["eaglei"]["events"]
    values = [
        *cfg["eaglei"]["years"],
        events["min_customers"],
        events["must_count_peak"],
        events["flat_reading_flag_hours"],
        events["max_bridged_empty_hours"],
        100 * events["threshold_share"],
        cfg["eaglei"]["interval_minutes"],
        cfg["eaglei"]["cleaning"]["ranking_min_customers"],
        cfg["sources"]["oe417"]["check"]["min_eaglei_customers"],
        cfg["sources"]["svi"]["edition"],
        cfg["sources"]["noaa_storms"]["match"]["min_lift"],
        cfg["sources"]["noaa_storms"]["match"]["placebo_shift_days"],
        cfg["analysis"]["min_events_per_quartile"],
        95,
        cfg["forecast"]["prediction_hours"],
        cfg["forecast"]["min_type_events"],
        cfg["forecast"]["mondrian_min_events"],
        cfg["forecast"]["baseline_min_events"],
        cfg["forecast"]["permutation_repeats"],
        *cfg["forecast"]["size_bands"],
        round(100 * cfg["forecast"]["coverage"]),
        round(100 * (1 - cfg["forecast"]["coverage"])),
        round(100 * events["t90_restored_share"]),
    ]
    return {Decimal(str(v)) for v in values}


def public_numbers() -> set[Decimal]:
    with PUBLIC_REPORTS.open(encoding="utf-8", newline="") as fh:
        return {Decimal(row["value"]) for row in csv.DictReader(fh)}


def allowed_numbers(results: dict[str, Result], cfg: dict) -> dict[str, set[Decimal]]:
    shared = fixed_numbers(cfg) | public_numbers()
    shared |= {n for row in results["footnotes"].rows for v in row for n in numbers_in(v)}
    per_question = {
        name: shared | {n for row in result.rows for v in row for n in numbers_in(v)}
        for name, result in results.items()
    }
    everything = set().union(*per_question.values())
    return {**per_question, "all": everything}


def prose_lines(text: str, sections: list[str] | None = None):
    """Line number, section key and text of every prose line outside the table markers."""
    spans = table_spans(text)
    offset = 0
    section = "all"
    in_scope = sections is None
    in_code = False
    for number, line in enumerate(text.splitlines(keepends=True), start=1):
        start = offset
        offset += len(line)
        if any(s <= start < e for _, s, e in spans):
            continue
        if line.startswith("```"):
            in_code = not in_code
            continue
        if line.startswith("## "):
            title = line[3:].strip()
            match = re.match(r"Q(\d)\b", title)
            section = f"q{match.group(1)}" if match else "all"
            if sections is not None:
                in_scope = title in sections
        if in_scope and not in_code:
            yield number, section, line


def check_prose(path: Path, allowed: dict[str, set[Decimal]], sections=None) -> list[str]:
    problems = []
    text = path.read_text(encoding="utf-8")
    for number, section, line in prose_lines(text, sections):
        for token in NUMBER.findall(NOT_NUMBERS.sub(" ", line)):
            if Decimal(token.replace(",", "")) not in allowed.get(section, allowed["all"]):
                where = section if section != "all" else "any query"
                problems.append(
                    f"{path.name} line {number}: {token} is not in the results of {where}"
                )
    return problems


def check_tables(text: str, tables: dict[str, str], doc: str) -> list[str]:
    problems = []
    for name, start, end in table_spans(text):
        if name not in tables:
            problems.append(f"{doc} has a table marker for {name}, which no query returns")
        elif text[start:end].strip() != tables[name]:
            problems.append(f"{doc} table {name} differs from a fresh run")
    return problems


def connect(duckdb_path: Path | None):
    if duckdb_path is not None:
        return duckdb.connect(str(duckdb_path), read_only=True)
    host, http_path, token = connection_values()
    return sql.connect(server_hostname=host, http_path=http_path, access_token=token)


def collect(duckdb_path: Path | None, cfg: dict) -> dict[str, Result]:
    connection = connect(duckdb_path)
    try:
        cursor = connection.cursor()
        if duckdb_path is None:
            cursor.execute("SET TIME ZONE 'UTC'")
        results = run_queries(cursor)
    finally:
        connection.close()
    results["q6"] = svi_summary(results["q6"], cfg)
    results.update(read_forecast_files())
    return results


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--write", action="store_true", help="rewrite the tables and charts")
    parser.add_argument("--show", action="store_true", help="print every table")
    parser.add_argument("--duckdb-path", type=Path, help="run on a DuckDB file instead")
    args = parser.parse_args()
    cfg = load_config()
    log = RunLog("run_analysis")
    try:
        with log.step("analysis queries") as step:
            results = collect(args.duckdb_path, cfg)
            step.rows = sum(len(r.rows) for r in results.values())
        tables = rendered(results)
        if args.show:
            for name, table in tables.items():
                log.info(f"{name}\n{table}\n")
        if args.write:
            from charts import draw_all

            with log.step("write findings tables") as step:
                step.rows = 0
                for doc in TABLE_DOCS:
                    text = doc.read_text(encoding="utf-8")
                    doc.write_text(
                        write_tables(text, tables, doc.name), encoding="utf-8", newline="\n"
                    )
                    step.rows += len(table_spans(text))
            with log.step("draw charts") as step:
                step.rows = len(draw_all(results))
            return 0
        with log.step("check findings") as step:
            allowed = allowed_numbers(results, cfg)
            problems = []
            for doc in TABLE_DOCS:
                problems += check_tables(doc.read_text(encoding="utf-8"), tables, doc.name)
            for doc in (FINDINGS, CASE_STUDY, FORECAST_RESULTS, MODEL_CARD):
                problems += check_prose(doc, allowed)
            problems += check_prose(README, allowed, README_SECTIONS)
            for problem in problems:
                log.info(problem)
            step.rows = len(problems)
            if problems:
                step.status = "failed"
                log.info(f"{len(problems)} published numbers differ from the queries.")
                return 1
            log.info("Every published table and number matches the queries.")
        return 0
    finally:
        log.summary()


if __name__ == "__main__":
    sys.exit(main())
