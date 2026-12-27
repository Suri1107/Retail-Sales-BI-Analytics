# Changelog

All notable milestones and verified changes for the **Retail Sales BI Analytics Platform** are documented below.

## [Milestone 20] — Live Browser Verification & Final <3s Performance Optimization
- **Cold-Path Optimizations:** Lowered `MAX_EXECUTION_TIME` to `1000ms` (`cancellations`, `data-quality`) and `1200ms` (`exceptions`) in `backend/app/api/v1/endpoints/analytics.py`, and added SHA-256-keyed `_ARTIFACT_CACHE` + `600ms` affinity fallback bound in `backend/app/services/ml_service.py`.
- **Measured API Improvements:** `cancellations` (`1,103.7–1,295.5ms` cold / `4.3–21.6ms` warm), `data-quality` (`1,022.0–1,028.3ms` cold / `5.7–12.7ms` warm), `exceptions` (`1,214.8–1,234.4ms` cold / `6.9–12.0ms` warm), `ml/recommendations` (`45.1–77.3ms` cold), `agent/recommendations` (`90.9–210.1ms` cold), and private workspace `WS_AF60525DBC03` `agent/recommendations` (`2,785.7ms` cold, down from `4,287.2ms`).
- **Live Chrome DevTools Verification (`127.0.0.1:9222`, isolated profile):** Verified all 13 target tabs (`92.9–564.1ms` 1st load, `99.6–216.2ms` 2nd load), 8 core tabs (`101.8–449.4ms`), and `WS_AF60525DBC03` browser isolation with `0` console errors and `0` failed network requests; documented in `docs/milestones/MILESTONE_20_VERIFICATION_REPORT.md`.

## [Milestone 19] — Dashboard-Wide 3-Second Loading & Navigation Optimization
- **Root-Cause Fixes:** Eliminated 43–50s cold scans on unindexed `v_gold_cancellation_and_churn_analysis`, `v_gold_data_quality_metrics`, and `v_gold_data_quality_exceptions`, fixed `AgenticAIViews.tsx` and `MachineLearningViews.tsx` mounting fan-outs (where all sub-tabs fetched simultaneously and blocked rendering behind full-page spinners), and fixed mid-request pooled connection context loss (`-20326`) after `MLService._log_prediction` commits.
- **Backend Optimizations:**
  - Wrapped `GET /api/v1/analytics/cancellations`, `/data-quality`, `/exceptions`, `GET /api/v1/ml/forecast`, `/segmentation`, `/recommendations`, and `GET /api/v1/agent/anomalies`, `/recommendations` in tenant-aware singleflight `analytics_cache.get_or_compute` (`backend/app/api/v1/endpoints/analytics.py`, `ml.py`, `agent.py`), with `acknowledge_anomaly` invalidating stale tenant caches.
  - Added bounded `MAX_EXECUTION_TIME` hints + clean rollback/tenant-context restoration and fast fallbacks (`v_gold_monthly_sales_trends` for cancellations, `tenant_dataset_prepared_manifest` for data quality) so even uncached cold requests complete in `<= 2.61s`.
  - Updated `AgentService._fetch_bounded_bi_snapshot` (`backend/app/services/agent_service.py`) to read `analytics_cache` / `tenant_dataset_prepared_manifest` directly (`<10ms`) instead of triggering 41s `v_gold_data_quality_metrics` scans, and updated `MLService._log_prediction` (`backend/app/services/ml_service.py`) to restore `sp_set_app_tenant_context` after commit/rollback.
  - Expanded `backend/app/main.py` `_prewarm_default_tenant_caches()` with resilient per-task error isolation so `TENANT_DEFAULT` caches warm cleanly at startup.
- **Frontend Optimizations:**
  - Added client-side `cachedGet(...)` deduplication and TTL caching to ML and Agentic AI endpoints in `dashboard/src/services/api.ts`.
  - Converted `MachineLearningViews.tsx` and `AgenticAIViews.tsx` to lazy per-subtab data fetching and non-blocking inline loading states so tab switches stay instant (`<500ms`) and `AI BI Assistant` renders immediately.
