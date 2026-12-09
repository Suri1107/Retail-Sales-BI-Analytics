"""Product Recommendation Trainer & Held-Out Basket Evaluation Suite (Domain 4).

Supports:
1. Content-Based Semantic + Commercial Velocity Similarity (`v_gold_product_performance`)
2. Chronological Sparse Item-Item Collaborative Filtering & Personalized Basket Holdout Evaluation
   (`v_gold_ml_invoice_baskets`, without running the unbounded Gold affinity self-join)

Strictly distinguishes content-based similarity from held-out basket Precision@K / Recall@K / NDCG@K.
"""

import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy.sparse import csr_matrix
from fastapi import HTTPException, status
from sklearn.decomposition import TruncatedSVD
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
from sklearn.preprocessing import StandardScaler, normalize
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.services.ml_trainers.common import model_artifact_dir

NON_COMMERCIAL_CODES = {"POST", "DOT", "M", "BANK CHARGES", "CRUK", "D", "AMAZONFEE", "S", "PADS", "B"}


def _clean_desc(val: Any) -> str:
    txt = str(val or "").strip().upper()
    if not txt or txt in ("NONE", "NAN", "NULL", "?"):
        return "UNLABELED GIFTWARE ITEM"
    return re.sub(r"\s+", " ", re.sub(r"[^A-Z0-9 ]", " ", txt)).strip() or "UNLABELED GIFTWARE ITEM"


def _compute_train_basket_item_cf(
    train_baskets_df: pd.DataFrame,
    code_to_idx: Dict[str, int],
    n_items: int,
) -> np.ndarray:
    """Computes sparse Item-Item Cosine Similarity strictly from chronological training baskets."""
    bdf = train_baskets_df[train_baskets_df["stock_code"].isin(code_to_idx)].copy()
    if bdf.empty:
        return np.zeros((n_items, n_items), dtype=np.float32)

    inv_codes, inv_idx = np.unique(bdf["invoice_no"].astype(str).values, return_inverse=True)
    item_idx = np.array([code_to_idx[c] for c in bdf["stock_code"].values], dtype=np.int32)
    data = np.ones(len(bdf), dtype=np.float32)

    mat = csr_matrix((data, (inv_idx, item_idx)), shape=(len(inv_codes), n_items), dtype=np.float32)
    # Column L2 normalize -> X^T @ X computes exact cosine item-item co-purchase similarity
    mat_norm = normalize(mat, norm="l2", axis=0, copy=False)
    cf_sim = (mat_norm.T @ mat_norm).toarray().astype(np.float32)
    np.fill_diagonal(cf_sim, 0.0)
    return cf_sim


