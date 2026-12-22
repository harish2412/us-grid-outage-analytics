"""Write the dbt docs into Unity Catalog as comments and tags, then check the catalog (D-168).

The tables in scope have a layer entry in their dbt meta. They are the gold tables and the
predictions mart, which dbt knows as sources, and the marts and the seed that dbt builds. For each
one the script writes the table and column descriptions as comments and every meta entry as a tag,
but only where the catalog differs. It takes the row count and hash sum of every table it changes
before and after, to prove that comments and tags leave the data alone. The check then reads
information_schema and fails on a column without a comment or on any comment or tag that differs
from the yml files.

It reads dbt/target/manifest.json, so run dbt parse first, as tasks.py catalog does.

Usage:
    uv run python scripts/catalog_docs.py
    uv run python scripts/catalog_docs.py --check
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass

from databricks import sql
from run_databricks import connection_values
from run_log import RunLog, format_table
from sql_params import PROJECT_ROOT

MANIFEST = PROJECT_ROOT / "dbt" / "target" / "manifest.json"
CATALOG = "workspace"
# The row count and hash sum of the incremental proof (D-107).
CHECKSUM = "COUNT(*), SUM(CAST(XXHASH64(*) AS DECIMAL(38, 0)))"


@dataclass
class Table:
    comment: str
    tags: dict[str, str]
    columns: dict[str, str]
    column_tags: dict[str, dict[str, str]]


def one_line(text: str | None) -> str:
    return " ".join((text or "").split())


def literal(text: str) -> str:
    return "'" + text.replace("\\", "\\\\").replace("'", "\\'") + "'"


def tag_list(tags: dict[str, str]) -> str:
    return ", ".join(f"{literal(k)} = {literal(v)}" for k, v in sorted(tags.items()))


def documented() -> dict[str, Table]:
    if not MANIFEST.exists():
        sys.exit("dbt/target/manifest.json is missing. Run scripts/run_dbt.py parse first.")
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    nodes = [
        *manifest["sources"].values(),
        *(n for n in manifest["nodes"].values() if n["resource_type"] in ("model", "seed")),
    ]
    tables = {}
    for node in nodes:
        if "layer" not in node["meta"]:
            continue
        name = node["identifier"] if node["resource_type"] == "source" else node["alias"]
        columns = {c.lower(): v for c, v in node["columns"].items()}
        tables[f"{node['database']}.{node['schema']}.{name}".lower()] = Table(
            comment=one_line(node["description"]),
            tags={k: str(v) for k, v in node["meta"].items()},
            columns={c: one_line(v["description"]) for c, v in columns.items()},
            column_tags={
                c: {k: str(t) for k, t in v["meta"].items()}
                for c, v in columns.items()
                if v["meta"]
            },
        )
    if any(not name.startswith(f"{CATALOG}.") for name in tables):
        sys.exit(f"Every documented table must be in the {CATALOG} catalog.")
    return tables


def in_catalog(cursor, tables: dict[str, Table]) -> dict[str, Table]:
    schemas = ", ".join(sorted({literal(n.split(".")[1]) for n in tables}))
    found: dict[str, Table] = {}

    def rows(query: str) -> list[tuple]:
        cursor.execute(query)
        return cursor.fetchall()

    for schema, table, comment in rows(
        f"SELECT table_schema, table_name, comment FROM {CATALOG}.information_schema.tables "
        f"WHERE table_schema IN ({schemas})"
    ):
        found[f"{CATALOG}.{schema}.{table}"] = Table(one_line(comment), {}, {}, {})
    for schema, table, column, comment in rows(
        f"SELECT table_schema, table_name, column_name, comment "
        f"FROM {CATALOG}.information_schema.columns WHERE table_schema IN ({schemas})"
    ):
        found[f"{CATALOG}.{schema}.{table}"].columns[column.lower()] = one_line(comment)
    for schema, table, key, value in rows(
        f"SELECT schema_name, table_name, tag_name, tag_value "
        f"FROM {CATALOG}.information_schema.table_tags WHERE schema_name IN ({schemas})"
    ):
        found[f"{CATALOG}.{schema}.{table}"].tags[key] = value
    for schema, table, column, key, value in rows(
        f"SELECT schema_name, table_name, column_name, tag_name, tag_value "
        f"FROM {CATALOG}.information_schema.column_tags WHERE schema_name IN ({schemas})"
    ):
        tags = found[f"{CATALOG}.{schema}.{table}"].column_tags
        tags.setdefault(column.lower(), {})[key] = value
    return found


def tag_statements(target: str, wanted: dict[str, str], current: dict[str, str]) -> list[str]:
    statements = []
    extra = sorted(set(current) - set(wanted))
    if extra:
        statements.append(f"{target} UNSET TAGS ({', '.join(literal(k) for k in extra)})")
    changed = {k: v for k, v in wanted.items() if current.get(k) != v}
    if changed:
        statements.append(f"{target} SET TAGS ({tag_list(changed)})")
    return statements


def statements_for(name: str, wanted: Table, current: Table) -> list[str]:
    statements = []
    if wanted.comment != current.comment:
        statements.append(f"COMMENT ON TABLE {name} IS {literal(wanted.comment)}")
    comments = [
        f"`{c}` COMMENT {literal(text)}"
        for c, text in wanted.columns.items()
        if c in current.columns and text != current.columns[c]
    ]
    if comments:
        statements.append(f"ALTER TABLE {name} ALTER COLUMN {', '.join(comments)}")
    statements += tag_statements(f"ALTER TABLE {name}", wanted.tags, current.tags)
    for column in sorted(set(wanted.column_tags) | set(current.column_tags)):
        if column in current.columns:
            statements += tag_statements(
                f"ALTER TABLE {name} ALTER COLUMN `{column}`",
                wanted.column_tags.get(column, {}),
                current.column_tags.get(column, {}),
            )
    return statements


def checksums(cursor, names: list[str]) -> dict[str, tuple]:
    query = " UNION ALL ".join(f"SELECT {literal(n)}, {CHECKSUM} FROM {n}" for n in names)
    cursor.execute(query)
    return {name: (count, total) for name, count, total in cursor.fetchall()}


def apply(cursor, tables: dict[str, Table], log: RunLog) -> bool:
    current = in_catalog(cursor, tables)
    plan = {n: statements_for(n, t, current[n]) for n, t in tables.items() if n in current}
    touched = sorted(n for n, s in plan.items() if s)
    if not touched:
        log.info("The catalog already matches the yml files.")
        return True
    with log.step("row counts and hashes before") as step:
        before = checksums(cursor, touched)
        step.rows = len(touched)
    with log.step("write comments and tags") as step:
        for name in touched:
            for statement in plan[name]:
                cursor.execute(statement)
        step.rows = sum(len(plan[n]) for n in touched)
    with log.step("row counts and hashes after") as step:
        after = checksums(cursor, touched)
        step.rows = len(touched)
    rows = [(n, len(plan[n]), before[n][0], after[n][0], before[n] == after[n]) for n in touched]
    log.info(format_table(["table", "statements", "rows before", "rows after", "unchanged"], rows))
    return all(before[n] == after[n] for n in touched)


def differences(cursor, tables: dict[str, Table]) -> list[str]:
    current = in_catalog(cursor, tables)
    found = []
    for name, wanted in sorted(tables.items()):
        have = current.get(name)
        if have is None:
            found.append(f"{name} is not in the catalog")
            continue
        if wanted.comment != have.comment:
            found.append(f"{name} has a different table comment")
        if wanted.tags != have.tags:
            found.append(f"{name} has tags {have.tags}, the yml says {wanted.tags}")
        for column in sorted(set(wanted.columns) - set(have.columns)):
            found.append(f"{name}.{column} is in the yml but not in the table")
        for column, comment in have.columns.items():
            if not wanted.columns.get(column):
                found.append(f"{name}.{column} has no description in the yml")
            elif wanted.columns[column] != comment:
                found.append(f"{name}.{column} has a different comment")
            if wanted.column_tags.get(column, {}) != have.column_tags.get(column, {}):
                found.append(f"{name}.{column} has tags that differ from the yml")
    return found


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--check", action="store_true", help="only compare the catalog with the yml"
    )
    args = parser.parse_args()
    tables = documented()
    log = RunLog("catalog_docs")
    passed = True
    try:
        host, http_path, token = connection_values()
        with (
            sql.connect(
                server_hostname=host, http_path=http_path, access_token=token
            ) as connection,
            connection.cursor() as cursor,
        ):
            if not args.check:
                # The hash after the write must be computed again, not served from the cache.
                cursor.execute("SET use_cached_result = false")
                passed = apply(cursor, tables, log)
                if not passed:
                    log.info("A table changed while its comments and tags were written.")
            with log.step("check the catalog against the yml") as step:
                found = differences(cursor, tables)
                step.rows = sum(len(t.columns) for t in tables.values())
                if found:
                    step.status = "failed"
            columns = sum(len(t.columns) for t in tables.values())
            tagged = sum(len(t.column_tags) for t in tables.values())
            log.info(f"{len(tables)} tables, {columns} columns, {tagged} tagged columns checked.")
            for line in found:
                log.info(f"  {line}")
            passed = passed and not found
    finally:
        log.summary()
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
