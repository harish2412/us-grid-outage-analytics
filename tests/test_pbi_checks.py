"""The comparer behind tasks.py check-pbi, which CI can test without Power BI Desktop (D-164)."""

from __future__ import annotations

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "compare_checks", ROOT / "powerbi" / "tools" / "compare_checks.py"
)
compare_checks = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(compare_checks)


def write(path: Path, text: str) -> Path:
    path.write_text(text, encoding="utf-8")
    return path


def test_compare_allows_float_noise_and_names_differences(tmp_path: Path) -> None:
    expected = write(tmp_path / "expected.csv", "Item,Value\nhours,1.5\nlabel,Harris\n")
    noisy = write(
        tmp_path / "noisy.csv", '"[Item]","[Value]"\n"hours","1.5000000000001"\n"label","Harris"\n'
    )
    wrong = write(tmp_path / "wrong.csv", '"[Item]","[Value]"\n"hours","1.75"\n')

    assert compare_checks.compare(expected, noisy) == (2, [])
    rows, problems = compare_checks.compare(expected, wrong)
    assert rows == 2
    assert problems == ["2 rows expected, 1 returned", "row 1 Value, expected '1.5', got '1.75'"]
    assert compare_checks.compare(expected, tmp_path / "missing.csv")[1] == [
        "no result file missing.csv"
    ]
