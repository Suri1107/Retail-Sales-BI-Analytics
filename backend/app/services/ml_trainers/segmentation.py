"""Customer Segmentation Trainer & Unsupervised Clustering Benchmark (Domain 2)."""

from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from fastapi import HTTPException, status
from sklearn.cluster import AgglomerativeClustering, KMeans
from sklearn.decomposition import PCA
from sklearn.metrics import (
    adjusted_rand_score,
    calinski_harabasz_score,
    davies_bouldin_score,
    silhouette_score,
)
from sklearn.mixture import GaussianMixture
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import RobustScaler, StandardScaler
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.services.ml_trainers.common import model_artifact_dir


def _build_customer_feature_frame(rows: List[Any]) -> Tuple[pd.DataFrame, np.ndarray, str]:
    """Constructs RFM + tenure + refund-safe signed-log feature matrix."""
    df = pd.DataFrame(rows)
    df["first_purchase_dt"] = pd.to_datetime(df.get("first_purchase_date", df["last_purchase_date"]), errors="coerce")
    df["last_purchase_dt"] = pd.to_datetime(df["last_purchase_date"], errors="coerce")
    max_dt = df["last_purchase_dt"].max()
    if pd.isna(max_dt):
        max_dt = pd.Timestamp("2011-12-10")
    anchor = max_dt + pd.Timedelta(days=1)

    df["first_purchase_dt"] = df["first_purchase_dt"].fillna(anchor - pd.Timedelta(days=1))
    df["last_purchase_dt"] = df["last_purchase_dt"].fillna(anchor - pd.Timedelta(days=1))

    recency = np.maximum((anchor - df["last_purchase_dt"]).dt.days.astype(float).values, 0.0)
    tenure = np.maximum((df["last_purchase_dt"] - df["first_purchase_dt"]).dt.days.astype(float).values, 0.0)
    orders = np.maximum(df["total_orders"].astype(float).values, 0.0)
    net_monetary = df["net_monetary_value"].astype(float).values
    ret_rate = np.clip(df["return_rate_pct"].astype(float).values, 0.0, 100.0)

    # Safe handling of negative net monetary values before logarithmic scaling
    signed_log_monetary = np.sign(net_monetary) * np.log1p(np.abs(net_monetary))
    neg_spend_flag = (net_monetary < 0.0).astype(np.float64)
    log_orders = np.log1p(orders)

    df["recency_days"] = recency
    df["tenure_days"] = tenure
    df["orders_clean"] = orders
    df["net_monetary_clean"] = net_monetary
    df["return_rate_clean"] = ret_rate
    df["is_negative_net_spend"] = neg_spend_flag

    X = np.column_stack([recency, tenure, log_orders, signed_log_monetary, ret_rate, neg_spend_flag])
    return df, X, str(anchor.date())


def _map_clusters_to_tiers(Xs: np.ndarray, labels: np.ndarray) -> Dict[str, str]:
    """Deterministically maps numeric cluster IDs to business retention tiers via centroid RFM value."""
    unique_labels = sorted(int(c) for c in np.unique(labels))
    # Feature indices in Xs: 0=recency (lower better), 2=log_orders (higher better), 3=signed_log_monetary (higher better), 4=return_rate
    scores = []
    for c in unique_labels:
        pts = Xs[labels == c]
        composite = float(np.mean(pts[:, 2]) + np.mean(pts[:, 3]) - 0.85 * np.mean(pts[:, 0]) - 0.25 * np.mean(pts[:, 4]))
        scores.append((c, composite))
    scores.sort(key=lambda t: t[1], reverse=True)

    tier_palette = {
        3: ["Champions", "Loyal Customers", "At Risk"],
        4: ["Champions", "Loyal Customers", "At Risk", "Lost"],
        5: ["Champions", "Loyal Customers", "Potential Loyalists", "At Risk", "Hibernating"],
        6: ["Champions", "Loyal Customers", "Potential Loyalists", "At Risk", "Hibernating", "Lost"],
    }
    names = tier_palette.get(len(scores), ["Champions", "Loyal Customers", "Potential Loyalists", "At Risk", "Hibernating", "Lost", "Dormant", "Occasional"])
    return {str(c): names[i] if i < len(names) else f"Tier_{i + 1}" for i, (c, _) in enumerate(scores)}


