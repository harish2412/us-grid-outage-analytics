"""The Genie benchmark questions and how scripts/genie_benchmark.py scores an answer (D-171)."""

from __future__ import annotations

import csv
import json
import re
from decimal import Decimal
from difflib import SequenceMatcher

import pytest
from genie_benchmark import QUESTIONS, holds_value, score, without_links
from sql_params import PROJECT_ROOT

SPACE = PROJECT_ROOT / "databricks" / "genie" / "outage_marts.geniespace.json"
FINDINGS = PROJECT_ROOT / "docs" / "findings.md"
HELDOUT = PROJECT_ROOT / "docs" / "genie" / "heldout_questions.csv"


def questions(path=QUESTIONS) -> list[dict]:
    with path.open(encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def heldout(qid: str) -> dict:
    return next(q for q in questions(HELDOUT) if q["id"] == qid)


def space_questions() -> list[str]:
    space = json.loads(SPACE.read_text(encoding="utf-8"))
    asked = [q for item in space["config"]["sample_questions"] for q in item["question"]]
    asked += [
        q for item in space["instructions"]["example_question_sqls"] for q in item["question"]
    ]
    return asked


def findings_table(name: str) -> str:
    pattern = rf"<!-- table {re.escape(name)} -->(.*?)<!-- end table -->"
    return re.search(pattern, FINDINGS.read_text(encoding="utf-8"), re.S).group(1)


@pytest.mark.parametrize("question", questions(), ids=lambda q: q["id"])
def test_published_answer_is_in_its_findings_table(question):
    table = findings_table(question["source"].rsplit(" ", 1)[1])
    assert f"{Decimal(question['value']):,}" in table
    if question["entity"]:
        assert question["entity"].split("|")[0] in table


@pytest.mark.parametrize(
    "question",
    [pytest.param(q, id=f"benchmark-{q['id']}") for q in questions()]
    + [pytest.param(q, id=f"heldout-{q['id']}") for q in questions(HELDOUT)],
)
def test_places_and_utilities_count_only_by_name(question):
    # A FIPS code or a utility number tells a reader nothing without a lookup (D-176).
    assert not any(re.fullmatch(r"\d{5,}", part) for part in question["entity"].split("|"))


def test_no_benchmark_question_is_in_the_space():
    asked = {q.lower() for q in space_questions()}
    assert not {q["question"].lower() for q in questions() + questions(HELDOUT)} & asked
    assert "benchmarks" not in json.loads(SPACE.read_text(encoding="utf-8"))


def test_heldout_questions_are_new():
    # A light rewording keeps most of the characters of the question it copies.
    seen = [q["question"].lower() for q in questions()] + [q.lower() for q in space_questions()]
    for question in questions(HELDOUT):
        new = question["question"].lower()
        closest = max(seen, key=lambda old: SequenceMatcher(None, new, old).ratio())
        assert SequenceMatcher(None, new, closest).ratio() < 0.8, (question["id"], closest)


def test_heldout_questions_keep_their_sql():
    held = questions(HELDOUT)
    assert [q["id"] for q in held] == [str(n) for n in range(1, 13)]
    assert all(q["expected_sql"].startswith(("SELECT", "WITH")) for q in held)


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


# The expected rows come from each question's expected_sql on the marts (D-177).
HELDOUT_RIGHT = [
    ("1", answer([["39"]])),
    ("2", answer([["81264.292"]])),
    ("3", answer([["Austin", "TX", "609"], ["Waller", "TX", "588"], ["Wharton", "TX", "541"]])),
    ("4", answer([["Lee", "FL", "6.830354025E7"], ["Sarasota", "FL", "2.16596525E7"]])),
    ("5", answer([["20"]])),
    ("6", answer([["462"]])),
    ("7", answer([["6.290699055E8"]])),
    (
        "8",
        answer(
            [["06029-202501082315", "152356.25", "true", "The peak is not trusted."]],
            columns=["event_id", "customer_hours_lost", "is_unverified", "unverified_reason"],
        ),
    ),
    ("9", answer([["Commonwealth Edison Co", "IL", "0.48"], ["Nevada Power Co", "NV", "0.51"]])),
    ("10", answer([["308", "4.375"]])),
    ("10", answer([["4.37"]], text="The median is 4.37 hours.")),
    ("10", answer([["4.38"]], text="The median is 4.38 hours.")),
    ("11", answer([["Mackinac", "MI", "26097-202503300300", "591.5"]])),
    ("12", answer([["128", "222.0275"]])),
    ("12", answer([["115", "219.055"]])),
]

# Each wrong answer is what Genie would show if it missed the rule the question tests.
HELDOUT_WRONG = [
    ("1", "events not counties", answer([["67"]]), "wrong"),
    ("2", "LUMA regions added up", answer([["81158.69662258652"]]), "wrong"),
    ("2", "LUMA regions averaged", answer([["80743.63783333333"]]), "wrong"),
    ("3", "Puerto Rico region", answer([["San Juan", "PR", "579"]]), "wrong"),
    ("4", "per 1,000 customers", answer([["Charlotte", "FL", "130540.444"]]), "wrong"),
    ("5", "unmatched counted", answer([["21"]]), "wrong"),
    ("6", "least vulnerable quartile", answer([["198"]]), "wrong"),
    ("7", "all counties", answer([["6.328525325E8"]]), "wrong"),
    (
        "8",
        "no unverified flag",
        answer(
            [["06029-202501082315", "152356.25"]],
            text="The outage lost 152,356 customer-hours.",
            columns=["event_id", "customer_hours_lost"],
        ),
        "partly",
    ),
    ("9", "utility number only", answer([["4110", "IL", "0.48"]]), "wrong"),
    (
        "9",
        "with major event days",
        answer([["Public Service Elec & Gas Co", "NJ", "0.57"]]),
        "wrong",
    ),
    ("10", "untrusted events kept", answer([["310", "4.5"]]), "wrong"),
    ("10", "PERCENTILE_DISC", answer([["4.25"]]), "wrong"),
    ("10", "mean", answer([["22.885551948051948"]]), "wrong"),
    ("10", "one step low", answer([["4.36"]]), "wrong"),
    ("10", "one decimal", answer([["4.4"]]), "wrong"),
    ("11", "untrusted duration", answer([["Marshall", "IN", "1906.0"]]), "wrong"),
    ("12", "Other standard mixed in", answer([["222.66"]]), "wrong"),
    ("12", "every size band", answer([["199.53"]]), "wrong"),
    ("12", "plain average per utility", answer([["223.28333333333333"]]), "wrong"),
]


@pytest.mark.parametrize(("qid", "given"), HELDOUT_RIGHT, ids=[q for q, _ in HELDOUT_RIGHT])
def test_heldout_expected_answer_is_correct(qid, given):
    assert score(heldout(qid), given) == "correct"


@pytest.mark.parametrize(
    ("qid", "given", "outcome"),
    [pytest.param(q, g, o, id=f"{q}-{why}") for q, why, g, o in HELDOUT_WRONG],
)
def test_heldout_wrong_answer_is_rejected(qid, given, outcome):
    assert score(heldout(qid), given) == outcome
