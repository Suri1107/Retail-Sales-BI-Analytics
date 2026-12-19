# Private Appsmith Administration Dashboard Guide (Milestone 17)

## 1. Architecture & Access Boundaries
- **Read-Only APIs (`/api/v1/admin/appsmith/*`):** All endpoints are strictly HTTP `GET` and require `require_platform_owner` (`role == 'ADMIN'`, `tenant_id == 'TENANT_DEFAULT'`, plus optional `PLATFORM_OWNER_EMAILS` allowlist in `.env`).
- **Customer Isolation Preserved:** Private customer workspace owners (`OPERATOR` on `WS_*`), `ANALYST`, and `AUDITOR` accounts receive `HTTP 403 Forbidden`.
- **Zero Secret Exposure:** `password_hash`, JWT secrets, tokens, and API keys are never returned; `details_json` payloads are recursively scrubbed (`[REDACTED]`).

## 2. Backend `.env` Configuration
1. Add your platform owner email(s) in `.env` (never commit `.env`):
   ```env
   PLATFORM_OWNER_EMAILS=your-admin-email@example.com
   BACKEND_CORS_ORIGINS=["http://localhost:3000","http://127.0.0.1:3000","http://localhost:5173","http://localhost:8080"]
   ```
2. Start FastAPI (`uvicorn backend.app.main:app --host 0.0.0.0 --port 8000`).

## 3. Launch Private Appsmith & Import App
1. Start Appsmith CE bound strictly to localhost:
   ```powershell
   docker compose -f deploy/appsmith/docker-compose.appsmith.yml up -d
   ```
2. Open `http://127.0.0.1:8080`, complete Appsmith's initial local admin setup, and click **Create New → Import → Import from JSON**.
3. Upload `deploy/appsmith/retail_bi_admin_dashboard.json`.
4. Obtain a short-lived platform-owner JWT via `POST /api/v1/auth/login` and store it in Appsmith's `owner_jwt` store key (`storeValue('owner_jwt', token, false)`) or configure the `RetailBI_Admin_API` datasource Authorization header.
5. `AdminAutoRefresh.startPolling()` refreshes `/admin/appsmith/overview` every 30 seconds automatically with zero manual data transfer.
