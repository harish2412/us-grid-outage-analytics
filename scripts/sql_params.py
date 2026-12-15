"""Fill the ${name} placeholders in sql/databricks/*.sql from config/pipeline.yml."""

from __future__ import annotations

import math
import re
from datetime import datetime, timedelta
from pathlib import Path
from string import Template

import yaml

PROJECT_ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = PROJECT_ROOT / "config" / "pipeline.yml"
SECTION = re.compile(r"^-- section (\w+)\n", re.MULTILINE)
LOADS = ["full", "incremental"]
# D-107: the sections of 02_silver.sql each load runs, in order.
SILVER_SECTIONS = {
    "full": [
        "setup",
        "source_full",
        "stage",
        "dim_full",
        "dim_additions",
        "views",
        "write_full",
        "finish",
    ],
    "incremental": [
        "setup",
        "source_incremental",
        "stage",
        "dim_additions",
        "views",
        "write_incremental",
        "finish",
    ],
}


def load_config() -> dict:
    with CONFIG_PATH.open(encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def union_rows(rows: list[str]) -> str:
    return "\n    UNION ALL\n    ".join(rows)


def zone_version_rows(cfg: dict) -> str:
    versions = sorted(cfg["sources"]["nws_zones"]["versions"].items(), key=lambda v: v[1])
    return union_rows(
        [
            f"SELECT '{name}' AS zone_version, DATE '{start}' AS valid_from"
            for name, start in versions
        ]
    )


def size_band_rows(cfg: dict) -> str:
    bands = cfg["sources"]["eia861"]["size_bands"]
    edges = [band["max_customers"] for band in bands]
    if edges[-1] is not None or None in edges[:-1] or edges[:-1] != sorted(set(edges[:-1])):
        raise ValueError("size_bands need rising max_customers and an open last band")
    rows, lower = [], 0
    for rank, band in enumerate(bands, start=1):
        upper = "CAST(NULL AS BIGINT)" if band["max_customers"] is None else band["max_customers"]
        rows.append(
            f"SELECT {rank} AS size_band_rank, '{band['label']}' AS size_band, "
            f"{lower} AS min_customers, {upper} AS max_customers"
        )
        lower = band["max_customers"]
    return union_rows(rows)


def storm_type_rows(cfg: dict) -> str:
    match = cfg["sources"]["noaa_storms"]["match"]
    rules = {
        "match": match["severity_order"],
        "no_timing_signal": match["no_timing_signal"],
        "no_grid_damage": match["no_grid_damage"],
    }
    names = [name for listed in rules.values() for name in listed]
    if len(names) != len(set(names)) or any("'" in name for name in names):
        raise ValueError("storm match types must be unique and hold no quotes")
    rows = []
    for rule, listed in rules.items():
        for rank, name in enumerate(listed, start=1):
            severity = rank if rule == "match" else "CAST(NULL AS INT)"
            rows.append(
                f"SELECT '{name}' AS event_type, {severity} AS severity_rank, '{rule}' AS match_rule"
            )
    return union_rows(rows)


def row_count_rows(cfg: dict, layer: str) -> str:
    """Each table's row count with the range config allows, for 90_quality_checks.sql."""
    schema = cfg["databricks"]["schema"]
    tolerance = cfg["quality"]["row_count_tolerance"]
    rows = []
    for table, expected in cfg["quality"]["expected_rows"][layer].items():
        if not re.fullmatch(r"[a-z0-9_]+", table):
            raise ValueError(f"unexpected table name in quality.expected_rows: {table}")
        low = math.floor(expected * (1 - tolerance))
        high = math.ceil(expected * (1 + tolerance))
        rows.append(
            f"SELECT '{table}' AS table_name, COUNT(*) AS value, {low} AS min_value, "
            f"{high} AS max_value FROM {schema}.{table}"
        )
    return union_rows(rows)


def timestamp(value: datetime) -> str:
    return f"TIMESTAMP '{value:%Y-%m-%d %H:%M:%S}'"


def load_params(cfg: dict, long_span: int, interval: int) -> dict[str, str]:
    """The newest year, its rewrite window and its source files, for an incremental load (D-107)."""
    eaglei = cfg["eaglei"]
    sources = cfg["sources"]
    window = eaglei["incremental"]
    plateau = eaglei["cleaning"]["plateau"]
    load_year = max(int(year) for year in eaglei["years"])
    # A reading's flags depend on readings up to the longest dropout low span plus the
    # recovery slot and a spike neighbour later, or on the rest of a plateau run and its
    # baseline hour on either side.
    needed = max(
        long_span + 2 * interval,
        (plateau["max_slots"] - 1) * interval + plateau["baseline_minutes"],
    )
    for key in ["lookback_hours", "context_hours"]:
        if window[key] * 60 < needed:
            raise ValueError(f"eaglei.incremental.{key} must cover at least {needed} minutes")
    year_start = datetime(load_year, 1, 1)
    rewrite_from = year_start - timedelta(hours=window["lookback_hours"])
    context_from = rewrite_from - timedelta(hours=window["context_hours"])
    noaa = sources["noaa_storms"]
    created = noaa["created"].get(load_year)
    nws_files = [
        f"'{name}.dbx'"
        for name, start in sources["nws_zones"]["versions"].items()
        if start.year == load_year
    ]
    return {
        "load_year": str(load_year),
        "load_year_start": timestamp(year_start),
        "silver_rewrite_from": timestamp(rewrite_from),
        "silver_context_from": timestamp(context_from),
        "noaa_load_file": noaa["file_pattern"].format(year=load_year, created=created)
        if created
        else "",
        "nws_load_files": ", ".join(nws_files) or "''",
    }


def bronze_sections(cfg: dict, load: str) -> list[str]:
    """The sections of 01_bronze.sql a load runs (D-107)."""
    sources = cfg["sources"]
    years = sorted(int(year) for year in cfg["eaglei"]["years"])
    oe417_years = sorted(int(year) for year in sources["oe417"]["years"])
    if load == "full":
        return [
            "reference",
            *[f"eaglei_{year}" for year in years],
            *[f"oe417_{year}" for year in oe417_years],
            "sources",
        ]
    newest = years[-1]
    names = ["reference", f"eaglei_{newest}"]
    if newest in oe417_years:
        names.append(f"oe417_{newest}")
    if newest in sources["noaa_storms"]["created"]:
        names.append("noaa_year")
    if any(start.year == newest for start in sources["nws_zones"]["versions"].values()):
        names.append("nws_year")
    if newest in sources["eia861"]["years"]:
        names.append("eia861_year")
    return names


def sql_params(cfg: dict) -> dict[str, str]:
    eaglei = cfg["eaglei"]
    cleaning = eaglei["cleaning"]
    dropout = cleaning["dropout"]
    events = eaglei["events"]
    storm_match = cfg["sources"]["noaa_storms"]["match"]
    oe417_check = cfg["sources"]["oe417"]["check"]
    interval = int(eaglei["interval_minutes"])
    short_span, long_span = dropout["max_low_span_minutes"], dropout["long_max_low_span_minutes"]
    if short_span % interval or long_span % interval:
        raise ValueError("dropout low spans must be whole numbers of intervals")
    if long_span < short_span:
        raise ValueError("dropout.long_max_low_span_minutes must not be below max_low_span_minutes")
    if cleaning["max_bridged_gap_minutes"] % interval:
        raise ValueError("max_bridged_gap_minutes must be a whole number of intervals")
    empty_minutes = events["max_bridged_empty_hours"] * 60
    if empty_minutes % interval:
        raise ValueError("max_bridged_empty_hours must be a whole number of intervals")
    plateau = cleaning["plateau"]
    if plateau["baseline_minutes"] % interval:
        raise ValueError("plateau.baseline_minutes must be a whole number of intervals")
    if not 1 < plateau["min_slots"] <= plateau["max_slots"]:
        raise ValueError("plateau needs 1 < min_slots <= max_slots")
    if not all(str(s).isdigit() and len(str(s)) == 2 for s in plateau["excluded_state_fips"]):
        raise ValueError("plateau.excluded_state_fips must hold two-digit state codes")
    restored_share = events["t90_restored_share"]
    if not 0 < restored_share < 1:
        raise ValueError("t90_restored_share must lie between 0 and 1")
    criterion = oe417_check["major_criterion"]
    # The text goes inside a LIKE pattern on LOWER(alert_criteria).
    if criterion != criterion.lower() or any(c in criterion for c in "'%_"):
        raise ValueError("oe417 major_criterion must be lower case without quotes, % or _")
    return {
        **load_params(cfg, long_span, interval),
        "referee_max_excess": str(cleaning["denominator"]["eia_referee_max_excess"]),
        "denominator_evidence_last_year": str(int(cleaning["denominator"]["evidence_last_year"])),
        "zone_versions": zone_version_rows(cfg),
        "size_bands": size_band_rows(cfg),
        "interval_minutes": str(interval),
        "dropout_min_pre_drop": str(dropout["min_pre_drop_customers"]),
        "dropout_max_fall_share": str(dropout["max_fall_share"]),
        "dropout_max_low_span_minutes": str(short_span),
        "dropout_long_min_pre_drop": str(dropout["long_min_pre_drop_customers"]),
        "dropout_long_max_low_span_minutes": str(long_span),
        "dropout_min_recovery_share": str(dropout["min_recovery_share"]),
        "spike_min_jump_factor": str(cleaning["spike"]["min_jump_factor"]),
        "implausible_factor": str(cleaning["implausible_factor"]),
        "plateau_min_counties": str(int(plateau["min_counties"])),
        "plateau_min_slots": str(int(plateau["min_slots"])),
        "plateau_max_slots": str(int(plateau["max_slots"])),
        "plateau_max_flat_share": str(plateau["max_flat_share"]),
        "plateau_min_jump_factor": str(plateau["min_jump_factor"]),
        "plateau_min_jump_customers": str(int(plateau["min_jump_customers"])),
        "plateau_baseline_slots": str(plateau["baseline_minutes"] // interval),
        "plateau_excluded_states": ", ".join(f"'{s}'" for s in plateau["excluded_state_fips"]),
        "ranking_min_customers": str(cleaning["ranking_min_customers"]),
        "max_bridged_slots": str(cleaning["max_bridged_gap_minutes"] // interval),
        "max_bridged_empty_slots": str(int(empty_minutes // interval)),
        "event_min_customers": str(events["min_customers"]),
        "event_threshold_share": str(events["threshold_share"]),
        # Rounded, because 1 - 0.9 is 0.09999999999999998 in floating point and would miss a
        # reading of exactly a tenth of the peak.
        "t90_remaining_share": str(round(1 - restored_share, 6)),
        "storm_event_types": storm_type_rows(cfg),
        "storm_lead_hours": str(int(storm_match["lead_hours"])),
        "storm_lag_hours": str(int(storm_match["lag_hours"])),
        "oe417_major_criterion": criterion,
        "oe417_min_customers": str(int(oe417_check["min_eaglei_customers"])),
        "oe417_tolerance_days": str(int(oe417_check["tolerance_days"])),
        "study_years": ", ".join(str(int(year)) for year in eaglei["years"]),
        "bronze_row_counts": row_count_rows(cfg, "bronze"),
        "silver_row_counts": row_count_rows(cfg, "silver"),
        "gold_row_counts": row_count_rows(cfg, "gold"),
    }


def render_sql(path: Path, cfg: dict, **run_values: str) -> str:
    """run_values fill placeholders known only when a run starts, like run_started_at."""
    return Template(path.read_text(encoding="utf-8")).substitute(sql_params(cfg), **run_values)


def split_sections(text: str) -> dict[str, list[str]]:
    """Statements of each "-- section <name>" part of a rendered file."""
    parts = SECTION.split(text)
    return {
        name: split_statements(body) for name, body in zip(parts[1::2], parts[2::2], strict=True)
    }


def file_statements(path: Path, cfg: dict, load: str = "full") -> list[str]:
    """The statements of one pipeline file that a load runs. 01 and 02 have load sections."""
    if path.name == "01_bronze.sql":
        names = bronze_sections(cfg, load)
    elif path.name == "02_silver.sql":
        names = SILVER_SECTIONS[load]
    else:
        return split_statements(render_sql(path, cfg))
    sections = split_sections(render_sql(path, cfg))
    missing = [name for name in names if name not in sections]
    if missing:
        raise ValueError(f"{path.name} has no section {', '.join(missing)}")
    return [stmt for name in names for stmt in sections[name]]


def split_statements(sql: str) -> list[str]:
    """Split a rendered SQL file into statements. Assumes no ';' inside comments or strings."""
    lines = [line for line in sql.splitlines() if not line.lstrip().startswith("--")]
    return [stmt.strip() for stmt in "\n".join(lines).split(";") if stmt.strip()]
