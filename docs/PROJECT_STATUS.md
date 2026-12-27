# Project Status — Retail Sales BI Analytics Platform

**Last Verified Date:** 2026-12-27  
**Active Branch:** `main` (`https://github.com/Suri1107/Retail-Sales-BI-Analytics.git`)  
**Current Milestone:** Milestone 22 (A–C) Complete — Live Ops Wiring, Quota Enforcement, Scheduled Digests, ErrorBoundary & GitHub Actions CI (`158` baseline + `25` M20–M22 unit tests, `tsc --noEmit`, `vite build`)

---

## 1. Completed Milestones

| Milestone | Name | Status | Verification Summary |
|---|---|---|---|
| **M1** | Database Foundation & Exploratory Cleaning | Complete | Exploratory Python pipeline (`src/`), Bronze schema & initial import |
| **M2** | Multi-Tenant Schema & Concurrency Registries | Complete | Migrations `001–003` (`app_tenants`, `app_users`, L1–L3 registries, Raw/Staging/Work/Silver) |
| **M3** | Security Functions & Medallion Stored Procedures | Complete | Migrations `004–005`, 13 stored routines (`SECURITY DEFINER`), SHA-256 parity tests |
| **M4** | Gold Analytical Views & Least-Privilege RBAC | Complete | Migration `006` (10 `v_gold_*` views), provisioning scripts (`01–03`) |
| **M5** | FastAPI Backend Core & Analytics APIs | Complete | JWT auth, tenant pool hygiene, 8 core Gold analytics endpoints |
| **M6** | React + TypeScript Executive Dashboard | Complete | 7 analytical tabs, Sales/Products/Customers/Reports/Admin views |
| **M7** | Governed Initial Bronze Ingestion | Complete | `UPL_LEGACY_BRONZE_001`: `541,909` staged, `541,877` Silver, `32` quarantined |
| **M8** | Gold View Optimization Study & Baseline Restoration | Complete | Controlled baseline rollback to Migration 006 verified; optimization plan documented |
| **M9** | Backend Dataset Lifecycle & ML Readiness | Complete | Dataset upload/process/activate + 4 preliminary heuristic ML endpoints + `/affinity`, `/exceptions` |
| **M10** | Frontend & Backend Full Integration | Complete | `DataManagementViews`, `MachineLearningViews`, Phase 3 `ProductsTab`/`DataQualityTab` |
| **M11** | Complete Data Persistence Architecture | Complete | Migration `007` (9 tables) + Grant `04`, external `storage/` archival, UI integration, `a2844b8` pushed |
| **M12** | Actual ML Training, Evaluation & Migration 008 | Complete (Part C & D Registered) | Controlled activation of `MDL_CUST_5906AFE772`, `MDL_PROD_B372BF8302`, `MDL_FC_HEURISTIC_V1`; Migration 008 (`v_gold_ml_customer_daily_activity`, `v_gold_ml_invoice_baskets`) verified; temporal Propensity `MDL_PURC_066F4C22AE` (`ROC-AUC=0.7442`) & Basket CF `MDL_PROD_289B3943D6` (`NDCG@5=0.1587`) trained and awaiting activation approval |
| **M13** | Agentic AI Intelligence Layer | Complete | `/api/v1/agent/*` endpoints, lazy `300s` cached Gold Q&A, Modified Z-Score anomalies (`6` live), ML-backed recommendations, `PENDING_REVIEW` 8-step workflow + RBAC approval, `AgenticAIViews` dashboard integration |
| **UX+** | Premium Animation & Interaction Upgrade | Complete | Staggered card float/settle entrance, spring tab & sub-tab transitions, smooth value-updating `AnimatedCounter`, animated Recharts graphs across all tabs, Web Audio sound effects with `Sound On / Muted` toggle, `prefers-reduced-motion` compliant |
| **M14** | Production-Grade AI Intelligence | Complete | `AIProviderService` (`Gemini` header auth + fallback), multi-turn `conversation_id` memory, `reasoning_steps`, ML explainability, `investigate_anomaly` RCA, grounding `evaluation`, `AgenticAIViews` upgrade, `5` new tests |
| **M15** | Production Readiness & Deployment | Complete | Fail-closed secret check, `45213`/`20323`/`20326` -> `403`, security headers + request IDs, login rate limit `429`, tenant TTL cache (`3.7ms` warm), `/health/live` & `/health/ready`, mobile drawer, Docker + Nginx configs (`docker` CLI absent locally) |
| **Auth+** | Log In & Create Account Upgrade | Complete | `POST /api/v1/auth/signup` (Argon2id, safe default `ANALYST`, duplicate `409`, rate limit `429`), dual-mode animated `LoginModal` redirecting to `Log In`, all `"Sign In"` replaced with `"Log In"`, live E2E verified |
| **FX+** | Global Region, Country & Live Currency System | Complete | 5 Regions -> filtered Country selector defaulting to `Asia-Pacific / India (INR)`, live `/analytics/fx-rates` with 15m TTL cache + fallback + timestamp, single-hop GBP presentation conversion across all tabs, charts, KPIs, ML & AI views, `test_fx_currency.py` (`5` passed) |
| **Tenant+** | 5-Region Tenant Provisioning & Signup Fix | Complete | Migration `009` + `GET /api/v1/auth/tenants` synced all 6 active DB tenants (`TENANT_DEFAULT`, `TENANT_APAC`, `TENANT_EUR`, `TENANT_US`, `TENANT_SA`, `TENANT_MEA`) with `Header`, `LoginModal` & `AdminViews`; live signup, login & strict Gold RLS verified across all 5 regions |
| **M16** | Private Customer Workspaces | Complete | Auto-provisioned private `WS_*` workspaces on signup (`OPERATOR` owner without global `ADMIN`), workspace-scoped `require_workspace_owner_or_roles`, empty workspace onboarding, fixed `sp_validate_and_prepare_manifest` 5-arg call, live 2-customer same-region E2E isolation verified (`150` tests) |
| **M17** | Unified Auth & Private Admin Dashboard | Complete | 3-option animated `LoginModal` (`User` / `Create Account` / `Admin` + `Back`), `POST /auth/admin/login` with TOTP MFA & `require_platform_owner`, full 8-module `PlatformAdminDashboard` (30s auto-refresh, dark/light theme, CSV export, schema preview, `runtime_metrics`) + Appsmith artifacts (`154` tests) |
| **M17C** | Login Simplification & Performance | Complete | Simplified `Sign In` modal (`Sign in as User` / `Sign in as Admin`), dataset-version-aware `TenantTTLCache` + singleflight + `900s` TTL + startup prewarm, React `lazy()` tab splitting, progressive KPI-first `OverviewTab`, client TTL deduplication (`155` tests) |
| **M17D** | Permanent Gold Summary Optimization | Complete (Live Deployed) | Version-scoped `gold_agg_*` (`utf8mb4_bin`), `010b` view switch, decoupled resumable chunked affinity (`sp_refresh_tenant_affinity_chunk`), paginated `/affinity` + fast-path guard, live cold APIs `11.8–638.7 ms` (`overview` `39.69 ms` cold / `13.43 ms` warm, exact `19,865` orders / `9,679,867.53` net sales), `158` tests |
| **M18A** | Interactive Global Sales Map | Complete | Locally bundled `d3-geo` + `world-atlas` 7-continent choropleth (`GlobalSalesMap.tsx`), ISO-3166 normalization + unmatched location report (`countryIsoMap.ts`), metric switcher, zoom/pan/fullscreen/continent presets, selected-country Domestic Net Value & Cross-Border Share fix (`GeographyTab.tsx`) |
| **DQ+** | Data Quality & Sidebar Sync | Complete | Animated Valid/Quarantined donut chart, `100% Data Quality — No Issues Detected` clean state, fixed Y-axis integer/`k` formatting, completeness/missing/duplicate/invalid metrics (`DataQualityTab.tsx`), and `WS_*` sidebar tenant sync fix (`AuthContext.tsx`, `Sidebar.tsx`) |
| **M18B** | Distinct Analytical Sub-Views | Complete | Replaced duplicate tables in `SalesViews.tsx` (Orders vs Gross-to-Net Reconciliation Waterfall), `ProductViews.tsx` (Merchandising Catalog vs Velocity `Units/Day` & Fast/Slow Movers), and `CustomerViews.tsx` (Directory vs `first_purchase_date` Cohort Retention & LTV) |
| **M18C** | Functionality & Export Audit | Complete | Zero dead buttons across all modules; real CSV, multi-sheet XLSX (`openpyxl`), and PDF exports (`GET /analytics/export`), multi-filter `/overview` (`start_date`, `end_date`, `country`, `stock_code`), live `/analytics/daily` & `/analytics/products` charts in `OverviewTab.tsx`, and `Header.tsx` notification/help popovers |
| **RPT+** | Distinct Reports & Audit Lineage | Complete | Separated `ReportsViews.tsx` (`reports-financial`) from `AuditLineageView.tsx` (`reports-audit`) with live Bronze→Staging→Silver→Gold lineage, audit distribution chart, login security events, upload history, and searchable tenant activity log |
| **M19** | 3-Second Tab Loading & Lazy Caching | Complete | Tenant-aware singleflight caching, `MAX_EXECUTION_TIME` + summary/manifest fallbacks, resilient startup prewarm, pooled-session tenant context restoration, per-subtab lazy fetching in `MachineLearningViews.tsx` & `AgenticAIViews.tsx`; all 13 tab APIs `<= 2.61s` cold / `<= 24.4ms` warm (`TENANT_DEFAULT` + `WS_AF60525DBC03` isolation verified) |
| **M20** | Live Browser Verification & `< 3s` Final Optimization | Complete | Dedicated Chrome DevTools verification across all 13 tabs (`92.9–564.1ms` 1st load, `99.6–216.2ms` 2nd load, `0` console/network errors), 8 core tabs, and `WS_AF60525DBC03` isolation; `_ARTIFACT_CACHE` + `1000ms` cold bounds brought `cancellations` (`1.10s`), `data-quality` (`1.02s`), and `WS_AF60525DBC03` `agent/recommendations` (`2.79s`) all under `3s` (`docs/milestones/MILESTONE_20_VERIFICATION_REPORT.md`) |
| **M20A–G** | Admin User 360° Telemetry & Delegated Access | Complete | Migrations `011–012` + Grants `06–07` (on disk for MySQL root/admin execution); non-blocking auth/dataset/tab telemetry hooks; 8 read-only `/admin/user360/*` & 4 `/admin/access/*` endpoints (root `surajkrishnagowda1107@gmail.com` + `1_WEEK`/`4_WEEKS`/`6_WEEKS`/`PERMANENT` grants); full 8-tab `User360Console`, `User360Drawer`, and `DatasetOutputViewer` (`13` M20 unit tests passed) |
| **M21A–B** | Enterprise Admin Operations Suite | Complete | Migration `013` + Grant `08` (`admin_alerts`, `admin_api_request_metrics_hourly`, `user_action_events`, `admin_workspace_quotas`, `admin_announcements`); non-blocking HTTP metrics middleware; `/admin/ops/*` + `/announcements/active`; dedicated Admin Console left sidebar (`AlertsCenterTab`, `ApiMetricsTab`, `QuotasTab`, `AnnouncementsTab`) + dismissible `AnnouncementBanner` (`5` M21 unit tests passed) |
| **M22A–C** | Live Ops Wiring, Digests, ErrorBoundary & CI | Complete | Silenced `schema_json` Pydantic warning; wired `EXPORT_*`/`AI_QUERY`/`ML_PREDICT`/`DATASET_*` tracking, workspace suspension/quota guards, and auto-alerts (`DATA_QUALITY`, `SECURITY`, `PERFORMANCE`); Migration `014` + Grant `09` (`scheduled_report_digests`), `ScheduledDigestsTab`, `ErrorBoundary`, `activate_m12_ml_models.sql`, `bootstrap_m20_to_m22_sql.*`, `.github/workflows/ci.yml` (`7` M22 unit tests passed) |

