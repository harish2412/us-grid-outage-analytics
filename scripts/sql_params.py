"""Fill the ${name} placeholders in sql/databricks/*.sql from config/pipeline.yml."""

from __future__ import annotations

from pathlib import Path
from string import Template

import yaml

PROJECT_ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = PROJECT_ROOT / "config" / "pipeline.yml"

# 02_silver.sql looks five rows ahead for the dropout recovery reading.
MAX_DROPOUT_LEAD_ROWS = 5


def load_config() -> dict:
    with CONFIG_PATH.open(encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def union_rows(rows: list[str]) -> str:
    return "\n    UNION ALL\n    ".join(rows)


def zone_version_rows(cfg: dict) -> str:
    versions = sorted(cfg["sources"]["nws_zones"]["versions"].items(), key=lambda v: v[1])
    return union_rows(
        [f"SELECT '{name}' AS zone_version, DATE '{start}' AS valid_from" for name, start in versions]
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


def sql_params(cfg: dict) -> dict[str, str]:
    eaglei = cfg["eaglei"]
    cleaning = eaglei["cleaning"]
    dropout = cleaning["dropout"]
    events = eaglei["events"]
    interval = int(eaglei["interval_minutes"])
    if dropout["max_low_span_minutes"] // interval + 1 > MAX_DROPOUT_LEAD_ROWS:
        raise ValueError(
            "dropout.max_low_span_minutes needs more LEAD columns than 02_silver.sql has"
        )
    if cleaning["max_bridged_gap_minutes"] % interval:
        raise ValueError("max_bridged_gap_minutes must be a whole number of intervals")
    return {
        "referee_max_excess": str(cleaning["denominator"]["eia_referee_max_excess"]),
        "zone_versions": zone_version_rows(cfg),
        "size_bands": size_band_rows(cfg),
        "interval_minutes": str(interval),
        "dropout_min_pre_drop": str(dropout["min_pre_drop_customers"]),
        "dropout_max_fall_share": str(dropout["max_fall_share"]),
        "dropout_max_low_span_minutes": str(dropout["max_low_span_minutes"]),
        "dropout_min_recovery_share": str(dropout["min_recovery_share"]),
        "spike_min_jump_factor": str(cleaning["spike"]["min_jump_factor"]),
        "implausible_factor": str(cleaning["implausible_factor"]),
        "ranking_min_customers": str(cleaning["ranking_min_customers"]),
        "max_bridged_slots": str(cleaning["max_bridged_gap_minutes"] // interval),
        "event_min_customers": str(events["min_customers"]),
        "event_threshold_share": str(events["threshold_share"]),
    }


def render_sql(path: Path, cfg: dict) -> str:
    return Template(path.read_text(encoding="utf-8")).substitute(sql_params(cfg))


def split_statements(sql: str) -> list[str]:
    """Split a rendered SQL file into statements. Assumes no ';' inside comments or strings."""
    lines = [line for line in sql.splitlines() if not line.lstrip().startswith("--")]
    return [stmt.strip() for stmt in "\n".join(lines).split(";") if stmt.strip()]
