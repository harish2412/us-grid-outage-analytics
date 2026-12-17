"""What tasks.py clean deletes, with and without --raw (D-087), and where check-pbi stops (D-164)."""

from __future__ import annotations

from pathlib import Path

import pytest

import tasks

KEPT_WITHOUT_RAW = [
    "data/raw/_duckdb_tmp",
    "data/raw/eaglei_parquet",
    "data/raw/eia861_parquet",
    "data/raw/oe417_parquet",
]


def make_tree(root: Path) -> None:
    for name in [".pytest_cache", "scripts/__pycache__", *KEPT_WITHOUT_RAW]:
        (root / name).mkdir(parents=True)


def test_plain_clean_keeps_slow_outputs(tmp_path: Path, monkeypatch) -> None:
    make_tree(tmp_path)
    monkeypatch.setattr(tasks, "PROJECT_ROOT", tmp_path)
    found = [path.relative_to(tmp_path).as_posix() for path in tasks.build_outputs(raw=False)]
    assert found == [".pytest_cache", "scripts/__pycache__"]


def test_raw_clean_takes_data_raw(tmp_path: Path, monkeypatch) -> None:
    make_tree(tmp_path)
    monkeypatch.setattr(tasks, "PROJECT_ROOT", tmp_path)
    found = [path.relative_to(tmp_path).as_posix() for path in tasks.build_outputs(raw=True)]
    # The rebuilt outputs all sit inside data/raw, so deleting that folder covers them.
    assert found == [".pytest_cache", "scripts/__pycache__", "data/raw"]


def test_check_pbi_stops_off_windows(monkeypatch, capsys) -> None:
    """The Power BI checks need Desktop, so other systems stop before any target runs (D-164)."""
    monkeypatch.setattr(tasks.sys, "platform", "linux")
    monkeypatch.setattr(tasks.sys, "argv", ["tasks.py", "check-pbi"])
    with pytest.raises(SystemExit) as stop:
        tasks.main()
    assert stop.value.code == 2
    assert "only on Windows" in capsys.readouterr().err
