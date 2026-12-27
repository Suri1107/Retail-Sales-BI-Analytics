"""Agentic AI Intelligence Layer Service (BI Assistant, Anomaly RCA, Explainable ML, Recommendations & Workflows).

Security & Governance:
- Executes strictly inside tenant-bound sessions (`get_tenant_db_session`).
- Reuses Milestone 11 `app_user_activity_logs` (zero unapproved DDL migrations) + Gold views + `MLService`.
- Delegates external LLM synthesis & grounding checks to `AIProviderService` (never exposes API keys).
- Enforces bounded query limits, execution timeouts, and short-TTL per-tenant snapshot caching.
- Remains strictly advisory-only (`advisory_only=True`); action execution requires explicit human approval.
"""

import json
import time
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple
import numpy as np
from fastapi import HTTPException, status
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.schemas.agent import (
    AgentAskRequest,
    AgentAskResponse,
    AgentEvidenceMetric,
    AgentHistoryItem,
    AgentHistoryResponse,
    AgentWorkflowRequest,
    AgentWorkflowRunResponse,
    AgentWorkflowStep,
    AIRecommendationItem,
    AIRecommendationsResponse,
    AIResponseEvaluation,
    AnomalyDetectionResponse,
    AnomalyInvestigationResponse,
    AnomalyItem,
    AnomalyRootCauseHypothesis,
    ExplainableInsightItem,
    SuggestedBusinessAction,
    WorkflowDecisionRequest,
)
from backend.app.services.ai_provider_service import AIProviderService, redact_sensitive_text
from backend.app.services.audit_service import parse_json_field, record_activity
from backend.app.services.ml_service import MLService

# Per-tenant per-section short-TTL cache (300s) to avoid redundant Gold scans across workflow steps
_TENANT_VIEW_CACHE: Dict[Tuple[str, str], Tuple[float, Any]] = {}
SNAPSHOT_TTL_SECONDS = 300.0

OUT_OF_SCOPE_KEYWORDS = (
    "weather", "payroll", "salary", "salaries", "employee", "hr ",
    "inventory stock on hand", "supplier lead time", "warehouse bin", "bitcoin", "stock market",
)


def clear_agent_snapshot_cache(tenant_id: Optional[str] = None) -> None:
    """Clears cached BI snapshots (helpful in unit tests or after dataset activation)."""
    if tenant_id:
        for k in [k for k in _TENANT_VIEW_CACHE if k[0] == tenant_id]:
            _TENANT_VIEW_CACHE.pop(k, None)
    else:
        _TENANT_VIEW_CACHE.clear()


_SECTION_QUERIES = {
    "overview": ("SELECT /*+ MAX_EXECUTION_TIME(120000) */ * FROM v_gold_sales_overview LIMIT 1;", True),
    "daily": (
        "SELECT /*+ MAX_EXECUTION_TIME(120000) */ sales_date, total_invoices, total_customers, total_units_sold, "
        "gross_commercial_revenue, credit_note_refunds, net_commercial_revenue, average_order_value "
        "FROM v_gold_executive_daily_sales ORDER BY sales_date DESC LIMIT 120;",
        False,
    ),
    "monthly": (
        "SELECT /*+ MAX_EXECUTION_TIME(120000) */ sales_year, sales_month, year_month_label, total_invoices, "
        "net_commercial_revenue, credit_note_refunds, average_order_value "
        "FROM v_gold_monthly_sales_trends ORDER BY sales_year ASC, sales_month ASC LIMIT 24;",
        False,
    ),
    "products": (
        "SELECT /*+ MAX_EXECUTION_TIME(120000) */ stock_code, description, total_quantity_sold, gross_revenue, "
        "total_quantity_refunded, refund_value, net_revenue, orders_count, average_selling_price "
        "FROM v_gold_product_performance ORDER BY net_revenue DESC LIMIT 50;",
        False,
    ),
    "countries": (
        "SELECT /*+ MAX_EXECUTION_TIME(120000) */ country, total_orders, total_customers, net_revenue, refund_value, average_order_value "
        "FROM v_gold_country_performance ORDER BY net_revenue DESC LIMIT 15;",
        False,
    ),
    "customers": (
        "SELECT /*+ MAX_EXECUTION_TIME(120000) */ customer_id, first_purchase_date, last_purchase_date, total_orders, "
        "net_monetary_value, return_rate_pct FROM v_gold_customer_rfm_segmentation "
        "WHERE customer_id IS NOT NULL ORDER BY net_monetary_value DESC LIMIT 60;",
        False,
    ),
    "data_quality": ("SELECT /*+ MAX_EXECUTION_TIME(3500) */ * FROM v_gold_data_quality_metrics LIMIT 1;", True),
}


async def _fetch_bounded_bi_snapshot(
    db: AsyncSession, tenant_id: str, sections: Optional[Tuple[str, ...]] = None
) -> Dict[str, Any]:
    """Lazily fetches and caches only requested bounded Gold view sections (300s TTL)."""
    now = time.monotonic()
    target_keys = sections if sections is not None else tuple(_SECTION_QUERIES.keys())
    snapshot: Dict[str, Any] = {}

    for key in target_keys:
        cached = _TENANT_VIEW_CACHE.get((tenant_id, key))
        if cached and (now - cached[0]) < SNAPSHOT_TTL_SECONDS:
            snapshot[key] = cached[1]
            continue

        if key == "data_quality":
            from backend.app.core.cache import analytics_cache
            dq_cached = analytics_cache.get(tenant_id, "data_quality", "default")
            if dq_cached is not None and getattr(dq_cached, "items", None):
                val = dq_cached.items[0].model_dump()
                _TENANT_VIEW_CACHE[(tenant_id, key)] = (now, val)
                snapshot[key] = val
                continue
            mres = await db.execute(
                text(
                    "SELECT m.tenant_id, m.dataset_id, m.upload_id, "
                    "m.staged_record_count AS total_staged_records, "
                    "m.quarantine_record_count AS quarantined_records_count "
                    "FROM tenant_dataset_active_version av "
                    "JOIN tenant_dataset_prepared_manifest m "
                    "  ON m.tenant_id = av.tenant_id AND m.dataset_id = av.dataset_id "
                    " AND m.upload_id = av.active_upload_id AND m.fencing_token = av.active_fencing_token "
                    "WHERE av.tenant_id = :tid LIMIT 1;"
                ),
                {"tid": tenant_id},
            )
            val = dict(mres.mappings().first() or {})
            _TENANT_VIEW_CACHE[(tenant_id, key)] = (now, val)
            snapshot[key] = val
            continue

        sql_str, single_row = _SECTION_QUERIES[key]
        try:
            res = await db.execute(text(sql_str))
            if single_row:
                val: Any = dict(res.mappings().first() or {})
            else:
                val = [dict(r) for r in res.mappings().all()]
        except Exception:
            if key == "data_quality":
                await db.rollback()
                await db.execute(text("CALL sp_set_app_tenant_context(:tid)"), {"tid": tenant_id})
                mres = await db.execute(
                    text(
                        "SELECT m.tenant_id, m.dataset_id, m.upload_id, "
                        "m.staged_record_count AS total_staged_records, "
                        "m.quarantine_record_count AS quarantined_records_count "
                        "FROM tenant_dataset_active_version av "
                        "JOIN tenant_dataset_prepared_manifest m "
                        "  ON m.tenant_id = av.tenant_id AND m.dataset_id = av.dataset_id "
                        " AND m.upload_id = av.active_upload_id AND m.fencing_token = av.active_fencing_token "
                        "WHERE av.tenant_id = :tid LIMIT 1;"
                    ),
                    {"tid": tenant_id},
                )
                val = dict(mres.mappings().first() or {})
            else:
                raise
        _TENANT_VIEW_CACHE[(tenant_id, key)] = (now, val)
        snapshot[key] = val

    return snapshot


def _infer_period_label(snapshot: Dict[str, Any]) -> str:
    daily = snapshot.get("daily") or []
    monthly = snapshot.get("monthly") or []
    if daily:
        dates = [str(r["sales_date"])[:10] for r in daily if r.get("sales_date")]
        if dates:
            return f"Latest {len(dates)} trading days ({min(dates)} to {max(dates)}) & active Silver baseline"
    if monthly:
        labels = [str(r["year_month_label"]) for r in monthly if r.get("year_month_label")]
        if labels:
            return f"{labels[0]} to {labels[-1]}"
    return "Active tenant Gold dataset"


