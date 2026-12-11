# Changelog

All notable milestones and verified changes for the **Retail Sales BI Analytics Platform** are documented below.

## [Global Currency & Region Upgrade] — Region → Country Selection & Live FX Conversion
- Added backend `FXRateService` (`backend/app/services/fx_service.py`) and `GET /api/v1/analytics/fx-rates` (`backend/app/api/v1/endpoints/analytics.py`, `backend/app/schemas/analytics.py`) fetching live `GBP`-anchored rates (`open_er_api` primary + `frankfurter` secondary) with `15`-minute TTL caching, stale-live fallback, offline reference fallback, ISO `fetched_at` timestamps, and single-hop `convert_from_gbp` math.
- Created `dashboard/src/utils/geographyCurrency.ts` and `dashboard/src/context/CurrencyContext.tsx` (`CurrencyProvider`, `useCurrency`) supporting 5 global regions (`Asia-Pacific`, `Europe`, `North America`, `South America`, `Middle East & Africa`), dynamically filtered official countries defaulting to `Asia-Pacific -> India (INR, ₹)`, shared-currency parity across Eurozone markets (`EUR`), zero double-conversion guarantee, and session persistence across `localStorage` and MySQL user preferences (`/api/v1/auth/preferences` `ui_settings_json`).
- Upgraded `Header.tsx` (`App.tsx`) with cascading **Region** and **Country** selectors beside tenant context plus a live/cached currency & timestamp indicator badge with on-demand FX refresh.
- Integrated `useCurrency()` and locale-aware `AnimatedCounter` across all analytics tabs (`OverviewTab`, `TrendsTab`, `ProductsTab`, `CustomersTab`, `GeographyTab`, `CancellationsTab`) and views (`SalesViews`, `ProductViews`, `CustomerViews`, `ReportsViews`, `MachineLearningViews`, `AgenticAIViews`) without mutating stored MySQL amounts.
- Added `backend/tests/test_fx_currency.py` (`5` tests) and verified live FX quotes (`INR`, `GBP`, `USD`, `EUR` Germany/France parity, `JPY`, `AED`, `BRL`), `tsc --noEmit`, and `vite build` (`2,437` modules).

## [Auth Upgrade] — Log In & Create Account Authentication Experience
- Added public self-service registration endpoint `POST /api/v1/auth/signup` (`backend/app/api/v1/endpoints/auth.py`) backed by `PublicSignupRequest` (`backend/app/schemas/persistence.py`, `extra="forbid"` blocking privilege fields), Argon2id password hashing, password strength & match validation, duplicate email protection (`409`), active-tenant enforcement (`403`), rate limiting (`429`), and hardcoded non-privileged default role `ANALYST`.
- Upgraded `LoginModal.tsx`, `AuthContext.tsx`, `Header.tsx`, `AuthRequiredState.tsx`, `api.ts`, and `types/index.ts` with smooth animated **Log In** and **Create Account** views (`AnimatePresence`), confirm-password validation, auto-redirect to Log In after registration, and universal replacement of all `"Sign In"` wording with `"Log In"` across every dashboard tab and view.
- Added `backend/tests/test_auth_signup.py` and verified end-to-end registration, duplicate blocking, privilege-escalation rejection (`422` / `403`), Argon2id login, TypeScript `--noEmit`, and Vite production build.

