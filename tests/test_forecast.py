"""Pieces of the restoration forecast in scripts/forecast_restoration.py (D-136 to D-139)."""

from __future__ import annotations

import lightgbm as lgb
import numpy as np
import pandas as pd
import pytest
from forecast_restoration import (
    NUMBERS,
    calibrated,
    conformal_shifts,
    design,
    design_spec,
    export_models,
    group_shifts,
    prepare,
    row_shifts,
)

CFG = {
    "forecast": {
        "prediction_hours": 2,
        "train_years": [2022, 2023],
        "calibration_year": 2024,
        "test_year": 2025,
        "min_type_events": 2,
    }
}
DATA_END = pd.Timestamp("2026-01-01 00:00")


def event(start: str, hours: float, **changes) -> dict:
    begin = pd.Timestamp(start)
    row = dict.fromkeys(NUMBERS, 1.0)
    row.update(
        {
            "event_id": f"48201-{begin:%Y%m%d%H%M}",
            "fips_code": "48201",
            "year": begin.year,
            "storm_type_so_far": "Thunderstorm Wind",
            "census_region": "South",
            "state_abbr": "TX",
            "geography_type": "county",
            "county_customers": 1000.0,
            "event_threshold": 100.0,
            "event_start": begin,
            "prediction_at": begin + pd.Timedelta(hours=2),
            "event_end": begin + pd.Timedelta(hours=hours),
            "duration_hours": hours,
            "restored_at": begin + pd.Timedelta(hours=3),
            "t90_reached": True,
            "t90_search_end": begin + pd.Timedelta(hours=hours + 5),
            "possible_frozen_feed": False,
            "empty_hours": 0.0,
        }
    )
    row.update(changes)
    return row


def test_split_suspects_and_targets() -> None:
    frame = pd.DataFrame(
        [
            event("2022-03-01 10:00", 5),
            # ISO week 1 of 2024 is odd, so it tunes. Week 2 calibrates.
            event("2024-01-02 10:00", 5),
            event("2024-01-09 10:00", 5),
            event("2023-06-01 10:00", 5, possible_frozen_feed=True),
            event("2025-06-01 10:00", 5, empty_hours=0.25),
            # Ends at the end of the data, so its remaining hours are cut off.
            event("2025-12-31 20:00", 4),
            # T90 came before the moment, so only the remaining hours are forecast.
            event("2025-03-01 10:00", 6, restored_at=pd.Timestamp("2025-03-01 11:30")),
            # T90 never came, so the search end is a lower bound.
            event("2025-04-01 10:00", 6, restored_at=None, t90_reached=False),
        ]
    )
    df = prepare(frame, CFG, DATA_END)
    assert list(df["split"]) == [
        "train",
        "tune",
        "calibrate",
        "none",
        "test",
        "test",
        "test",
        "test",
    ]
    assert list(df["is_suspect"]) == [False, False, False, True, True, False, False, False]
    assert list(df["remaining_hours"]) == [3, 3, 3, 3, 3, 2, 4, 4]
    assert list(df["remaining_observed"]) == [True] * 5 + [False, True, True]
    assert list(df["t90_in_scope"])[-2:] == [False, True]
    assert list(df["t90_observed"])[-2:] == [False, False]
    assert df["t90_hours"].iloc[0] == 1
    assert df["t90_hours"].iloc[-1] == 9


def test_design_maps_rare_and_unseen_levels() -> None:
    rows = [event("2022-03-01 10:00", 5) for _ in range(3)]
    rows.append(event("2022-03-02 10:00", 5, storm_type_so_far="Hail", out_hour_before=None))
    train = prepare(pd.DataFrame(rows), CFG, DATA_END)
    spec = design_spec(train, CFG)
    assert spec["levels"]["storm_type_so_far"] == ["Thunderstorm Wind", "other"]
    assert "log_out_hour_before" in spec["missing"]

    new = prepare(
        pd.DataFrame([event("2025-03-01 10:00", 5, storm_type_so_far="Tornado", state_abbr="OK")]),
        CFG,
        DATA_END,
    )
    x = design(new, spec, impute=False)
    other = spec["columns"].index("storm_type_so_far__other")
    texas = spec["columns"].index("state_abbr__tx")
    assert x.shape == (1, len(spec["columns"]))
    assert (x[0, other], x[0, texas]) == (1, 0)
    imputed = design(train, spec, impute=True)
    assert imputed.shape[1] == len(spec["columns"]) + len(spec["missing"])
    assert not np.isnan(imputed).any()


