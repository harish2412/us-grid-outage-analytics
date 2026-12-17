"""Compare the Power BI measure check results with their expected CSVs (D-164).

run_checks.ps1 writes one CSV per DAX query to build/pbi_checks. Every row and value must match the
CSV of the same name in powerbi/measure_checks. Numbers may differ only by floating point noise.
"""

from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def same(expected: str, actual: str) -> bool:
    if expected == actual:
        return True
    try:
        return abs(float(expected) - float(actual)) < 1e-9
    except ValueError:
        return False


def read(path: Path) -> list[list[str]]:
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.reader(f))


def compare(expected_path: Path, actual_path: Path) -> tuple[int, list[str]]:
    """Return the expected row count and every difference. Headers are not compared."""
    expected = read(expected_path)
    if not actual_path.exists():
        return len(expected) - 1, [f"no result file {actual_path.name}"]
    actual = read(actual_path)
    problems = []
    if len(expected) != len(actual):
        problems.append(f"{len(expected) - 1} rows expected, {len(actual) - 1} returned")
    for i, (want, got) in enumerate(zip(expected[1:], actual[1:], strict=False), start=1):
        if len(want) != len(got):
            problems.append(f"row {i}, {len(want)} columns expected, {len(got)} returned")
            continue
        for column, w, g in zip(expected[0], want, got, strict=True):
            if not same(w, g):
                problems.append(f"row {i} {column}, expected {w!r}, got {g!r}")
    return len(expected) - 1, problems


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--expected", type=Path, default=ROOT / "powerbi" / "measure_checks")
    parser.add_argument("--actual", type=Path, default=ROOT / "build" / "pbi_checks")
    args = parser.parse_args()

    checks = sorted(args.expected.glob("*.csv"))
    if not checks:
        print(f"No expected CSVs in {args.expected}")
        return 1
    total = 0
    differ = 0
    for expected in checks:
        rows, problems = compare(expected, args.actual / expected.name)
        total += rows
        differ += bool(problems)
        print(f"{expected.stem}: {rows} rows, {'differs' if problems else 'match'}")
        for problem in problems[:20]:
            print(f"    {problem}")
    print(f"{len(checks)} checks, {total} rows, {differ} differ")
    return 1 if differ else 0


if __name__ == "__main__":
    sys.exit(main())
