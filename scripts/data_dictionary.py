"""Write docs/data_dictionary.md from the dbt docs artifacts.

The dictionary covers the tables with a layer entry in their dbt meta, the same tables that
scripts/catalog_docs.py writes to Unity Catalog (D-168). Descriptions come from the yml files
through manifest.json, and column types and order come from the built tables through
catalog.json. Run tasks.py dbt-docs, which writes both first. The script fails if a built column
has no description, so the dictionary always covers every column.

Usage:
    uv run python scripts/data_dictionary.py
"""

from __future__ import annotations

import json
import sys

from sql_params import PROJECT_ROOT

TARGET = PROJECT_ROOT / "dbt" / "target"
OUT = PROJECT_ROOT / "docs" / "data_dictionary.md"
INTRO = """# Data dictionary

These are the tables that the analysis queries and Power BI read, and the gold tables behind
them. The marts in `workspace.outages_marts` come first, then the gold tables in
`workspace.outages`. Every time is UTC. Column types are the Databricks types of the built tables.
`scripts/data_dictionary.py` writes this file from the dbt docs, so the text matches the yml files
in `dbt/` and the comments in Unity Catalog (D-168).
"""
SECTIONS = {
    "mart": (
        "Marts",
        "dbt builds these as a star schema, facts first and then dimensions. Two are not built by a "
        "dbt model. `fct_restoration_predictions` comes from `scripts/forecast_restoration.py` "
        "(D-138) and `unverified_events` is a seed (D-141).",
    ),
    "gold": (
        "Gold tables",
        "The pipeline SQL in `sql/databricks/` builds these. dbt reads them as sources.",
    ),
}


def one_line(text: str) -> str:
    return " ".join(text.split()).replace("|", "/")


def order(node: dict) -> tuple:
    name = node["name"]
    return (not name.startswith("fct_"), not name.startswith("dim_"), name)


def main() -> int:
    manifest = json.loads((TARGET / "manifest.json").read_text(encoding="utf-8"))
    catalog = json.loads((TARGET / "catalog.json").read_text(encoding="utf-8"))
    nodes = [
        n
        for n in [*manifest["nodes"].values(), *manifest["sources"].values()]
        if n["resource_type"] in ("model", "seed", "source") and "layer" in n["meta"]
    ]
    lines = [INTRO]
    missing = []
    for layer, (title, text) in SECTIONS.items():
        lines += [f"## {title}", "", text, ""]
        for node in sorted((n for n in nodes if n["meta"]["layer"] == layer), key=order):
            kind = "sources" if node["resource_type"] == "source" else "nodes"
            built = catalog[kind].get(node["unique_id"])
            if built is None:
                sys.exit(f"{node['name']} is not in catalog.json. Run tasks.py dbt-docs first.")
            lines += [f"### {node['name']}", "", one_line(node["description"]), ""]
            lines += ["| Column | Type | Description |", "|---|---|---|"]
            documented = {name.lower(): c for name, c in node["columns"].items()}
            for column in sorted(built["columns"].values(), key=lambda c: c["index"]):
                description = documented.get(column["name"].lower(), {}).get("description", "")
                if not description:
                    missing.append(f"{node['name']}.{column['name']}")
                lines.append(
                    f"| {column['name']} | {column['type'].lower()} | {one_line(description)} |"
                )
            lines.append("")
    if missing:
        sys.exit("These columns have no description in the yml: " + ", ".join(missing))
    OUT.write_bytes("\n".join(lines).encode("utf-8"))
    print(f"Wrote {OUT.relative_to(PROJECT_ROOT).as_posix()} with {len(nodes)} tables.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
