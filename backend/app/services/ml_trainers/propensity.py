"""Repeat Purchase & 30-Day Inactivity Risk Trainer (Domain 3).

Strict Temporal Cutoff Safeguards:
- Never substitutes lifetime repeat-customer status (total_orders >= 2) as future prediction.
- Constructs features strictly from transactions on or before observation cutoff T_c.
- Constructs binary target labels exclusively from subsequent non-overlapping 30-day windows (T_c, T_c + 30d].
- Distinguishes 30-day inactivity risk from confirmed contractual churn.
"""

from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from fastapi import HTTPException, status
from sklearn.calibration import CalibratedClassifierCV
from sklearn.dummy import DummyClassifier
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    average_precision_score,
    balanced_accuracy_score,
    brier_score_loss,
    confusion_matrix,
    f1_score,
    log_loss,
    roc_auc_score,
)
from sklearn.model_selection import StratifiedKFold
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.services.ml_trainers.common import bootstrap_metric_ci, model_artifact_dir

TEMPORAL_FEATURE_NAMES = [
    "recency_days_at_cutoff",
    "tenure_days_at_cutoff",
    "log1p_orders_pre_cutoff",
    "signed_log1p_net_spend_pre_cutoff",
    "log1p_aov_pre_cutoff",
    "return_rate_pre_cutoff_pct",
    "orders_last_30d_pre_cutoff",
    "orders_last_60d_pre_cutoff",
]


def _build_temporal_snapshot_examples(
    tx_df: pd.DataFrame,
    cutoff_dates: List[pd.Timestamp],
    horizon_days: int = 30,
) -> pd.DataFrame:
    """Builds strict causal (X_before_cutoff, y_next_30d) rows per (customer_id, cutoff)."""
    records: List[Dict[str, Any]] = []
    for cutoff in cutoff_dates:
        win_end = cutoff + pd.Timedelta(days=horizon_days)
        pre = tx_df[tx_df["sales_date"] <= cutoff]
        fut = tx_df[(tx_df["sales_date"] > cutoff) & (tx_df["sales_date"] <= win_end) & (tx_df["commercial_orders"] > 0)]
        if pre.empty:
            continue

        future_buyers = set(fut["customer_id"].astype(int).tolist())
        pre_recent30 = cutoff - pd.Timedelta(days=30)
        pre_recent60 = cutoff - pd.Timedelta(days=60)

        grp = pre.groupby("customer_id", as_index=False).agg(
            first_dt=("sales_date", "min"),
            last_dt=("sales_date", "max"),
            orders=("commercial_orders", "sum"),
            net_spend=("net_spend", "sum"),
            gross_spend=("gross_spend", "sum"),
            refund_val=("refund_amount", "sum"),
        )
        # Only evaluate customers who had already made >= 1 commercial purchase prior to cutoff
        grp = grp[grp["orders"] >= 1].copy()
        if grp.empty:
            continue

        r30 = pre[pre["sales_date"] > pre_recent30].groupby("customer_id")["commercial_orders"].sum().to_dict()
        r60 = pre[pre["sales_date"] > pre_recent60].groupby("customer_id")["commercial_orders"].sum().to_dict()

        for _, r in grp.iterrows():
            cid = int(r["customer_id"])
            rec = max((cutoff - r["last_dt"]).days, 0)
            ten = max((r["last_dt"] - r["first_dt"]).days, 0)
            ord_c = float(r["orders"])
            net_s = float(r["net_spend"])
            gross_s = max(float(r["gross_spend"]), 0.0)
            ref_v = max(float(r["refund_val"]), 0.0)
            aov = max(net_s / max(ord_c, 1.0), 0.0)
            ret_pct = min((ref_v / gross_s * 100.0), 100.0) if gross_s > 0 else 0.0

            records.append(
                {
                    "customer_id": cid,
                    "cutoff_date": cutoff,
                    "recency_days_at_cutoff": float(rec),
                    "tenure_days_at_cutoff": float(ten),
                    "log1p_orders_pre_cutoff": float(np.log1p(ord_c)),
                    "signed_log1p_net_spend_pre_cutoff": float(np.sign(net_s) * np.log1p(abs(net_s))),
                    "log1p_aov_pre_cutoff": float(np.log1p(aov)),
                    "return_rate_pre_cutoff_pct": float(ret_pct),
                    "orders_last_30d_pre_cutoff": float(r30.get(cid, 0.0)),
                    "orders_last_60d_pre_cutoff": float(r60.get(cid, 0.0)),
                    "y_repeat_next_30d": 1 if cid in future_buyers else 0,
                }
            )
    return pd.DataFrame(records)


