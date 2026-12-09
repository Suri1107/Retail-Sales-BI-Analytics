# Milestone 13 — Agentic AI Intelligence Layer Report

**Date:** 2026-12-09  
**Starting Checkpoint:** `a82db88` (`main` == `origin/main`)  
**Status:** **Completed, Live-Verified & Synchronized**

---

## 1. Architecture & Persistence Strategy
- **Stack Preserved:** FastAPI + Async SQLAlchemy (`backend/`), React + TypeScript + Vite (`dashboard/`), MySQL 8.4 LTS (`retail_sales_db`), fail-closed `sp_set_app_tenant_context` / `fn_get_effective_tenant()`.
- **Zero Unapproved Database Migrations:** Reused existing Milestone 11 `app_user_activity_logs` (`AGENT_QUERY`, `AGENT_ANOMALY_SCAN`, `AGENT_ANOMALY_ACK`, `AGENT_RECOMMENDATION`, `AGENT_WORKFLOW_RUN`, `AGENT_APPROVAL_DECISION`), ML registry tables, and Gold views (`v_gold_sales_overview`, `v_gold_executive_daily_sales`, `v_gold_monthly_sales_trends`, `v_gold_product_performance`, `v_gold_country_performance`, `v_gold_customer_rfm_segmentation`, `v_gold_data_quality_metrics`).
- **Pending ML Candidates Preserved:** `MDL_PURC_066F4C22AE` and `MDL_PROD_289B3943D6` remained strictly `is_active = FALSE`.
- **Database Integrity:** Bronze (`541,909`), Silver (`541,877`), 10 baseline Gold views, and Migration 008 views remain untouched; `surajdb` never accessed.

---

## 2. Capabilities Implemented

1. **AI BI Assistant (`POST /api/v1/agent/ask`):**
   - Classifies intent (`OVERVIEW`, `REVENUE_TRENDS`, `PRODUCTS`, `CUSTOMERS`, `GEOGRAPHY`, `DATA_QUALITY`, `ML_FORECAST`, `ML_MODELS`, `ANOMALIES`, `OUT_OF_SCOPE`).
   - Validates & blocks prompt/SQL injection patterns via `validate_safe_business_query()`.
   - Clearly returns `data_available: false` and `provider_mode` (`DETERMINISTIC_ANALYTICAL_ENGINE` when no LLM key is set, or optional env-configured `GEMINI_API` / `OPENAI_API`).
2. **Intelligent Anomaly Detection (`GET /api/v1/agent/anomalies`, `POST /api/v1/agent/anomalies/{fingerprint}/acknowledge`):**
   - Computes Modified Z-Score (Median / MAD) revenue spikes & drops, SKU refund-rate/negative-net anomalies, and high-value customer behavior shifts.
   - Deduplicates and suppresses previously acknowledged fingerprints via `AGENT_ANOMALY_ACK`.
3. **AI Recommendation Engine (`GET /api/v1/agent/recommendations`):**
   - Consults active ML models (`MDL_FC_HEURISTIC_V1`, `MDL_CUST_5906AFE772`, `MDL_PROD_B372BF8302`) and active anomalies with priority, confidence score, supporting metrics, and explicit non-guarantee disclaimers.
4. **Controlled 8-Step Workflow Orchestration & Human Approval (`POST /api/v1/agent/workflows/run`, `POST /api/v1/agent/workflows/{run_id}/decision`, `GET /api/v1/agent/history`):**
   - Stages runs in `PENDING_REVIEW` (`advisory_only: true`); requires explicit human `APPROVED`/`REJECTED` review (`ADMIN`, `TENANT_ADMIN`, `ANALYST`), persisted cleanly in `app_user_activity_logs`.
5. **Performance & Security:**
   - Lazy per-tenant per-section Gold snapshot cache (`300s` TTL) + `MAX_EXECUTION_TIME(120000)` + `LIMIT` bounds prevent redundant slow Gold scans.

---

## 3. Frontend Integration (`dashboard/`)
- Added `Agentic AI` section in [Sidebar.tsx](../../dashboard/src/components/layout/Sidebar.tsx), mounted in [App.tsx](../../dashboard/src/App.tsx), typed in [types/index.ts](../../dashboard/src/types/index.ts), connected in [api.ts](../../dashboard/src/services/api.ts), and built interactive tabs in [AgenticAIViews.tsx](../../dashboard/src/components/views/AgenticAIViews.tsx).

---

## 4. Verification Snapshot
- **Milestone 13 Unit Tests (`backend/tests/test_milestone13_agent.py`):** `5 passed` (prompt/SQL injection rejection, out-of-scope honesty, anomaly deduplication, 8-step workflow & human approval history, cross-tenant `404`, and `AUDITOR` RBAC `403`).
- **Live FastAPI + MySQL 8.4 Verification (`scratch/verify_milestone13_live.py`):** Verified `/agent/ask` (`OVERVIEW`, `OUT_OF_SCOPE`, injection `422`), `/agent/anomalies` (`6` active anomalies detected), `/agent/recommendations` (`MDL_FC_HEURISTIC_V1`, `MDL_CUST_5906AFE772`, `MDL_PROD_B372BF8302`), `/agent/workflows/run` -> human `APPROVED` decision -> `/agent/history`, cross-tenant rejection, and unchanged pending ML flags (`MDL_PURC_066F4C22AE=False`, `MDL_PROD_289B3943D6=False`).
- **Complete Validation (`scripts/git_backup.ps1`):** `130 passed` backend pytest tests, `tsc --noEmit` exit `0`, and `vite build` (`2,432` modules).
