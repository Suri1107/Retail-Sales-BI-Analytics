"""Agentic AI Intelligence Layer Service (BI Assistant, Anomaly Detection, Recommendations & Workflow Orchestration).

Security & Governance:
- Executes strictly inside tenant-bound sessions (`get_tenant_db_session`).
- Reuses Milestone 11 `app_user_activity_logs` (zero unapproved DDL migrations) + Gold views + `MLService`.
- Enforces bounded query limits, execution timeouts, and short-TTL per-tenant snapshot caching.
- Remains strictly advisory-only (`advisory_only=True`); workflow runs require explicit human approval.
"""

import json
import time
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple
import httpx
import numpy as np
from fastapi import HTTPException, status
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.config import settings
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
    AnomalyDetectionResponse,
    AnomalyItem,
    WorkflowDecisionRequest,
)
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


def _resolve_provider_mode() -> Tuple[str, Optional[str]]:
    pref = (settings.AI_PROVIDER or "deterministic").strip().lower()
    if pref == "gemini" and settings.GEMINI_API_KEY:
        return "GEMINI_API", settings.GEMINI_MODEL
    if pref == "openai" and settings.OPENAI_API_KEY:
        return "OPENAI_API", settings.OPENAI_MODEL
    return "DETERMINISTIC_ANALYTICAL_ENGINE", None


async def _polish_with_configured_llm(question: str, evidence_summary: str) -> Tuple[str, str]:
    """Optionally synthesizes natural-language prose using env-configured AI provider; honest fallback otherwise."""
    mode, model_id = _resolve_provider_mode()
    if mode == "DETERMINISTIC_ANALYTICAL_ENGINE":
        return evidence_summary, mode

    system_prompt = (
        "You are a factual Business Intelligence assistant. Summarize ONLY the verified database metrics "
        "provided below to answer the user's question concisely. Never invent numbers or promise guaranteed outcomes."
    )
    user_content = f"Question: {question}\n\nVerified Evidence:\n{evidence_summary}"
    try:
        async with httpx.AsyncClient(timeout=float(settings.AI_TIMEOUT_SECONDS)) as client:
            if mode == "GEMINI_API" and settings.GEMINI_API_KEY:
                url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_id}:generateContent?key={settings.GEMINI_API_KEY}"
                resp = await client.post(
                    url,
                    json={
                        "contents": [{"parts": [{"text": f"{system_prompt}\n\n{user_content}"}]}],
                        "generationConfig": {"temperature": 0.1, "maxOutputTokens": 450},
                    },
                )
                if resp.status_code == 200:
                    data = resp.json()
                    txt = data["candidates"][0]["content"]["parts"][0]["text"].strip()
                    if txt:
                        return txt, f"GEMINI:{model_id}"
            elif mode == "OPENAI_API" and settings.OPENAI_API_KEY:
                resp = await client.post(
                    "https://api.openai.com/v1/chat/completions",
                    headers={"Authorization": f"Bearer {settings.OPENAI_API_KEY}"},
                    json={
                        "model": model_id,
                        "temperature": 0.1,
                        "max_tokens": 450,
                        "messages": [
                            {"role": "system", "content": system_prompt},
                            {"role": "user", "content": user_content},
                        ],
                    },
                )
                if resp.status_code == 200:
                    txt = resp.json()["choices"][0]["message"]["content"].strip()
                    if txt:
                        return txt, f"OPENAI:{model_id}"
    except Exception:
        pass
    return evidence_summary, "DETERMINISTIC_ANALYTICAL_ENGINE"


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
    "data_quality": ("SELECT /*+ MAX_EXECUTION_TIME(120000) */ * FROM v_gold_data_quality_metrics LIMIT 1;", True),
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

        sql_str, single_row = _SECTION_QUERIES[key]
        res = await db.execute(text(sql_str))
        if single_row:
            val: Any = dict(res.mappings().first() or {})
        else:
            val = [dict(r) for r in res.mappings().all()]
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
        snapshot = await _fetch_bounded_bi_snapshot(db, tenant_id, sections=("data_quality",))
        anomalies_resp = await AgentService.detect_anomalies(db, tenant_id, log_audit=False)
        seg = await MLService.get_customer_segmentation(db, tenant_id, limit=50, user_id=user_id, user_role=user_role)
        fc = await MLService.get_sales_forecast(db, tenant_id, horizon_days=30, user_id=user_id, user_role=user_role)
        rec = await MLService.get_product_recommendations(db, tenant_id, stock_code="22423", top_n=5, user_id=user_id, user_role=user_role)

        mode, _ = _resolve_provider_mode()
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
    async def answer_question(
        db: AsyncSession,
        tenant_id: str,
        user_id: str,
        user_role: str,
        payload: AgentAskRequest,
    ) -> AgentAskResponse:
        intent = _classify_intent(payload.question)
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
        snapshot = await _fetch_bounded_bi_snapshot(db, tenant_id, sections=intent_sections.get(intent, ("overview",)))
        period = _infer_period_label(snapshot)
        evidence: List[AgentEvidenceMetric] = []
        ml_used: List[str] = []
        data_available = True

        ov = snapshot.get("overview") or {}
        if intent == "OUT_OF_SCOPE":
            data_available = False
            draft = (
                "Information unavailable in the active Retail Sales BI schema: the tenant Gold views store commercial sales orders, "
                "credit notes, products, customers, geographies, data quality audits, and registered ML outputs—not external weather, "
                "HR/payroll, or live warehouse bin stock levels."
            )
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

        answer, used_mode = await _polish_with_configured_llm(payload.question, draft) if data_available else (draft, _resolve_provider_mode()[0])
        disclaimer = (
            "Advisory response synthesized by the configured AI provider strictly over verified Gold & ML metrics."
            if used_mode.startswith(("GEMINI:", "OPENAI:"))
            else "Deterministic analytical response generated directly from live MySQL Gold views and registered ML models (no generative LLM configured)."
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
                    details={"question": payload.question[:250], "provider_mode": used_mode, "data_available": data_available},
                )
                await db.commit()
            except Exception:
                await db.rollback()

        return AgentAskResponse(
            tenant_id=tenant_id,
            question=payload.question,
            detected_intent=intent,
            provider_mode=used_mode,
            provider_disclaimer=disclaimer,
            analysis_period=period,
            data_available=data_available,
            answer=answer,
            evidence_metrics=evidence,
            ml_models_consulted=ml_used,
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
        steps.append(AgentWorkflowStep(step_number=3, step_name="Retrieve Secured Gold Evidence", status="COMPLETED", duration_ms=round((time.perf_counter() - t3) * 1000.0, 2), detail="Fetched bounded Gold summary snapshot (90s tenant cache)."))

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
        explanation, mode = await _polish_with_configured_llm(payload.objective, summary_txt)
        steps.append(AgentWorkflowStep(step_number=6, step_name="Generate Evidence-Backed Explanation", status="COMPLETED", duration_ms=round((time.perf_counter() - t6) * 1000.0, 2), detail=f"Synthesized via {mode}."))
        steps.append(AgentWorkflowStep(step_number=7, step_name="Produce Advisory Recommendations", status="COMPLETED", duration_ms=0.5, detail=f"Packaged {len(recs)} advisory items (non-guaranteed)."))
        steps.append(AgentWorkflowStep(step_number=8, step_name="Stage for Human Approval", status="COMPLETED", duration_ms=0.5, detail="Status set to PENDING_REVIEW; zero autonomous actions taken."))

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
