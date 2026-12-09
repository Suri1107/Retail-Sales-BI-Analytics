"""Product Recommendation Trainer & Content-Hybrid Similarity Evaluator (Domain 4)."""

import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from fastapi import HTTPException, status
from sklearn.decomposition import TruncatedSVD
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
from sklearn.preprocessing import StandardScaler
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.services.ml_trainers.common import model_artifact_dir

NON_COMMERCIAL_CODES = {"POST", "DOT", "M", "BANK CHARGES", "CRUK", "D", "AMAZONFEE", "S", "PADS", "B"}


def _clean_desc(val: Any) -> str:
    txt = str(val or "").strip().upper()
    if not txt or txt in ("NONE", "NAN", "NULL", "?"):
        return "UNLABELED GIFTWARE ITEM"
    return re.sub(r"\s+", " ", re.sub(r"[^A-Z0-9 ]", " ", txt)).strip() or "UNLABELED GIFTWARE ITEM"


def _evaluate_basket_holdout(
    basket_rows: List[Any],
    code_to_idx: Dict[str, int],
    sim_matrices: Dict[str, np.ndarray],
    top_k: int = 5,
) -> Dict[str, Dict[str, float]]:
    """Evaluates recommender relevance on held-out chronological invoice baskets (Precision@K, Recall@K, NDCG@K)."""
    bdf = pd.DataFrame(basket_rows)
    bdf["sales_date"] = pd.to_datetime(bdf["sales_date"])
    bdf = bdf[bdf["stock_code"].isin(code_to_idx)]
    cutoff = bdf["sales_date"].quantile(0.8)
    test_baskets = bdf[bdf["sales_date"] > cutoff].groupby("invoice_no")["stock_code"].apply(list)
    test_baskets = [list(dict.fromkeys(items)) for items in test_baskets if len(set(items)) >= 2][:400]
    if not test_baskets:
        return {}

    results: Dict[str, Dict[str, float]] = {}
    for name, score_mat in sim_matrices.items():
        precs, recs, ndcgs = [], [], []
        for items in test_baskets:
            seed_item = items[0]
            truth = set(items[1:])
            s_idx = code_to_idx[seed_item]
            row_scores = score_mat[s_idx].copy()
            row_scores[s_idx] = -1e9
            top_indices = np.argsort(row_scores)[::-1][:top_k]
            hits = [1.0 if idx in {code_to_idx[t] for t in truth} else 0.0 for idx in top_indices]
            n_hits = sum(hits)
            precs.append(n_hits / top_k)
            recs.append(n_hits / max(len(truth), 1))
            dcg = sum(h / np.log2(rank + 2) for rank, h in enumerate(hits))
            idcg = sum(1.0 / np.log2(rank + 2) for rank in range(min(len(truth), top_k)))
            ndcgs.append(dcg / idcg if idcg > 0 else 0.0)
        results[name] = {
            "precision_at_5": round(float(np.mean(precs)), 4),
            "recall_at_5": round(float(np.mean(recs)), 4),
            "ndcg_at_5": round(float(np.mean(ndcgs)), 4),
            "evaluated_baskets": len(test_baskets),
        }
    return results


