"""Ask the Genie space the benchmark questions and score each answer (D-171).

Each question in docs/genie/benchmark_questions.csv, or in the file given with --questions, goes to
the deployed space in a new conversation. The script keeps the SQL Genie wrote, the first rows of
its result and its text, and scores the answer by the rule in docs/genie/benchmark.md. It compares
numbers, not wording.
  correct    one result row holds the published value at its published precision, and the place or
             utility the question asks for, by name, in that row or in Genie's text
  partly     as correct, but the answer leaves out a condition the value depends on
  wrong      no result row holds the value, or not with the right entity
  no answer  Genie asks back, fails, times out or runs no query
A value or an entity can list accepted alternatives split by |.
Genie can answer differently on another day, so every run writes a new file named after the
question file and the date, with _2, _3 and so on for a later run on the same date.

Usage:
    uv run python scripts/genie_benchmark.py
    uv run python scripts/genie_benchmark.py --questions docs/genie/heldout_questions.csv
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import subprocess
import sys
import time
from datetime import UTC, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from pathlib import Path

from databricks.sdk import WorkspaceClient
from run_log import RunLog, format_table
from sql_params import PROJECT_ROOT, load_config

GENIE_DIR = PROJECT_ROOT / "docs" / "genie"
QUESTIONS = GENIE_DIR / "benchmark_questions.csv"
SPACE_KEY = "outage_marts"
TIMEOUT = timedelta(minutes=5)
KEPT_ROWS = 10
OUTCOMES = ["correct", "partly", "wrong", "no answer"]
# Genie can link to its conversation, and the link holds the host and the workspace IDs.
LINK = re.compile(r"\[([^\]]*)\]\(https?://[^)]*\)|https?://\S+")


def deployed_space_id(job: dict) -> str:
    summary = subprocess.run(
        [
            "databricks",
            "bundle",
            "summary",
            "-o",
            "json",
            "-t",
            job["bundle_target"],
            "--profile",
            job["cli_profile"],
        ],
        cwd=PROJECT_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    if summary.returncode:
        sys.exit(f"databricks bundle summary failed.\n{summary.stderr}")
    found = json.loads(summary.stdout)["resources"].get("genie_spaces", {}).get(SPACE_KEY, {})
    if not found.get("id"):
        sys.exit("The Genie space is not deployed yet. Run: uv run python tasks.py job-deploy")
    return found["id"]


def holds_value(cell: str | None, published: str) -> bool:
    target = Decimal(published)
    try:
        value = Decimal((cell or "").replace(",", ""))
    except InvalidOperation:
        return False
    return value.quantize(target, rounding=ROUND_HALF_UP) == target


def without_links(text: str) -> str:
    return LINK.sub(lambda m: m.group(1) or "", text)


def names(text: str, entity: str) -> bool:
    return any(re.search(rf"\b{re.escape(t)}\b", text, re.IGNORECASE) for t in entity.split("|"))


def score(question: dict, answer: dict) -> str:
    rows = answer["rows"]
    if answer["error"] or not rows:
        return "no answer"
    entity = question["entity"]
    values = question["value"].split("|")
    hits = [
        row
        for row in rows
        if any(holds_value(cell, value) for cell in row for value in values)
        and (
            not entity
            or names(" ".join(c or "" for c in row), entity)
            or (len(rows) == 1 and names(answer["text"], entity))
        )
    ]
    if not hits:
        return "wrong"
    condition = question["condition"]
    if condition:
        seen = " ".join([answer["text"], *answer["columns"], *(c or "" for r in hits for c in r)])
        if condition.lower() not in seen.lower():
            return "partly"
    return "correct"


def ask(workspace: WorkspaceClient, space_id: str, question: str) -> dict:
    answer = {"sql": "", "columns": [], "rows": [], "row_count": 0, "text": "", "error": ""}
    texts = []
    try:
        message = workspace.genie.start_conversation_and_wait(space_id, question, timeout=TIMEOUT)
        for attachment in message.attachments or []:
            if attachment.text and attachment.text.content:
                texts.append(attachment.text.content)
            if not attachment.query:
                continue
            answer["sql"] = attachment.query.query or ""
            if attachment.query.description:
                texts.append(attachment.query.description)
            result = workspace.genie.get_message_attachment_query_result(
                space_id, message.conversation_id, message.message_id, attachment.attachment_id
            ).statement_response
            if result.manifest and result.manifest.schema:
                answer["columns"] = [c.name for c in result.manifest.schema.columns or []]
            if result.result and result.result.data_array:
                answer["rows"] = result.result.data_array
            if result.manifest:
                answer["row_count"] = result.manifest.total_row_count or len(answer["rows"])
    except Exception as err:
        # Whatever went wrong, the question has no answer and the run goes on to the next one.
        answer["error"] = without_links(f"{type(err).__name__}: {err}")[:500]
    answer["text"] = without_links("\n".join(texts))
    if not answer["sql"] and not answer["error"]:
        answer["error"] = "Genie ran no query"
    return answer


def main() -> int:
    parser = argparse.ArgumentParser(description="Ask the Genie space the benchmark questions.")
    parser.add_argument("--questions", type=Path, default=QUESTIONS, help="question file to ask")
    args = parser.parse_args()
    with args.questions.open(encoding="utf-8", newline="") as fh:
        questions = list(csv.DictReader(fh))
    job = load_config()["databricks"]["job"]
    space_id = deployed_space_id(job)
    workspace = WorkspaceClient(profile=job["cli_profile"])
    run_date = datetime.now(UTC).strftime("%Y-%m-%d")
    name = args.questions.stem.removesuffix("_questions")
    out = GENIE_DIR / f"{name}_results_{run_date}.csv"
    run = 2
    while out.exists():
        out = GENIE_DIR / f"{name}_results_{run_date}_{run}.csv"
        run += 1
    log = RunLog("genie_benchmark")
    results = []
    try:
        for question in questions:
            with log.step(f"question {question['id']}") as step:
                started = time.perf_counter()
                answer = ask(workspace, space_id, question["question"])
                outcome = score(question, answer)
                step.rows = len(answer["rows"])
                step.status = outcome
            results.append((question, answer, outcome, round(time.perf_counter() - started, 1)))
    finally:
        log.summary()

    with out.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh, lineterminator="\n")
        writer.writerow(
            [
                "run_date",
                "id",
                "level",
                "question",
                "published_answer",
                "outcome",
                "seconds",
                "genie_sql",
                "result_columns",
                "result_rows",
                "result_row_count",
                "genie_text",
                "error",
            ]
        )
        for question, answer, outcome, seconds in results:
            writer.writerow(
                [
                    run_date,
                    question["id"],
                    question["level"],
                    question["question"],
                    question["published_answer"],
                    outcome,
                    seconds,
                    answer["sql"],
                    json.dumps(answer["columns"]),
                    json.dumps(answer["rows"][:KEPT_ROWS]),
                    answer["row_count"],
                    answer["text"],
                    answer["error"],
                ]
            )
    log.info(
        format_table(
            ["id", "level", "outcome", "seconds"],
            [(q["id"], q["level"], o, s) for q, _, o, s in results],
        )
    )
    counts = {o: sum(1 for r in results if r[2] == o) for o in OUTCOMES}
    log.info(
        f"Score {counts['correct']} of {len(results)} correct, {counts['partly']} partly, "
        f"{counts['wrong']} wrong, {counts['no answer']} no answer."
    )
    log.info(f"Wrote {out.relative_to(PROJECT_ROOT).as_posix()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