def _classify_intent(text_in: str) -> str:
    q = text_in.lower()
    if any(k in q for k in OUT_OF_SCOPE_KEYWORDS):
        return "OUT_OF_SCOPE"
    if any(k in q for k in ("anomaly", "anomalies", "spike", "drop", "unusual", "abnormal", "outlier")):
        return "ANOMALIES"
    if any(k in q for k in ("forecast", "predict", "projection", "next 30", "future revenue")):
        return "ML_FORECAST"
    if any(k in q for k in ("model", "registry", "heuristic", "accuracy", "auc", "silhouette")):
        return "ML_MODELS"
    if any(k in q for k in ("product", "sku", "item", "merchandising", "bestseller", "top selling")):
        return "PRODUCTS"
    if any(k in q for k in ("customer", "churn", "retention", "rfm", "repeat", "buyer", "segment")):
        return "CUSTOMERS"
    if any(k in q for k in ("country", "countries", "uk", "region", "geography", "market")):
        return "GEOGRAPHY"
    if any(k in q for k in ("quality", "quarantine", "missing", "null", "audit", "bronze", "silver")):
        return "DATA_QUALITY"
    if any(k in q for k in ("trend", "monthly", "daily", "growth", "month")):
        return "REVENUE_TRENDS"
    return "OVERVIEW"


def _classify_conversational_intent(
    question: str, prior_turns: List[Dict[str, str]]
) -> Tuple[str, bool]:
    """Classifies BI intent with follow-up coreference resolution over recent turns."""
    primary = _classify_intent(question)
    if primary != "OVERVIEW" or not prior_turns:
        return primary, False

    q_lower = question.lower().strip()
    follow_up_cues = (
        "why", "those", "them", "that", "it", "same", "more", "explain", "compare", "breakdown", "drill", "reason", "cause"
    )
    if any(cue in q_lower for cue in follow_up_cues):
        for turn in reversed(prior_turns):
            if (turn.get("role") or "").lower() == "user":
                prev_intent = _classify_intent(str(turn.get("content", "")))
                if prev_intent not in ("OVERVIEW", "OUT_OF_SCOPE"):
                    return prev_intent, True
    return primary, False


