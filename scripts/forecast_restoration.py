"""Train the restoration forecast and score it once on the test year (D-133 to D-139).

Two hours after an outage event starts, each model predicts how many more hours the event lasts
and how many hours until 90% of its peak is back (T90). The features come from the
fct_restoration_features mart, which holds only what was known at that moment (D-134, D-135).

Without --final the run trains on the training years, tunes on the odd ISO weeks of the
calibration year, calibrates on its even weeks and reports on the tuning weeks. It never reads
the test year. Each storm type with enough calibration events gets its own conformal shift, the
rest take the shift of all events (D-140). --final also scores the test year and writes these.
  workspace.outages_marts.fct_restoration_predictions  one row per test event and model
  docs/forecast/permutation_importance.csv             what the LightGBM p50 models rely on
  docs/forecast/training_summary.csv                   rows, chosen settings and conformal shifts
  docs/forecast/group_shifts.csv                       conformal shifts per storm type
  docs/forecast/model_spec.json                        inputs of the exported models
  build/forecast/                                      LightGBM text and ONNX models, not committed

Usage:
    uv run python scripts/forecast_restoration.py
    uv run python scripts/forecast_restoration.py --final
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import re
import sys
from pathlib import Path
from statistics import NormalDist

import lightgbm as lgb
import numpy as np
import pandas as pd
import xgboost as xgb
from databricks import sql
from databricks.sdk import WorkspaceClient
from run_databricks import connection_values
from run_log import RunLog, format_table
from sklearn.ensemble import RandomForestRegressor
from sklearn.linear_model import Ridge
from sql_params import PROJECT_ROOT, load_config

MARTS = "workspace.outages_marts"
FORECAST_DOCS = PROJECT_ROOT / "docs" / "forecast"
MODEL_DIR = PROJECT_ROOT / "build" / "forecast"
TARGETS = ["remaining", "t90"]
MODELS = ["baseline", "ridge", "random_forest", "lightgbm", "xgboost_aft"]
QUANTILES = (0.1, 0.5, 0.9)
THREADS = 8
SPLITS = ("train", "tune", "calibrate", "test", "none")
TIMESTAMPS = ["event_start", "prediction_at", "event_end", "restored_at", "t90_search_end"]
CATEGORIES = ["storm_type_so_far", "census_region", "state_abbr", "geography_type"]
NUMBERS = [
    "county_customers",
    "event_threshold",
    "prediction_month",
    "prediction_hour_utc",
    "readings_so_far",
    "slots_above_threshold",
    "out_at_start",
    "out_hour_before",
    "out_last_slot",
    "peak_so_far",
    "peak_share_so_far",
    "last_share_of_peak",
    "hours_since_peak",
    "customer_hours_so_far",
    "other_counties_out",
    "storms_so_far",
    "past_events",
    "past_long_events",
    "past_mean_log_remaining_hours",
    "past_mean_log_t90_hours",
    "hours_since_last_event",
    "duration_hours",
    "empty_hours",
]
# Raw inputs that are permuted together, because one cannot change without the other.
FEATURE_GROUPS = {
    "county size": ["county_customers", "event_threshold"],
    "census region": ["census_region"],
    "state": ["state_abbr"],
    "geography type": ["geography_type"],
    "month": ["prediction_month"],
    "hour of day": ["prediction_hour_utc"],
    "readings so far": ["readings_so_far"],
    "slots above threshold": ["slots_above_threshold"],
    "out at start": ["out_at_start"],
    "out an hour before": ["out_hour_before"],
    "out at the last slot": ["out_last_slot"],
    "peak so far": ["peak_so_far", "peak_share_so_far"],
    "last share of peak": ["last_share_of_peak"],
    "hours since peak": ["hours_since_peak"],
    "customer-hours so far": ["customer_hours_so_far"],
    "other counties out": ["other_counties_out"],
    "storm type so far": ["storm_type_so_far"],
    "storms so far": ["storms_so_far"],
    "past events": ["past_events", "past_long_events"],
    "past remaining hours": ["past_mean_log_remaining_hours"],
    "past T90 hours": ["past_mean_log_t90_hours"],
    "hours since last event": ["hours_since_last_event"],
}
LOAD_SQL = """
SELECT
    f.*,
    o.duration_hours,
    o.event_end,
    o.restored_at,
    o.t90_reached,
    o.t90_search_end,
    o.empty_hours,
    o.possible_frozen_feed
FROM {marts}.fct_restoration_features AS f
INNER JOIN {marts}.fct_outage_events AS o
    ON f.event_id = o.event_id