def test_conformal_shifts_reach_the_coverage() -> None:
    rng = np.random.default_rng(1)
    y = rng.normal(size=999)
    q10, q90 = np.full(999, -0.5), np.full(999, 0.5)
    low, high = conformal_shifts(y, q10, q90, 0.9)
    assert np.mean(y <= q90 + high) >= 0.9
    assert np.mean(y >= q10 + low) >= 0.9
    # k is the 900th of 999 sorted residuals, so exactly that many sit at or under p90.
    assert np.sum(y <= q90 + high) == 900


def test_calibrated_quantiles_never_cross() -> None:
    raw = np.array([[1.0, 2.0, 3.0], [1.0, 2.0, 3.0]])
    out = calibrated(raw, (1.5, -1.5))
    assert (out[:, 0] <= out[:, 1]).all() and (out[:, 1] <= out[:, 2]).all()
    assert out[0].tolist() == [2.0, 2.0, 2.0]


def test_group_shifts_cover_each_storm_type() -> None:
    rng = np.random.default_rng(2)
    # Wind events run longer than the raw p90 promises, rain events shorter. One shift for both
    # would cover the pair but neither type.
    y = np.concatenate([rng.normal(1.0, 1, 500), rng.normal(-1.0, 1, 500), rng.normal(0, 1, 20)])
    storms = np.array(["wind"] * 500 + ["rain"] * 500 + ["hail"] * 20)
    raw = np.tile([-1.0, 0.0, 1.0], (len(y), 1))
    groups = group_shifts(y, raw, storms, 0.9, 100)
    assert set(groups) == {"rain", "wind"}
    assert groups["wind"][2] == 500
    overall = (-9.0, 9.0)
    per_row = row_shifts(storms, overall, groups)
    out = calibrated(raw, per_row)
    for storm in ("wind", "rain"):
        rows = storms == storm
        assert np.mean(y[rows] <= out[rows, 2]) >= 0.9
        assert np.mean(y[rows] >= out[rows, 0]) >= 0.9
    # Hail has too few events, so it falls back to the overall shifts.
    assert (per_row[storms == "hail"] == overall).all()


def test_onnx_export_matches_lightgbm(tmp_path, monkeypatch) -> None:
    pytest.importorskip("onnxruntime")
    rows = [
        event(f"2022-0{1 + i % 9}-1{i % 9} 10:00", 3 + i % 7, out_hour_before=None if i % 4 else 5)
        for i in range(200)
    ]
    df = prepare(pd.DataFrame(rows), CFG, DATA_END)
    spec = design_spec(df, CFG)
    x = design(df, spec, impute=False)
    y = np.log(df["remaining_hours"].to_numpy())
    params = {"objective": "quantile", "verbose": -1, "min_child_samples": 5, "num_leaves": 7}
    boosters = [lgb.train({**params, "alpha": a}, lgb.Dataset(x, y), 20) for a in (0.1, 0.5, 0.9)]
    trained = {
        name: {"spec": spec, "fitted": {"lightgbm": boosters}} for name in ("remaining", "t90")
    }
    monkeypatch.setattr("forecast_restoration.MODEL_DIR", tmp_path)

    class Quiet:
        def info(self, message: str) -> None:
            pass

    gaps = export_models(trained, df, CFG, Quiet())
    assert max(gaps.values()) < 1e-4
    assert len(list(tmp_path.glob("*.onnx"))) == 6