## [Milestone 15] — Production Readiness & Deployment
- Added fail-closed production secret validation (`Settings.validate_production_secrets()` in `backend/app/core/config.py`), auto-disabled production Swagger/OpenAPI when `ENVIRONMENT=production`, structured request logging (`backend/app/core/logging_config.py`), and HTTP security headers + `X-Request-ID` tracing in `backend/app/main.py`.
- Extended `dbapi_exception_handler` in `backend/app/main.py` so `45213`, `20323`, and `20326` tenant isolation errors consistently map to `HTTP 403 TENANT_SECURITY_ERROR`; added unhandled `500` exception sanitization and explicit CORS method/header whitelists.
- Added login brute-force sliding-window rate limiting (`backend/app/core/rate_limiter.py`, `HTTP 429` + `Retry-After`) and sanitized DB auth errors in `backend/app/api/v1/endpoints/auth.py`.
- Implemented bounded tenant-isolated TTL caching (`backend/app/core/cache.py`, `27,068ms` cold -> `3.7ms` warm `/analytics/overview`) across Gold `analytics.py` endpoints with automatic invalidation on `/datasets/activate`, plus `/health/live`, fail-closed `/health/ready` (`503` on DB down), and pool/cache metrics in `/health`.
- Made dashboard layout responsive for mobile/tablet viewports with a slide-over navigation drawer (`Sidebar.tsx`, `Header.tsx`, `App.tsx`) and `VITE_API_BASE_URL` configuration in `dashboard/src/services/api.ts`.
- Added production containerization and reverse-proxy configs (`.dockerignore`, `Dockerfile.backend`, `dashboard/Dockerfile`, `deploy/nginx.conf`, `docker-compose.yml`, updated `.env.example`).
- Added `backend/tests/test_milestone15_production_readiness.py` (`5` tests) and verified `140` pytest tests passing, live MySQL 8.4 E2E checks, TypeScript `--noEmit` exit `0`, and Vite production build.

## [Milestone 14] — Production-Grade AI Intelligence
- Created `backend/app/services/ai_provider_service.py` (`AIProviderService`) supporting configurable `AI_PROVIDER=deterministic|gemini|openai|auto`, header-based Gemini authentication (`x-goog-api-key` — never query-string URLs), multi-turn conversation context, retry/backoff (`AI_MAX_RETRIES`), secret redaction (`redact_sensitive_text`), objective grounding scoring (`evaluate_grounding`), and honest fallback diagnostics.
- Added `GET /api/v1/agent/provider/status` and `POST /api/v1/agent/anomalies/{fingerprint}/investigate` in `backend/app/api/v1/endpoints/agent.py` and `backend/app/services/agent_service.py`.
- Upgraded `/agent/ask` (`backend/app/schemas/agent.py`) with `conversation_id` / `conversation_history` multi-turn memory scoped by `(tenant_id, user_id)` in `app_user_activity_logs`, follow-up intent resolution (`_classify_conversational_intent`), multi-step `reasoning_steps`, `explainable_insights`, human-approved `suggested_actions`, and `AIResponseEvaluation` metrics.
- Implemented correlated anomaly root-cause analysis (`investigate_anomaly`) with hypotheses, correlated Gold/ML metrics, advisory workflow staging actions, and `AGENT_ANOMALY_INVESTIGATION` persistence (zero new schema DDL required).
- Upgraded `AgenticAIViews.tsx`, `api.ts`, and `types/index.ts` with multi-turn thread controls, reasoning traces, ML explainability blocks, evaluation telemetry pills, and inline anomaly root-cause investigation.
- Added `backend/tests/test_milestone14_ai_intelligence.py` (`5` tests) and verified `135` pytest tests passing, live FastAPI + MySQL 8.4 multi-turn & anomaly RCA checks, TypeScript `--noEmit` exit `0`, and Vite production build (`2,435` modules).

## [UX Upgrade] — Premium Dashboard Animations & Interaction Layer
- Added reusable Framer Motion primitives (`AnimatedPage`, `AnimatedCard`, `AnimatedSection`, `AnimatedChartContainer`, `AnimatedProgressBar`) in `dashboard/src/components/common/MotionPrimitives.tsx` with staggered slide-in, float-and-settle cards, spring tab transitions (`AnimatePresence` in `App.tsx`, `MachineLearningViews.tsx`, `AgenticAIViews.tsx`), accordion sidebar menus (`Sidebar.tsx`), and full `prefers-reduced-motion` support.
- Upgraded `AnimatedCounter.tsx` to smoothly interpolate across live value updates (`previousValue -> target`) instead of resetting to zero, and applied dynamic counting across KPI cards, donut totals, Forecast metrics, Propensity scores, and Financial Reports (`ReportsViews.tsx`).
- Animated all Recharts graphs across every dashboard tab (`OverviewTab`, `TrendsTab`, `ProductsTab`, `CustomersTab`, `GeographyTab`, `CancellationsTab`, `DataQualityTab`, and `MachineLearningViews`) including progressive area/line draws, bottom-to-top vertical bars, left-to-right horizontal bars, expanding donut segments, sequential multi-series delays, interactive date-range/filter chart transitions, and subtle axis/legend entrance reveals in `dashboard/src/index.css`.
- Implemented a zero-dependency Web Audio synthesizer (`dashboard/src/utils/sound.ts`) and `SoundProvider` (`dashboard/src/context/SoundContext.tsx`) with water-droplet navigation taps, soft digital clicks, login/approval chimes, `75ms` anti-overlap throttling, browser autoplay compliance, and a persisted `Sound On / Muted` header toggle (`Header.tsx`).