def _plot_propensity_charts(
    charts_dir: Path,
    y_test: np.ndarray,
    champion_probs: np.ndarray,
    champion_name: str,
    model_scores: List[Dict[str, Any]],
) -> List[str]:
    charts_dir.mkdir(parents=True, exist_ok=True)
    cm = confusion_matrix(y_test, (champion_probs >= 0.5).astype(int))
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.5, 4.2))
    im = ax1.imshow(cm, cmap="Blues")
    ax1.set_xticks([0, 1])
    ax1.set_yticks([0, 1])
    ax1.set_xticklabels(["No Order 30d", "Purchased 30d"])
    ax1.set_yticklabels(["No Order 30d", "Purchased 30d"])
    ax1.set_title(f"{champion_name} Holdout Confusion Matrix")
    for i in range(cm.shape[0]):
        for j in range(cm.shape[1]):
            ax1.text(j, i, str(cm[i, j]), ha="center", va="center", color="white" if cm[i, j] > cm.max() / 2 else "black")

    names = [m["candidate"] for m in model_scores]
    aucs = [m["holdout_roc_auc"] for m in model_scores]
    ax2.barh(names, aucs, color="#2855B8")
    ax2.set_xlim(0.45, 1.0)
    ax2.set_title("Temporal 30d Repeat Purchase ROC-AUC")
    ax2.set_xlabel("Holdout ROC-AUC")
    ax2.invert_yaxis()
    fig.tight_layout()
    p1 = charts_dir / "propensity_evaluation.png"
    fig.savefig(p1, dpi=140)
    plt.close(fig)
    return [p1.name]


