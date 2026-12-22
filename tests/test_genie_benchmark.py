"""The Genie benchmark questions and how scripts/genie_benchmark.py scores an answer (D-171)."""

from __future__ import annotations

import csv
import json
import re
from decimal import Decimal

import pytest
from genie_benchmark import QUESTIONS, holds_value, score, without_links
from sql_params import PROJECT_ROOT

SPACE = PROJECT_ROOT / "databricks" / "genie" / "outage_marts.geniespace.json"
FINDINGS = PROJECT_ROOT / "docs" / "findings.md"


def questions() -> list[dict]:
    with QUESTIONS.open(encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def findings_table(name: str) -> str:
    pattern = rf"<!-- table {re.escape(name)} -->(.*?)<!-- end table -->"
    return re.search(pattern, FINDINGS.read_text(encoding="utf-8"), re.S).group(1)


@pytest.mark.parametrize("question", questions(), ids=lambda q: q["id"])
def test_published_answer_is_in_its_findings_table(question):
    table = findings_table(question["source"].rsplit(" ", 1)[1])
    assert f"{Decimal(question['value']):,}" in table
    if question["entity"]:
        assert question["entity"].split("|")[0] in table


@pytest.mark.parametrize("question", questions(), ids=lambda q: q["id"])
def test_places_and_utilities_count_only_by_name(question):
    # A FIPS code or a utility number tells a reader nothing without a lookup (D-176).
    assert not any(re.fullmatch(r"\d{5,}", part) for part in question["entity"].split("|"))


def test_no_benchmark_question_is_in_the_space():
    space = json.loads(SPACE.read_text(encoding="utf-8"))
    asked = [q for item in space["config"]["sample_questions"] for q in item["question"]]
    asked += [
        q for item in space["instructions"]["example_question_sqls"] for q in item["question"]
    ]
    assert not {q["question"].lower() for q in questions()} & {q.lower() for q in asked}
    assert "benchmarks" not in space


def test_value_must_hold_at_the_published_precision():
    assert holds_value("9770.08", "9770.1")
    assert holds_value("1.37447054E8", "137447054")
    assert holds_value("1.9954", "2.00")
    assert not holds_value("9770.2", "9770.1")
    assert not holds_value("Harris", "9770.1")
    assert not holds_value(None, "9770.1")


QUESTION = {"value": "497603.9", "entity": "Yancey", "condition": ""}


def answer(rows, text="", error="", columns=()):
    return {"rows": rows, "text": text, "error": error, "columns": list(columns)}


@pytest.mark.parametrize(
    ("question", "given", "outcome"),
    [
        (QUESTION, answer([["Yancey", "NC", "497603.92"]]), "correct"),
        (QUESTION, answer([["497603.9"]], text="Yancey County, North Carolina"), "correct"),
        (QUESTION, answer([["Avery", "NC", "497603.92"]]), "wrong"),
        (QUESTION, answer([["37199", "NC", "497603.92"]]), "wrong"),
        (QUESTION, answer([["Yancey", "NC", "350000.0"]]), "wrong"),
        (QUESTION, answer([], error="Genie ran no query"), "no answer"),
        (
            {"value": "739727", "entity": "", "condition": "unverified"},
            answer([["739727"]], text="The peak was 739,727."),
            "partly",
        ),
        (
            {"value": "739727", "entity": "", "condition": "unverified"},
            answer([["739727", "true"]], columns=["peak_customers_out", "is_unverified"]),
            "correct",
        ),
    ],
)
def test_score(question, given, outcome):
    assert score(question, given) == outcome


@pytest.mark.parametrize(
    ("text", "kept"),
    [
        (
            "At **111.75 hours**.[Query Result](https://host.example.com/genie/rooms/1/chats/2?o=3)",
            "At **111.75 hours**.Query Result",
        ),
        ("See https://host.example.com/genie/rooms/1 for more", "See  for more"),
        ("No link here", "No link here"),
    ],
)
def test_links_are_removed_from_genie_text(text, kept):
    assert without_links(text) == kept


def test_space_lines_do_not_run_together():
    # Genie joins the lines of an instruction or an example query with nothing between them.
    space = json.loads(SPACE.read_text(encoding="utf-8"))
    blocks = [item["content"] for item in space["instructions"]["text_instructions"]]
    blocks += [item["sql"] for item in space["instructions"]["example_question_sqls"]]
    for block in blocks:
        assert all(line.endswith("\n") for line in block[:-1]), block[0]