- **Verified Before -> After API Timings (`TENANT_DEFAULT`, 13 affected tabs):**
  - `cancellations`: `43,180–45,400ms` uncached -> `2,612.2ms` cold / `5.6ms` warm
  - `data-quality`: `44,708–49,783ms` uncached -> `2,521.8ms` cold / `24.4ms` warm
  - `exceptions`: `3,463.6ms` cold / `4,026.6ms` warm -> `2,013.3ms` cold / `4.2ms` warm
  - `agent/recommendations`: `41,807ms` uncached -> `636.6ms` cold / `4.9ms` warm
  - `ml/recommendations`: `939.0ms` cold / `2,854.5ms` warm -> `580.4ms` cold / `4.8ms` warm
  - Remaining ML & Agentic AI endpoints (`forecast`, `segmentation`, `purchase-prediction`, `models`, `predictions/history`, `provider/status`, `anomalies`, `history`): `8.4–56.4ms` cold / `2.9–21.0ms` warm.
  - Verified live `WS_AF60525DBC03` tenant isolation across `cancellations`, `data-quality`, and `agent/recommendations`.

## [Reports Separation] — Financial Statements vs. Audit Trail & Lineage
- Separated `ReportsViews.tsx` (`reports-financial` vs `reports-audit`) into two completely distinct interfaces:
  - **Financial Statements (`ReportsViews.tsx`):** Preserved GAAP-reconciled financial summary, Gross-to-Net revenue breakdown, invoice metrics, persisted report snapshots, CSV download, and saved analytics configurations.
  - **Audit Trail & Lineage (`AuditLineageView.tsx`):** Built a dedicated compliance and provenance view backed live by `/auth/activity`, `/auth/login-history`, `/datasets/history`, `/datasets/manifests`, and `/datasets/active-version`, featuring Bronze → Staging → Silver → Gold lineage cards, audit event distribution `BarChart`, security login events table, dataset upload/transformation history, searchable/filterable activity audit log, and CSV export.
- Verified live tenant isolation across `TENANT_DEFAULT` and `WS_AF60525DBC03`, `pytest`, `tsc --noEmit`, and `vite build`.

## [Milestone 18C] — Dashboard Functionality, Multi-Filter & Export Audit
- Added backend filtered overview support (`start_date`, `end_date`, `country`, `stock_code`) on `GET /api/v1/analytics/overview` and a tenant-isolated `GET /api/v1/analytics/export` endpoint (`backend/app/services/export_service.py`) generating real CSV, multi-sheet Excel (`.xlsx` via `openpyxl`), and standards-compliant PDF (`.pdf`) downloads respecting active filters and currency conversion.
- Audited all dashboard buttons and controls (`scratch/audit_buttons.py`), replacing simulated trend/category data and non-functional buttons in `OverviewTab.tsx` with live `/analytics/daily` and `/analytics/products` series, period comparison toggle, collapsible multi-filter bar (`Apply`/`Reset`), and CSV/XLSX/PDF export dropdown with download confirmation and error handling.
- Wired `Header.tsx` Notification Bell and Help popovers so zero dead buttons remain across the dashboard.

## [Milestone 18B] — Distinct Analytical Sub-Views (Zero Duplicate Tables)
- Replaced duplicate `SalesViews.tsx` rendering with two distinct analytical views backed by live `/analytics/daily`, `/analytics/monthly`, and `/analytics/overview` APIs:
  - **Commercial Orders (`sales-orders`):** Order KPIs (`Total Commercial Orders`, `Total Units Fulfilled`, `AOV`, `Guest Checkout Orders`), animated daily order volume `AreaChart`, and searchable order/fulfillment ledger with `Units / Order`.
  - **Revenue Reconciliation (`sales-revenue`):** Reconciliation KPIs (`Gross Commercial Billing`, `Credit Note Deductions`, `Net Commercial Revenue`, `Reconciliation Variance`), Gross-to-Net Waterfall `BarChart`, Monthly Gross vs. Net & Refunds `BarChart`, and daily expected-vs-reported variance audit table.