## [Milestone 13] — Agentic AI Intelligence Layer
- Added environment-configured AI provider settings (`AI_PROVIDER=deterministic|gemini|openai`, `GEMINI_API_KEY`, `OPENAI_API_KEY`, `AI_TIMEOUT_SECONDS`) in `backend/app/core/config.py` and `.env.example`, defaulting to an explicitly labeled `DETERMINISTIC_ANALYTICAL_ENGINE` when no LLM key is configured.
- Created modular Agentic AI backend services & schemas (`backend/app/schemas/agent.py`, `backend/app/services/agent_service.py`, `backend/app/api/v1/endpoints/agent.py`, mounted at `/api/v1/agent` in `backend/app/api/v1/router.py`) reusing Gold views, `MLService`, and `app_user_activity_logs` (zero unapproved schema DDL).
- Implemented natural-language BI Assistant Q&A (`/agent/ask` with prompt/SQL injection validation & out-of-scope honesty), Modified Z-Score anomaly detection (`/agent/anomalies` & `/anomalies/{fingerprint}/acknowledge` duplicate suppression), ML-grounded recommendations (`/agent/recommendations`), controlled 8-step workflow execution (`/agent/workflows/run`), human approval decisions (`/agent/workflows/{run_id}/decision` RBAC-guarded), and persisted audit history (`/agent/history`), with `300s` per-tenant per-view lazy caching.
- Integrated interactive `Agentic AI` section and 5 sub-views (`dashboard/src/components/views/AgenticAIViews.tsx`, `Sidebar.tsx`, `App.tsx`, `api.ts`, `types/index.ts`).
- Preserved pending ML candidates (`MDL_PURC_066F4C22AE`, `MDL_PROD_289B3943D6` remain `is_active=FALSE`), Bronze (`541,909`), Silver (`541,877`), and baseline Gold views.
- Verified `130` pytest tests passing (including `backend/tests/test_milestone13_agent.py`), live API/MySQL Agentic AI integration tests, TypeScript `--noEmit` clean, and Vite production build (`2,432` modules).

## [Milestone 12] — Actual Machine Learning Training, Evaluation & Agentic AI Readiness
- Pinned core ML dependencies (`scikit-learn==1.9.1`, `scipy==1.18.1`, `statsmodels==0.15.0`, `joblib==1.6.0`) and runtime packages in `backend/requirements.txt`.
- Replaced single-model training prototypes with modular benchmarked suites under `backend/app/services/ml_trainers/` (`forecasting.py`, `segmentation.py`, `propensity.py`, `recommendation.py`, `common.py`), generating `.joblib` pipelines + JSON manifests + charts under `storage/models/` (excluded from Git) and verifying SHA-256 checksums before loading artifacts in `backend/app/services/ml_service.py`.
- Upgraded `MLTrainRequest` (`activate=False` default) and `MachineLearningViews.tsx` so trained candidates register without auto-activating before user approval.
- Extended prediction schemas (`backend/app/schemas/ml.py`, `dashboard/src/types/index.ts`) with future Agentic AI advisory fields (`model_name`, `prediction_timestamp`, `dataset_upload_id`, `confidence_score`, `model_limitations`, `explainable_insights`, `suggested_actions` with `advisory_only=True`).
- Executed single-domain benchmarks against `retail_sales_db`:
  - `SALES_FORECAST` (`MDL_SALE_53334D3DFE`, RandomForest vs baselines; simple heuristic baseline still outperformed on Q4 61-step WAPE `22.67%` vs `31.37%`).
  - `CUSTOMER_SEGMENTATION` (`MDL_CUST_5906AFE772`, `KMeans K=5`, `Silhouette=0.3892`, `Bootstrap ARI=0.9816`, refund-safe signed-log handling of `44` negative-net-spend accounts).
  - `PRODUCT_RECOMMENDATION` (`MDL_PROD_B372BF8302`, `ContentVelocityHybrid` over `3,898` commercial SKUs, `16.75%` coverage, `1.87%` avg refund rate; honestly labeled content similarity pending approved basket view).
  - `PURCHASE_PROPENSITY` strictly gated (`HTTP 412 TEMPORAL_SNAPSHOT_VIEW_REQUIRED`) so lifetime `total_orders >= 2` is never substituted for future 30-day temporal prediction.
