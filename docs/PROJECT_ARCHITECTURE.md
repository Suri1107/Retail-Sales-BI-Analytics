# Project Architecture — Retail Sales BI Analytics Platform

## 1. High-Level Stack
- **Frontend (`dashboard/`):** React 18, TypeScript, Vite (`http://127.0.0.1:5173`, proxying `/api/v1` to `:8000`), Tailwind CSS, Recharts, Lucide React.
- **Backend (`backend/`):** FastAPI (`http://127.0.0.1:8000`), async SQLAlchemy + `aiomysql`, Pydantic v2 Settings, Argon2id password hashing, HS256 JWT authentication.
- **Database (`sql/`):** MySQL 8.4 LTS (`retail_sales_db`) implementing a multi-tenant Medallion pipeline (`Bronze -> Staging -> Work -> Silver -> Gold`).

## 2. Multi-Tenant Security & Session Hygiene
- **Authentication:** `POST /api/v1/auth/login` verifies credentials in `app_users` + `app_tenants` using Argon2id and issues an HS256 JWT (`60` minute TTL) carrying `sub`, `email`, `tenant_id`, and `role`.
- **Connection-Scoped Tenant Binding ([backend/app/api/deps.py](../backend/app/api/deps.py)):**
  1. On connection checkout, FastAPI executes `CALL sp_set_app_tenant_context(:tenant_id)` to bind `@app_verified_tenant_id`.
  2. Queries execute against `SQL SECURITY DEFINER` Gold views (`v_gold_*`) owned by locked account `'gold_view_definer'@'localhost'`, filtering via `fn_get_effective_tenant()`.
  3. On teardown (`finally`), FastAPI executes `CALL sp_clear_app_tenant_context()` (`SET @app_verified_tenant_id = NULL`) before returning the connection to the pool.
- **Least-Privilege Isolation:** `fastapi_app@localhost` cannot directly `SELECT` from `retail_transactions`, `stg_retail_transactions`, `work_retail_transactions`, or `silver_retail_transactions`, preventing cross-tenant or un-audited table scans.

## 3. Data Flow & Concurrency Control
- **Three-Level Locking Hierarchy:**
  - **L1 (`tenant_dataset_upload_registry`):** Monotonic fencing tokens & worker lease expiry.
  - **L2 (`tenant_dataset_prepared_manifest`):** Lifecycle status (`INITIALIZING` -> `PREPARED` -> `COMMITTED` -> `ACTIVE` / `SUPERSEDED`) and 3-stage count reconciliation.
  - **L3 (`tenant_dataset_active_version`):** Atomic pointer directing all Gold analytical views to the active `upload_id` and `fencing_token`.
- **Dynamic Upload & Persistent Archive Flow:** `POST /api/v1/datasets/upload` validates CSV/XLSX -> archives original file bytes under `storage/uploads/<tenant_id>/<dataset_id>/<upload_id>/` (outside Git) with SHA-256 checksum recorded in `tenant_dataset_file_archive` -> inserts raw lines into `raw_dataset_uploads` -> `POST /process` stages (`sp_stage_raw_transactions`), transforms (`sp_transform_to_work`), and reconciles (`sp_validate_and_prepare_manifest`) -> `POST /activate` commits to `silver_retail_transactions` and atomically swaps `tenant_dataset_active_version`. Archived source files remain downloadable via path-traversal-guarded `GET /api/v1/datasets/archive/{upload_id}/download`.

## 4. Analytical, Audit & ML Persistence Layer (Milestone 11)
- **User & Tenant Governance:** `POST /auth/login` updates `app_users.last_login_at` and records `app_user_login_history` + `app_user_activity_logs`; `/auth/register`, `/auth/preferences`, and `/auth/tenant-settings` persist multi-tenant config and RBAC changes.
- **Analytics & Report Persistence:** Saved filter presets (`analytics_saved_configs`) and auditable metric snapshots + CSV exports (`analytics_generated_reports`, `storage/reports/`) survive server restarts and preserve active dataset lineage (`active_upload_id`, `active_fencing_token`).
- **ML Model Registry & Inference Lineage:** `ml_model_registry` tracks baseline heuristic models (`is_heuristic=TRUE`) and reproducible trained artifacts saved under `storage/models/` (`model_artifact.json` + `experiment_manifest.json`). Every call to `/ml/*` records its source `model_version_id`, latency, and summary in `ml_prediction_history`.