- Replaced duplicate `ProductViews.tsx` rendering with two distinct analytical views backed by `/analytics/products` and `/analytics/daily`:
  - **Merchandising Catalog (`products-catalog`):** Catalog KPIs, Top 10 SKU Revenue Contribution horizontal `BarChart`, click-to-inspect SKU detail drawer, and pricing/share directory.
  - **Velocity Analysis (`products-inventory`):** Active selling-span calculation, `Units / Day` and `Units / Order` KPIs, Daily Unit Demand `AreaChart`, and Fast / Steady / Slow Mover tier rankings.
- Upgraded `CustomerViews.tsx` (`customers-directory` vs `customers-cohorts`) so **LTV & Cohort Retention** groups customers by actual `first_purchase_date` month (`YYYY-MM`), rendering Cohort Retention % & Avg LTV charts and cohort table distinct from the searchable **Customer Account Directory**.

## [Data Quality & Sidebar Tenant Sync Upgrade]
- Upgraded `DataQualityTab.tsx` with an animated Valid vs. Quarantined donut chart (`PieChart`), a 4-card completeness/integrity summary (Total Staged & Valid %, Conformed Missing Values & Field Completeness %, Invalid/Quarantined, Duplicates & Completeness), a green `"100% Data Quality — No Issues Detected"` state when all tracked anomaly counts are zero, and fixed integer/k Y-axis tick formatting (`allowDecimals={false}`) eliminating repeated `0k` labels.
- Fixed the private-workspace sidebar tenant mismatch in `AuthContext.tsx` and `Sidebar.tsx` so `WS_*` workspace IDs are preserved across `getActiveTenants()` directory refreshes and displayed identically in both Header and Sidebar.
- Verified live backend tenant isolation on `/api/v1/analytics/data-quality` (`TENANT_DEFAULT` vs `WS_AF60525DBC03`).

## [Milestone 18A] — Interactive Global Sales Map & Domestic Geography KPIs
- Added interactive 7-continent world choropleth map (`dashboard/src/components/tabs/GlobalSalesMap.tsx`) powered by `d3-geo`, `topojson-client`, and locally bundled `world-atlas/countries-110m.json` below the existing Geography KPIs, bar chart, and country table without duplicate API/DB queries.
- Implemented ISO-3166 country normalization (`dashboard/src/utils/countryIsoMap.ts`) with unmapped/microstate location reporting, log-scaled light-to-dark blue gradient, grey missing-data fill, distinct negative-revenue highlight (`#E11D48`), dynamic legend, hover tooltips, click detail drawer, metric switcher (`Revenue`, `Orders`, `Customers`, `Refunds`, `Units Sold`), continent presets (defaulting to World), zoom/pan/reset, fullscreen toggle, and live currency conversion.
- Fixed `GeographyTab.tsx` Domestic Market KPIs so `Domestic Net Value` and `Cross-Border Share` are computed from the user's selected country in `CurrencyContext` rather than the highest-revenue country.

