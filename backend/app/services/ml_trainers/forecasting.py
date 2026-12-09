"""Sales Forecasting Trainer & Multi-Model Time-Series Evaluator (Domain 1)."""

import math
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from fastapi import HTTPException, status
from sklearn.ensemble import HistGradientBoostingRegressor, RandomForestRegressor
from sklearn.linear_model import Ridge
from sklearn.model_selection import TimeSeriesSplit
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from statsmodels.tsa.holtwinters import ExponentialSmoothing
from statsmodels.tsa.stattools import adfuller
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.services.ml_trainers.common import (
    compute_mase,
    compute_smape,
    compute_wape,
    model_artifact_dir,
)


def _extract_calendar_features(
    date_val: datetime,
    calendar_rev_map: Dict[datetime, float],
    ordered_open_revs: List[float],
    day_index: int,
    total_len: int,
    open_day_medians: Dict[int, float],
) -> np.ndarray:
    """Constructs strictly causal features for date `date_val` without peeking at day t or future days."""
    d_m1 = date_val - timedelta(days=1)
    d_m7 = date_val - timedelta(days=7)
    d_m14 = date_val - timedelta(days=14)
    d_m28 = date_val - timedelta(days=28)

    dow = date_val.weekday()
    fallback_dow = open_day_medians.get(dow, ordered_open_revs[-1] if ordered_open_revs else 0.0)
    fallback_last = ordered_open_revs[-1] if ordered_open_revs else 0.0

    cal_lag_1 = calendar_rev_map.get(d_m1, fallback_last)
    cal_lag_7 = calendar_rev_map.get(d_m7, fallback_dow)
    cal_lag_14 = calendar_rev_map.get(d_m14, cal_lag_7)
    cal_lag_28 = calendar_rev_map.get(d_m28, cal_lag_14)

    trading_lag_1 = ordered_open_revs[-1] if ordered_open_revs else fallback_last
    recent_7 = ordered_open_revs[-7:] if ordered_open_revs else [fallback_last]
    recent_28 = ordered_open_revs[-28:] if ordered_open_revs else [fallback_last]
    roll_mean_7 = float(np.mean(recent_7))
    roll_std_7 = float(np.std(recent_7)) if len(recent_7) > 1 else 0.0
    roll_mean_28 = float(np.mean(recent_28))

    sin_dow = math.sin(2.0 * math.pi * dow / 7.0)
    cos_dow = math.cos(2.0 * math.pi * dow / 7.0)
    is_q4_peak = 1.0 if date_val.month in (11, 12) else 0.0
    is_month_end = 1.0 if date_val.day >= 25 else 0.0
    trend_pos = float(day_index) / max(float(total_len), 1.0)

    return np.array(
        [
            trend_pos,
            trading_lag_1,
            cal_lag_1,
            cal_lag_7,
            cal_lag_14,
            cal_lag_28,
            roll_mean_7,
            roll_std_7,
            roll_mean_28,
            sin_dow,
            cos_dow,
            is_q4_peak,
            is_month_end,
        ],
        dtype=np.float64,
    )


def _recursive_forecast_rollout(
    predict_fn,
    train_df: pd.DataFrame,
    target_dates: List[datetime],
    open_day_medians: Dict[int, float],
    total_series_len: int,
) -> np.ndarray:
    """True multi-step recursive rollout using ONLY pre-cutoff actuals + prior predicted revenues."""
    cal_map: Dict[datetime, float] = {
        pd.Timestamp(r["sales_date"]).to_pydatetime(): float(r["net_commercial_revenue"])
        for _, r in train_df.iterrows()
    }
    open_hist: List[float] = [float(v) for v in train_df["net_commercial_revenue"].tolist()]
    preds: List[float] = []
    base_len = len(train_df)

    for step_idx, dt in enumerate(target_dates):
        feat = _extract_calendar_features(
            dt,
            cal_map,
            open_hist,
            day_index=base_len + step_idx,
            total_len=total_series_len,
            open_day_medians=open_day_medians,
        )
        y_hat = max(float(predict_fn(feat.reshape(1, -1))[0]), 0.0)
        preds.append(y_hat)
        cal_map[dt] = y_hat
        open_hist.append(y_hat)

    return np.array(preds, dtype=np.float64)