## 5. Analytical Latency Safeguards
- The restored baseline Gold views (Migration 006) remain unmodified.
- Because `v_gold_product_affinity` executes an unoptimized self-join over `541,877` Silver rows with per-row `fn_get_effective_tenant()` evaluation, both `/api/v1/ml/recommendations` (`MAX_EXECUTION_TIME(2000)` + velocity fallback) and `/api/v1/analytics/affinity` (`MAX_EXECUTION_TIME(15000)` + clean rollback + HTTP `504`) enforce bounded query execution to prevent orphaned long-running MySQL queries.

## 6. Agentic AI Intelligence Layer (Milestone 13)
- **Service Module:** `backend/app/services/agent_service.py` (`AgentService`) mounted at `/api/v1/agent` (`backend/app/api/v1/endpoints/agent.py`) and typed via `backend/app/schemas/agent.py`.
- **Execution Mode & Transparency:** Environment-configured `AI_PROVIDER` (`deterministic`, `gemini`, or `openai`), defaulting safely to `DETERMINISTIC_ANALYTICAL_ENGINE` using live MySQL Gold analytics and registered `MLService` inferences when no external API key is present.
- **Lazy Section Caching & Guardrails:** Per-tenant, per-intent `300s` lazy view cache (`_TENANT_VIEW_CACHE`) paired with `MAX_EXECUTION_TIME(120000)` prevents redundant Gold scans; regex input guards (`validate_safe_business_query`) reject prompt/SQL injection payloads; zero-query short-circuit handles out-of-scope prompts.
- **Controlled Advisory Workflow & Persistence:** Reuses Milestone 11 `app_user_activity_logs` (zero DDL changes) to persist AI queries, anomaly scans/acknowledgments (`suppress_acknowledged` duplicate suppression), recommendations (`advisory_only = True`), 8-step workflow stages (`PENDING_REVIEW`), and RBAC-gated human approvals/rejections (`ADMIN`, `TENANT_ADMIN`, `ANALYST`).
- **Frontend Views:** `dashboard/src/components/views/AgenticAIViews.tsx` integrated under the `Agentic AI` navigation group (`agent-assistant`, `agent-anomalies`, `agent-recommendations`, `agent-workflows`, `agent-history`).

## 7. Premium Animation & Subtle Audio Layer (UX Upgrade)
- **Motion Primitives:** `dashboard/src/components/common/MotionPrimitives.tsx` (`AnimatedPage`, `AnimatedCard`, `AnimatedChartContainer`, `AnimatedProgressBar`) paired with `AnimatedCounter.tsx` (interpolating smoothly across value changes) and global `AnimatePresence mode="wait"` tab transitions in `App.tsx`, `MachineLearningViews.tsx`, and `AgenticAIViews.tsx`.
- **Chart Animation Discipline:** Every Recharts graph (`AreaChart`, `LineChart`, `BarChart`, horizontal `BarChart`, `PieChart`) configures explicit `isAnimationActive={!shouldReduceMotion}`, sequential `animationBegin` delays for multi-series views, chart-keyed filter transitions, and subtle CSS axis/legend entrance animations (`dashboard/src/index.css`) with zero distracting idle motion.
- **Tactile Web Audio Engine:** `dashboard/src/utils/sound.ts` and `dashboard/src/context/SoundContext.tsx` synthesize soft water-droplet navigation taps, digital button clicks, and confirmation chimes strictly inside user gestures with `75ms` anti-overlap throttling and a `localStorage`-persisted `Sound On / Muted` toggle in `Header.tsx`.