## [Milestone 17D] — Permanent Gold Summary Optimization & Resumable Affinity
- Implemented version-scoped pre-aggregated Gold summary tables (`sql/migrations/010_permanent_gold_optimization.sql`, `gold_agg_*` keyed by `(tenant_id, dataset_id, upload_id, fencing_token)` with `utf8mb4_bin` collation) and switched the 7 `v_gold_*` views via `sql/migrations/010b_switch_gold_views.sql` (`SQL SECURITY DEFINER`, joining `tenant_dataset_active_version`).
- Decoupled full SKU co-purchase affinity into a separate resumable chunked background procedure (`sp_refresh_tenant_affinity_chunk` + `gold_agg_affinity_job_status` + `scripts/run_m17d_affinity_job.py` + non-blocking post-activation task in `DatasetService._run_background_affinity_job`) while keeping the 6 core summaries synchronous during `activate_dataset` and blocking partial/incomplete affinity results (`js.status = 'COMPLETED'`).
- Added paginated affinity (`LIMIT`/`OFFSET` on `GET /api/v1/analytics/affinity` + fast-path status guard) and `600s` activation/process HTTP timeouts (`dashboard/src/services/api.ts`, `dataset_service.py`).
- Added automated backfill-before-switch deployment (`scripts/deploy_milestone17d_optimization.py`) with `mysqldump` backup, advisory lock, `utf8mb4_bin` & grant preflight checks, active-tenant context prevalidation, and automatic rollback (`sql/migrations/010_rollback_permanent_gold_optimization.sql`).
- Verified live `retail_sales_db` cold API latencies down from `66–70s` to `11.8–638.7 ms` (`overview` `39.69 ms` cold / `13.43 ms` warm, exact `19,865` orders / `9,679,867.53` net sales), `158` backend tests passed, `tsc --noEmit`, and `vite build`.

## [Milestone 17C] — Login Simplification & Dashboard Performance Optimization
- Simplified unified access UI (`LoginModal.tsx`, `AuthRequiredState.tsx`): renamed modal & button heading to `"Sign In"`, removed `"Create New Account"` from the unified modal while preserving the homepage `"Create Account"` button, and retained `"Sign in as User"` and `"Sign in as Admin"` with animated transitions and `"Back"` navigation.
- Upgraded `backend/app/core/cache.py` (`TenantTTLCache`) with dataset-version-aware keys (`upload_id#fencing_token`), singleflight request coalescing (`get_or_compute`), `900s` default TTL (`ANALYTICS_CACHE_TTL_SECONDS`), customer RFM caching (`GET /api/v1/analytics/customers`), bounded `asyncio.Semaphore(2)` parallelization in `AppsmithAdminService.get_analytics_snapshot`, and background startup prewarming in `backend/app/main.py`.
- Added client-side tenant-scoped TTL caching + in-flight request deduplication (`cachedGet`, `clearClientAnalyticsCache` in `dashboard/src/services/api.ts`, cleared on `logout` and `/datasets/activate`), React `lazy()` + `Suspense` splitting for inactive tabs and `PlatformAdminDashboard` in `dashboard/src/App.tsx`, and two-stage progressive loading (KPIs first, secondary panels in parallel) in `OverviewTab.tsx`.
- Added `backend/tests/test_milestone17c_cache_and_auth.py` and verified warm API latency, TypeScript, Vite split bundles, and full pytest suite.

## [Milestone 17] — Unified Authentication & Private Administrative Dashboard
- Upgraded unified authentication (`LoginModal.tsx`, `AuthContext.tsx`, `Header.tsx`, `AuthRequiredState.tsx`) on a single URL with three animated entry options (`Sign in as User`, `Create New Account`, `Sign in as Admin`), form reveal only after selection, smooth transitions, and `Back` navigation.
- Added dedicated Platform Owner login (`POST /api/v1/auth/admin/login`, `GET /api/v1/auth/admin/mfa-status` in `backend/app/api/v1/endpoints/auth.py`), RFC 6238 TOTP MFA (`verify_totp_code` in `backend/app/core/security.py`, `ADMIN_MFA_SECRET`/`ADMIN_MFA_REQUIRED`), and `is_platform_owner`/`mfa_verified` claims enforced server-side in `require_platform_owner`.
- Built the complete 8-module `PlatformAdminDashboard.tsx` (`Overview`, `User Management`, `Dataset Explorer` with inferred schema & preview, `Analytics Explorer` with tenant lineage, `ML Monitoring`, `AI Monitoring`, `System Health` backed by `runtime_metrics`, `Audit Logs`), featuring 30-second auto-refresh, search/filtering/pagination, CSV exports, drill-downs, animated charts/counters, subtle sound effects, and Dark/Light theme toggle, alongside read-only Appsmith integration (`deploy/appsmith/`).
- Added MFA/RBAC/health tests in `backend/tests/test_appsmith_admin.py` and verified `pytest`, `tsc --noEmit`, and `vite build`.