## 2. Verified Integrity & Test Snapshot
- **Backend Test Suite:** `158` baseline tests passed (M20 live DB) + `25` M20–M22 unit tests passed (`test_telemetry_hooks.py`, `test_admin_user360_api.py`, `test_admin_access_grants.py`, `test_admin_ops_api.py`, `test_m22a_ops_wiring.py`, `test_m22b_digests_and_ml.py`)
- **Frontend TypeScript (`tsc --noEmit`):** Exit code `0` (zero errors)
- **Frontend Production Build (`vite build`):** Clean production bundle (`PlatformAdminDashboard` split chunk)
- **MySQL Live Baseline Immutability (`retail_sales_db`):**
  - Bronze (`retail_transactions`): `541,909` rows preserved
  - Valid Silver (`silver_retail_transactions`): `541,877` rows preserved
  - Quarantined Exceptions: `32`
  - Active Pointer: `TENANT_DEFAULT` / `ONLINE_RETAIL` / `UPL_LEGACY_BRONZE_001` / Token `#1`

## 3. Pending Approvals & Deployment Notes
1. **SQL Migrations Ready on Disk (Admin/Root Execution Required):** Run `scripts/bootstrap_m20_to_m22_sql.ps1` (or `.sh`) as MySQL `root` to execute migrations `011–014`, grants `06–09`, and `scripts/activate_m12_ml_models.sql` (migrations `001–014` total).
2. **ML Candidate Activation Approval:** Temporal Propensity (`MDL_PURC_066F4C22AE`) and Basket CF (`MDL_PROD_289B3943D6`) remain `is_active = FALSE` pending explicit activation approval.