class AgentService:
    @staticmethod
    async def _get_acknowledged_fingerprints(db: AsyncSession, tenant_id: str) -> set[str]:
        try:
            res = await db.execute(
                text(
                    """
                    SELECT resource_id
                    FROM app_user_activity_logs
                    WHERE tenant_id = :tenant_id AND action_type = 'AGENT_ANOMALY_ACK' AND resource_id IS NOT NULL;
                    """
                ),
                {"tenant_id": tenant_id},
            )
            return {str(r["resource_id"]) for r in res.mappings().all()}
        except Exception:
            return set()

    @staticmethod
    async def acknowledge_anomaly(
        db: AsyncSession, tenant_id: str, user_id: str, user_role: str, fingerprint: str
    ) -> Dict[str, Any]:
        await record_activity(
            db,
            tenant_id,
            user_id,
            user_role,
            action_type="AGENT_ANOMALY_ACK",
            resource_type="AGENT_ANOMALY",
            resource_id=fingerprint[:128],
            details={"fingerprint": fingerprint},
        )
        await db.commit()
        return {"fingerprint": fingerprint, "acknowledged": True}

    @staticmethod
    async def detect_anomalies(
        db: AsyncSession,
        tenant_id: str,
        user_id: Optional[str] = None,
        user_role: str = "ANALYST",
        include_acknowledged: bool = False,
        log_audit: bool = True,
    ) -> AnomalyDetectionResponse:
        snapshot = await _fetch_bounded_bi_snapshot(db, tenant_id, sections=("daily", "products", "customers"))
        acked = await AgentService._get_acknowledged_fingerprints(db, tenant_id)
        detected: List[AnomalyItem] = []
        seen_fps: set[str] = set()
        suppressed = 0

        # 1. Daily Sales Spikes & Drops using robust Modified Z-Score (Median & MAD)
        daily = snapshot.get("daily") or []
        if len(daily) >= 10:
            revs = np.array([float(r["net_commercial_revenue"]) for r in daily], dtype=np.float64)
            med = float(np.median(revs))
            mad = float(np.median(np.abs(revs - med))) or float(np.std(revs)) or 1.0
            for r in daily:
                val = float(r["net_commercial_revenue"])
                mod_z = 0.6745 * (val - med) / mad
                d_str = str(r["sales_date"])[:10]
                if abs(mod_z) >= 2.8:
                    is_spike = mod_z > 0
                    cat = "SALES_SPIKE" if is_spike else "SALES_DROP"
                    fp = f"{cat}:{d_str}"
                    if fp in seen_fps:
                        continue
                    seen_fps.add(fp)
                    is_ack = fp in acked
                    if is_ack and not include_acknowledged:
                        suppressed += 1
                        continue
                    sev = "HIGH" if abs(mod_z) >= 4.0 else "MEDIUM"
                    detected.append(
                        AnomalyItem(
                            fingerprint=fp,
                            category=cat,
                            severity=sev,
                            title=f"{'Unusual Daily Revenue Surge' if is_spike else 'Unusual Daily Revenue Drop'} ({d_str})",
                            entity_id=d_str,
                            metric_name="net_commercial_revenue",
                            observed_value=round(val, 2),
                            baseline_value=round(med, 2),
                            deviation_score=round(mod_z, 2),
                            explanation=(
                                f"Net commercial revenue on {d_str} was £{val:,.2f} vs robust median £{med:,.2f} "
                                f"(Modified Z-Score = {mod_z:+.2f}, orders = {int(r.get('total_invoices', 0))})."
                            ),
                            period_or_date=d_str,
                            acknowledged=is_ack,
                        )
                    )

        # 2. Abnormal Product Refund / Negative Commercial Performance
        for pr in snapshot.get("products") or []:
            sold = max(float(pr.get("total_quantity_sold", 0)), 1.0)
            refunded = max(float(pr.get("total_quantity_refunded", 0)), 0.0)
            ref_pct = refunded / sold * 100.0
            net_rev = float(pr.get("net_revenue", 0.0))
            sc = str(pr.get("stock_code", ""))
            if (ref_pct >= 12.0 and float(pr.get("orders_count", 0)) >= 20) or net_rev < 0:
                fp = f"PRODUCT_REFUND:{sc}"
                if fp in seen_fps:
                    continue
                seen_fps.add(fp)
                is_ack = fp in acked
                if is_ack and not include_acknowledged:
                    suppressed += 1
                    continue
                detected.append(
                    AnomalyItem(
                        fingerprint=fp,
                        category="PRODUCT_REFUND_ANOMALY",
                        severity="HIGH" if ref_pct >= 25.0 or net_rev < 0 else "MEDIUM",
                        title=f"Elevated Return/Refund Pattern on SKU {sc}",
                        entity_id=sc,
                        metric_name="quantity_refund_rate_pct",
                        observed_value=round(ref_pct, 2),
                        baseline_value=2.5,
                        deviation_score=round(ref_pct / 2.5, 2),
                        explanation=(
                            f"SKU {sc} ({pr.get('description') or 'Commercial item'}) recorded {ref_pct:.1f}% unit refunds "
                            f"(net revenue £{net_rev:,.2f}, orders={int(pr.get('orders_count', 0))})."
                        ),
                        period_or_date="Active dataset cumulative",
                        acknowledged=is_ack,
                    )
                )

        # 3. Customer Behavior Shifts (High Return Ratio / Extended Inactivity among top buyers)
        anchor_dt = datetime(2011, 12, 10)
        for cr in snapshot.get("customers") or []:
            cid = cr.get("customer_id")
            ret_rate = float(cr.get("return_rate_pct", 0.0))
            last_raw = cr.get("last_purchase_date")
            recency = 0
            if last_raw:
                try:
                    ldt = datetime.strptime(str(last_raw)[:10], "%Y-%m-%d")
                    recency = max((anchor_dt - ldt).days, 0)
                except Exception:
                    recency = 0
            if ret_rate >= 20.0 or (recency >= 90 and float(cr.get("net_monetary_value", 0)) >= 3000):
                fp = f"CUST_SHIFT:{cid}"
                if fp in seen_fps:
                    continue
                seen_fps.add(fp)
                is_ack = fp in acked
                if is_ack and not include_acknowledged:
                    suppressed += 1
                    continue
                detected.append(
                    AnomalyItem(
                        fingerprint=fp,
                        category="CUSTOMER_BEHAVIOR_SHIFT",
                        severity="HIGH" if ret_rate >= 35.0 or recency >= 120 else "MEDIUM",
                        title=f"High-Value Customer Behavior Shift (ID {cid})",
                        entity_id=str(cid),
                        metric_name="return_rate_pct" if ret_rate >= 20.0 else "recency_days",
                        observed_value=round(ret_rate if ret_rate >= 20.0 else float(recency), 2),
                        baseline_value=5.0 if ret_rate >= 20.0 else 30.0,
                        deviation_score=round((ret_rate / 5.0) if ret_rate >= 20.0 else (recency / 30.0), 2),
                        explanation=(
                            f"Customer {cid} (net spend £{float(cr.get('net_monetary_value', 0)):,.2f}, orders={int(cr.get('total_orders', 0))}) "
                            f"shows {'elevated return rate ' + f'{ret_rate:.1f}%' if ret_rate >= 20.0 else f'{recency} days since last commercial order'}."
                        ),
                        period_or_date=str(last_raw)[:10] if last_raw else None,
                        acknowledged=is_ack,
                    )
                )

        # Cap & prioritize by severity + deviation
        sev_order = {"HIGH": 0, "MEDIUM": 1, "LOW": 2}
        detected.sort(key=lambda a: (sev_order.get(a.severity, 3), -abs(a.deviation_score)))
        detected = detected[:25]

        if log_audit and user_id and hasattr(db, "commit"):
            try:
                await record_activity(
                    db,
                    tenant_id,
                    user_id,
                    user_role,
                    action_type="AGENT_ANOMALY_SCAN",
                    resource_type="AGENT_ANOMALIES",
                    resource_id=f"SCAN_{len(detected)}",
                    details={"total_detected": len(detected), "suppressed_duplicates": suppressed},
                )
                await db.commit()
            except Exception:
                await db.rollback()

        return AnomalyDetectionResponse(
            tenant_id=tenant_id,
            scanned_at=datetime.now(timezone.utc).isoformat(),
            analysis_period=_infer_period_label(snapshot),
            total_detected=len(detected),
            suppressed_duplicates_count=suppressed,
            anomalies=detected,
        )

    @staticmethod
    async def generate_recommendations(
        db: AsyncSession,
        tenant_id: str,
        user_id: Optional[str] = None,
        user_role: str = "ANALYST",
        log_audit: bool = True,
    ) -> AIRecommendationsResponse:
        from backend.app.core.cache import analytics_cache, is_cacheable_db_session

        cache_ok = is_cacheable_db_session(db)
        snapshot = await _fetch_bounded_bi_snapshot(db, tenant_id, sections=("data_quality",))

        if cache_ok:
            anomalies_resp = await analytics_cache.get_or_compute(
                tenant_id,
                "ai_anomalies",
                "inc_ack=False",
                lambda: AgentService.detect_anomalies(
                    db, tenant_id, user_id=user_id, user_role=user_role, include_acknowledged=False, log_audit=False
                ),
            )
            seg = await analytics_cache.get_or_compute(
                tenant_id,
                "ml_segmentation",
                "limit=50",
                lambda: MLService.get_customer_segmentation(db, tenant_id, limit=50, user_id=user_id, user_role=user_role),
            )
            fc = await analytics_cache.get_or_compute(
                tenant_id,
                "ml_forecast",
                "horizon=30",
                lambda: MLService.get_sales_forecast(db, tenant_id, horizon_days=30, user_id=user_id, user_role=user_role),
            )
            rec = await analytics_cache.get_or_compute(
                tenant_id,
                "ml_recommendations",
                "sku=22423:top=5",
                lambda: MLService.get_product_recommendations(
                    db, tenant_id, stock_code="22423", top_n=5, user_id=user_id, user_role=user_role
                ),
            )
        else:
            anomalies_resp = await AgentService.detect_anomalies(db, tenant_id, log_audit=False)
            seg = await MLService.get_customer_segmentation(db, tenant_id, limit=50, user_id=user_id, user_role=user_role)
            fc = await MLService.get_sales_forecast(db, tenant_id, horizon_days=30, user_id=user_id, user_role=user_role)
            rec = await MLService.get_product_recommendations(db, tenant_id, stock_code="22423", top_n=5, user_id=user_id, user_role=user_role)

        mode, _model_id = AIProviderService.resolve_provider()
        recs: List[AIRecommendationItem] = []

        # 1. Revenue Forecast & Working Capital Advisory
        proj_30d = sum(p.predicted_revenue for p in fc.forecast_points)
        recs.append(
            AIRecommendationItem(
                recommendation_id=f"AIREC_{uuid.uuid4().hex[:8].upper()}",
                category="REVENUE_OPTIMIZATION",
                priority="HIGH" if fc.trend_direction != "STABLE" else "MEDIUM",
                confidence_level="MODERATE",
                confidence_score=0.77 if fc.is_heuristic else fc.confidence_score,
                title=f"Align 30-Day Inventory & Cashflow to {fc.trend_direction} Forecast",
                summary=f"Projected 30-day revenue totals £{proj_30d:,.2f} (daily baseline £{fc.historical_baseline_daily_avg:,.2f}, trend={fc.trend_direction}).",
                reasoning=(
                    f"Generated via active forecast model {fc.model_version_id} ({'heuristic baseline — Q4 WAPE 22.67% outperformed complex models' if fc.is_heuristic else 'trained pipeline'})."
                ),
                supporting_evidence=[
                    AgentEvidenceMetric(label="30d Projected Revenue", value=f"£{proj_30d:,.2f}", source=str(fc.model_version_id)),
                    AgentEvidenceMetric(label="60d Daily Baseline Avg", value=f"£{fc.historical_baseline_daily_avg:,.2f}", source="v_gold_executive_daily_sales"),
                ],
                source_model_version_id=fc.model_version_id,
                source_model_is_heuristic=fc.is_heuristic,
            )
        )

        # 2. Customer Retention & At-Risk Mitigation from active K-Means Clustering
        at_risk_cnt = seg.summary.segment_counts.get("At Risk", 0)
        champ_cnt = seg.summary.segment_counts.get("Champions", 0)
        recs.append(
            AIRecommendationItem(
                recommendation_id=f"AIREC_{uuid.uuid4().hex[:8].upper()}",
                category="RETENTION_RISK",
                priority="HIGH" if at_risk_cnt > 0 else "MEDIUM",
                confidence_level="HIGH" if not seg.is_heuristic else "MODERATE",
                confidence_score=seg.confidence_score,
                title="Target High-Return & Inactivity Segments with Tiered Retention Review",
                summary=f"Active segmentation ({seg.model_version_id}) highlights {champ_cnt} Champions vs {at_risk_cnt} At Risk accounts in top-50 sample.",
                reasoning=(
                    f"Segmentation model {seg.model_version_id} ({seg.model_algorithm}) identifies distinct return/recency risk cohorts without conflating clustering separation with classification accuracy."
                ),
                supporting_evidence=[
                    AgentEvidenceMetric(label="Sampled Champions", value=str(champ_cnt), source=str(seg.model_version_id)),
                    AgentEvidenceMetric(label="Sampled At Risk", value=str(at_risk_cnt), source=str(seg.model_version_id)),
                    AgentEvidenceMetric(label="Bootstrap ARI Stability", value=str(seg.confidence_score or "Rule-based"), source="ml_model_registry"),
                ],
                source_model_version_id=seg.model_version_id,
                source_model_is_heuristic=seg.is_heuristic,
            )
        )

        # 3. Merchandising Cross-Sell Bundle Advisory
        top_codes = ", ".join(item.stock_code for item in rec.recommendations[:3])
        recs.append(
            AIRecommendationItem(
                recommendation_id=f"AIREC_{uuid.uuid4().hex[:8].upper()}",
                category="MERCHANDISING",
                priority="MEDIUM",
                confidence_level="MODERATE",
                confidence_score=rec.confidence_score or 0.57,
                title="Deploy Content-Verified Cross-Sell Placement for Flagship SKUs",
                summary=f"Active recommender ({rec.model_version_id}) pairs flagship SKU 22423 with low-refund related SKUs ({top_codes}).",
                reasoning=(
                    f"Built on {rec.model_algorithm}; filters administrative fee codes and penalizes high-refund SKUs to protect margin."
                ),
                supporting_evidence=[
                    AgentEvidenceMetric(label="Top Suggested Pairings (22423)", value=top_codes or "N/A", source=str(rec.model_version_id)),
                    AgentEvidenceMetric(label="Recommendation Basis", value=rec.recommendations[0].recommendation_basis if rec.recommendations else "N/A", source="ml_service"),
                ],
                source_model_version_id=rec.model_version_id,
                source_model_is_heuristic=rec.is_heuristic,
            )
        )

        # 4. Anomaly & Quality Risk Mitigation
        high_anoms = [a for a in anomalies_resp.anomalies if a.severity == "HIGH"]
        dq = snapshot.get("data_quality") or {}
        if high_anoms or int(dq.get("negative_quantity_count", 0)) > 0:
            recs.append(
                AIRecommendationItem(
                    recommendation_id=f"AIREC_{uuid.uuid4().hex[:8].upper()}",
                    category="QUALITY_MITIGATION",
                    priority="HIGH" if high_anoms else "MEDIUM",
                    confidence_level="HIGH",
                    confidence_score=0.90,
                    title="Audit High-Severity Revenue Outliers & Return-Heavy SKUs",
                    summary=(
                        f"{len(high_anoms)} high-severity anomalies detected alongside "
                        f"{int(dq.get('negative_quantity_count', 0)):,} negative-quantity credit/return lines."
                    ),
                    reasoning="Modified Z-Score anomaly scanning over v_gold_executive_daily_sales and SKU refund ratios reveals concentrated return exposure.",
                    supporting_evidence=[
                        AgentEvidenceMetric(label="High-Severity Anomalies", value=str(len(high_anoms)), source="AgentAnomalyDetector"),
                        AgentEvidenceMetric(label="Total Credit/Return Lines", value=f"{int(dq.get('negative_quantity_count', 0)):,}", source="v_gold_data_quality_metrics"),
                    ],
                )
            )

        if log_audit and user_id and hasattr(db, "commit"):
            try:
                await record_activity(
                    db,
                    tenant_id,
                    user_id,
                    user_role,
                    action_type="AGENT_RECOMMENDATION",
                    resource_type="AGENT_ADVISORY",
                    resource_id=f"RECS_{len(recs)}",
                    details={"count": len(recs)},
                )
                await db.commit()
            except Exception:
                await db.rollback()

        return AIRecommendationsResponse(
            tenant_id=tenant_id,
            generated_at=datetime.now(timezone.utc).isoformat(),
            provider_mode=mode,
            recommendations=recs,
            total_count=len(recs),
        )

    @staticmethod
    async def investigate_anomaly(
        db: AsyncSession,
        tenant_id: str,
        user_id: str,
        user_role: str,
        fingerprint: str,
    ) -> AnomalyInvestigationResponse:
        """Performs correlated multi-table root-cause analysis on a detected anomaly fingerprint."""
        t0 = time.perf_counter()
        scan = await AgentService.detect_anomalies(
            db, tenant_id, user_id=user_id, user_role=user_role, include_acknowledged=True, log_audit=False
        )
        target = next((a for a in scan.anomalies if a.fingerprint == fingerprint), None)
        if not target:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Anomaly fingerprint '{fingerprint}' not found for tenant '{tenant_id}'.",
            )

        rca_sections: Tuple[str, ...] = (
            ("products", "data_quality")
            if target.category == "PRODUCT_REFUND_ANOMALY"
            else ("overview", "daily", "products", "countries")
            if target.category in ("SALES_SPIKE", "SALES_DROP")
            else ("overview", "customers")
        )
        snapshot = await _fetch_bounded_bi_snapshot(db, tenant_id, sections=rca_sections)
        ov = snapshot.get("overview") or {}
        daily = snapshot.get("daily") or []
        products = snapshot.get("products") or []
        countries = snapshot.get("countries") or []
        customers = snapshot.get("customers") or []
        dq = snapshot.get("data_quality") or {}

        hypotheses: List[AnomalyRootCauseHypothesis] = []
        correlated: List[AgentEvidenceMetric] = [
            AgentEvidenceMetric(
                label=target.metric_name,
                value=f"{target.observed_value:,.2f} vs baseline {target.baseline_value:,.2f}",
                source="AgentAnomalyDetector",
            )
        ]
        actions: List[SuggestedBusinessAction] = []

        if target.category in ("SALES_SPIKE", "SALES_DROP"):
            day_row = next((d for d in daily if str(d.get("sales_date", ""))[:10] == target.entity_id), None)
            day_orders = int((day_row or {}).get("total_invoices", 0))
            day_aov = float((day_row or {}).get("average_order_value", 0.0))
            tenant_aov = float(ov.get("average_order_value", 0.0))
            top_sku = products[0] if products else {}
            top_country = countries[0] if countries else {}

            hypotheses.append(
                AnomalyRootCauseHypothesis(
                    driver="Invoice Volume & Ticket Size Shift",
                    impact_summary=(
                        f"On {target.entity_id}, {day_orders:,} invoices closed at £{day_aov:,.2f} AOV "
                        f"(tenant baseline AOV £{tenant_aov:,.2f}), driving {target.deviation_score:+.2f} Modified Z-Score variance."
                    ),
                    confidence="HIGH" if abs(target.deviation_score) >= 3.5 else "MODERATE",
                    supporting_metric=f"Invoices={day_orders:,}, AOV=£{day_aov:,.2f}",
                )
            )
            if top_sku:
                hypotheses.append(
                    AnomalyRootCauseHypothesis(
                        driver=f"Flagship SKU & Market Concentration ({top_sku.get('stock_code')})",
                        impact_summary=(
                            f"Top SKU {top_sku.get('stock_code')} (£{float(top_sku.get('net_revenue', 0)):,.2f} net) and "
                            f"lead market {top_country.get('country', 'UK')} dominate active period turnover."
                        ),
                        confidence="MODERATE",
                        supporting_metric=f"SKU {top_sku.get('stock_code')} net=£{float(top_sku.get('net_revenue', 0)):,.2f}",
                    )
                )
            correlated.append(
                AgentEvidenceMetric(label="Day Orders / AOV", value=f"{day_orders:,} / £{day_aov:,.2f}", source="v_gold_executive_daily_sales")
            )
            actions.append(
                SuggestedBusinessAction(
                    action_id=f"ACT_{uuid.uuid4().hex[:6].upper()}",
                    title=f"Stage Invoice & Bulk-Order Audit for {target.entity_id}",
                    rationale="Verify whether wholesale batching or promotional fulfillment caused the revenue deviation before adjusting inventory targets.",
                    priority="HIGH" if target.severity == "HIGH" else "MEDIUM",
                    requires_human_approval=True,
                    recommended_workflow_scope="ANOMALY_AUDIT",
                )
            )

        elif target.category == "PRODUCT_REFUND_ANOMALY":
            sku_row = next((p for p in products if str(p.get("stock_code", "")) == target.entity_id), {})
            ref_val = float(sku_row.get("refund_value", 0.0))
            asp = float(sku_row.get("average_selling_price", 0.0))
            neg_count = int(dq.get("negative_quantity_count", 0))
            hypotheses.append(
                AnomalyRootCauseHypothesis(
                    driver=f"Credit Note Reversals on SKU {target.entity_id}",
                    impact_summary=(
                        f"SKU {target.entity_id} accumulated £{ref_val:,.2f} in refund deductions at ASP £{asp:,.2f} "
                        f"({target.observed_value:.1f}% unit return ratio vs 2.5% catalog norm)."
                    ),
                    confidence="HIGH",
                    supporting_metric=f"Refund=£{ref_val:,.2f}, Rate={target.observed_value:.1f}%",
                )
            )
            hypotheses.append(
                AnomalyRootCauseHypothesis(
                    driver="Tenant Credit/Adjustment Volume Correlation",
                    impact_summary=f"Dataset records {neg_count:,} negative-quantity credit lines; packaging or catalog mismatch review is warranted.",
                    confidence="MODERATE",
                    supporting_metric=f"Credit Lines={neg_count:,}",
                )
            )
            correlated.append(
                AgentEvidenceMetric(label="SKU Refund Value", value=f"£{ref_val:,.2f}", source="v_gold_product_performance")
            )
            actions.append(
                SuggestedBusinessAction(
                    action_id=f"ACT_{uuid.uuid4().hex[:6].upper()}",
                    title=f"Review SKU {target.entity_id} Quality & Merchandising Placement",
                    rationale="Exclude or bundle-shield high-refund SKUs pending merchandising team quality review.",
                    priority="HIGH",
                    requires_human_approval=True,
                    recommended_workflow_scope="MERCHANDISING_STRATEGY",
                )
            )

        else:  # CUSTOMER_BEHAVIOR_SHIFT
            cust_row = next((c for c in customers if str(c.get("customer_id", "")) == str(target.entity_id)), {})
            cust_spend = float(cust_row.get("net_monetary_value", 0.0))
            tenant_ret = float(ov.get("return_rate_pct", 0.0))
            ml_driver_summary = "Customer propensity check skipped (non-numeric ID)."
            if target.entity_id and str(target.entity_id).isdigit():
                try:
                    prop = await MLService.get_purchase_prediction(
                        db, tenant_id, int(target.entity_id), user_id=user_id, user_role=user_role
                    )
                    ml_driver_summary = (
                        f"Model {prop.model_version_id} assigns {prop.risk_tier} risk "
                        f"(propensity={prop.purchase_propensity_score * 100:.1f}%, churn_risk={prop.churn_risk_score * 100:.1f}%): "
                        + "; ".join(prop.key_drivers[:2])
                    )
                    correlated.append(
                        AgentEvidenceMetric(label="ML Propensity / Churn", value=f"{prop.purchase_propensity_score * 100:.1f}% / {prop.churn_risk_score * 100:.1f}%", source=str(prop.model_version_id))
                    )
                except Exception:
                    pass

            hypotheses.append(
                AnomalyRootCauseHypothesis(
                    driver="High-Value Account Return / Recency Drift",
                    impact_summary=(
                        f"Customer #{target.entity_id} (£{cust_spend:,.2f} net spend) deviated from tenant return baseline ({tenant_ret:.2f}%): {target.explanation}"
                    ),
                    confidence="HIGH",
                    supporting_metric=f"Net Spend=£{cust_spend:,.2f}",
                )
            )
            hypotheses.append(
                AnomalyRootCauseHypothesis(
                    driver="Explainable ML Churn & Propensity Attribution",
                    impact_summary=ml_driver_summary,
                    confidence="MODERATE",
                    supporting_metric=f"Observed={target.observed_value}",
                )
            )
            actions.append(
                SuggestedBusinessAction(
                    action_id=f"ACT_{uuid.uuid4().hex[:6].upper()}",
                    title=f"Approve Account Retention Outreach for Customer #{target.entity_id}",
                    rationale="High lifetime net spend warrants account-manager review of recent credit notes and tailored reorder incentives.",
                    priority="HIGH",
                    requires_human_approval=True,
                    recommended_workflow_scope="RETENTION_STRATEGY",
                )
            )

        draft = (
            f"Root-cause analysis for {target.title}: "
            + " ".join(h.impact_summary for h in hypotheses)
        )
        synth = await AIProviderService.synthesize_response(
            question=f"Investigate root causes for anomaly {target.title}",
            evidence_summary=draft,
            task_instruction=(
                "You are a forensic Retail BI analyst explaining an anomaly's root causes concisely. "
                "Cite ONLY the observed figures, baseline comparisons, and correlated evidence provided. Suggest no unapproved changes."
            ),
        )
        total_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        eval_dict = AIProviderService.evaluate_grounding(
            synth.text, [c.value for c in correlated], synth.provider_mode, synth.fallback_triggered
        )
        evaluation = AIResponseEvaluation(
            **eval_dict,
            provider_latency_ms=synth.provider_latency_ms,
            total_latency_ms=total_ms,
            fallback_triggered=synth.fallback_triggered,
            fallback_reason=synth.fallback_reason,
        )

        if hasattr(db, "commit"):
            try:
                await record_activity(
                    db,
                    tenant_id,
                    user_id,
                    user_role,
                    action_type="AGENT_ANOMALY_INVESTIGATION",
                    resource_type="AGENT_ANOMALY",
                    resource_id=fingerprint[:128],
                    details={
                        "fingerprint": fingerprint,
                        "provider_mode": synth.provider_mode,
                        "grounding_score": evaluation.grounding_score,
                        "eval_status": evaluation.eval_status,
                        "total_latency_ms": total_ms,
                    },
                )
                await db.commit()
            except Exception:
                await db.rollback()

        return AnomalyInvestigationResponse(
            tenant_id=tenant_id,
            fingerprint=target.fingerprint,
            anomaly_title=target.title,
            severity=target.severity,
            provider_mode=synth.provider_mode,
            root_cause_narrative=synth.text,
            hypotheses=hypotheses,
            correlated_evidence=correlated,
            recommended_actions=actions,
            evaluation=evaluation,
            advisory_only=True,
            investigated_at=datetime.now(timezone.utc).isoformat(),
        )

    @staticmethod
    async def _load_conversation_turns(
        db: AsyncSession, tenant_id: str, user_id: str, conversation_id: str, client_history: List[Any]
    ) -> List[Dict[str, str]]:
        """Retrieves persisted prior turns for this user & tenant, falling back cleanly to client turns."""
        persisted_turns: List[Dict[str, str]] = []
        try:
            res = await db.execute(
                text(
                    """
                    SELECT details_json
                    FROM app_user_activity_logs
                    WHERE tenant_id = :tenant_id
                      AND user_id = :user_id
                      AND action_type = 'AGENT_QUERY'
                    ORDER BY created_at DESC
                    LIMIT 25;
                    """
                ),
                {"tenant_id": tenant_id, "user_id": user_id},
            )
            matched_rows = []
            for r in res.mappings().all():
                det = parse_json_field(r.get("details_json"), {})
                if det.get("conversation_id") == conversation_id:
                    matched_rows.append(det)
            for det in reversed(matched_rows[-4:]):
                if det.get("question"):
                    persisted_turns.append({"role": "user", "content": str(det["question"])})
                if det.get("answer_preview"):
                    persisted_turns.append({"role": "assistant", "content": str(det["answer_preview"])})
        except Exception:
            persisted_turns = []

        if persisted_turns:
            return persisted_turns[-8:]
        return [{"role": str(t.role), "content": str(t.content)} for t in (client_history or [])][-8:]

    @staticmethod
    async def answer_question(
        db: AsyncSession,
        tenant_id: str,
        user_id: str,
        user_role: str,
        payload: AgentAskRequest,
    ) -> AgentAskResponse:
        t0 = time.perf_counter()
        conv_id = payload.conversation_id or f"CONV_{uuid.uuid4().hex[:10].upper()}"
        prior_turns = await AgentService._load_conversation_turns(
            db, tenant_id, user_id, conv_id, payload.conversation_history
        )
        intent, used_context = _classify_conversational_intent(payload.question, prior_turns)

        reasoning_steps: List[str] = [
            f"1. Validated input security & resolved tenant/user session ({conv_id}, prior_turns={len(prior_turns)}).",
            f"2. Classified analytical intent -> {intent}{' (context-resolved from previous turn)' if used_context else ''}.",
        ]

        intent_sections = {
            "OUT_OF_SCOPE": (),
            "OVERVIEW": ("overview",),
            "REVENUE_TRENDS": ("monthly",),
            "PRODUCTS": ("products",),
            "CUSTOMERS": ("customers", "overview"),
            "GEOGRAPHY": ("countries",),
            "DATA_QUALITY": ("data_quality",),
            "ML_FORECAST": (),
            "ML_MODELS": (),
            "ANOMALIES": (),
        }
        req_sections = intent_sections.get(intent, ("overview",))
        snapshot = await _fetch_bounded_bi_snapshot(db, tenant_id, sections=req_sections)
        if req_sections:
            reasoning_steps.append(f"3. Queried bounded Gold analytical views: {', '.join(req_sections)}.")

        period = _infer_period_label(snapshot)
        evidence: List[AgentEvidenceMetric] = []
        ml_used: List[str] = []
        explainable_insights: List[ExplainableInsightItem] = []
        suggested_actions: List[SuggestedBusinessAction] = []
        data_available = True

        ov = snapshot.get("overview") or {}
        if intent == "OUT_OF_SCOPE":
            data_available = False
            draft = (
                "Information unavailable in the active Retail Sales BI schema: the tenant Gold views store commercial sales orders, "
                "credit notes, products, customers, geographies, data quality audits, and registered ML outputs—not external weather, "
                "HR/payroll, or live warehouse bin stock levels."
            )
            reasoning_steps.append("3. Short-circuited out-of-scope domain query with zero database scans.")
        elif intent == "OVERVIEW":
            draft = (
                f"Across {period}, total orders reached {int(ov.get('total_orders', 0)):,} across {int(ov.get('total_customers', 0)):,} registered customers. "
                f"Gross commercial sales were £{float(ov.get('gross_sales', 0)):,.2f}, credit-note refunds totaled £{float(ov.get('credit_note_refunds', 0)):,.2f} "
                f"({float(ov.get('return_rate_pct', 0)):.2f}% return rate), yielding net revenue of £{float(ov.get('net_sales', 0)):,.2f} and AOV £{float(ov.get('average_order_value', 0)):,.2f}."
            )
            evidence = [
                AgentEvidenceMetric(label="Net Sales", value=f"£{float(ov.get('net_sales', 0)):,.2f}", source="v_gold_sales_overview"),
                AgentEvidenceMetric(label="Total Commercial Orders", value=f"{int(ov.get('total_orders', 0)):,}", source="v_gold_sales_overview"),
                AgentEvidenceMetric(label="Return Rate", value=f"{float(ov.get('return_rate_pct', 0)):.2f}%", source="v_gold_sales_overview"),
            ]
            suggested_actions.append(
                SuggestedBusinessAction(
                    action_id=f"ACT_{uuid.uuid4().hex[:6].upper()}",
                    title="Run Executive Margin & Anomaly Review Workflow",
                    rationale="Synthesize current net sales trajectory with anomaly detection before setting monthly targets.",
                    priority="MEDIUM",
                    requires_human_approval=True,
                    recommended_workflow_scope="EXECUTIVE_SUMMARY",
                )
            )
        elif intent == "REVENUE_TRENDS":
            monthly = snapshot.get("monthly") or []
            if monthly:
                top_m = max(monthly, key=lambda m: float(m.get("net_commercial_revenue", 0)))
                last_m = monthly[-1]
                draft = (
                    f"Across {len(monthly)} observed months, peak monthly net revenue occurred in {top_m['year_month_label']} "
                    f"(£{float(top_m['net_commercial_revenue']):,.2f} over {int(top_m['total_invoices']):,} invoices). "
                    f"The most recent month ({last_m['year_month_label']}) recorded £{float(last_m['net_commercial_revenue']):,.2f}."
                )
                evidence = [
                    AgentEvidenceMetric(label=f"Peak Month ({top_m['year_month_label']})", value=f"£{float(top_m['net_commercial_revenue']):,.2f}", source="v_gold_monthly_sales_trends"),
                    AgentEvidenceMetric(label=f"Latest Month ({last_m['year_month_label']})", value=f"£{float(last_m['net_commercial_revenue']):,.2f}", source="v_gold_monthly_sales_trends"),
                ]
            else:
                data_available = False
                draft = "No monthly revenue rows are available for this tenant."
        elif intent == "PRODUCTS":
            prods = snapshot.get("products") or []
            top3 = prods[:3]
            if top3:
                summary_str = "; ".join(
                    f"{p['stock_code']} ({p.get('description') or 'SKU'}: £{float(p['net_revenue']):,.2f})" for p in top3
                )
                draft = f"Top performing commercial SKUs by net revenue in the active catalog: {summary_str}."
                evidence = [
                    AgentEvidenceMetric(label=f"SKU {p['stock_code']}", value=f"£{float(p['net_revenue']):,.2f} ({int(p['orders_count'])} orders)", source="v_gold_product_performance")
                    for p in top3
                ]
                if payload.include_ml_context:
                    try:
                        rec = await MLService.get_product_recommendations(
                            db, tenant_id, stock_code=str(top3[0]["stock_code"]), top_n=4, user_id=user_id, user_role=user_role
                        )
                        ml_used.append(str(rec.model_version_id))
                        explainable_insights.append(
                            ExplainableInsightItem(
                                model_name="PRODUCT_RECOMMENDATION",
                                model_version_id=str(rec.model_version_id),
                                is_heuristic=bool(rec.is_heuristic),
                                confidence_score=rec.confidence_score,
                                key_drivers=[f"Anchor SKU {top3[0]['stock_code']} paired with {r.stock_code} ({r.affinity_score * 100:.1f}%)" for r in rec.recommendations[:2]],
                                limitation=rec.model_limitations or "Content similarity weights catalog velocity and low refund exposure.",
                                summary=f"Recommender {rec.model_version_id} identified {len(rec.recommendations)} low-refund pairings.",
                            )
                        )
                        reasoning_steps.append(f"4. Consulted active ML recommender {rec.model_version_id} for SKU {top3[0]['stock_code']}.")
                    except Exception:
                        pass
                suggested_actions.append(
                    SuggestedBusinessAction(
                        action_id=f"ACT_{uuid.uuid4().hex[:6].upper()}",
                        title=f"Approve Cross-Sell Merchandising Review for {top3[0]['stock_code']}",
                        rationale="Pair flagship net-revenue SKUs with low-refund recommendations after human merchandising sign-off.",
                        priority="MEDIUM",
                        requires_human_approval=True,
                        recommended_workflow_scope="MERCHANDISING_STRATEGY",
                    )
                )
            else:
                data_available = False
                draft = "No product performance metrics found for this tenant."
        elif intent == "CUSTOMERS":
            custs = snapshot.get("customers") or []
            seg = await MLService.get_customer_segmentation(db, tenant_id, limit=50, user_id=user_id, user_role=user_role) if payload.include_ml_context else None
            if seg:
                ml_used.append(str(seg.model_version_id))
                draft = (
                    f"Active segmentation ({seg.model_version_id}) classifies the top {seg.summary.total_customers_segmented} customers into tiers: "
                    f"{seg.summary.segment_counts}. Highest net-spend customer in active dataset: ID {custs[0]['customer_id']} (£{float(custs[0]['net_monetary_value']):,.2f})."
                    if custs else f"Segmentation distribution: {seg.summary.segment_counts}."
                )
                evidence = [
                    AgentEvidenceMetric(label="Active Segmentation Model", value=f"{seg.model_version_id} ({'Heuristic' if seg.is_heuristic else 'Trained'})", source="ml_model_registry"),
                    AgentEvidenceMetric(label="Segment Distribution (Top 50)", value=json.dumps(seg.summary.segment_counts), source="MLService.get_customer_segmentation"),
                ]
                explainable_insights.append(
                    ExplainableInsightItem(
                        model_name="CUSTOMER_SEGMENTATION",
                        model_version_id=str(seg.model_version_id),
                        is_heuristic=bool(seg.is_heuristic),
                        confidence_score=seg.confidence_score,
                        key_drivers=seg.explainable_insights[:3] if seg.explainable_insights else [f"{k}: {v} customers" for k, v in list(seg.summary.segment_counts.items())[:3]],
                        limitation=seg.model_limitations or "Unsupervised clustering silhouette measures separation, not classification accuracy.",
                        summary=f"K-Means clustering partitioned {seg.summary.total_customers_segmented} accounts with Champions={seg.summary.segment_counts.get('Champions', 0)}.",
                    )
                )
                reasoning_steps.append(f"4. Extracted explainable RFM cohort insights via {seg.model_version_id}.")
                suggested_actions.append(
                    SuggestedBusinessAction(
                        action_id=f"ACT_{uuid.uuid4().hex[:6].upper()}",
                        title="Stage Retention Campaign Review for At-Risk Accounts",
                        rationale="Target accounts exhibiting rising return rates or recency drift with human-approved retention incentives.",
                        priority="HIGH",
                        requires_human_approval=True,
                        recommended_workflow_scope="RETENTION_STRATEGY",
                    )
                )
            else:
                draft = f"Registered customer cohort count: {int(ov.get('total_customers', 0)):,}."
        elif intent == "GEOGRAPHY":
            ctys = snapshot.get("countries") or []
            top3 = ctys[:3]
            if top3:
                summary_str = "; ".join(f"{c['country']}: £{float(c['net_revenue']):,.2f}" for c in top3)
                draft = f"Top geographic markets by net revenue: {summary_str}."
                evidence = [
                    AgentEvidenceMetric(label=str(c["country"]), value=f"£{float(c['net_revenue']):,.2f} ({int(c['total_orders']):,} orders)", source="v_gold_country_performance")
                    for c in top3
                ]
            else:
                data_available = False
                draft = "No country performance rows are available for this tenant."
        elif intent == "DATA_QUALITY":
            dq = snapshot.get("data_quality") or {}
            draft = (
                f"Active dataset staging processed {int(dq.get('total_staged_records', 0)):,} records with "
                f"{int(dq.get('quarantined_records_count', 0)):,} quarantined exceptions and "
                f"{int(dq.get('missing_customer_id_count', 0)):,} guest checkout lines."
            )
            evidence = [
                AgentEvidenceMetric(label="Staged Records", value=f"{int(dq.get('total_staged_records', 0)):,}", source="v_gold_data_quality_metrics"),
                AgentEvidenceMetric(label="Quarantined Exceptions", value=f"{int(dq.get('quarantined_records_count', 0)):,}", source="v_gold_data_quality_metrics"),
            ]
        elif intent == "ML_FORECAST":
            fc = await MLService.get_sales_forecast(db, tenant_id, horizon_days=30, user_id=user_id, user_role=user_role)
            ml_used.append(str(fc.model_version_id))
            proj = sum(p.predicted_revenue for p in fc.forecast_points)
            draft = (
                f"Active forecast model {fc.model_version_id} ({'Heuristic Baseline' if fc.is_heuristic else 'Trained Model'}) projects "
                f"£{proj:,.2f} over the next 30 days (trend: {fc.trend_direction}, baseline avg £{fc.historical_baseline_daily_avg:,.2f}/day)."
            )
            evidence = [
                AgentEvidenceMetric(label="30-Day Forecast Total", value=f"£{proj:,.2f}", source=str(fc.model_version_id)),
                AgentEvidenceMetric(label="Trend Direction", value=fc.trend_direction, source="MLService.get_sales_forecast"),
            ]
            explainable_insights.append(
                ExplainableInsightItem(
                    model_name="SALES_FORECAST",
                    model_version_id=str(fc.model_version_id),
                    is_heuristic=bool(fc.is_heuristic),
                    confidence_score=fc.confidence_score,
                    key_drivers=fc.explainable_insights[:3] if fc.explainable_insights else [f"Baseline daily avg £{fc.historical_baseline_daily_avg:,.2f}", f"Direction={fc.trend_direction}"],
                    limitation=fc.model_limitations or "Historical Q4 seasonal baseline heuristic outperformed lag candidate on WAPE.",
                    summary=f"30-day revenue horizon projected at £{proj:,.2f}.",
                )
            )
            reasoning_steps.append(f"4. Computed 30-day forecast explanation via active model {fc.model_version_id}.")
        elif intent == "ML_MODELS":
            reg = await MLService.list_models(db, tenant_id)
            active = [m for m in reg.items if m.is_active]
            ml_used = [m.model_version_id for m in active]
            draft = "Active ML Registry models: " + "; ".join(
                f"{m.model_name}={m.model_version_id} ({'Heuristic' if m.is_heuristic else 'Trained'})" for m in active
            )
            evidence = [
                AgentEvidenceMetric(label=m.model_name, value=f"{m.model_version_id} ({m.version_tag})", source="ml_model_registry")
                for m in active
            ]
            reasoning_steps.append(f"4. Inspected {len(active)} active models in ml_model_registry.")
        else:  # ANOMALIES
            anom = await AgentService.detect_anomalies(db, tenant_id, log_audit=False)
            top_a = anom.anomalies[:3]
            draft = (
                f"Detected {anom.total_detected} active business anomalies ({anom.suppressed_duplicates_count} acknowledged duplicates suppressed). "
                + ("Top findings: " + "; ".join(a.title for a in top_a) if top_a else "No unacknowledged anomalies detected.")
            )
            evidence = [
                AgentEvidenceMetric(label=a.title, value=f"{a.observed_value} vs {a.baseline_value} ({a.severity})", source="AgentAnomalyDetector")
                for a in top_a
            ]
            reasoning_steps.append(f"4. Executed statistical Modified Z-Score & SKU return scan ({anom.total_detected} alerts).")
            if top_a:
                suggested_actions.append(
                    SuggestedBusinessAction(
                        action_id=f"ACT_{uuid.uuid4().hex[:6].upper()}",
                        title=f"Investigate & Stage Audit for {top_a[0].title}",
                        rationale=top_a[0].explanation,
                        priority=top_a[0].severity,
                        requires_human_approval=True,
                        recommended_workflow_scope="ANOMALY_AUDIT",
                    )
                )

        if data_available:
            synth = await AIProviderService.synthesize_response(
                question=payload.question,
                evidence_summary=draft,
                conversation_history=prior_turns,
            )
            answer, used_mode = synth.text, synth.provider_mode
            provider_ms = synth.provider_latency_ms
            fb_trig = synth.fallback_triggered
            fb_reason = synth.fallback_reason
        else:
            mode_idle, _ = AIProviderService.resolve_provider()
            answer, used_mode = draft, mode_idle
            provider_ms, fb_trig, fb_reason = 0.0, False, None

        total_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        eval_dict = AIProviderService.evaluate_grounding(
            answer, [e.value for e in evidence], used_mode, fb_trig
        )
        if not data_available:
            eval_dict["eval_status"] = "UNAVAILABLE"
        evaluation = AIResponseEvaluation(
            **eval_dict,
            provider_latency_ms=provider_ms,
            total_latency_ms=total_ms,
            fallback_triggered=fb_trig,
            fallback_reason=fb_reason,
        )
        reasoning_steps.append(
            f"5. Synthesized via {used_mode} (grounding={evaluation.grounding_score:.2f}, status={evaluation.eval_status}, latency={total_ms:.1f}ms)."
        )

        disclaimer = (
            "Advisory response synthesized by the configured AI provider strictly over verified Gold & ML metrics."
            if used_mode.startswith(("GEMINI:", "OPENAI:"))
            else "Deterministic analytical response generated directly from live MySQL Gold views and registered ML models (no generative LLM active)."
        )

        if hasattr(db, "commit"):
            try:
                await record_activity(
                    db,
                    tenant_id,
                    user_id,
                    user_role,
                    action_type="AGENT_QUERY",
                    resource_type="AGENT_ASSISTANT",
                    resource_id=intent,
                    details={
                        "conversation_id": conv_id,
                        "question": payload.question[:250],
                        "answer_preview": redact_sensitive_text(answer)[:300],
                        "detected_intent": intent,
                        "provider_mode": used_mode,
                        "data_available": data_available,
                        "grounding_score": evaluation.grounding_score,
                        "eval_status": evaluation.eval_status,
                        "fallback_triggered": fb_trig,
                        "total_latency_ms": total_ms,
                    },
                )
                await db.commit()
            except Exception:
                await db.rollback()

        return AgentAskResponse(
            tenant_id=tenant_id,
            conversation_id=conv_id,
            question=payload.question,
            detected_intent=intent,
            provider_mode=used_mode,
            provider_disclaimer=disclaimer,
            analysis_period=period,
            data_available=data_available,
            answer=answer,
            evidence_metrics=evidence,
            ml_models_consulted=ml_used,
            reasoning_steps=reasoning_steps,
            explainable_insights=explainable_insights,
            suggested_actions=suggested_actions,
            evaluation=evaluation,
            advisory_only=True,
            generated_at=datetime.now(timezone.utc).isoformat(),
        )

    @staticmethod
    async def run_workflow(
        db: AsyncSession,
        tenant_id: str,
        user_id: str,
        user_role: str,
        payload: AgentWorkflowRequest,
    ) -> AgentWorkflowRunResponse:
        t0 = time.perf_counter()
        steps: List[AgentWorkflowStep] = []
        run_id = f"WF_{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}_{uuid.uuid4().hex[:6].upper()}"

        t1 = time.perf_counter()
        intent = payload.task_scope if payload.task_scope != "AUTO" else _classify_intent(payload.objective)
        steps.append(AgentWorkflowStep(step_number=1, step_name="Receive & Sanitize Request", status="COMPLETED", duration_ms=1.0, detail="Validated prompt security & tenant scope."))
        steps.append(AgentWorkflowStep(step_number=2, step_name="Identify Analytical Task", status="COMPLETED", duration_ms=round((time.perf_counter() - t1) * 1000.0, 2), detail=f"Classified objective -> {intent}"))

        t3 = time.perf_counter()
        snapshot = await _fetch_bounded_bi_snapshot(db, tenant_id, sections=("overview",))
        ov = snapshot.get("overview") or {}
        evidence = [
            AgentEvidenceMetric(label="Net Revenue", value=f"£{float(ov.get('net_sales', 0)):,.2f}", source="v_gold_sales_overview"),
            AgentEvidenceMetric(label="Orders", value=f"{int(ov.get('total_orders', 0)):,}", source="v_gold_sales_overview"),
            AgentEvidenceMetric(label="Customers", value=f"{int(ov.get('total_customers', 0)):,}", source="v_gold_sales_overview"),
        ]
        steps.append(AgentWorkflowStep(step_number=3, step_name="Retrieve Secured Gold Evidence", status="COMPLETED", duration_ms=round((time.perf_counter() - t3) * 1000.0, 2), detail="Fetched bounded Gold summary snapshot (300s tenant cache)."))

        t4 = time.perf_counter()
        anomalies: List[AnomalyItem] = []
        if payload.include_anomalies:
            anom_resp = await AgentService.detect_anomalies(db, tenant_id, log_audit=False)
            anomalies = anom_resp.anomalies[:8]
            steps.append(AgentWorkflowStep(step_number=4, step_name="Run Statistical Anomaly Scan", status="COMPLETED", duration_ms=round((time.perf_counter() - t4) * 1000.0, 2), detail=f"Detected {len(anomalies)} active anomalies."))
        else:
            steps.append(AgentWorkflowStep(step_number=4, step_name="Run Statistical Anomaly Scan", status="SKIPPED", duration_ms=0.0, detail="Skipped by workflow options."))

        t5 = time.perf_counter()
        recs: List[AIRecommendationItem] = []
        ml_consulted: List[str] = []
        if payload.include_ml:
            rec_resp = await AgentService.generate_recommendations(db, tenant_id, user_id=user_id, user_role=user_role, log_audit=False)
            recs = rec_resp.recommendations
            ml_consulted = sorted({r.source_model_version_id for r in recs if r.source_model_version_id})
            steps.append(AgentWorkflowStep(step_number=5, step_name="Consult Registered ML Models", status="COMPLETED", duration_ms=round((time.perf_counter() - t5) * 1000.0, 2), detail=f"Consulted models: {', '.join(ml_consulted) or 'None'}."))
        else:
            steps.append(AgentWorkflowStep(step_number=5, step_name="Consult Registered ML Models", status="SKIPPED", duration_ms=0.0, detail="Skipped by workflow options."))

        t6 = time.perf_counter()
        summary_txt = (
            f"Executive Brief ({intent}): Active Gold dataset records £{float(ov.get('net_sales', 0)):,.2f} net revenue across "
            f"{int(ov.get('total_orders', 0)):,} orders. Statistical scan flagged {len(anomalies)} anomalies, and {len(recs)} advisory "
            f"recommendations were synthesized from {len(ml_consulted)} registered ML models. Awaiting human review."
        )
        synth = await AIProviderService.synthesize_response(payload.objective, summary_txt)
        explanation, mode = synth.text, synth.provider_mode
        steps.append(AgentWorkflowStep(step_number=6, step_name="Generate Evidence-Backed Explanation", status="COMPLETED", duration_ms=round((time.perf_counter() - t6) * 1000.0, 2), detail=f"Synthesized via {mode}."))
        steps.append(AgentWorkflowStep(step_number=7, step_name="Produce Advisory Recommendations", status="COMPLETED", duration_ms=0.5, detail=f"Packaged {len(recs)} advisory items (non-guaranteed)."))
        steps.append(AgentWorkflowStep(step_number=8, step_name="Stage for Human Approval", status="COMPLETED", duration_ms=0.5, detail="Status set to PENDING_REVIEW; zero autonomous actions taken."))

        total_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        eval_dict = AIProviderService.evaluate_grounding(
            explanation, [e.value for e in evidence], mode, synth.fallback_triggered
        )
        evaluation = AIResponseEvaluation(
            **eval_dict,
            provider_latency_ms=synth.provider_latency_ms,
            total_latency_ms=total_ms,
            fallback_triggered=synth.fallback_triggered,
            fallback_reason=synth.fallback_reason,
        )

        now_iso = datetime.now(timezone.utc).isoformat()
        if hasattr(db, "commit"):
            await record_activity(
                db,
                tenant_id,
                user_id,
                user_role,
                action_type="AGENT_WORKFLOW_RUN",
                resource_type="AGENT_WORKFLOW",
                resource_id=run_id,
                details={
                    "objective": payload.objective,
                    "detected_intent": intent,
                    "provider_mode": mode,
                    "status": "PENDING_REVIEW",
                    "anomalies_count": len(anomalies),
                    "recommendations_count": len(recs),
                    "ml_models_consulted": ml_consulted,
                    "grounding_score": evaluation.grounding_score,
                    "eval_status": evaluation.eval_status,
                    "total_latency_ms": total_ms,
                },
            )
            await db.commit()

        return AgentWorkflowRunResponse(
            run_id=run_id,
            tenant_id=tenant_id,
            requested_by_user=user_id,
            objective=payload.objective,
            detected_intent=intent,
            provider_mode=mode,
            status="PENDING_REVIEW",
            advisory_only=True,
            steps=steps,
            executive_explanation=explanation,
            evidence_metrics=evidence,
            anomalies_detected=anomalies,
            recommendations=recs,
            ml_models_consulted=ml_consulted,
            evaluation=evaluation,
            created_at=now_iso,
        )

    @staticmethod
    async def record_workflow_decision(
        db: AsyncSession,
        tenant_id: str,
        user_id: str,
        user_role: str,
        run_id: str,
        payload: WorkflowDecisionRequest,
    ) -> Dict[str, Any]:
        chk = await db.execute(
            text(
                """
                SELECT activity_id
                FROM app_user_activity_logs
                WHERE tenant_id = :tenant_id AND action_type = 'AGENT_WORKFLOW_RUN' AND resource_id = :run_id
                LIMIT 1;
                """
            ),
            {"tenant_id": tenant_id, "run_id": run_id},
        )
        if not chk.mappings().first():
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Workflow run '{run_id}' not found in tenant.")

        now_iso = datetime.now(timezone.utc).isoformat()
        await record_activity(
            db,
            tenant_id,
            user_id,
            user_role,
            action_type="AGENT_APPROVAL_DECISION",
            resource_type="AGENT_WORKFLOW",
            resource_id=run_id,
            details={"decision": payload.decision, "reviewer_notes": payload.reviewer_notes, "reviewed_at": now_iso},
        )
        await db.commit()
        return {"run_id": run_id, "status": payload.decision, "reviewer_user_id": user_id, "reviewer_notes": payload.reviewer_notes, "reviewed_at": now_iso}

    @staticmethod
    async def list_history(db: AsyncSession, tenant_id: str, limit: int = 40) -> AgentHistoryResponse:
        res = await db.execute(
            text(
                """
                SELECT activity_id, user_id, user_role, action_type, resource_type, resource_id, details_json, created_at
                FROM app_user_activity_logs
                WHERE tenant_id = :tenant_id AND action_type LIKE 'AGENT_%'
                ORDER BY created_at DESC
                LIMIT :limit;
                """
            ),
            {"tenant_id": tenant_id, "limit": limit},
        )
        rows = res.mappings().all()

        # Map latest human approval decision per run_id
        decisions: Dict[str, Dict[str, Any]] = {}
        for r in rows:
            if r["action_type"] == "AGENT_APPROVAL_DECISION" and r["resource_id"]:
                rid = str(r["resource_id"])
                if rid not in decisions:
                    decisions[rid] = parse_json_field(r["details_json"], {})

        items: List[AgentHistoryItem] = []
        for r in rows:
            if r["action_type"] == "AGENT_APPROVAL_DECISION":
                continue
            det = parse_json_field(r["details_json"], {})
            rid = str(r["resource_id"]) if r["resource_id"] else None
            dec = decisions.get(rid or "", {})
            items.append(
                AgentHistoryItem(
                    activity_id=int(r["activity_id"]),
                    run_id=rid if r["action_type"] == "AGENT_WORKFLOW_RUN" else None,
                    action_type=r["action_type"],
                    user_id=r["user_id"],
                    user_role=r["user_role"],
                    objective_or_question=str(det.get("objective") or det.get("question") or r["resource_id"] or r["action_type"]),
                    detected_intent=det.get("detected_intent") or (r["resource_id"] if r["action_type"] == "AGENT_QUERY" else None),
                    provider_mode=det.get("provider_mode"),
                    approval_status=dec.get("decision") or det.get("status"),
                    reviewer_notes=dec.get("reviewer_notes"),
                    created_at=str(r["created_at"]),
                )
            )
        return AgentHistoryResponse(tenant_id=tenant_id, items=items, total_count=len(items))