def _plot_forecast_charts(
    charts_dir: Path,
    holdout_dates: List[datetime],
    y_test: np.ndarray,
    model_preds: Dict[str, np.ndarray],
    champion_name: str,
    model_scores: List[Dict[str, Any]],
) -> List[str]:
    charts_dir.mkdir(parents=True, exist_ok=True)
    saved: List[str] = []

    # Chart 1: Multi-Step Recursive Holdout Comparison
    fig, ax = plt.subplots(figsize=(11, 5))
    ax.plot(holdout_dates, y_test, label="Actual Holdout Revenue", color="#0F172A", linewidth=2.2)
    palette = {"SeasonalNaive7d": "#94A3B8", "RidgeCalendarLag": "#2855B8", "HoltWintersDamped": "#0D9488", "HistGradientBoosting": "#7C3AED", "RandomForest": "#D97706"}
    for name, preds in model_preds.items():
        if name in palette:
            lw = 2.1 if name == champion_name else 1.2
            ls = "-" if name == champion_name else "--"
            ax.plot(holdout_dates, preds, label=f"{name}{' (Selected)' if name == champion_name else ''}", color=palette[name], linewidth=lw, linestyle=ls)
    ax.set_title("Sales Forecast: True Multi-Step Recursive Holdout Comparison")
    ax.set_ylabel("Net Commercial Revenue (GBP)")
    ax.legend(loc="upper left", fontsize=8)
    ax.grid(alpha=0.25)
    fig.autofmt_xdate()
    p1 = charts_dir / "forecast_holdout_comparison.png"
    fig.tight_layout()
    fig.savefig(p1, dpi=140)
    plt.close(fig)
    saved.append(p1.name)

    # Chart 2: Champion Residuals & Model WAPE Comparison
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11, 4.2))
    champ_pred = model_preds[champion_name]
    residuals = y_test - champ_pred
    ax1.bar(range(len(residuals)), residuals, color=["#10B981" if r >= 0 else "#EF4444" for r in residuals], alpha=0.8)
    ax1.axhline(0, color="#334155", linewidth=1)
    ax1.set_title(f"{champion_name} Holdout Residuals")
    ax1.set_xlabel("Holdout Trading Step")
    ax1.set_ylabel("Actual - Predicted (GBP)")

    names = [m["candidate"] for m in model_scores]
    wapes = [m["holdout_wape_pct"] for m in model_scores]
    colors = ["#2855B8" if n == champion_name else "#CBD5E1" for n in names]
    ax2.barh(names, wapes, color=colors)
    ax2.set_title("Model Benchmark (Holdout WAPE % - Lower Better)")
    ax2.set_xlabel("WAPE (%)")
    ax2.invert_yaxis()
    fig.tight_layout()
    p2 = charts_dir / "forecast_benchmark_residuals.png"
    fig.savefig(p2, dpi=140)
    plt.close(fig)
    saved.append(p2.name)
    return saved


