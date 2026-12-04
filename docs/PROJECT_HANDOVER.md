# Project Handover Guide

## 1. Environment & Credentials
- Local runtime secrets reside strictly in `.env` (excluded from Git; see `.env.example` for required keys: `MYSQL_*`, `JWT_SECRET_KEY`, `APP_INTERNAL_SECRET`, `GOLD_VIEW_DEFINER_PASSWORD`).
- Never use `root` for application runtime; FastAPI connects as `fastapi_app@localhost`.
- Never access `surajdb`; target database is strictly `retail_sales_db`.

## 2. Local Development Commands
- **Backend (FastAPI, port 8000):**
  ```powershell
  .venv\Scripts\uvicorn.exe backend.app.main:app --host 127.0.0.1 --port 8000
  ```
- **Frontend (Vite, port 5173):**
  ```powershell
  Set-Location dashboard
  ..\.tools\node\node.exe node_modules\vite\bin\vite.js --host 127.0.0.1 --port 5173
  ```
- **Verification Suite:**
  - `.venv\Scripts\pytest.exe backend/tests/` (`105` tests)
  - `.tools\node\node.exe dashboard\node_modules\typescript\bin\tsc --noEmit -p dashboard\tsconfig.json`
  - `Set-Location dashboard; ..\.tools\node\node.exe node_modules\vite\bin\vite.js build`

## 3. GitHub Synchronization Workflow
- **Remote:** `https://github.com/Suri1107/Retail-Sales-BI-Analytics.git` (`main`)
- **Automated Backup Script:** `scripts/git_backup.ps1`
  ```powershell
  powershell -ExecutionPolicy Bypass -File scripts/git_backup.ps1 -CommitMessage "feat: <verified milestone summary>"
  ```
- **Rules for AI & Human Contributors:** See [AGENTS.md](../AGENTS.md) and [GEMINI.md](../GEMINI.md). Every completed milestone must pass verification, security scanning, documentation updates, and `origin/main` push parity before being marked complete.