WHERE o.duration_hours > {hours} AND f.county_customers IS NOT NULL AND f.year IN ({years})
ORDER BY f.event_id
"""


def connect():
    host, http_path, token = connection_values()
    return sql.connect(server_hostname=host, http_path=http_path, access_token=token)


def load_events(cursor, cfg: dict, years: list[int]) -> tuple[pd.DataFrame, pd.Timestamp]:
    # The boosted models depend on row order, and a rebuilt table can return its rows in a new
    # order, so the query sorts them (D-140).
    cursor.execute("SET TIME ZONE 'UTC'")
    cursor.execute(
        LOAD_SQL.format(
            marts=MARTS,
            hours=cfg["forecast"]["prediction_hours"],
            years=", ".join(str(y) for y in years),
        )
    )
    frame = cursor.fetchall_arrow().to_pandas()
    # The last search end of all is the end of the data, so an event that ends there is cut off.
    cursor.execute(f"SELECT MAX(t90_search_end) FROM {MARTS}.fct_outage_events")
    data_end = pd.Timestamp(cursor.fetchone()[0]).tz_localize(None)
    return frame, data_end


def naive_utc(column: pd.Series) -> pd.Series:
    column = pd.to_datetime(column)
    return column.dt.tz_convert("UTC").dt.tz_localize(None) if column.dt.tz else column


def prepare(frame: pd.DataFrame, cfg: dict, data_end: pd.Timestamp) -> pd.DataFrame:
    """Targets, censoring, the suspect flag and the split of every event in scope."""
    fc = cfg["forecast"]
    df = frame.copy()
    for column in TIMESTAMPS:
        df[column] = naive_utc(df[column])
    # Databricks returns DECIMAL columns as Python decimals.
    for column in NUMBERS:
        df[column] = pd.to_numeric(df[column]).astype(float)

    df["remaining_hours"] = df["duration_hours"].astype(float) - fc["prediction_hours"]
    df["remaining_observed"] = df["event_end"] < data_end
    to_t90 = (df["restored_at"] - df["prediction_at"]).dt.total_seconds() / 3600
    to_search_end = (df["t90_search_end"] - df["prediction_at"]).dt.total_seconds() / 3600
    reached = df["t90_reached"].astype(bool)
    # T90 that came at or before the moment cannot be forecast (D-133).
    df["t90_in_scope"] = ~reached | (to_t90 > 0)
    df["t90_observed"] = reached & df["t90_in_scope"]
    df["t90_hours"] = to_t90.where(reached, to_search_end)
    df["is_suspect"] = df["possible_frozen_feed"].astype(bool) | (df["empty_hours"] > 0)

    week = df["event_start"].dt.isocalendar().week.astype(int)
    year = df["year"].astype(int)
    split = np.select(
        [
            year.isin(fc["train_years"]),
            (year == fc["calibration_year"]) & (week % 2 == 1),
            year == fc["calibration_year"],
            year == fc["test_year"],
        ],
        ["train", "tune", "calibrate", "test"],
        default="none",
    )
    # Suspect events teach and calibrate nothing (D-136). The test year keeps them, flagged.
    df["split"] = np.where(df["is_suspect"] & (split != "test"), "none", split)
    return df


def target(df: pd.DataFrame, name: str) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Hours, whether they were observed, and whether the event is in scope for the target."""
    if name == "remaining":
        in_scope = np.ones(len(df), dtype=bool)
        return df["remaining_hours"].to_numpy(), df["remaining_observed"].to_numpy(), in_scope
    return df["t90_hours"].to_numpy(), df["t90_observed"].to_numpy(), df["t90_in_scope"].to_numpy()


def slug(text: str) -> str:
    return re.sub(r"\W+", "_", str(text).lower()).strip("_")


def design_spec(train: pd.DataFrame, cfg: dict) -> dict:
    counts = train["storm_type_so_far"].value_counts()
    storm_levels = sorted(counts[counts >= cfg["forecast"]["min_type_events"]].index)
    levels = {"storm_type_so_far": storm_levels + ["other"]}
    for column in CATEGORIES[1:]:
        levels[column] = sorted(train[column].dropna().unique())
    numeric = numeric_features(train)
    columns = list(numeric.columns) + [
        f"{column}__{slug(level)}" for column, values in levels.items() for level in values
    ]
    return {
        "levels": levels,
        "columns": columns,
        "medians": {c: float(numeric[c].median()) for c in numeric.columns},
        "missing": [c for c in numeric.columns if numeric[c].isna().any()],
    }


def numeric_features(df: pd.DataFrame) -> pd.DataFrame:
    log1p = np.log1p
    out = pd.DataFrame(index=df.index)
    out["log_customers"] = np.log(df["county_customers"].astype(float))
    out["log_threshold"] = np.log(df["event_threshold"].astype(float))
    out["readings_so_far"] = df["readings_so_far"].astype(float)
    out["slots_above_threshold"] = df["slots_above_threshold"].astype(float)
    for column in ["out_at_start", "out_hour_before", "out_last_slot", "peak_so_far"]:
        out[f"log_{column}"] = log1p(df[column].astype(float))
    out["growth_last_hour"] = out["log_out_last_slot"] - out["log_out_hour_before"]
    out["growth_since_start"] = out["log_out_last_slot"] - out["log_out_at_start"]
    out["peak_share_so_far"] = df["peak_share_so_far"].astype(float)
    out["last_share_of_peak"] = df["last_share_of_peak"].astype(float)
    out["hours_since_peak"] = df["hours_since_peak"].astype(float)
    out["log_customer_hours_so_far"] = log1p(df["customer_hours_so_far"].astype(float))
    out["log_other_counties_out"] = log1p(df["other_counties_out"].astype(float))
    out["storms_so_far"] = df["storms_so_far"].astype(float)
    past = df["past_events"].astype(float)
    out["log_past_events"] = log1p(past)
    out["past_long_share"] = df["past_long_events"].astype(float) / past.where(past > 0)
    out["past_mean_log_remaining_hours"] = df["past_mean_log_remaining_hours"].astype(float)
    out["past_mean_log_t90_hours"] = df["past_mean_log_t90_hours"].astype(float)
    out["log_hours_since_last_event"] = log1p(df["hours_since_last_event"].astype(float))
    month = 2 * math.pi * (df["prediction_month"].astype(float) - 1) / 12
    hour = 2 * math.pi * df["prediction_hour_utc"].astype(float) / 24
    out["month_sin"], out["month_cos"] = np.sin(month), np.cos(month)
    out["hour_sin"], out["hour_cos"] = np.sin(hour), np.cos(hour)
    return out


