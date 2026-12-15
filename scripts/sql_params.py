"""Fill the ${name} placeholders in sql/databricks/*.sql from config/pipeline.yml."""

from __future__ import annotations

import math
import re
from pathlib import Path
from string import Template

import yaml

PROJECT_ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = PROJECT_ROOT / "config" / "pipeline.yml"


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
    criterion = oe417_check["major_criterion"]
    # The text goes inside a LIKE pattern on LOWER(alert_criteria).
    if criterion != criterion.lower() or any(c in criterion for c in "'%_"):
        raise ValueError("oe417 major_criterion must be lower case without quotes, % or _")
    return {
        "referee_max_excess": str(cleaning["denominator"]["eia_referee_max_excess"]),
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
        "ranking_min_customers": str(cleaning["ranking_min_customers"]),
        "max_bridged_slots": str(cleaning["max_bridged_gap_minutes"] // interval),
        "event_min_customers": str(events["min_customers"]),
        "event_threshold_share": str(events["threshold_share"]),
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


def split_statements(sql: str) -> list[str]:
    """Split a rendered SQL file into statements. Assumes no ';' inside comments or strings."""
    lines = [line for line in sql.splitlines() if not line.lstrip().startswith("--")]
    return [stmt.strip() for stmt in "\n".join(lines).split(";") if stmt.strip()]