- Deployed Migration `008` (`sql/migrations/008_create_ml_temporal_views.sql`, `sql/provisioning/05_grant_ml_temporal_views.sql`, rollback `sql/rollback/008_drop_ml_temporal_views.sql`): additive `SQL SECURITY DEFINER` views `v_gold_ml_customer_daily_activity` and `v_gold_ml_invoice_baskets`, verified with fail-closed `-20326` / `-20323` isolation.
- Executed controlled activation (`scripts/activate_milestone12_models.py`): `CUSTOMER_SEGMENTATION` (`MDL_CUST_5906AFE772`), `PRODUCT_RECOMMENDATION` (`MDL_PROD_B372BF8302`), and `SALES_FORECAST` restored to `MDL_FC_HEURISTIC_V1`.
- Completed temporal 30-day `PURCHASE_PROPENSITY` (`MDL_PURC_066F4C22AE`, `RandomForestCalibrated`, out-of-time `ROC-AUC=0.7442`, `PR-AUC=0.6458`, `Brier=0.1823`) and chronological held-out basket `PRODUCT_RECOMMENDATION` (`MDL_PROD_289B3943D6`, `BasketItemCF`, `P@5=0.1273`, `NDCG@5=0.1587` vs Popularity `0.0789`), both registered with `is_active=FALSE` pending user approval.
- Verified `124` backend pytest tests passing, `tsc --noEmit` & Vite production build passing, and documented full benchmark comparisons in `docs/milestones/MILESTONE_12_TRAINING_REPORT.md` & `docs/milestones/MILESTONE_12_MIGRATION_008_RECOVERY_REPORT.md`.