def _evaluate_basket_holdout(
    test_baskets_df: pd.DataFrame,
    train_cust_history: Dict[int, List[str]],
    code_to_idx: Dict[str, int],
    sim_matrices: Dict[str, np.ndarray],
    top_k: int = 5,
) -> Dict[str, Dict[str, float]]:
    """Evaluates Precision@K, Recall@K, and NDCG@K on held-out chronological baskets & customers."""
    bdf = test_baskets_df[test_baskets_df["stock_code"].isin(code_to_idx)]
    if bdf.empty:
        return {}

    grouped = bdf.groupby("invoice_no")["stock_code"].apply(list)
    eval_baskets = [list(dict.fromkeys(items)) for items in grouped if len(set(items)) >= 2][:600]
    if not eval_baskets:
        return {}

    # Personalized holdout cohorts: customers with both train history and test basket purchases
    cust_test_baskets = bdf.dropna(subset=["customer_id"]).groupby("customer_id")["stock_code"].apply(set).to_dict()
    eval_customers = [
        (int(cid), [c for c in train_cust_history[int(cid)] if c in code_to_idx], {c for c in truth if c in code_to_idx})
        for cid, truth in cust_test_baskets.items()
        if int(cid) in train_cust_history and len([c for c in train_cust_history[int(cid)] if c in code_to_idx]) >= 1
    ][:400]

    results: Dict[str, Dict[str, float]] = {}
    for name, score_mat in sim_matrices.items():
        precs, recs, ndcgs = [], [], []
        for items in eval_baskets:
            seed_item = items[0]
            truth_set = {code_to_idx[t] for t in items[1:] if t in code_to_idx}
            if not truth_set:
                continue
            s_idx = code_to_idx[seed_item]
            row_scores = score_mat[s_idx].copy()
            row_scores[s_idx] = -1e9
            top_indices = np.argsort(row_scores)[::-1][:top_k]
            hits = [1.0 if idx in truth_set else 0.0 for idx in top_indices]
            n_hits = sum(hits)
            precs.append(n_hits / top_k)
            recs.append(n_hits / max(len(truth_set), 1))
            dcg = sum(h / np.log2(rank + 2) for rank, h in enumerate(hits))
            idcg = sum(1.0 / np.log2(rank + 2) for rank in range(min(len(truth_set), top_k)))
            ndcgs.append(dcg / idcg if idcg > 0 else 0.0)

        p_precs, p_recs, p_ndcgs = [], [], []
        for _, hist_skus, truth_skus in eval_customers:
            if not truth_skus:
                continue
            hist_idx = [code_to_idx[c] for c in hist_skus[-10:]]
            agg_scores = np.mean(score_mat[hist_idx], axis=0).copy()
            for hi in hist_idx:
                agg_scores[hi] = -1e9
            top_indices = np.argsort(agg_scores)[::-1][:top_k]
            truth_idx = {code_to_idx[t] for t in truth_skus}
            hits = [1.0 if idx in truth_idx else 0.0 for idx in top_indices]
            p_precs.append(sum(hits) / top_k)
            p_recs.append(sum(hits) / max(len(truth_idx), 1))
            dcg = sum(h / np.log2(rank + 2) for rank, h in enumerate(hits))
            idcg = sum(1.0 / np.log2(rank + 2) for rank in range(min(len(truth_idx), top_k)))
            p_ndcgs.append(dcg / idcg if idcg > 0 else 0.0)

        results[name] = {
            "precision_at_5": round(float(np.mean(precs)), 4) if precs else 0.0,
            "recall_at_5": round(float(np.mean(recs)), 4) if recs else 0.0,
            "ndcg_at_5": round(float(np.mean(ndcgs)), 4) if ndcgs else 0.0,
            "evaluated_baskets": len(eval_baskets),
            "personalized_precision_at_5": round(float(np.mean(p_precs)), 4) if p_precs else None,
            "personalized_recall_at_5": round(float(np.mean(p_recs)), 4) if p_recs else None,
            "personalized_ndcg_at_5": round(float(np.mean(p_ndcgs)), 4) if p_ndcgs else None,
            "evaluated_customers": len(eval_customers),
        }
    return results


def _plot_recommendation_charts(
    charts_dir: Path,
    comparison_rows: List[Dict[str, Any]],
    basket_available: bool,
) -> List[str]:
    charts_dir.mkdir(parents=True, exist_ok=True)
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11, 4.4))
    names = [r["candidate"] for r in comparison_rows]
    if basket_available and "ndcg_at_5" in comparison_rows[0]:
        vals1 = [r.get("ndcg_at_5", 0.0) for r in comparison_rows]
        vals2 = [r.get("precision_at_5", 0.0) for r in comparison_rows]
        t1, xl1 = "Held-Out Basket NDCG@5 (Higher Better)", "NDCG@5"
        t2, xl2 = "Held-Out Basket Precision@5", "Precision@5"
    else:
        vals1 = [r["mean_top5_cosine_sim"] for r in comparison_rows]
        vals2 = [r["catalog_coverage_pct"] for r in comparison_rows]
        t1, xl1 = "Mean Top-5 Semantic Cosine Similarity", "Cosine Similarity (0-1)"
        t2, xl2 = "Catalog Recommendation Coverage (%)", "Unique Recommended SKUs (%)"

    ax1.barh(names, vals1, color="#2855B8")
    ax1.set_title(t1)
    ax1.set_xlabel(xl1)
    ax1.invert_yaxis()

    ax2.barh(names, vals2, color="#25B8BA")
    ax2.set_title(t2)
    ax2.set_xlabel(xl2)
    ax2.invert_yaxis()

    fig.tight_layout()
    p1 = charts_dir / "recommendation_benchmark.png"
    fig.savefig(p1, dpi=140)
    plt.close(fig)
    return [p1.name]


