"""Step logging for pipeline runs.

Each run writes logs/<name>_<UTC start time>.log and shows the same lines on screen. A step logs
one line when it starts and one when it ends, with its duration and rows, and summary() ends the
run with one table of every step.
"""

from __future__ import annotations

import logging
import sys
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime

from sql_params import PROJECT_ROOT

LOG_DIR = PROJECT_ROOT / "logs"


def format_table(headers: list[str], rows: list[tuple]) -> str:
    def cell(header: str, value: object) -> str:
        if isinstance(value, bool):
            return str(value).lower()
        if isinstance(value, int) and header != "year":
            return f"{value:,}"
        return "" if value is None else str(value)

    text = [[cell(h, v) for h, v in zip(headers, row, strict=True)] for row in rows]
    widths = [
        max(len(h), *(len(r[i]) for r in text)) if text else len(h) for i, h in enumerate(headers)
    ]
    lines = ["  " + "  ".join(h.rjust(w) for h, w in zip(headers, widths, strict=True))]
    lines += [
        "  " + "  ".join(v.rjust(w) for v, w in zip(row, widths, strict=True)) for row in text
    ]
    return "\n".join(lines)


@dataclass
class Step:
    name: str
    started: datetime
    seconds: float = 0.0
    rows: int | None = None
    status: str = "running"


class RunLog:
    def __init__(self, name: str) -> None:
        self.started = datetime.now(UTC)
        LOG_DIR.mkdir(exist_ok=True)
        self.path = LOG_DIR / f"{name}_{self.started:%Y%m%dT%H%M%SZ}.log"
        self.steps: list[Step] = []
        self.logger = logging.getLogger(name)
        self.logger.setLevel(logging.INFO)
        self.logger.propagate = False
        # Log times are UTC, like every time in the data.
        stamped = logging.Formatter("%(asctime)s  %(message)s", "%Y-%m-%d %H:%M:%S")
        stamped.converter = time.gmtime
        to_file = logging.FileHandler(self.path, encoding="utf-8")
        to_file.setFormatter(stamped)
        to_screen = logging.StreamHandler(sys.stdout)
        to_screen.setFormatter(logging.Formatter("%(message)s"))
        self.logger.handlers = [to_file, to_screen]

    def info(self, message: str = "") -> None:
        for line in message.splitlines() or [""]:
            self.logger.info(line)

    @contextmanager
    def step(self, name: str) -> Iterator[Step]:
        record = Step(name, datetime.now(UTC))
        self.steps.append(record)
        self.info(f"start  {name}")
        started = time.perf_counter()
        try:
            yield record
            # A step may set its own status, like skipped.
            if record.status == "running":
                record.status = "ok"
        except BaseException:
            record.status = "failed"
            raise
        finally:
            record.seconds = time.perf_counter() - started
            rows = "" if record.rows is None else f", {record.rows:,} rows"
            self.info(f"end    {name}  {record.status} in {record.seconds:.1f}s{rows}")

    def summary(self) -> None:
        total = (datetime.now(UTC) - self.started).total_seconds()
        rows = [
            (s.name, f"{s.started:%H:%M:%S}", f"{s.seconds:.1f}", s.rows, s.status)
            for s in self.steps
        ]
        self.info()
        self.info(f"Summary of the run started {self.started:%Y-%m-%d %H:%M:%S} UTC")
        self.info(format_table(["step", "started UTC", "seconds", "rows", "status"], rows))
        self.info(f"Total {total:.1f}s. Log in {self.path.relative_to(PROJECT_ROOT).as_posix()}")
        for handler in self.logger.handlers:
            handler.close()