async def train_purchase_propensity_suite(
    db: AsyncSession,
    tenant_id: str,
    version_tag: str,
    random_seed: int,
    candidate_override: Optional[str] = None,
) -> Tuple[str, Dict[str, Any], Dict[str, Any], Dict[str, Any], Any, str]:
    """Trains true chronological-cutoff 30-day repeat purchase & inactivity risk models."""
    # Verify whether tenant-scoped temporal daily customer activity view exists
    chk = await db.execute(text("SHOW FULL TABLES LIKE 'v_gold_ml_customer_daily_activity';"))
    if not chk.mappings().first():
        raise HTTPException(
            status_code=status.HTTP_412_PRECONDITION_FAILED,
            detail=(
                "TEMPORAL_SNAPSHOT_VIEW_REQUIRED: Existing Gold views (v_gold_customer_rfm_segmentation) contain "
                "only lifetime aggregates without pre-cutoff windows and cannot be used to fabricate future 30-day "
                "purchase labels. Approve and deploy tenant-scoped v_gold_ml_customer_daily_activity first."
            ),
        )

    res = await db.execute(
        text(
            """
            SELECT customer_id, sales_date, commercial_orders, gross_spend, refund_amount, net_spend
            FROM v_gold_ml_customer_daily_activity
            ORDER BY sales_date ASC, customer_id ASC;
            """
        )
    )
    rows = res.mappings().all()
    if len(rows) < 40:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Insufficient temporal customer daily records to construct non-overlapping 30-day windows.",
        )

    tx_df = pd.DataFrame(rows)
    tx_df["sales_date"] = pd.to_datetime(tx_df["sales_date"]).dt.normalize()
    for col in ("commercial_orders", "gross_spend", "refund_amount", "net_spend"):
        tx_df[col] = tx_df[col].astype(float)

    min_d, max_d = tx_df["sales_date"].min(), tx_df["sales_date"].max()
    # Non-overlapping chronological outcome windows [T_c, T_c + 30d]
    # Test cutoff = max_d - 30d -> predicts (max_d - 30d, max_d]; train cutoffs end <= test_cutoff - 30d
    test_cutoff = max_d - pd.Timedelta(days=30)
    train_cutoffs: List[pd.Timestamp] = []
    cursor = test_cutoff - pd.Timedelta(days=30)
    while cursor >= min_d + pd.Timedelta(days=60) and len(train_cutoffs) < 4:
        train_cutoffs.append(cursor)
        cursor -= pd.Timedelta(days=30)
    train_cutoffs.sort()

    if not train_cutoffs:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Date span is too short for non-overlapping 30-day train/test cutoff windows.",
        )

    train_panel = _build_temporal_snapshot_examples(tx_df, train_cutoffs, horizon_days=30)
    test_panel = _build_temporal_snapshot_examples(tx_df, [test_cutoff], horizon_days=30)
    if len(train_panel) < 30 or len(test_panel) < 20:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Insufficient pre-cutoff customer cohorts for temporal training and holdout validation.",
        )

    X_train = train_panel[TEMPORAL_FEATURE_NAMES].values.astype(np.float64)
    y_train = train_panel["y_repeat_next_30d"].values.astype(int)
    X_test = test_panel[TEMPORAL_FEATURE_NAMES].values.astype(np.float64)
    y_test = test_panel["y_repeat_next_30d"].values.astype(int)

    # Candidate definitions (fitting scalers/calibrators strictly inside training set / CV)
    models = {
        "MajorityBaseline": DummyClassifier(strategy="most_frequent"),
        "LogisticRegressionL2": Pipeline([("scaler", StandardScaler()), ("clf", LogisticRegression(C=0.5, max_iter=500, random_state=random_seed))]),
        "RandomForestCalibrated": CalibratedClassifierCV(
            RandomForestClassifier(n_estimators=180, max_depth=7, min_samples_leaf=8, random_state=random_seed, n_jobs=-1),
            method="sigmoid",
            cv=min(5, max(2, int(np.bincount(y_train).min()))),
        ),
        "HistGradientBoostingCalibrated": CalibratedClassifierCV(
            HistGradientBoostingClassifier(max_depth=4, learning_rate=0.05, max_iter=150, l2_regularization=2.0, random_state=random_seed),
            method="sigmoid",
            cv=min(5, max(2, int(np.bincount(y_train).min()))),
        ),
    }

    model_scores: List[Dict[str, Any]] = []
    fitted_models: Dict[str, Any] = {}
    holdout_probs: Dict[str, np.ndarray] = {}

    for name, mdl in models.items():
        mdl.fit(X_train, y_train)
        fitted_models[name] = mdl
        probs = mdl.predict_proba(X_test)[:, 1]
        holdout_probs[name] = probs
        preds = (probs >= 0.5).astype(int)

        roc = float(roc_auc_score(y_test, probs)) if len(np.unique(y_test)) > 1 else 0.5
        pr = float(average_precision_score(y_test, probs)) if len(np.unique(y_test)) > 1 else float(np.mean(y_test))
        brier = float(brier_score_loss(y_test, probs))
        ll = float(log_loss(y_test, np.clip(probs, 1e-6, 1 - 1e-6)))
        f1 = float(f1_score(y_test, preds, zero_division=0))
        bal_acc = float(balanced_accuracy_score(y_test, preds))
        auc_lo, auc_hi = bootstrap_metric_ci(y_test, probs, roc_auc_score, n_resamples=250, seed=random_seed)

        model_scores.append(
            {
                "candidate": name,
                "is_baseline": name == "MajorityBaseline",
                "holdout_roc_auc": round(roc, 4),
                "holdout_roc_auc_95ci": [round(auc_lo, 4), round(auc_hi, 4)],
                "holdout_pr_auc": round(pr, 4),
                "holdout_f1": round(f1, 4),
                "holdout_balanced_accuracy": round(bal_acc, 4),
                "holdout_brier_score": round(brier, 4),
                "holdout_log_loss": round(ll, 4),
            }
        )

    model_scores.sort(key=lambda r: (r["holdout_roc_auc"], -r["holdout_brier_score"]), reverse=True)
    if candidate_override and candidate_override in fitted_models:
        selected_name = candidate_override
    else:
        non_base = [r for r in model_scores if not r["is_baseline"]]
        selected_name = non_base[0]["candidate"]

    sel_metrics = next(r for r in model_scores if r["candidate"] == selected_name)
    sel_pipe = fitted_models[selected_name]
    sel_probs = holdout_probs[selected_name]

    # Single-feature ROC-AUC leakage audit across test_panel
    single_feature_aucs = {
        fname: round(float(roc_auc_score(y_test, X_test[:, idx])), 4)
        if len(np.unique(y_test)) > 1
        else 0.5
        for idx, fname in enumerate(TEMPORAL_FEATURE_NAMES)
    }

    target_json, _ = model_artifact_dir(tenant_id, "PURCHASE_PROPENSITY", version_tag)
    charts = _plot_propensity_charts(target_json.parent / "charts", y_test, sel_probs, selected_name, model_scores)

    algo_labels = {
        "LogisticRegressionL2": "Temporal L2 Logistic Regression (scikit-learn)",
        "RandomForestCalibrated": "Calibrated RandomForest Temporal Propensity (scikit-learn)",
        "HistGradientBoostingCalibrated": "Calibrated HistGradientBoosting Temporal Propensity (scikit-learn)",
    }

    hyperparams = {
        "selected_candidate": selected_name,
        "prediction_window_days": 30,
        "train_cutoffs": [str(c.date()) for c in train_cutoffs],
        "holdout_cutoff": str(test_cutoff.date()),
        "features": TEMPORAL_FEATURE_NAMES,
        "random_seed": random_seed,
    }
    metrics = {
        "selected_candidate": selected_name,
        "train_cohorts_count": len(train_panel),
        "holdout_test_count": len(test_panel),
        "holdout_positive_rate_pct": round(float(np.mean(y_test) * 100.0), 2),
        "holdout_roc_auc": sel_metrics["holdout_roc_auc"],
        "holdout_roc_auc_95ci": sel_metrics["holdout_roc_auc_95ci"],
        "holdout_pr_auc": sel_metrics["holdout_pr_auc"],
        "holdout_f1": sel_metrics["holdout_f1"],
        "holdout_balanced_accuracy": sel_metrics["holdout_balanced_accuracy"],
        "holdout_brier_score": sel_metrics["holdout_brier_score"],
        "holdout_log_loss": sel_metrics["holdout_log_loss"],
        "confusion_matrix": confusion_matrix(y_test, (sel_probs >= 0.5).astype(int)).tolist(),
        "single_feature_auc_audit": single_feature_aucs,
        "benchmark_comparison": model_scores,
        "charts": charts,
    }
    artifact = {
        "model_type": "sklearn_temporal_propensity_v2",
        "selected_candidate": selected_name,
        "feature_names": TEMPORAL_FEATURE_NAMES,
        "prediction_window_days": 30,
        "risk_definition": "30-day purchase inactivity risk (1 - calibrated probability of ordering within 30 days), not confirmed contractual churn.",
        "limitations": [
            "Non-contractual retail B2B/B2C behavior: predicted score measures 30-day purchase inactivity probability, not permanent account cancellation.",
            "Training cutoffs exclude unregistered guest orders (customer_id IS NULL).",
        ],
    }
    notes = (
        f"Temporal non-overlapping 30-day propensity benchmark across {len(train_panel)} train cohorts & {len(test_panel)} out-of-time test customers. "
        f"Selected {selected_name}: ROC-AUC={sel_metrics['holdout_roc_auc']:.4f}, PR-AUC={sel_metrics['holdout_pr_auc']:.4f}, Brier={sel_metrics['holdout_brier_score']:.4f}."
    )
    return algo_labels.get(selected_name, selected_name), hyperparams, metrics, artifact, sel_pipe, notes