## [Milestone 11] — Complete Data Persistence Architecture
- Added additive MySQL persistence schema (`sql/migrations/007_create_persistence_architecture.sql`), least-privilege grants (`sql/provisioning/04_grant_persistence_tables.sql`), and controlled deployment runner (`scripts/deploy_milestone11_persistence.py`): `app_user_login_history`, `app_user_activity_logs`, `app_user_preferences`, `app_tenant_settings`, `tenant_dataset_file_archive`, `analytics_saved_configs`, `analytics_generated_reports`, `ml_model_registry` (with 4 baseline heuristic seeds), and `ml_prediction_history`.
- Implemented persistent user registration (`POST /api/v1/auth/register`), user management (`/users`, `/users/{user_id}`), `app_users.last_login_at` updates, login history (`/login-history`), activity audit logs (`/activity`), dashboard preferences (`/preferences`), and tenant settings (`/tenant-settings`) in `backend/app/api/v1/endpoints/auth.py` and `backend/app/services/audit_service.py`.
- Implemented original CSV/XLSX file archival under `storage/uploads/` (outside Git), SHA-256 verification, upload history (`GET /api/v1/datasets/history`), and path-traversal-guarded file recovery (`GET /api/v1/datasets/archive/{upload_id}/download`) in `backend/app/services/dataset_service.py` and `backend/app/api/v1/endpoints/datasets.py`.
- Implemented saved analytics filter presets (`/api/v1/analytics/configs`) and persisted CSV report snapshots (`/api/v1/analytics/reports/generate`, `/reports`, `/reports/{report_id}/download`) under `storage/reports/` in `backend/app/services/analytics_persistence_service.py`.
- Implemented reproducible ML model training (`backend/app/services/ml_training_service.py`) storing `model_artifact.json` + `experiment_manifest.json` under `storage/models/`, model registry & activation endpoints (`/api/v1/ml/models`, `/models/train`, `/models/{model_version_id}/activate`), duplicate-version `409 Conflict` protection, prediction provenance logging (`ml_prediction_history`), and prediction history (`GET /api/v1/ml/predictions/history`), while keeping preliminary heuristic predictions explicitly flagged with `is_heuristic: true`.
- Connected persistence UIs across `AdminViews.tsx`, `DataManagementViews.tsx`, `ReportsViews.tsx`, `MachineLearningViews.tsx` (including dynamic heuristic vs. trained runtime banner), `Sidebar.tsx`, `App.tsx`, and `api.ts`.
- Added Milestone 11 test suite (`backend/tests/test_milestone11_persistence.py`) with all `120` pytest tests passing, `tsc --noEmit` & Vite production build passing, and live FastAPI + MySQL 8.4 restart-recovery & cross-tenant isolation verified.

## [Milestone 10] — Frontend & Backend Integration
- Connected Dataset Management lifecycle (`GET /datasets/active`, `GET /datasets/manifests`, `POST /datasets/upload`, `POST /datasets/process`, `POST /datasets/activate`) in `dashboard/src/components/views/DataManagementViews.tsx`.
- Integrated Preliminary Heuristic Machine Learning Dashboard (`dashboard/src/components/views/MachineLearningViews.tsx`) across 5 views with explicit preliminary heuristic banners.
- Integrated Phase 3 Analytics: Quarantined Exceptions audit table in `dashboard/src/components/tabs/DataQualityTab.tsx` and Market Basket Co-Purchase Affinity UI in `dashboard/src/components/tabs/ProductsTab.tsx`.
- Added `MAX_EXECUTION_TIME(15000)` safety guardrail and clean tenant-context rollback on `/api/v1/analytics/affinity` in `backend/app/api/v1/endpoints/analytics.py`, plus `MAX_EXECUTION_TIME(2000)` + velocity fallback in `backend/app/services/ml_service.py`.
- Verified `105` pytest tests passing, TypeScript `--noEmit` clean, and Vite production build (`2,431` modules).

## [Milestone 9] — FastAPI Backend Completion & ML Readiness
- Implemented Dataset Management endpoints and service (`backend/app/api/v1/endpoints/datasets.py`, `backend/app/services/dataset_service.py`).
- Implemented Preliminary Heuristic ML endpoints and service (`backend/app/api/v1/endpoints/ml.py`, `backend/app/services/ml_service.py`).
- Added `/api/v1/analytics/affinity` and `/api/v1/analytics/exceptions` endpoints and schemas.

## [Milestone 8] — Controlled Gold View Baseline Restoration
- Restored all 10 baseline `v_gold_*` views from Migration 006 (`DEFINER='gold_view_definer'@'localhost'`, `SQL SECURITY DEFINER`).
- Added optimization research & regression test suite (`backend/tests/test_milestone8_optimization.py`, `sql/candidate/`).

## [Milestones 1–7] — Database Foundation, Security, Medallion Pipeline, APIs & Core UI
- Provisioned MySQL 8.4 schema (`app_tenants`, `app_users`, `tenant_user_mapping`, L1–L3 concurrency registries, Raw/Staging/Work/Silver tables, and 10 Gold views).
- Executed initial governed Bronze ingestion (`UPL_LEGACY_BRONZE_001`: 541,909 staged, 541,877 valid Silver, 32 quarantined).
- Built FastAPI authentication/analytics core and React + TypeScript dashboard shell.