async def train_product_recommendation_suite(
    db: AsyncSession,
    tenant_id: str,
    version_tag: str,
    random_seed: int,
    candidate_override: Optional[str] = None,
) -> Tuple[str, Dict[str, Any], Dict[str, Any], Dict[str, Any], Any, str]:
    """Trains and benchmarks content similarity AND (when approved) sparse Basket Item-CF recommenders."""
    res_v = await db.execute(
        text(
            """
            SELECT stock_code, description, total_quantity_sold, gross_revenue,
                   total_quantity_refunded, refund_value, net_revenue, orders_count, average_selling_price
            FROM v_gold_product_performance
            ORDER BY net_revenue DESC
            LIMIT 6000;
            """
        )
    )
    rows = res_v.mappings().all()
    if not rows:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="No product performance records found to build recommender artifact.",
        )

    df = pd.DataFrame(rows)
    df["stock_code"] = df["stock_code"].astype(str)
    df["net_revenue"] = df["net_revenue"].astype(float)
    df = df.sort_values("net_revenue", ascending=False).drop_duplicates(subset=["stock_code"]).reset_index(drop=True)
    df["clean_desc"] = df["description"].apply(_clean_desc)
    df["is_admin_code"] = df["stock_code"].str.upper().isin(NON_COMMERCIAL_CODES)
    df["orders_count"] = df.get("orders_count", pd.Series(np.ones(len(df)))).astype(float).clip(lower=0.0)
    df["qty_sold"] = df.get("total_quantity_sold", df["orders_count"]).astype(float).clip(lower=1.0)
    df["qty_refund"] = df.get("total_quantity_refunded", pd.Series(np.zeros(len(df)))).astype(float).clip(lower=0.0)
    df["asp"] = df.get("average_selling_price", pd.Series(np.ones(len(df)))).astype(float).clip(lower=0.0)
    df["refund_ratio"] = np.clip(df["qty_refund"] / df["qty_sold"], 0.0, 1.0)

    prod_df = df[(~df["is_admin_code"]) & (df["net_revenue"] > 0)].copy().reset_index(drop=True)
    if len(prod_df) < 10:
        prod_df = df.copy().reset_index(drop=True)

    prod_df = prod_df.head(4000).reset_index(drop=True)
    codes = prod_df["stock_code"].tolist()
    code_to_idx = {c: i for i, c in enumerate(codes)}

    max_rev = max(float(prod_df["net_revenue"].max()), 1.0)
    max_ord = max(float(prod_df["orders_count"].max()), 1.0)
    vel_score = (
        0.6 * np.log1p(prod_df["net_revenue"].values) / np.log1p(max_rev)
        + 0.4 * np.log1p(prod_df["orders_count"].values) / np.log1p(max_ord)
    )
    refund_pen = prod_df["refund_ratio"].values

    vec = TfidfVectorizer(ngram_range=(1, 2), min_df=1 if len(prod_df) < 50 else 2, max_features=2500, stop_words="english")
    tfidf_mat = vec.fit_transform(prod_df["clean_desc"])
    content_sim = cosine_similarity(tfidf_mat).astype(np.float32)

    n_comp = min(48, max(2, tfidf_mat.shape[1] - 1), len(prod_df) - 1)
    svd = TruncatedSVD(n_components=n_comp, random_state=random_seed)
    lsa_feats = svd.fit_transform(tfidf_mat)
    num_feats = StandardScaler().fit_transform(
        np.column_stack([np.log1p(prod_df["net_revenue"].values), np.log1p(prod_df["orders_count"].values), np.log1p(prod_df["asp"].values), refund_pen])
    )
    lsa_sim = np.clip(cosine_similarity(np.hstack([lsa_feats * 1.4, num_feats * 0.25])).astype(np.float32), 0.0, 1.0)

    vel_row = vel_score[None, :].astype(np.float32)
    ref_row = refund_pen[None, :].astype(np.float32)

    candidate_mats: Dict[str, np.ndarray] = {
        "PopularityVelocityBaseline": np.broadcast_to(vel_row - 0.15 * ref_row, content_sim.shape).copy(),
        "TfidfContentCosine": content_sim.copy(),
        "ContentVelocityHybrid": 0.72 * content_sim + 0.28 * vel_row - 0.15 * ref_row,
        "LatentSemanticHybridKNN": 0.70 * lsa_sim + 0.30 * vel_row - 0.15 * ref_row,
    }

    basket_eval: Dict[str, Dict[str, float]] = {}
    basket_available = False
    try:
        chk = await db.execute(text("SHOW FULL TABLES LIKE 'v_gold_ml_invoice_baskets';"))
        if chk.mappings().first():
            bres = await db.execute(
                text("SELECT invoice_no, sales_date, customer_id, stock_code FROM v_gold_ml_invoice_baskets LIMIT 600000;")
            )
            brows = bres.mappings().all()
            if brows:
                bdf = pd.DataFrame(brows)
                bdf["sales_date"] = pd.to_datetime(bdf["sales_date"])
                bdf["stock_code"] = bdf["stock_code"].astype(str)
                cutoff_dt = bdf["sales_date"].quantile(0.8)
                train_b_df = bdf[bdf["sales_date"] <= cutoff_dt]
                test_b_df = bdf[bdf["sales_date"] > cutoff_dt]

                cf_train_mat = _compute_train_basket_item_cf(train_b_df, code_to_idx, len(codes))
                train_cust_hist = (
                    train_b_df.dropna(subset=["customer_id"])
                    .sort_values("sales_date")
                    .groupby("customer_id")["stock_code"]
                    .apply(list)
                    .to_dict()
                )
                train_cust_hist = {int(k): v for k, v in train_cust_hist.items()}

                candidate_mats["BasketItemCF"] = cf_train_mat
                candidate_mats["PersonalizedBasketHybrid"] = (
                    0.55 * cf_train_mat + 0.30 * content_sim + 0.15 * vel_row - 0.10 * ref_row
                )

                basket_eval = _evaluate_basket_holdout(
                    test_b_df, train_cust_hist, code_to_idx, candidate_mats, top_k=5
                )
                if basket_eval:
                    basket_available = True
                    # Refit CF matrix on ALL baskets after chronological holdout selection
                    cf_full = _compute_train_basket_item_cf(bdf, code_to_idx, len(codes))
                    candidate_mats["BasketItemCF"] = cf_full
                    candidate_mats["PersonalizedBasketHybrid"] = (
                        0.55 * cf_full + 0.30 * content_sim + 0.15 * vel_row - 0.10 * ref_row
                    )
    except Exception:
        basket_available = False

    sample_n = min(150, len(prod_df))
    rng = np.random.default_rng(random_seed)
    query_indices = rng.choice(len(prod_df), size=sample_n, replace=False)

    comparison_rows: List[Dict[str, Any]] = []
    for name, mat in candidate_mats.items():
        rec_set = set()
        cos_vals, ref_vals = [], []
        for qi in query_indices:
            scores = mat[qi].copy()
            scores[qi] = -1e9
            top5 = np.argsort(scores)[::-1][:5]
            rec_set.update(int(j) for j in top5)
            cos_vals.append(float(np.mean(content_sim[qi, top5])))
            ref_vals.append(float(np.mean(refund_pen[top5]) * 100.0))

        row_m: Dict[str, Any] = {
            "candidate": name,
            "is_baseline": name in ("PopularityVelocityBaseline", "ContentVelocityHybrid") if basket_available else name == "PopularityVelocityBaseline",
            "mean_top5_cosine_sim": round(float(np.mean(cos_vals)), 4),
            "catalog_coverage_pct": round(len(rec_set) / len(prod_df) * 100.0, 2),
            "avg_recommended_refund_pct": round(float(np.mean(ref_vals)), 2),
        }
        if name in basket_eval:
            row_m.update(basket_eval[name])
        comparison_rows.append(row_m)

    if candidate_override and candidate_override in candidate_mats:
        selected_name = candidate_override
    elif basket_available and basket_eval:
        selected_name = max(basket_eval.keys(), key=lambda k: (basket_eval[k]["ndcg_at_5"], basket_eval[k]["precision_at_5"]))
    else:
        selected_name = "ContentVelocityHybrid"

    sel_mat = candidate_mats[selected_name]
    top_neighbors: Dict[str, List[Dict[str, Any]]] = {}
    for i, sc in enumerate(codes):
        row_s = sel_mat[i].copy()
        row_s[i] = -1e9
        top_idx = np.argsort(row_s)[::-1][:10]
        top_neighbors[sc] = [
            {
                "stock_code": codes[j],
                "description": prod_df.loc[j, "description"],
                "score": round(float(np.clip(sel_mat[i, j], 0.05, 0.99)), 4),
                "content_sim": round(float(content_sim[i, j]), 4),
                "asp": round(float(prod_df.loc[j, "asp"]), 2),
                "refund_pct": round(float(prod_df.loc[j, "refund_ratio"] * 100.0), 2),
            }
            for j in top_idx
        ]

    top_items = [
        {
            "stock_code": codes[i],
            "description": prod_df.loc[i, "description"],
            "score": round(float(np.clip(vel_score[i], 0.1, 0.99)), 4),
            "orders_count": int(prod_df.loc[i, "orders_count"]),
        }
        for i in range(min(100, len(prod_df)))
    ]

    sample_examples = {
        sc: [x["stock_code"] for x in top_neighbors[sc][:3]]
        for sc in ["22423", "85123A", "20725", "22197"]
        if sc in top_neighbors
    }

    target_json, _ = model_artifact_dir(tenant_id, "PRODUCT_RECOMMENDATION", version_tag)
    charts = _plot_recommendation_charts(target_json.parent / "charts", comparison_rows, basket_available)

    algo_label = (
        f"Chronological Basket Co-Purchase + Content Hybrid ({selected_name}, scikit-learn)"
        if basket_available
        else f"Content-Based TF-IDF + Commercial Velocity Similarity ({selected_name})"
    )
    pipeline_bundle = {
        "vectorizer": vec,
        "svd": svd,
        "top_neighbors": top_neighbors,
        "ranked_items": top_items,
        "selected_name": selected_name,
    }
    hyperparams = {
        "selected_candidate": selected_name,
        "catalog_skus_indexed": len(prod_df),
        "tfidf_ngram_range": [1, 2],
        "basket_cf_enabled": basket_available,
        "random_seed": random_seed,
    }
    sel_comp = next(r for r in comparison_rows if r["candidate"] == selected_name)
    metrics = {
        "evaluation_mode": "HELD_OUT_BASKET_RELEVANCE" if basket_available else "CONTENT_SIMILARITY_INTRINSIC_ONLY",
        "basket_level_eval_available": basket_available,
        "catalog_items_indexed": len(prod_df),
        "top_sku_orders": top_items[0]["orders_count"] if top_items else 0,
        "selected_candidate": selected_name,
        "mean_top5_cosine_sim": sel_comp["mean_top5_cosine_sim"],
        "catalog_coverage_pct": sel_comp["catalog_coverage_pct"],
        "avg_recommended_refund_pct": sel_comp["avg_recommended_refund_pct"],
        **({k: sel_comp[k] for k in ("precision_at_5", "recall_at_5", "ndcg_at_5", "evaluated_baskets", "personalized_precision_at_5", "personalized_recall_at_5", "personalized_ndcg_at_5", "evaluated_customers") if k in sel_comp}),
        "benchmark_comparison": comparison_rows,
        "sample_recommendations": sample_examples,
        "charts": charts,
    }
    limitations = [
        "Excludes the unbounded Gold product affinity self-join by construction.",
    ]
    if not basket_available:
        limitations.append(
            "Content-Based Similarity only: Precision@K / Recall@K / NDCG@K require approved tenant-scoped v_gold_ml_invoice_baskets."
        )
    else:
        limitations.append(
            "Personalized customer-history evaluation applies only to registered buyers (customer_id IS NOT NULL); guest checkouts use item-seed basket similarity."
        )

    artifact = {
        "model_type": "content_hybrid_recommender_v2",
        "selected_candidate": selected_name,
        "basket_level_eval_available": basket_available,
        "ranked_items": top_items,
        "top_neighbors": top_neighbors,
        "limitations": limitations,
    }
    notes = (
        f"Benchmarked {len(comparison_rows)} recommenders across {len(prod_df)} commercial SKUs. "
        f"Mode={metrics['evaluation_mode']}"
        + (f", Holdout NDCG@5={sel_comp['ndcg_at_5']:.4f}, P@5={sel_comp['precision_at_5']:.4f}." if basket_available else f", Coverage={sel_comp['catalog_coverage_pct']:.1f}%.")
    )
    return algo_label, hyperparams, metrics, artifact, pipeline_bundle, notes
