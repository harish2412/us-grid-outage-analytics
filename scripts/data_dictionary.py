"""Write docs/data_dictionary.md from the dbt docs artifacts.

Descriptions come from the model yml files through manifest.json, and column types and order come
from the built tables through catalog.json. Run tasks.py dbt-docs first, which writes both. The
script fails if a built column has no description, so the dictionary always covers every column.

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

These are the tables that dbt builds in `workspace.outages_marts`, the star schema that the
analysis queries and Power BI read. Facts come first, then dimensions. Every time is UTC. Column
types are the Databricks types of the built tables. `scripts/data_dictionary.py` writes this file
from the dbt docs, so the text matches the model yml files in `dbt/models/marts/`.
"""


def one_line(text: str) -> str:
    return " ".join(text.split()).replace("|", "/")


def main() -> int:
    manifest = json.loads((TARGET / "manifest.json").read_text(encoding="utf-8"))
    catalog = json.loads((TARGET / "catalog.json").read_text(encoding="utf-8"))
    models = [n for n in manifest["nodes"].values() if n["resource_type"] == "model"]
    models.sort(key=lambda n: (not n["name"].startswith("fct_"), n["name"]))
    lines = [INTRO]
    missing = []
    for model in models:
        built = catalog["nodes"].get(model["unique_id"])
        if built is None:
            sys.exit(f"{model['name']} is not in catalog.json. Run tasks.py dbt-docs first.")
        lines += [f"## {model['name']}", "", one_line(model["description"]), ""]
        lines += ["| Column | Type | Description |", "|---|---|---|"]
        documented = {name.lower(): c for name, c in model["columns"].items()}
        for column in sorted(built["columns"].values(), key=lambda c: c["index"]):
            description = documented.get(column["name"].lower(), {}).get("description", "")
            if not description:
                missing.append(f"{model['name']}.{column['name']}")
            lines.append(
                f"| {column['name']} | {column['type'].lower()} | {one_line(description)} |"
            )
        lines.append("")
    if missing:
        sys.exit("These columns have no description in the model yml: " + ", ".join(missing))
    OUT.write_bytes("\n".join(lines).encode("utf-8"))
    print(f"Wrote {OUT.relative_to(PROJECT_ROOT).as_posix()} with {len(models)} tables.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