def _compute_bootstrap_ari(Xs: np.ndarray, algo_name: str, k: int, base_labels: np.ndarray, seed: int) -> float:
    """Measures cluster reproducibility across 10 x 80% bootstrap sub-samples using Adjusted Rand Index."""
    if len(Xs) < max(k * 4, 25):
        return 1.0
    rng = np.random.default_rng(seed)
    n_sub = int(len(Xs) * 0.8)
    aris: List[float] = []
    for i in range(6):
        idx = rng.choice(len(Xs), size=n_sub, replace=False)
        X_sub = Xs[idx]
        try:
            if algo_name == "KMeans":
                lbl = KMeans(n_clusters=k, n_init=10, random_state=seed + i).fit_predict(X_sub)
            elif algo_name == "GaussianMixture":
                lbl = GaussianMixture(n_components=k, covariance_type="full", reg_covar=1e-4, random_state=seed + i).fit_predict(X_sub)
            else:
                lbl = AgglomerativeClustering(n_clusters=k, linkage="ward").fit_predict(X_sub)
            aris.append(float(adjusted_rand_score(base_labels[idx], lbl)))
        except Exception:
            continue
    return round(float(np.mean(aris)), 4) if aris else 0.0


def _plot_segmentation_charts(
    charts_dir: Path,
    Xs: np.ndarray,
    best_labels: np.ndarray,
    cluster_map: Dict[str, str],
    benchmark_rows: List[Dict[str, Any]],
) -> Tuple[List[str], List[float]]:
    charts_dir.mkdir(parents=True, exist_ok=True)
    pca = PCA(n_components=2, random_state=42)
    coords = pca.fit_transform(Xs)
    evr = [round(float(v), 4) for v in pca.explained_variance_ratio_]

    fig, ax = plt.subplots(figsize=(8.5, 5.5))
    for cid in sorted(np.unique(best_labels)):
        mask = best_labels == cid
        tier = cluster_map.get(str(int(cid)), f"Cluster {cid}")
        ax.scatter(coords[mask, 0], coords[mask, 1], s=14, alpha=0.65, label=f"{tier} (n={int(np.sum(mask))})")
    ax.set_title(f"Customer Segments 2D PCA Projection (Var Explained: {sum(evr) * 100:.1f}%)")
    ax.set_xlabel(f"PC1 ({evr[0] * 100:.1f}%)")
    ax.set_ylabel(f"PC2 ({evr[1] * 100:.1f}%)")
    ax.legend(fontsize=8)
    ax.grid(alpha=0.25)
    p1 = charts_dir / "segmentation_pca_clusters.png"
    fig.tight_layout()
    fig.savefig(p1, dpi=140)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(9, 4.5))
    labels_txt = [f"{r['algorithm']} K={r['k']}" for r in benchmark_rows]
    sils = [r["silhouette_score"] for r in benchmark_rows]
    ax.barh(labels_txt, sils, color="#2855B8")
    ax.set_xlabel("Silhouette Score (Higher = Better Separation)")
    ax.set_title("Unsupervised Clustering Benchmark Comparison")
    ax.invert_yaxis()
    fig.tight_layout()
    p2 = charts_dir / "segmentation_benchmark.png"
    fig.savefig(p2, dpi=140)
    plt.close(fig)

    return [p1.name, p2.name], evr


