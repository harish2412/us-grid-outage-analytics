"""The dbt docs that scripts/catalog_docs.py writes to Unity Catalog (D-168)."""

from __future__ import annotations

import ast
import re

import pytest
import yaml
from catalog_docs import Table, literal, one_line, statements_for
from sql_params import PROJECT_ROOT

SOURCES = PROJECT_ROOT / "dbt" / "models" / "sources.yml"
SQL_DIR = PROJECT_ROOT / "sql" / "databricks"
FORECAST = PROJECT_ROOT / "scripts" / "forecast_restoration.py"
COMMENT = re.compile(r"COMMENT ON TABLE workspace\.outages\.(\w+) IS\s*'((?:[^'\\]|\\.)*)'")
GOLD_TABLE = re.compile(
    r"CREATE (?:OR REPLACE )?TABLE (?:IF NOT EXISTS )?workspace\.outages\.(gold_\w+)"
)


def source_tables() -> dict[str, dict]:
    sources = yaml.safe_load(SOURCES.read_text(encoding="utf-8"))["sources"]
    return {t["name"]: t for s in sources for t in s["tables"]}


def layer(table: dict) -> str | None:
    return table.get("config", {}).get("meta", {}).get("layer")


def sql_comments() -> dict[str, str]:
    comments = {}
    for path in SQL_DIR.glob("*.sql"):
        for name, text in COMMENT.findall(path.read_text(encoding="utf-8")):
            comments[name] = one_line(text)
    return comments


def test_every_gold_table_is_documented():
    created = {n for p in SQL_DIR.glob("*.sql") for n in GOLD_TABLE.findall(p.read_text("utf-8"))}
    gold = {n for n, t in source_tables().items() if layer(t) == "gold"}
    assert created == gold


def test_gold_descriptions_repeat_the_sql_comments():
    comments = sql_comments()
    for name, table in source_tables().items():
        if layer(table) == "gold":
            assert one_line(table["description"]) == comments[name], name


def test_predictions_description_repeats_the_forecast_comment():
    texts = [
        "".join(v.value for v in node.values if isinstance(v, ast.Constant))
        for node in ast.walk(ast.parse(FORECAST.read_text(encoding="utf-8")))
        if isinstance(node, ast.JoinedStr)
    ]
    (statement,) = [t for t in texts if t.startswith("COMMENT ON TABLE")]
    comment = re.search(r"IS '(.*)'$", statement).group(1)
    assert one_line(source_tables()["fct_restoration_predictions"]["description"]) == comment


def test_rule_tags_name_a_decision():
    decisions = set(
        re.findall(
            r"^## (D-\d{3})", (PROJECT_ROOT / "docs" / "decisions.md").read_text("utf-8"), re.M
        )
    )
    files = [SOURCES, *(PROJECT_ROOT / "dbt" / "models" / "marts").glob("*.yml")]
    rules = [
        r for path in files for r in re.findall(r"^\s+rule: (\S+)$", path.read_text("utf-8"), re.M)
    ]
    assert rules
    assert set(rules) <= decisions


def test_literal_escapes_quotes_and_backslashes():
    assert literal("the county's a\\b") == "'the county\\'s a\\\\b'"


@pytest.mark.parametrize(
    ("wanted", "current", "expected"),
    [
        (
            Table("t", {"layer": "gold"}, {"a": "A", "b": "B"}, {"a": {"rule": "D-024"}}),
            Table("t", {"layer": "gold"}, {"a": "A", "b": "B"}, {"a": {"rule": "D-024"}}),
            [],
        ),
        (
            Table("new", {"layer": "gold"}, {"a": "A", "b": "B"}, {}),
            Table("old", {}, {"a": "", "b": "B"}, {}),
            [
                "COMMENT ON TABLE x IS 'new'",
                "ALTER TABLE x ALTER COLUMN `a` COMMENT 'A'",
                "ALTER TABLE x SET TAGS ('layer' = 'gold')",
            ],
        ),
        (
            Table("t", {"layer": "mart"}, {"a": "A"}, {"a": {"rule": "D-039"}}),
            Table("t", {"layer": "gold", "owner": "me"}, {"a": "A"}, {"a": {"rule": "D-024"}}),
            [
                "ALTER TABLE x UNSET TAGS ('owner')",
                "ALTER TABLE x SET TAGS ('layer' = 'mart')",
                "ALTER TABLE x ALTER COLUMN `a` SET TAGS ('rule' = 'D-039')",
            ],
        ),
    ],
)
def test_statements_write_only_what_differs(wanted, current, expected):
    assert statements_for("x", wanted, current) == expected