## 8. Production-Grade AI Intelligence (Milestone 14)
- **AI Provider Layer:** `backend/app/services/ai_provider_service.py` (`AIProviderService`) supports configurable `AI_PROVIDER=deterministic|gemini|openai|auto`, sends Gemini keys exclusively via `x-goog-api-key` headers, retries transient `429`/`503` failures, scrubs secrets from logs/fallbacks (`redact_sensitive_text`), and scores factual grounding (`evaluate_grounding`).
- **Conversational Memory & Explainability:** `/api/v1/agent/ask` persists and reloads tenant/user-scoped multi-turn threads via `app_user_activity_logs` (`conversation_id`), resolves follow-up intents (`_classify_conversational_intent`), returns `reasoning_steps`, ML `explainable_insights`, human-approved `suggested_actions`, and `AIResponseEvaluation`.
- **Root-Cause Anomaly Investigation:** `POST /api/v1/agent/anomalies/{fingerprint}/investigate` inspects category-scoped Gold views and `MLService.get_purchase_prediction()` to produce structured hypotheses and advisory workflow staging actions.

## 9. Production Readiness & Deployment Topology (Milestone 15)
- **Security & Config Hardening:** `Settings.validate_production_secrets()` fails closed in `production`; `SlidingWindowRateLimiter` protects `POST /api/v1/auth/login` (`HTTP 429`); HTTP middleware enforces `X-Request-ID`, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`, and `Permissions-Policy`.
- **Caching & Health Probes:** `TenantTTLCache` (`backend/app/core/cache.py`) caches Gold read queries strictly per `tenant_id` (invalidated automatically on dataset activation), alongside `/health/live`, `/health/ready` (`503` on DB down), and `/health` pool diagnostics.
- **Responsive Shell & Containers:** `Sidebar.tsx` and `Header.tsx` provide desktop collapsible and mobile slide-over drawer navigation; `Dockerfile.backend`, `dashboard/Dockerfile`, `deploy/nginx.conf`, and `docker-compose.yml` package the 3-tier MySQL 8.4 / FastAPI / Nginx stack.

## 10. Global Region → Country Selection & Presentation FX Layer
- **Live FX Rate Service:** `backend/app/services/fx_service.py` (`FXRateService`) exposes `GET /api/v1/analytics/fx-rates` anchored strictly on canonical base `GBP` (`15`-minute TTL cache, stale-live fallback, and deterministic offline reference fallback with ISO `fetched_at` timestamps).
- **Geography & Currency Context:** `dashboard/src/utils/geographyCurrency.ts` maps 5 global regions (`Asia-Pacific`, `Europe`, `North America`, `South America`, `Middle East & Africa`) and dynamically filtered countries (defaulting to `Asia-Pacific -> India (INR, ₹)`) into `CurrencyContext.tsx`, persisting user selection in `localStorage` and MySQL `app_user_preferences.ui_settings_json` while keeping stored database transactions immutable in `GBP` and executing single-hop presentation conversion (`amountGBP * rate`) across all KPIs, charts, tables, ML forecasts, reports, and AI views.

## 11. Private Customer Workspaces (Milestone 16)
- **Per-Customer Isolation:** `POST /api/v1/auth/signup` provisions a dedicated `WS_<12HEX>` workspace in `app_tenants` + `app_tenant_settings` for every new customer (`OPERATOR` role), decoupling data ownership completely from Region/Country currency preferences.
- **Scoped Workspace Ownership:** `require_workspace_owner_or_roles` (`backend/app/api/deps.py`) grants `OPERATOR` dataset ingestion/activation, ML training/activation, and workspace settings access strictly inside their own `WS_*` tenant while blocking global `ADMIN` endpoints and shared `TENANT_DEFAULT` mutations.

## 12. Private Appsmith Administration Dashboard (Milestone 17)
- **Platform-Owner-Only Read-Only APIs:** `/api/v1/admin/appsmith/*` (`backend/app/api/v1/endpoints/appsmith_admin.py`) enforces `require_platform_owner` (`ADMIN` on `TENANT_DEFAULT` + optional `PLATFORM_OWNER_EMAILS` allowlist), exposes paginated/filterable telemetry without `password_hash` or secrets, and uses `analytics_cache` for Gold chart snapshots.
- **Appsmith Artifacts:** `deploy/appsmith/docker-compose.appsmith.yml`, `deploy/appsmith/retail_bi_admin_dashboard.json`, and `docs/APPSMITH_ADMIN_GUIDE.md`.