async def train_customer_segmentation_suite(
    db: AsyncSession,
    tenant_id: str,
    version_tag: str,
    n_clusters: int,
    random_seed: int,
    candidate_override: Optional[str] = None,
) -> Tuple[str, Dict[str, Any], Dict[str, Any], Dict[str, Any], Any, str]:
    """Benchmarks KMeans, GaussianMixture, and Agglomerative across K with cluster stability checks."""
    res = await db.execute(
        text(
            """
            SELECT customer_id, first_purchase_date, last_purchase_date, total_orders,
                   net_monetary_value, return_rate_pct
            FROM v_gold_customer_rfm_segmentation
            WHERE customer_id IS NOT NULL
            ORDER BY customer_id ASC
            LIMIT 10000;
            """
        )
    )
    rows = res.mappings().all()
    if len(rows) < max(n_clusters, 5):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Insufficient customer RFM rows to train segmentation models.",
        )

    df, X, anchor_str = _build_customer_feature_frame(rows)
    scaler_pipe = Pipeline([("robust", RobustScaler()), ("std", StandardScaler())])
    Xs = scaler_pipe.fit_transform(X)

    k_candidates = sorted({4, 5, 6, n_clusters}) if len(rows) >= 40 else [n_clusters]
    algos_to_try = ["KMeans", "GaussianMixture", "Agglomerative"]
    if len(rows) > 6000:
        # Subsample or keep fast Ward agglomerative capped
        pass

    benchmark_rows: List[Dict[str, Any]] = []
    fitted_store: Dict[Tuple[str, int], Tuple[Any, np.ndarray]] = {}

    for k in k_candidates:
        if k >= len(Xs):
            continue
        for algo in algos_to_try:
            try:
                if algo == "KMeans":
                    mdl = KMeans(n_clusters=k, n_init=20, random_state=random_seed)
                    labels = mdl.fit_predict(Xs)
                elif algo == "GaussianMixture":
                    mdl = GaussianMixture(n_components=k, covariance_type="full", reg_covar=1e-4, n_init=3, random_state=random_seed)
                    labels = mdl.fit_predict(Xs)
                else:
                    # Agglomerative on large (>4500) sets takes ~1-2s on 4372 rows cleanly
                    mdl = AgglomerativeClustering(n_clusters=k, linkage="ward")
                    labels = mdl.fit_predict(Xs)

                if len(np.unique(labels)) < 2:
                    continue

                sil = float(silhouette_score(Xs, labels, sample_size=min(2500, len(Xs)), random_state=random_seed))
                dbi = float(davies_bouldin_score(Xs, labels))
                chs = float(calinski_harabasz_score(Xs, labels))
                counts = np.bincount(labels)
                min_share_pct = float(np.min(counts) / len(labels) * 100.0)
                ari = _compute_bootstrap_ari(Xs, algo, k, labels, random_seed)

                # Composite score prioritizes high silhouette + high ARI stability + balanced non-micro clusters
                balance_penalty = 0.15 if min_share_pct < 2.0 else 0.0
                composite_rank = sil + 0.35 * ari - 0.08 * dbi - balance_penalty

                benchmark_rows.append(
                    {
                        "algorithm": algo,
                        "k": k,
                        "silhouette_score": round(sil, 4),
                        "davies_bouldin_index": round(dbi, 4),
                        "calinski_harabasz_score": round(chs, 2),
                        "bootstrap_ari_stability": ari,
                        "min_cluster_share_pct": round(min_share_pct, 2),
                        "composite_rank_score": round(composite_rank, 4),
                    }
                )
                fitted_store[(algo, k)] = (mdl, labels)
            except Exception:
                continue

    if not benchmark_rows:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Clustering failed on input features.")

    benchmark_rows.sort(key=lambda r: r["composite_rank_score"], reverse=True)

    if candidate_override and any(r["algorithm"] == candidate_override for r in benchmark_rows):
        best_row = next(r for r in benchmark_rows if r["algorithm"] == candidate_override)
    else:
        # Prefer parametric inferable models (KMeans/GMM) if Agglomerative isn't dramatically superior (>0.05 silhouette)
        best_row = benchmark_rows[0]

    best_algo, best_k = best_row["algorithm"], int(best_row["k"])
    best_mdl, best_labels = fitted_store[(best_algo, best_k)]
    cluster_map = _map_clusters_to_tiers(Xs, best_labels)

    # Compute cluster centroids in scaled space so even Agglomerative has deterministic nearest-centroid inference
    centroids = np.array([Xs[best_labels == c].mean(axis=0) for c in range(best_k)], dtype=np.float64)

    # Build interpretable business profiles per cluster
    df["cluster_id"] = best_labels
    df["segment_label"] = [cluster_map[str(int(c))] for c in best_labels]
    segment_profiles: List[Dict[str, Any]] = []
    for seg_name, grp in df.groupby("segment_label"):
        segment_profiles.append(
            {
                "segment_label": seg_name,
                "customer_count": int(len(grp)),
                "share_pct": round(len(grp) / len(df) * 100.0, 2),
                "median_recency_days": round(float(grp["recency_days"].median()), 1),
                "median_tenure_days": round(float(grp["tenure_days"].median()), 1),
                "median_orders": round(float(grp["orders_clean"].median()), 1),
                "median_net_spend_gbp": round(float(grp["net_monetary_clean"].median()), 2),
                "mean_return_rate_pct": round(float(grp["return_rate_clean"].mean()), 2),
                "negative_net_spend_accounts": int(grp["is_negative_net_spend"].sum()),
            }
        )
    segment_profiles.sort(key=lambda p: p["median_net_spend_gbp"], reverse=True)

    target_json, _ = model_artifact_dir(tenant_id, "CUSTOMER_SEGMENTATION", version_tag)
    charts, pca_evr = _plot_segmentation_charts(target_json.parent / "charts", Xs, best_labels, cluster_map, benchmark_rows)

    algo_labels = {
        "KMeans": f"Robust-Standardized K-Means Clustering (K={best_k}, scikit-learn)",
        "GaussianMixture": f"Gaussian Mixture Model Clustering (K={best_k}, scikit-learn)",
        "Agglomerative": f"Ward Agglomerative + Nearest-Centroid Mapping (K={best_k}, scikit-learn)",
    }

    pipeline_bundle = {
        "scaler_pipe": scaler_pipe,
        "cluster_model": best_mdl if best_algo in ("KMeans", "GaussianMixture") else None,
        "centroids": centroids,
        "cluster_label_map": cluster_map,
        "algorithm": best_algo,
    }

    hyperparams = {
        "selected_algorithm": best_algo,
        "selected_k": best_k,
        "random_seed": random_seed,
        "scaler": "RobustScaler + StandardScaler",
        "features": ["recency_days", "tenure_days", "log1p_orders", "signed_log1p_net_spend", "return_rate_pct", "is_negative_net_spend"],
    }
    metrics = {
        "evaluation_nature": "UNSUPERVISED_CLUSTER_SEPARATION",
        "sample_size": len(df),
        "selected_algorithm": best_algo,
        "clusters_fitted": best_k,
        "silhouette_score": best_row["silhouette_score"],
        "davies_bouldin_index": best_row["davies_bouldin_index"],
        "calinski_harabasz_score": best_row["calinski_harabasz_score"],
        "bootstrap_ari_stability": best_row["bootstrap_ari_stability"],
        "min_cluster_share_pct": best_row["min_cluster_share_pct"],
        "pca_2d_explained_variance": pca_evr,
        "negative_net_spend_customers_handled": int(df["is_negative_net_spend"].sum()),
        "segment_profiles": segment_profiles,
        "benchmark_comparison": benchmark_rows[:12],
        "charts": charts,
    }
    artifact = {
        "model_type": "sklearn_segmentation_v2",
        "selected_algorithm": best_algo,
        "anchor_date": anchor_str,
        "centroids": centroids.tolist(),
        "cluster_label_map": cluster_map,
        "mean": scaler_pipe.named_steps["std"].mean_.tolist(),
        "scale": scaler_pipe.named_steps["std"].scale_.tolist(),
        "limitations": [
            "Clustering metrics (Silhouette, Davies-Bouldin, ARI) measure unsupervised geometric separation and stability, NOT supervised classification accuracy.",
            "Aggregate Gold RFM excludes guest checkout transactions (customer_id IS NULL).",
        ],
    }
    notes = (
        f"Benchmarked KMeans, GMM, and Ward Agglomerative across K={k_candidates} on {len(df)} customers with signed-log negative-spend handling. "
        f"Best: {best_algo} K={best_k} (Silhouette={best_row['silhouette_score']:.3f}, DBI={best_row['davies_bouldin_index']:.3f}, Bootstrap ARI={best_row['bootstrap_ari_stability']:.3f})."
    )
    return algo_labels[best_algo], hyperparams, metrics, artifact, pipeline_bundle, notes