def design(df: pd.DataFrame, spec: dict, impute: bool) -> np.ndarray:
    """The model matrix. Trees take missing values as they are, Ridge and the forest get the
    training median and a flag."""
    numeric = numeric_features(df)
    parts = [numeric]
    storm = df["storm_type_so_far"].where(
        df["storm_type_so_far"].isin(spec["levels"]["storm_type_so_far"]), "other"
    )
    for column, values in spec["levels"].items():
        source = storm if column == "storm_type_so_far" else df[column]
        parts.append(
            pd.DataFrame(
                {f"{column}__{slug(v)}": (source == v).astype(float) for v in values},
                index=df.index,
            )
        )
    matrix = pd.concat(parts, axis=1)[spec["columns"]]
    if impute:
        flags = matrix[spec["missing"]].isna().astype(float).add_suffix("__missing")
        matrix = pd.concat([matrix.fillna(spec["medians"]), flags], axis=1)
    return matrix.to_numpy(dtype=float)


def pinball(y: np.ndarray, q: np.ndarray, alpha: float) -> float:
    diff = y - q
    return float(np.mean(np.maximum(alpha * diff, (alpha - 1) * diff)))


def residual_quantiles(y: np.ndarray, fitted: np.ndarray) -> tuple[float, float]:
    low, high = np.quantile(y - fitted, [QUANTILES[0], QUANTILES[2]])
    return float(low), float(high)


def fit_baseline(train: pd.DataFrame, y: np.ndarray, cfg: dict) -> dict:
    """Quantiles of log hours per storm type and region, falling back to the storm type, then
    every event, when a group is thin."""
    frame = pd.DataFrame(
        {"storm": train["storm_type_so_far"], "region": train["census_region"], "y": y}
    )
    floor = cfg["forecast"]["baseline_min_events"]

    def table(keys: list[str]) -> dict:
        grouped = frame.groupby(keys)["y"]
        sizes = grouped.size()
        quantiles = grouped.quantile(list(QUANTILES)).unstack()
        return {
            key if isinstance(key, tuple) else (key,): tuple(quantiles.loc[key])
            for key in sizes[sizes >= floor].index
        }

    return {
        "pair": table(["storm", "region"]),
        "storm": table(["storm"]),
        "all": tuple(np.quantile(y, QUANTILES)),
    }


def predict_baseline(df: pd.DataFrame, fitted: dict) -> np.ndarray:
    rows = []
    for storm, region in zip(df["storm_type_so_far"], df["census_region"], strict=True):
        rows.append(
            fitted["pair"].get((storm, region)) or fitted["storm"].get((storm,)) or fitted["all"]
        )
    return np.array(rows, dtype=float)


def fit_ridge(x_train, y_train, x_tune, y_tune, cfg: dict) -> tuple[dict, str, float]:
    mean, scale = x_train.mean(axis=0), x_train.std(axis=0)
    scale[scale == 0] = 1
    best = None
    for alpha in cfg["forecast"]["ridge"]["alpha"]:
        model = Ridge(alpha=alpha).fit((x_train - mean) / scale, y_train)
        error = float(np.mean(np.abs(model.predict((x_tune - mean) / scale) - y_tune)))
        if best is None or error < best[2]:
            best = (model, alpha, error)
    model, alpha, error = best
    fitted = model.predict((x_train - mean) / scale)
    low, high = residual_quantiles(y_train, fitted)
    return (
        {"model": model, "mean": mean, "scale": scale, "low": low, "high": high},
        (f"alpha={alpha}"),
        error,
    )


def predict_ridge(fitted: dict, x: np.ndarray) -> np.ndarray:
    p50 = fitted["model"].predict((x - fitted["mean"]) / fitted["scale"])
    return np.column_stack([p50 + fitted["low"], p50, p50 + fitted["high"]])


def fit_forest(x_train, y_train, x_tune, y_tune, cfg: dict) -> tuple[dict, str, float]:
    rf = cfg["forecast"]["random_forest"]
    best = None
    for leaf in rf["min_samples_leaf"]:
        model = RandomForestRegressor(
            n_estimators=rf["n_estimators"],
            min_samples_leaf=leaf,
            max_features=rf["max_features"],
            max_samples=rf["max_samples"],
            oob_score=True,
            n_jobs=THREADS,
            random_state=cfg["forecast"]["seed"],
        ).fit(x_train, y_train)
        error = float(np.mean(np.abs(model.predict(x_tune) - y_tune)))
        if best is None or error < best[2]:
            best = (model, leaf, error)
    model, leaf, error = best
    # Out-of-bag residuals, because the forest fits its own training rows too closely.
    low, high = residual_quantiles(y_train, model.oob_prediction_)
    return {"model": model, "low": low, "high": high}, f"min_samples_leaf={leaf}", error


