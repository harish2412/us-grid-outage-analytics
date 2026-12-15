"""The synthetic cases in each scripts/test_*_duckdb.py, where every reading has a known answer."""

from __future__ import annotations

import pytest
import test_gold_events_duckdb
import test_gold_storms_reliability_duckdb
import test_silver_duckdb
import test_sources_duckdb

SUITES = [
    test_silver_duckdb,
    test_gold_events_duckdb,
    test_sources_duckdb,
    test_gold_storms_reliability_duckdb,
]


@pytest.mark.parametrize("suite", SUITES, ids=lambda suite: suite.__name__)
def test_synthetic_cases(suite, cfg: dict) -> None:
    assert suite.run_synthetic(cfg), f"{suite.__name__} reported failures, see the captured output"