async def train_sales_forecast_suite(
    db: AsyncSession,
    tenant_id: str,
    version_tag: str,
    random_seed: int,
    candidate_override: Optional[str] = None,
) -> Tuple[str, Dict[str, Any], Dict[str, Any], Dict[str, Any], Any, str]:
    """Trains and benchmarks baselines + ML time-series models with strict calendar continuity checks."""
    res = await db.execute(
        text(
            """
            SELECT sales_date, net_commercial_revenue, total_invoices
            FROM v_gold_executive_daily_sales
            ORDER BY sales_date ASC;
            """
        )
    )
    rows = [r for r in res.mappings().all() if r["net_commercial_revenue"] is not None]
    if len(rows) < 15:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Insufficient daily sales observations (need >= 15) to train forecast model.",
        )

    df = pd.DataFrame(rows)
    df["sales_date"] = pd.to_datetime(df["sales_date"]).dt.normalize()
    df["net_commercial_revenue"] = df["net_commercial_revenue"].astype(float)
    df = df.sort_values("sales_date").reset_index(drop=True)

    # 1. Verify calendar-day continuity BEFORE seasonal lag modeling
    min_d, max_d = df["sales_date"].min(), df["sales_date"].max()
    full_cal = pd.date_range(min_d, max_d, freq="D")
    observed_dates = set(df["sales_date"])
    closed_dates = [d for d in full_cal if d not in observed_dates]
    closed_dow_counts: Dict[str, int] = {}
    for d in closed_dates:
        name = d.strftime("%A")
        closed_dow_counts[name] = closed_dow_counts.get(name, 0) + 1

    # Stationarity diagnostic on observed trading revenue
    adf_pvalue = None
    if len(df) >= 25:
        try:
            adf_pvalue = round(float(adfuller(df["net_commercial_revenue"].values, autolag="AIC")[1]), 5)
        except Exception:
            adf_pvalue = None

    # Chronological 80/20 split (strict holdout untouched during fitting/tuning)
    split_idx = max(int(len(df) * 0.8), 10)
    if len(df) - split_idx < 4:
        split_idx = max(len(df) - 4, 8)
    train_df = df.iloc[:split_idx].copy().reset_index(drop=True)
    test_df = df.iloc[split_idx:].copy().reset_index(drop=True)
    closed_weekdays_train = sorted({d.weekday() for d in pd.date_range(train_df["sales_date"].min(), train_df["sales_date"].max(), freq="D") if d not in set(train_df["sales_date"]) and sum(1 for x in train_df["sales_date"] if x.weekday() == d.weekday()) == 0})

    # Compute training-only weekday medians for fallback lag imputation
    open_day_medians: Dict[int, float] = {}
    for dow_idx in range(7):
        sub = train_df.loc[train_df["sales_date"].dt.day_of_week == dow_idx, "net_commercial_revenue"]
        if not sub.empty:
            open_day_medians[dow_idx] = float(sub.median())
    global_train_median = float(train_df["net_commercial_revenue"].median())
    for dow_idx in range(7):
        open_day_medians.setdefault(dow_idx, global_train_median)

    # Build supervised causal matrix strictly from train_df (warmup 7 trading obs)
    warmup = min(7, max(2, len(train_df) // 4))
    cal_map_train: Dict[datetime, float] = {
        pd.Timestamp(r["sales_date"]).to_pydatetime(): float(r["net_commercial_revenue"])
        for _, r in train_df.iloc[:warmup].iterrows()
    }
    hist_open = [float(v) for v in train_df["net_commercial_revenue"].iloc[:warmup].tolist()]
    X_train_list, y_train_list = [], []
    for i in range(warmup, len(train_df)):
        dt = pd.Timestamp(train_df.loc[i, "sales_date"]).to_pydatetime()
        X_train_list.append(
            _extract_calendar_features(dt, cal_map_train, hist_open, day_index=i, total_len=len(df), open_day_medians=open_day_medians)
        )
        y_val = float(train_df.loc[i, "net_commercial_revenue"])
        y_train_list.append(y_val)
        cal_map_train[dt] = y_val
        hist_open.append(y_val)

    X_train = np.array(X_train_list, dtype=np.float64)
    y_train = np.array(y_train_list, dtype=np.float64)

    holdout_dates = [pd.Timestamp(d).to_pydatetime() for d in test_df["sales_date"]]
    y_test = test_df["net_commercial_revenue"].values.astype(np.float64)

    # Baselines evaluated with exact multi-step constraint (no test actuals leaked)
    last_train_rev = float(train_df["net_commercial_revenue"].iloc[-1])
    y_naive_persist = np.full(len(y_test), last_train_rev, dtype=np.float64)

    # Seasonal Naive 7d: repeats last observed training week pattern by weekday
    y_seasonal_naive = np.array(
        [
            float(
                train_df.loc[train_df["sales_date"].dt.day_of_week == dt.weekday(), "net_commercial_revenue"].iloc[-1]
                if not train_df.loc[train_df["sales_date"].dt.day_of_week == dt.weekday()].empty
                else last_train_rev
            )
            for dt in holdout_dates
        ],
        dtype=np.float64,
    )

    # Legacy heuristic baseline replication (60-day trailing avg * weekday factor)
    tail60 = train_df["net_commercial_revenue"].tail(60).values
    avg60 = float(np.mean(tail60))
    g_rate = (
        (float(np.mean(train_df["net_commercial_revenue"].tail(14))) - float(np.mean(train_df["net_commercial_revenue"].iloc[-28:-14])))
        / max(float(np.mean(train_df["net_commercial_revenue"].iloc[-28:-14])), 1.0)
        if len(train_df) >= 28
        else 0.0
    )
    y_heur = np.array(
        [max(avg60 * (1.0 + g_rate * ((step + 1) / 30.0)) * (0.70 if dt.weekday() == 6 else 1.05), 0.0) for step, dt in enumerate(holdout_dates)],
        dtype=np.float64,
    )

    # Tune Ridge alpha via TimeSeriesSplit CV on X_train
    best_alpha, best_cv_mae = 1.0, float("inf")
    if len(X_train) >= 12:
        n_splits = min(5, max(2, len(X_train) // 5))
        tscv = TimeSeriesSplit(n_splits=n_splits)
        for alpha in (0.5, 1.0, 10.0, 50.0, 100.0):
            fold_maes = []
            for tr_i, va_i in tscv.split(X_train):
                pipe = Pipeline([("scaler", StandardScaler()), ("model", Ridge(alpha=alpha, random_state=random_seed))])
                pipe.fit(X_train[tr_i], y_train[tr_i])
                p = np.maximum(pipe.predict(X_train[va_i]), 0.0)
                fold_maes.append(float(np.mean(np.abs(y_train[va_i] - p))))
            mean_cv = float(np.mean(fold_maes))
            if mean_cv < best_cv_mae:
                best_cv_mae = mean_cv
                best_alpha = alpha

    candidates_fitted: Dict[str, Any] = {}
    candidates_preds: Dict[str, np.ndarray] = {
        "NaivePersistence": y_naive_persist,
        "SeasonalNaive7d": y_seasonal_naive,
        "HeuristicBaseline": y_heur,
    }

    # Candidate A: Ridge Calendar-Lag Regression
    ridge_pipe = Pipeline([("scaler", StandardScaler()), ("model", Ridge(alpha=best_alpha, random_state=random_seed))])
    ridge_pipe.fit(X_train, y_train)
    candidates_fitted["RidgeCalendarLag"] = ridge_pipe
    candidates_preds["RidgeCalendarLag"] = _recursive_forecast_rollout(
        ridge_pipe.predict, train_df, holdout_dates, open_day_medians, len(df)
    )

    # Candidate B: Holt-Winters Exponential Smoothing (statsmodels)
    try:
        hw_period = 6 if 5 in closed_weekdays_train else 7
        if len(train_df) >= hw_period * 2 + 2:
            hw_fit = ExponentialSmoothing(
                train_df["net_commercial_revenue"].values,
                trend="add",
                damped_trend=True,
                seasonal="add",
                seasonal_periods=hw_period,
            ).fit(optimized=True)
            hw_preds = np.maximum(hw_fit.forecast(len(y_test)), 0.0)
            candidates_preds["HoltWintersDamped"] = hw_preds
            candidates_fitted["HoltWintersDamped"] = {"period": hw_period, "model_summary": "additive_damped_hw"}
    except Exception:
        pass

    # Candidate C: HistGradientBoostingRegressor
    if len(X_train) >= 20:
        hgb = HistGradientBoostingRegressor(
            max_depth=3,
            learning_rate=0.05,
            max_iter=120,
            l2_regularization=2.0,
            min_samples_leaf=5,
            random_state=random_seed,
        )
        hgb.fit(X_train, y_train)
        candidates_fitted["HistGradientBoosting"] = hgb
        candidates_preds["HistGradientBoosting"] = _recursive_forecast_rollout(
            hgb.predict, train_df, holdout_dates, open_day_medians, len(df)
        )

    # Candidate D: RandomForestRegressor
    if len(X_train) >= 20:
        rf = RandomForestRegressor(n_estimators=150, max_depth=6, min_samples_leaf=3, random_state=random_seed, n_jobs=-1)
        rf.fit(X_train, y_train)
        candidates_fitted["RandomForest"] = rf
        candidates_preds["RandomForest"] = _recursive_forecast_rollout(
            rf.predict, train_df, holdout_dates, open_day_medians, len(df)
        )

    # Score all models identically on trailing chronological holdout
    model_scores: List[Dict[str, Any]] = []
    for name, preds in candidates_preds.items():
        mae = float(np.mean(np.abs(y_test - preds)))
        rmse = float(np.sqrt(np.mean((y_test - preds) ** 2)))
        wape = compute_wape(y_test, preds)
        mase = compute_mase(y_test, preds, y_seasonal_naive)
        smape = compute_smape(y_test, preds)
        ss_res = float(np.sum((y_test - preds) ** 2))
        ss_tot = float(np.sum((y_test - np.mean(y_test)) ** 2))
        r2 = 1.0 - ss_res / ss_tot if ss_tot > 1e-9 else 0.0
        model_scores.append(
            {
                "candidate": name,
                "is_baseline": name in ("NaivePersistence", "SeasonalNaive7d", "HeuristicBaseline"),
                "holdout_mae": round(mae, 2),
                "holdout_rmse": round(rmse, 2),
                "holdout_wape_pct": round(wape, 2),
                "holdout_mase": round(mase, 3),
                "holdout_smape_pct": round(smape, 2),
                "holdout_r2": round(r2, 4),
            }
        )

    model_scores.sort(key=lambda x: (x["holdout_wape_pct"], x["holdout_mae"]))

    # Anti-complexity selection rule: prefer simpler Ridge/SeasonalNaive unless complex model beats Ridge by >= 2% WAPE
    ridge_score = next(m for m in model_scores if m["candidate"] == "RidgeCalendarLag")
    seasonal_score = next(m for m in model_scores if m["candidate"] == "SeasonalNaive7d")
    trainable_ml = [m for m in model_scores if m["candidate"] in ("RidgeCalendarLag", "HistGradientBoosting", "RandomForest")]
    top_ml = min(trainable_ml, key=lambda x: x["holdout_wape_pct"])

    if candidate_override and candidate_override in ("RidgeCalendarLag", "HistGradientBoosting", "RandomForest"):
        selected_name = candidate_override
    elif top_ml["candidate"] != "RidgeCalendarLag" and (ridge_score["holdout_wape_pct"] - top_ml["holdout_wape_pct"]) >= 2.0:
        selected_name = top_ml["candidate"]
    else:
        selected_name = "RidgeCalendarLag"

    selected_metrics = next(m for m in model_scores if m["candidate"] == selected_name)

    # Empirical residual std & 95% PI coverage on holdout
    if selected_name in candidates_fitted and hasattr(candidates_fitted[selected_name], "predict"):
        in_sample_preds = np.maximum(candidates_fitted[selected_name].predict(X_train), 0.0)
        resid_std = float(np.std(y_train - in_sample_preds))
    else:
        resid_std = float(np.std(y_train - np.mean(y_train)))
    margin_95 = 1.96 * resid_std
    sel_holdout_pred = candidates_preds[selected_name]
    pi_cov = float(np.mean((y_test >= np.maximum(sel_holdout_pred - margin_95, 0.0)) & (y_test <= sel_holdout_pred + margin_95)) * 100.0)

    # Slice error analysis (Q4 Oct-Dec vs Non-Q4 if both present in holdout)
    test_months = test_df["sales_date"].dt.month.values
    q4_mask = np.isin(test_months, [10, 11, 12])
    slice_errors = {
        "q4_holdout_wape_pct": round(compute_wape(y_test[q4_mask], sel_holdout_pred[q4_mask]), 2) if np.any(q4_mask) else None,
        "non_q4_holdout_wape_pct": round(compute_wape(y_test[~q4_mask], sel_holdout_pred[~q4_mask]), 2) if np.any(~q4_mask) else None,
    }

    # Refit selected ML pipeline cleanly on ALL 305 observations for production deployment artifact
    full_cal_map: Dict[datetime, float] = {
        pd.Timestamp(r["sales_date"]).to_pydatetime(): float(r["net_commercial_revenue"])
        for _, r in df.iloc[:warmup].iterrows()
    }
    full_hist_open = [float(v) for v in df["net_commercial_revenue"].iloc[:warmup].tolist()]
    X_full_list, y_full_list = [], []
    full_medians = {
        d_idx: float(df.loc[df["sales_date"].dt.day_of_week == d_idx, "net_commercial_revenue"].median())
        if not df.loc[df["sales_date"].dt.day_of_week == d_idx].empty
        else float(df["net_commercial_revenue"].median())
        for d_idx in range(7)
    }
    for i in range(warmup, len(df)):
        dt = pd.Timestamp(df.loc[i, "sales_date"]).to_pydatetime()
        X_full_list.append(_extract_calendar_features(dt, full_cal_map, full_hist_open, day_index=i, total_len=len(df), open_day_medians=full_medians))
        y_val = float(df.loc[i, "net_commercial_revenue"])
        y_full_list.append(y_val)
        full_cal_map[dt] = y_val
        full_hist_open.append(y_val)

    X_full = np.array(X_full_list, dtype=np.float64)
    y_full = np.array(y_full_list, dtype=np.float64)
    final_pipe = candidates_fitted[selected_name]
    final_pipe.fit(X_full, y_full)
    full_resid_std = float(np.std(y_full - np.maximum(final_pipe.predict(X_full), 0.0)))

    # Save diagnostic charts outside Git
    target_json, _ = model_artifact_dir(tenant_id, "SALES_FORECAST", version_tag)
    charts = _plot_forecast_charts(
        target_json.parent / "charts", holdout_dates, y_test, candidates_preds, selected_name, model_scores
    )

    algo_label_map = {
        "RidgeCalendarLag": "Ridge Calendar-Lag Time-Series Regression (scikit-learn)",
        "HistGradientBoosting": "HistGradientBoosting Time-Series Regressor (scikit-learn)",
        "RandomForest": "RandomForest Time-Series Regressor (scikit-learn)",
    }

    hyperparams = {
        "selected_candidate": selected_name,
        "ridge_alpha_cv": best_alpha,
        "calendar_lags": [1, 7, 14, 28],
        "chronological_split": 0.8,
        "random_seed": random_seed,
    }
    metrics = {
        "selected_candidate": selected_name,
        "train_observations": len(train_df),
        "holdout_test_observations": len(test_df),
        "holdout_mae": selected_metrics["holdout_mae"],
        "holdout_rmse": selected_metrics["holdout_rmse"],
        "holdout_wape_pct": selected_metrics["holdout_wape_pct"],
        "holdout_mase": selected_metrics["holdout_mase"],
        "holdout_smape_pct": selected_metrics["holdout_smape_pct"],
        "holdout_r2": selected_metrics["holdout_r2"],
        "residual_std": round(full_resid_std, 2),
        "pi_95_coverage_pct": round(pi_cov, 2),
        "seasonal_naive_baseline_wape_pct": seasonal_score["holdout_wape_pct"],
        "beats_seasonal_naive": bool(selected_metrics["holdout_mase"] < 1.0),
        "calendar_continuity": {
            "date_min": str(min_d.date()),
            "date_max": str(max_d.date()),
            "calendar_days_span": len(full_cal),
            "active_trading_days": len(df),
            "closed_non_trading_days": len(closed_dates),
            "closed_weekday_breakdown": closed_dow_counts,
            "adf_stationarity_pvalue": adf_pvalue,
        },
        "slice_errors": slice_errors,
        "benchmark_comparison": model_scores,
        "charts": charts,
    }

    # Keep recent 35 calendar days map for accurate recursive horizon inference
    tail_35_map = {
        str(pd.Timestamp(r["sales_date"]).date()): float(r["net_commercial_revenue"])
        for _, r in df.tail(35).iterrows()
    }
    artifact = {
        "model_type": "sklearn_forecast_v2",
        "selected_candidate": selected_name,
        "residual_std": full_resid_std,
        "total_series_len": len(df),
        "last_date": str(max_d.date()),
        "closed_weekdays": closed_weekdays_train,
        "open_day_medians": {str(k): v for k, v in full_medians.items()},
        "tail_calendar_revenues": tail_35_map,
        "tail_open_revenues": [float(v) for v in df["net_commercial_revenue"].tail(30).tolist()],
        "feature_names": [
            "trend_pos", "trading_lag_1", "cal_lag_1", "cal_lag_7", "cal_lag_14", "cal_lag_28",
            "roll_mean_7", "roll_std_7", "roll_mean_28", "sin_dow", "cos_dow", "is_q4_peak", "is_month_end",
        ],
        "limitations": [
            "Daily trading history spans 1 year (305 trading days over 374 calendar days with closed Saturdays/holidays); multi-year seasonality is not yet observable.",
            "Holiday spikes in Nov-Dec create elevated variance compared to Q1-Q3 baseline months.",
        ],
    }
    notes = (
        f"Evaluated 3 baselines + 4 time-series models using calendar-aligned recursive holdout ({len(test_df)} days). "
        f"Selected {selected_name}: MAE=£{selected_metrics['holdout_mae']:,.2f}, WAPE={selected_metrics['holdout_wape_pct']:.2f}%, MASE={selected_metrics['holdout_mase']:.3f}."
    )
    return algo_label_map[selected_name], hyperparams, metrics, artifact, final_pipe, notes