def predict_forest(fitted: dict, x: np.ndarray) -> np.ndarray:
    p50 = fitted["model"].predict(x)
    return np.column_stack([p50 + fitted["low"], p50, p50 + fitted["high"]])


def fit_lightgbm(x_train, y_train, x_tune, y_tune, cfg: dict) -> tuple[list, str, float]:
    lc = cfg["forecast"]["lightgbm"]
    boosters, settings, p50_error = [], [], None
    for alpha in QUANTILES:
        best = None
        for leaves in lc["num_leaves"]:
            params = {
                "objective": "quantile",
                "alpha": alpha,
                "learning_rate": lc["learning_rate"],
                "num_leaves": leaves,
                "min_child_samples": lc["min_child_samples"],
                "seed": cfg["forecast"]["seed"],
                "deterministic": True,
                "num_threads": THREADS,
                "verbose": -1,
            }
            booster = lgb.train(
                params,
                lgb.Dataset(x_train, y_train),
                num_boost_round=lc["n_estimators"],
                valid_sets=[lgb.Dataset(x_tune, y_tune)],
                callbacks=[lgb.early_stopping(lc["early_stopping_rounds"], verbose=False)],
            )
            loss = pinball(y_tune, booster.predict(x_tune), alpha)
            if best is None or loss < best[2]:
                best = (booster, leaves, loss)
        booster, leaves, _ = best
        # Keep only the trees up to the best round, so the saved and exported model is the one
        # that was scored.
        trimmed = lgb.Booster(
            model_str=booster.model_to_string(num_iteration=booster.best_iteration)
        )
        boosters.append(trimmed)
        settings.append(f"p{int(alpha * 100)} num_leaves={leaves} rounds={booster.best_iteration}")
        if alpha == 0.5:
            p50_error = float(np.mean(np.abs(trimmed.predict(x_tune) - y_tune)))
    return boosters, ", ".join(settings), p50_error


def predict_lightgbm(boosters: list, x: np.ndarray) -> np.ndarray:
    return np.column_stack([b.predict(x) for b in boosters])