## [Milestone 16] — Private Customer Workspaces
- Upgraded `POST /api/v1/auth/signup` (`backend/app/api/v1/endpoints/auth.py`, `backend/app/schemas/persistence.py`) so every newly registered customer automatically receives a private, isolated `WS_*` workspace (`app_tenants` + `app_tenant_settings`) and `OPERATOR` workspace-owner role (never global `ADMIN`), while filtering `WS_*` workspaces out of `GET /api/v1/auth/tenants` and keeping `TENANT_DEFAULT` intact for development.
- Added `require_workspace_owner_or_roles` (`backend/app/api/deps.py`) and applied it to dataset management (`/datasets/upload`, `/process`, `/activate`, `/archive/{upload_id}/download`), ML training/activation (`/ml/models/train`, `/ml/models/{id}/activate`), and `/auth/tenant-settings` so private workspace owners can manage, activate, and model their own datasets without global `ADMIN` privileges while shared-tenant `OPERATOR`s remain blocked (`403`).
- Fixed `DatasetService.process_dataset` (`backend/app/services/dataset_service.py`) to pass the required 5th argument (`FALSE` for `p_force_revalidate`) to `sp_validate_and_prepare_manifest`.
- Updated `AuthContext.tsx`, `LoginModal.tsx`, `Header.tsx`, `OverviewTab.tsx`, `DataManagementViews.tsx`, and `MachineLearningViews.tsx` so new customers see an empty workspace with an `"Upload & Activate Dataset"` onboarding action, region/country controls only currency & localization, and uploaded/activated datasets automatically populate analytics, charts, and ML features.
- Added `backend/tests/test_private_workspaces.py` and verified live two-customer same-region E2E isolation (`scratch/verify_milestone16_workspaces.py`), full `pytest` (`150` passed), `tsc --noEmit`, and `vite build`.

## [Fix] — Provisioned Regional Tenants & Auth Registration Alignment
- Added idempotent SQL migration `sql/migrations/009_seed_regional_tenants.sql` and runner `scripts/provision_regional_tenants.py` provisioning and activating all 5 regional tenants (`TENANT_APAC`, `TENANT_EUR`, `TENANT_US`, `TENANT_SA`, `TENANT_MEA`) and matching `app_tenant_settings` rows in `retail_sales_db` while preserving `TENANT_DEFAULT`, existing `app_users`, Bronze/Silver data, and Gold RLS boundaries.
- Added active tenant directory endpoint `GET /api/v1/auth/tenants` (`backend/app/api/v1/endpoints/auth.py`, `backend/app/schemas/persistence.py` `TenantDirectoryResponse`) backed live by `app_tenants WHERE is_active = TRUE`.
- Connected `AuthContext.tsx`, `Header.tsx`, `LoginModal.tsx`, `AdminViews.tsx`, `api.ts`, and `types/index.ts` to the live `GET /api/v1/auth/tenants` directory and added explicit Organization/Regional Tenant selection inside the Create Account modal so client tenant IDs always match active MySQL records.
- Added `test_active_tenants_directory_and_regional_signup_login_flow` in `backend/tests/test_auth_signup.py` and verified live signup, Argon2id login, `/auth/me`, and strict Gold view Row-Level Security isolation across all 5 regional tenants (`TENANT_APAC`, `TENANT_EUR`, `TENANT_US`, `TENANT_SA`, `TENANT_MEA`) alongside preserved `TENANT_DEFAULT` metrics.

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
