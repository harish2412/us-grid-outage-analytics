"""The pipeline health dashboard file and how scripts/check_dashboard.py compares its values (D-172)."""

from __future__ import annotations

import csv
import json
import re

import pytest
from check_dashboard import CHECKS, DASHBOARD, compare, dataset_queries, matches
from sql_params import PROJECT_ROOT

DECISIONS = PROJECT_ROOT / "docs" / "decisions.md"


def checks() -> list[dict]:
    with CHECKS.open(encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def dashboard() -> dict:
    return json.loads(DASHBOARD.read_text(encoding="utf-8"))


def test_every_check_reads_a_column_of_its_dataset():
    queries = dataset_queries()
    for check in checks():
        for column in (check["key_column"], check["column"]):
            assert re.search(rf"\b{column}\b", queries[check["dataset"]]), check


def test_every_check_names_a_source_that_exists():
    decisions = set(re.findall(r"^## (D-\d{3})", DECISIONS.read_text(encoding="utf-8"), re.M))
    for check in checks():
        named = set(re.findall(r"D-\d{3}", check["source"]))
        assert named or check["source"].startswith("docs/findings.md"), check
        assert named <= decisions, check


def test_every_widget_reads_fields_its_query_selects():
    datasets = set(dataset_queries())
    for page in dashboard()["pages"]:
        assert page["pageType"] == "PAGE_TYPE_CANVAS"
        assert page["layoutVersion"] == "GRID_V1"
        for item in page["layout"]:
            widget = item["widget"]
            if "multilineTextboxSpec" in widget:
                continue
            query = widget["queries"][0]["query"]
            assert query["datasetName"] in datasets
            selected = {f["name"] for f in query["fields"]}
            encodings = widget["spec"]["encodings"]
            used = {e["fieldName"] for e in encodings.get("columns", [])}
            used |= {e["fieldName"] for key, e in encodings.items() if key != "columns"}
            assert used <= selected, widget["name"]


def test_every_row_of_the_grid_is_full():
    for page in dashboard()["pages"]:
        width_at: dict[int, int] = {}
        for item in page["layout"]:
            position = item["position"]
            width_at[position["y"]] = width_at.get(position["y"], 0) + position["width"]
        assert set(width_at.values()) == {12}, page["name"]


@pytest.mark.parametrize(
    ("actual", "expected", "tolerance", "result"),
    [
        (4896.341, "4896.3", "", True),
        (4896.36, "4896.3", "", False),
        (894239754.5, "894239754.50", "", True),
        (0, "0", "", True),
        (None, "0", "", False),
        (233.2, "233", "1", True),
        (320.5, "320", "1", True),
        (235.0, "233", "1", False),
    ],
)
def test_matches(actual, expected, tolerance, result):
    assert matches(actual, expected, tolerance) is result


def test_compare_marks_a_missing_row():
    rows = {"ds_gates": [{"layer": "gold", "checks": 118}]}
    found = compare(
        [
            {
                "dataset": "ds_gates",
                "key_column": "layer",
                "key": "gold",
                "column": "checks",
                "expected": "118",
                "tolerance": "",
                "source": "D-131",
            },
            {
                "dataset": "ds_gates",
                "key_column": "layer",
                "key": "silver",
                "column": "checks",
                "expected": "34",
                "tolerance": "",
                "source": "D-139",
            },
        ],
        rows,
    )
    assert [(f["actual"], f["result"]) for f in found] == [("118", "match"), ("", "differs")]