def aft_bounds(hours: np.ndarray, observed: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    return hours, np.where(observed, hours, np.inf)


def fit_aft(train_set, tune_set, cfg: dict) -> tuple[dict, str, float]:
    """XGBoost AFT on hours after the moment, so every event is taken as lasting two hours
    already. Events that never reach T90 are right censored at the end of the search."""
    ac = cfg["forecast"]["xgboost_aft"]
    (x_train, h_train, o_train), (x_tune, h_tune, o_tune) = train_set, tune_set
    dtrain = xgb.DMatrix(x_train)
    dtrain.set_float_info("label_lower_bound", aft_bounds(h_train, o_train)[0])
    dtrain.set_float_info("label_upper_bound", aft_bounds(h_train, o_train)[1])
    dtune = xgb.DMatrix(x_tune)
    dtune.set_float_info("label_lower_bound", aft_bounds(h_tune, o_tune)[0])
    dtune.set_float_info("label_upper_bound", aft_bounds(h_tune, o_tune)[1])
    best = None
    for distribution in ac["distribution"]:
        for scale in ac["distribution_scale"]:
            params = {
                "objective": "survival:aft",
                "eval_metric": "aft-nloglik",
                "aft_loss_distribution": distribution,
                "aft_loss_distribution_scale": scale,
                "learning_rate": ac["learning_rate"],
                "max_depth": ac["max_depth"],
                "tree_method": "hist",
                "seed": cfg["forecast"]["seed"],
                "nthread": THREADS,
            }
            booster = xgb.train(
                params,
                dtrain,
                num_boost_round=ac["num_boost_round"],
                evals=[(dtune, "tune")],
                early_stopping_rounds=ac["early_stopping_rounds"],
                verbose_eval=False,
            )
            if best is None or booster.best_score < best[0]["score"]:
                best = (
                    {"score": booster.best_score, "distribution": distribution, "scale": scale},
                    booster,
                )
    chosen, booster = best
    fitted = {"booster": booster, **chosen}
    p50 = predict_aft(fitted, x_tune)[:, 1]
    error = float(np.mean(np.abs(p50 - np.log(h_tune))[o_tune]))
    setting = (
        f"{chosen['distribution']} scale={chosen['scale']} rounds={booster.best_iteration + 1}"
    )
    return fitted, setting, error


def predict_aft(fitted: dict, x: np.ndarray) -> np.ndarray:
    booster = fitted["booster"]
    margin = booster.predict(
        xgb.DMatrix(x), output_margin=True, iteration_range=(0, booster.best_iteration + 1)
    )
    if fitted["distribution"] == "normal":
        z = np.array([NormalDist().inv_cdf(q) for q in QUANTILES])
    else:
        z = np.log(np.array(QUANTILES) / (1 - np.array(QUANTILES)))
    return margin[:, None] + fitted["scale"] * z[None, :]


def conformal_shifts(y: np.ndarray, q10: np.ndarray, q90: np.ndarray, coverage: float):
    """One-sided split conformal shifts on log hours, so p90 sits above and p10 below the
    coverage share of calibration events."""
    n = len(y)
    k = min(n, math.ceil((n + 1) * coverage))
    high = float(np.sort(y - q90)[k - 1])
    low = -float(np.sort(q10 - y)[k - 1])
    return low, high


def group_shifts(
    y: np.ndarray, raw: np.ndarray, storms: np.ndarray, coverage: float, min_events: int
) -> dict[str, tuple[float, float, int]]:
    """Mondrian conformal shifts, one pair per storm type with at least min_events calibration
    events, and how many events set them."""
    shifts = {}
    for storm in sorted(set(storms)):
        rows = storms == storm
        if rows.sum() >= min_events:
            low, high = conformal_shifts(y[rows], raw[rows, 0], raw[rows, 2], coverage)
            shifts[storm] = (low, high, int(rows.sum()))
    return shifts


def row_shifts(storms: np.ndarray, overall: tuple[float, float], groups: dict) -> np.ndarray:
    """The p10 and p90 shift of each event, its storm type's when it has one."""
    return np.array([groups[s][:2] if s in groups else overall for s in storms], dtype=float)


def calibrated(raw: np.ndarray, shifts) -> np.ndarray:
    """shifts is one (p10, p90) pair for every row, or one pair per row."""
    low, high = np.asarray(shifts, dtype=float).T
    p10 = np.minimum(raw[:, 0] + low, raw[:, 1])
    p90 = np.maximum(raw[:, 2] + high, raw[:, 1])
    return np.column_stack([p10, raw[:, 1], p90])


def scores(hours: np.ndarray, log_q: np.ndarray) -> dict:
    q = np.exp(log_q)
    return {
        "events": len(hours),
        "median_abs_error_hours": float(np.median(np.abs(q[:, 1] - hours))),
        "mean_abs_log_error": float(np.mean(np.abs(log_q[:, 1] - np.log(hours)))),
        "p90_coverage": float(np.mean(hours <= q[:, 2])),
        "interval_coverage": float(np.mean((hours >= q[:, 0]) & (hours <= q[:, 2]))),
        "median_width_hours": float(np.median(q[:, 2] - q[:, 0])),
    }


def train_target(df: pd.DataFrame, name: str, cfg: dict, log: RunLog) -> dict:
    """Fit, tune and calibrate every model for one target."""
    hours, observed, in_scope = target(df, name)
    rows = {s: (df["split"].to_numpy() == s) & in_scope for s in ("train", "tune", "calibrate")}
    known = {s: rows[s] & observed for s in rows}
    spec = design_spec(df[known["train"]], cfg)
    x = {s: design(df[rows[s]], spec, impute=False) for s in rows}
    xi = {s: design(df[known[s]], spec, impute=True) for s in rows}
    xk = {s: design(df[known[s]], spec, impute=False) for s in rows}
    y = {s: np.log(hours[known[s]]) for s in rows}

    fitted, raw_tune, raw_cal, settings, tune_errors = {}, {}, {}, {}, {}
    with log.step(f"{name} baseline") as step:
        fitted["baseline"] = fit_baseline(df[known["train"]], y["train"], cfg)
        settings["baseline"] = f"min {cfg['forecast']['baseline_min_events']} events per group"
        for s, out in (("tune", raw_tune), ("calibrate", raw_cal)):
            out["baseline"] = predict_baseline(df[known[s]], fitted["baseline"])
        step.rows = int(known["train"].sum())
    with log.step(f"{name} ridge") as step:
        fitted["ridge"], settings["ridge"], _ = fit_ridge(
            xi["train"], y["train"], xi["tune"], y["tune"], cfg
        )
        raw_tune["ridge"] = predict_ridge(fitted["ridge"], xi["tune"])
        raw_cal["ridge"] = predict_ridge(fitted["ridge"], xi["calibrate"])
        step.rows = int(known["train"].sum())
    with log.step(f"{name} random forest") as step:
        fitted["random_forest"], settings["random_forest"], _ = fit_forest(
            xi["train"], y["train"], xi["tune"], y["tune"], cfg
        )
        raw_tune["random_forest"] = predict_forest(fitted["random_forest"], xi["tune"])
        raw_cal["random_forest"] = predict_forest(fitted["random_forest"], xi["calibrate"])
        step.rows = int(known["train"].sum())
    with log.step(f"{name} lightgbm") as step:
        fitted["lightgbm"], settings["lightgbm"], _ = fit_lightgbm(
            xk["train"], y["train"], xk["tune"], y["tune"], cfg
        )
        raw_tune["lightgbm"] = predict_lightgbm(fitted["lightgbm"], xk["tune"])
        raw_cal["lightgbm"] = predict_lightgbm(fitted["lightgbm"], xk["calibrate"])
        step.rows = int(known["train"].sum())
    with log.step(f"{name} xgboost aft") as step:
        fitted["xgboost_aft"], settings["xgboost_aft"], _ = fit_aft(
            (x["train"], hours[rows["train"]], observed[rows["train"]]),
            (x["tune"], hours[rows["tune"]], observed[rows["tune"]]),
            cfg,
        )
        raw_tune["xgboost_aft"] = predict_aft(fitted["xgboost_aft"], xk["tune"])
        raw_cal["xgboost_aft"] = predict_aft(fitted["xgboost_aft"], xk["calibrate"])
        step.rows = int(rows["train"].sum())

    coverage = cfg["forecast"]["coverage"]
    storms = {s: df.loc[known[s], "storm_type_so_far"].to_numpy() for s in ("tune", "calibrate")}
    shifts, groups, single_tune, by_storm = {}, {}, {}, []
    for model in MODELS:
        shifts[model] = conformal_shifts(
            y["calibrate"], raw_cal[model][:, 0], raw_cal[model][:, 2], coverage
        )
        groups[model] = group_shifts(
            y["calibrate"],
            raw_cal[model],
            storms["calibrate"],
            coverage,
            cfg["forecast"]["mondrian_min_events"],
        )
        single = calibrated(raw_tune[model], shifts[model])
        mondrian = calibrated(
            raw_tune[model], row_shifts(storms["tune"], shifts[model], groups[model])
        )
        tune_errors[model] = scores(np.exp(y["tune"]), mondrian)
        single_tune[model] = scores(np.exp(y["tune"]), single)
        if model == "lightgbm":
            for storm in groups[model]:
                group = storms["tune"] == storm
                by_storm.append(
                    (
                        storm,
                        int(group.sum()),
                        f"{np.mean(y['tune'][group] <= single[group, 2]):.3f}",
                        f"{np.mean(y['tune'][group] <= mondrian[group, 2]):.3f}",
                    )
                )
    counts = {s: int(rows[s].sum()) for s in rows}
    counts.update({f"{s}_observed": int(known[s].sum()) for s in rows})
    return {
        "spec": spec,
        "fitted": fitted,
        "settings": settings,
        "shifts": shifts,
        "groups": groups,
        "tune": tune_errors,
        "single_tune": single_tune,
        "tune_by_storm": by_storm,
        "counts": counts,
    }


def predict(trained: dict, model: str, df: pd.DataFrame) -> np.ndarray:
    spec, fitted = trained["spec"], trained["fitted"][model]
    if model == "baseline":
        return predict_baseline(df, fitted)
    if model == "ridge":
        return predict_ridge(fitted, design(df, spec, impute=True))
    if model == "random_forest":
        return predict_forest(fitted, design(df, spec, impute=True))
    if model == "lightgbm":
        return predict_lightgbm(fitted, design(df, spec, impute=False))
    return predict_aft(fitted, design(df, spec, impute=False))


def size_band(peak: pd.Series, bands: list[int]) -> pd.Series:
    low, high = bands
    labels = [f"under {low:,}", f"{low:,} to {high - 1:,}", f"{high:,} or more"]
    return pd.Series(
        np.select([peak.fillna(0) < low, peak < high], labels[:2], labels[2]), index=peak.index
    )


def prediction_rows(test: pd.DataFrame, trained: dict, cfg: dict) -> pd.DataFrame:
    base = pd.DataFrame(
        {
            "event_id": test["event_id"],
            "fips_code": test["fips_code"],
            "state_abbr": test["state_abbr"],
            "year": test["year"].astype(int),
            "event_start": test["event_start"],
            "prediction_at": test["prediction_at"],
            "is_suspect": test["is_suspect"],
            "storm_type_so_far": test["storm_type_so_far"],
            "census_region": test["census_region"],
            "peak_so_far": test["peak_so_far"],
            "size_band": size_band(test["peak_so_far"], cfg["forecast"]["size_bands"]),
            "actual_remaining_hours": test["remaining_hours"],
            "remaining_observed": test["remaining_observed"],
            "t90_in_scope": test["t90_in_scope"],
            "actual_hours_to_t90": test["t90_hours"].where(test["t90_in_scope"]),
            "t90_observed": test["t90_observed"],
        }
    )
    frames = []
    for model in MODELS:
        frame = base.copy()
        frame.insert(6, "model", model)
        for name in TARGETS:
            raw = predict(trained[name], model, test)
            overall = trained[name]["shifts"][model]
            per_event = row_shifts(
                test["storm_type_so_far"].to_numpy(), overall, trained[name]["groups"][model]
            )
            final = np.exp(calibrated(raw, per_event))
            single = np.exp(calibrated(raw, overall))
            keep = np.ones(len(test), dtype=bool) if name == "remaining" else test["t90_in_scope"]
            prefix = "remaining" if name == "remaining" else "t90"
            for i, q in enumerate(("p10", "p50", "p90")):
                frame[f"{prefix}_{q}"] = np.where(keep, final[:, i], np.nan)
            frame[f"{prefix}_p10_raw"] = np.where(keep, np.exp(raw[:, 0]), np.nan)
            frame[f"{prefix}_p90_raw"] = np.where(keep, np.exp(raw[:, 2]), np.nan)
            frame[f"{prefix}_p10_single_shift"] = np.where(keep, single[:, 0], np.nan)
            frame[f"{prefix}_p90_single_shift"] = np.where(keep, single[:, 2], np.nan)
        frames.append(frame)
    return pd.concat(frames, ignore_index=True)


def permutation_importance(test: pd.DataFrame, trained: dict, cfg: dict) -> list[tuple]:
    """Rise in mean absolute log error of the LightGBM p50 when one input is shuffled across
    the clean test events."""
    rng = np.random.default_rng(cfg["forecast"]["seed"])
    repeats = cfg["forecast"]["permutation_repeats"]
    rows = []
    for name in TARGETS:
        hours, observed, in_scope = target(test, name)
        keep = observed & in_scope & ~test["is_suspect"].to_numpy()
        events = test[keep].reset_index(drop=True)
        truth = np.log(hours[keep])
        booster = trained[name]["fitted"]["lightgbm"][1]
        spec = trained[name]["spec"]

        def error(frame: pd.DataFrame, booster=booster, spec=spec, truth=truth) -> float:
            return float(np.mean(np.abs(booster.predict(design(frame, spec, False)) - truth)))

        reference = error(events)
        for group, columns in FEATURE_GROUPS.items():
            rises = []
            for _ in range(repeats):
                order = rng.permutation(len(events))
                shuffled = events.copy()
                for column in columns:
                    shuffled[column] = events[column].to_numpy()[order]
                rises.append(error(shuffled) - reference)
            rows.append((name, group, float(np.mean(rises)), float(np.std(rises))))
    return sorted(rows, key=lambda r: (r[0], -r[2], r[1]))


def write_csv(path: Path, header: list[str], rows: list[tuple]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh, lineterminator="\n")
        writer.writerow(header)
        writer.writerows(rows)


def training_rows(trained: dict) -> list[tuple]:
    rows = []
    for name in TARGETS:
        counts = trained[name]["counts"]
        for model in MODELS:
            low, high = trained[name]["shifts"][model]
            rows.append(
                (
                    name,
                    model,
                    trained[name]["settings"][model],
                    counts["train_observed"] if model != "xgboost_aft" else counts["train"],
                    counts["tune_observed"] if model != "xgboost_aft" else counts["tune"],
                    counts["calibrate_observed"],
                    f"{math.exp(low):.3f}",
                    f"{math.exp(high):.3f}",
                )
            )
    return rows


def write_predictions(predictions: pd.DataFrame, cfg: dict, cursor, log: RunLog) -> None:
    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    local = MODEL_DIR / "restoration_predictions.parquet"
    # Times marked as UTC load as TIMESTAMP, like every other mart, not TIMESTAMP_NTZ.
    utc = {c: predictions[c].dt.tz_localize("UTC") for c in ("event_start", "prediction_at")}
    predictions.assign(**utc).to_parquet(local, index=False)
    volume_file = f"{cfg['databricks']['volume_path']}/forecast/{local.name}"
    host, _, token = connection_values()
    workspace = WorkspaceClient(host=f"https://{host}", token=token, auth_type="pat")
    with local.open("rb") as fh:
        workspace.files.upload(volume_file, fh, overwrite=True)
    columns = ", ".join(predictions.columns)
    cursor.execute(
        f"CREATE OR REPLACE TABLE {MARTS}.fct_restoration_predictions AS "
        f"SELECT {columns} FROM parquet.`{volume_file}`"
    )
    cursor.execute(
        f"COMMENT ON TABLE {MARTS}.fct_restoration_predictions IS 'Restoration forecasts for "
        f"the test year, one row per event and model, with p10, p50, p90 and the actual hours "
        f"(D-138). Written by scripts/forecast_restoration.py --final.'"
    )
    cursor.execute(f"SELECT COUNT(*) FROM {MARTS}.fct_restoration_predictions")
    log.info(f"fct_restoration_predictions has {cursor.fetchone()[0]:,} rows")


def group_rows(trained: dict) -> list[tuple]:
    rows = []
    for name in TARGETS:
        for model in MODELS:
            groups = trained[name]["groups"][model]
            for storm, (low, high, n) in sorted(groups.items(), key=lambda g: (-g[1][2], g[0])):
                rows.append(
                    (name, model, storm, n, f"{math.exp(low):.3f}", f"{math.exp(high):.3f}")
                )
    return rows


def export_models(trained: dict, test: pd.DataFrame, cfg: dict, log: RunLog) -> dict:
    """Save the LightGBM models as text and ONNX, and check ONNX gives the same predictions."""
    # The ONNX packages are development dependencies, only this export needs them.
    import onnxruntime
    from onnxmltools import convert_lightgbm
    from onnxmltools.convert.common.data_types import FloatTensorType

    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    largest = {}
    for name in TARGETS:
        spec = trained[name]["spec"]
        x = design(test, spec, impute=False).astype(np.float32)
        for q, booster in zip(
            ("p10", "p50", "p90"), trained[name]["fitted"]["lightgbm"], strict=True
        ):
            stem = MODEL_DIR / f"lightgbm_{name}_{q}"
            booster.save_model(str(stem.with_suffix(".txt")))
            onnx_model = convert_lightgbm(
                booster, initial_types=[("features", FloatTensorType([None, x.shape[1]]))]
            )
            stem.with_suffix(".onnx").write_bytes(onnx_model.SerializeToString())
            session = onnxruntime.InferenceSession(onnx_model.SerializeToString())
            from_onnx = session.run(None, {"features": x})[0].ravel()
            largest[f"{name}_{q}"] = float(np.max(np.abs(from_onnx - booster.predict(x))))
    log.info(
        "Largest gap between ONNX and LightGBM on the test events, in log hours\n"
        + format_table(["model", "gap"], [(k, f"{v:.2e}") for k, v in largest.items()])
    )
    return largest


def model_spec(trained: dict, cfg: dict) -> dict:
    return {
        "prediction_hours": cfg["forecast"]["prediction_hours"],
        "output": "natural log of hours after the prediction moment, p10 p50 p90 models",
        "targets": {
            name: {
                "columns": trained[name]["spec"]["columns"],
                "levels": trained[name]["spec"]["levels"],
                "conformal_shift_p10": trained[name]["shifts"]["lightgbm"][0],
                "conformal_shift_p90": trained[name]["shifts"]["lightgbm"][1],
                "storm_type_shifts": {
                    storm: {"p10": low, "p90": high, "calibration_events": n}
                    for storm, (low, high, n) in trained[name]["groups"]["lightgbm"].items()
                },
                "models": [f"lightgbm_{name}_{q}.onnx" for q in ("p10", "p50", "p90")],
            }
            for name in TARGETS
        },
        "inputs": "see numeric_features in scripts/forecast_restoration.py, missing values as NaN",
        "shifts": "storm_type_so_far picks its storm type shifts, any other type the overall ones",
    }


def split_counts(part: pd.DataFrame, name: str) -> tuple:
    return (
        name,
        len(part),
        int(part["is_suspect"].sum()),
        int((~part["remaining_observed"]).sum()),
        int((~part["t90_in_scope"]).sum()),
        int((part["t90_in_scope"] & ~part["t90_observed"]).sum()),
    )


def report(trained: dict, log: RunLog) -> None:
    for name in TARGETS:
        counts = trained[name]["counts"]
        log.info(
            f"\n{name}: train {counts['train']:,} ({counts['train_observed']:,} observed), "
            f"tune {counts['tune']:,}, calibrate {counts['calibrate']:,}"
        )
        rows = []
        for model in MODELS:
            s = trained[name]["tune"][model]
            low, high = trained[name]["shifts"][model]
            rows.append(
                (
                    model,
                    trained[name]["settings"][model],
                    f"{s['median_abs_error_hours']:.2f}",
                    f"{s['mean_abs_log_error']:.3f}",
                    f"{trained[name]['single_tune'][model]['p90_coverage']:.3f}",
                    f"{s['p90_coverage']:.3f}",
                    f"{s['interval_coverage']:.3f}",
                    f"{s['median_width_hours']:.2f}",
                    f"{math.exp(low):.3f}",
                    f"{math.exp(high):.3f}",
                )
            )
        log.info(
            "Tuning weeks after the conformal shifts\n"
            + format_table(
                [
                    "model",
                    "setting",
                    "median abs error h",
                    "abs log error",
                    "p90 coverage one shift",
                    "p90 coverage by storm",
                    "p10-p90 coverage",
                    "median width h",
                    "p10 factor",
                    "p90 factor",
                ],
                rows,
            )
        )
        log.info(
            "LightGBM p90 coverage on the tuning weeks, storm types with their own shift\n"
            + format_table(
                ["storm type", "tune events", "one shift", "by storm"],
                trained[name]["tune_by_storm"],
            )
        )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--final", action="store_true", help="also score the test year and write the results"
    )
    args = parser.parse_args()
    cfg = load_config()
    fc = cfg["forecast"]
    years = [*fc["train_years"], fc["calibration_year"]] + ([fc["test_year"]] if args.final else [])
    log = RunLog("forecast_restoration")
    connection = connect()
    try:
        cursor = connection.cursor()
        with log.step("load features") as step:
            frame, data_end = load_events(cursor, cfg, years)
            df = prepare(frame, cfg, data_end)
            step.rows = len(df)
        log.info(
            format_table(
                ["split", "events", "suspect", "cut off", "T90 by the moment", "T90 not reached"],
                [split_counts(df[df["split"] == s], s) for s in SPLITS],
            )
        )
        trained = {name: train_target(df, name, cfg, log) for name in TARGETS}
        report(trained, log)
        if not args.final:
            return 0

        test = df[df["split"] == "test"].reset_index(drop=True)
        with log.step("score the test year") as step:
            predictions = prediction_rows(test, trained, cfg)
            step.rows = len(predictions)
        with log.step("fct_restoration_predictions") as step:
            write_predictions(predictions, cfg, cursor, log)
            step.rows = len(predictions)
        with log.step("permutation importance") as step:
            importance = permutation_importance(test, trained, cfg)
            write_csv(
                FORECAST_DOCS / "permutation_importance.csv",
                ["predicts", "feature", "log_error_rise", "log_error_rise_sd"],
                [(t, f, f"{m:.4f}", f"{s:.4f}") for t, f, m, s in importance],
            )
            step.rows = len(importance)
        write_csv(
            FORECAST_DOCS / "training_summary.csv",
            [
                "predicts",
                "model",
                "setting",
                "train_events",
                "tune_events",
                "calibration_events",
                "p10_factor",
                "p90_factor",
            ],
            training_rows(trained),
        )
        write_csv(
            FORECAST_DOCS / "group_shifts.csv",
            ["predicts", "model", "storm_type", "calibration_events", "p10_factor", "p90_factor"],
            group_rows(trained),
        )
        with log.step("export LightGBM to ONNX") as step:
            export_models(trained, test, cfg, log)
            spec = model_spec(trained, cfg)
            (FORECAST_DOCS / "model_spec.json").write_text(
                json.dumps(spec, indent=2) + "\n", encoding="utf-8", newline="\n"
            )
            step.rows = 2 * len(QUANTILES)
        return 0
    finally:
        connection.close()
        log.summary()


if __name__ == "__main__":
    sys.exit(main())