def _plot_recommendation_charts(
    charts_dir: Path,
    comparison_rows: List[Dict[str, Any]],
) -> List[str]:
    charts_dir.mkdir(parents=True, exist_ok=True)
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.5, 4.2))
    names = [r["candidate"] for r in comparison_rows]
    sims = [r["mean_top5_cosine_sim"] for r in comparison_rows]
    covs = [r["catalog_coverage_pct"] for r in comparison_rows]

    ax1.barh(names, sims, color="#2855B8")
    ax1.set_title("Mean Top-5 Semantic Cosine Similarity")
    ax1.set_xlabel("Cosine Similarity (0-1)")
    ax1.invert_yaxis()

    ax2.barh(names, covs, color="#25B8BA")
    ax2.set_title("Catalog Recommendation Coverage (%)")
    ax2.set_xlabel("Unique Recommended SKUs (%)")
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
    """Trains and benchmarks content-based semantic + commercial velocity models (and basket CF if view exists)."""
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
    # Deduplicate by stock_code keeping highest net revenue variant so lookup index is 1:1
    df["net_revenue"] = df["net_revenue"].astype(float)
    df = df.sort_values("net_revenue", ascending=False).drop_duplicates(subset=["stock_code"]).reset_index(drop=True)
    df["clean_desc"] = df["description"].apply(_clean_desc)
    df["is_admin_code"] = df["stock_code"].str.upper().isin(NON_COMMERCIAL_CODES)
    df["orders_count"] = df.get("orders_count", pd.Series(np.ones(len(df)))).astype(float).clip(lower=0.0)
    df["qty_sold"] = df.get("total_quantity_sold", df["orders_count"]).astype(float).clip(lower=1.0)
    df["qty_refund"] = df.get("total_quantity_refunded", pd.Series(np.zeros(len(df)))).astype(float).clip(lower=0.0)
    df["asp"] = df.get("average_selling_price", pd.Series(np.ones(len(df)))).astype(float).clip(lower=0.0)
    df["refund_ratio"] = np.clip(df["qty_refund"] / df["qty_sold"], 0.0, 1.0)

    # Filter catalog to valid commercial retail products with positive revenue
    prod_df = df[(~df["is_admin_code"]) & (df["net_revenue"] > 0)].copy().reset_index(drop=True)
    if len(prod_df) < 10:
        prod_df = df.copy().reset_index(drop=True)

    # Cap TF-IDF + similarity matrix cleanly to top commercial catalog (<= 4000 SKUs fits < 60MB float32)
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

    # Latent Semantic + Standardized Price/Velocity Hybrid Matrix
    n_comp = min(48, max(2, tfidf_mat.shape[1] - 1), len(prod_df) - 1)
    svd = TruncatedSVD(n_components=n_comp, random_state=random_seed)
    lsa_feats = svd.fit_transform(tfidf_mat)
    num_feats = StandardScaler().fit_transform(
        np.column_stack([np.log1p(prod_df["net_revenue"].values), np.log1p(prod_df["orders_count"].values), np.log1p(prod_df["asp"].values), refund_pen])
    )
    hybrid_vec = np.hstack([lsa_feats * 1.4, num_feats * 0.25])
    lsa_sim = np.clip(cosine_similarity(hybrid_vec).astype(np.float32), 0.0, 1.0)

    # Candidate score matrices (rows = seed item, cols = candidate items)
    vel_row = vel_score[None, :].astype(np.float32)
    ref_row = refund_pen[None, :].astype(np.float32)
    pop_matrix = np.broadcast_to(vel_row - 0.15 * ref_row, content_sim.shape).copy()
    content_pure_matrix = content_sim.copy()
    content_hybrid_matrix = 0.72 * content_sim + 0.28 * vel_row - 0.15 * ref_row
    lsa_hybrid_matrix = 0.70 * lsa_sim + 0.30 * vel_row - 0.15 * ref_row

    # Check safely if optional approved basket view `v_gold_ml_invoice_baskets` exists
    basket_eval: Dict[str, Dict[str, float]] = {}
    basket_available = False
    try:
        chk = await db.execute(text("SHOW FULL TABLES LIKE 'v_gold_ml_invoice_baskets';"))
        if chk.mappings().first():
            bres = await db.execute(
                text("SELECT invoice_no, sales_date, stock_code FROM v_gold_ml_invoice_baskets LIMIT 100000;")
            )
            brows = bres.mappings().all()
            if brows:
                basket_available = True
                basket_eval = _evaluate_basket_holdout(
                    brows,
                    code_to_idx,
                    {
                        "PopularityVelocityBaseline": pop_matrix,
                        "TfidfContentCosine": content_pure_matrix,
                        "ContentVelocityHybrid": content_hybrid_matrix,
                        "LatentSemanticHybridKNN": lsa_hybrid_matrix,
                    },
                    top_k=5,
                )
    except Exception:
        basket_available = False

    # Intrinsic Catalog Similarity, Coverage & Safety Metrics (Honest — NEVER called purchase accuracy!)
    sample_n = min(150, len(prod_df))
    rng = np.random.default_rng(random_seed)
    query_indices = rng.choice(len(prod_df), size=sample_n, replace=False)

    candidate_mats = {
        "PopularityVelocityBaseline": pop_matrix,
        "TfidfContentCosine": content_pure_matrix,
        "ContentVelocityHybrid": content_hybrid_matrix,
        "LatentSemanticHybridKNN": lsa_hybrid_matrix,
    }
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
            "is_baseline": name == "PopularityVelocityBaseline",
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

    # Extract compact top-10 neighbors per SKU (reduces saved artifact size dramatically vs full 4000x4000 matrix!)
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

    # Sample inspection for common SKUs
    sample_examples = {
        sc: [x["stock_code"] for x in top_neighbors[sc][:3]]
        for sc in ["22423", "85123A", "20725", "22197"]
        if sc in top_neighbors
    }

    target_json, _ = model_artifact_dir(tenant_id, "PRODUCT_RECOMMENDATION", version_tag)
    charts = _plot_recommendation_charts(target_json.parent / "charts", comparison_rows)

    algo_label = (
        f"{selected_name} (Basket-Evaluated, scikit-learn)"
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
        "weights": {"content_sim": 0.72, "velocity": 0.28, "refund_penalty": 0.15},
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
        **({k: sel_comp[k] for k in ("precision_at_5", "recall_at_5", "ndcg_at_5", "evaluated_baskets") if k in sel_comp}),
        "benchmark_comparison": comparison_rows,
        "sample_recommendations": sample_examples,
        "charts": charts,
    }
    limitations = [
        "Trained on v_gold_product_performance (content descriptions + sales velocity + return safety); unbounded v_gold_product_affinity self-join was intentionally excluded.",
    ]
    if not basket_available:
        limitations.append(
            "Model is a Content-Based Semantic + Commercial Velocity Similarity recommender: Precision@K / Recall@K / NDCG@K could not be evaluated because tenant-scoped invoice-basket interactions are not exposed by the baseline Gold views."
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
        f"Benchmarked 4 recommenders across {len(prod_df)} commercial SKUs (non-commercial fee codes filtered). "
        f"Eval mode: {metrics['evaluation_mode']} (Coverage={sel_comp['catalog_coverage_pct']:.1f}%, Mean Cosine={sel_comp['mean_top5_cosine_sim']:.3f})."
    )
    return algo_label, hyperparams, metrics, artifact, pipeline_bundle, notes
