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
