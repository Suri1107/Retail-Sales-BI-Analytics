# Contributing Guidelines

## Architectural & Security Rules
1. **Preserve the Existing Stack:** React + TypeScript (`dashboard/`), FastAPI + Python (`backend/`), and MySQL 8.4 Medallion pipeline (`sql/`).
2. **Never Commit Sensitive or Large Files:**
   - Never commit `.env`, database passwords, JWT secrets, API keys, or personal emails/user IDs.
   - Never commit `.venv/`, `node_modules/`, `__pycache__/`, logs, database dumps, `data/` datasets, or trained model binaries (`.pkl`, `.joblib`, `.onnx`, `.pt`, `.h5`).
3. **Database Governance:**
   - Target database is strictly `retail_sales_db` (never access `surajdb`).
   - Do not modify historical Bronze (`retail_transactions`) or Silver (`silver_retail_transactions`) records outside governed stored procedures.
   - Preserve fail-closed tenant context hygiene (`sp_set_app_tenant_context` / `sp_clear_app_tenant_context`).

## Verification Before Committing
Run all relevant checks before running `scripts/git_backup.ps1`:
- **Backend Tests:** `& ".venv\Scripts\pytest.exe" backend/tests/`
- **TypeScript Check:** `& ".tools\node\node.exe" "dashboard\node_modules\typescript\bin\tsc" --noEmit -p "dashboard\tsconfig.json"`
- **Frontend Production Build:** `Set-Location dashboard; & "..\.tools\node\node.exe" "node_modules\vite\bin\vite.js" build`

## Commit Message Convention
Use descriptive prefixes:
- `feat:` new feature or milestone integration
- `fix:` bug fix or safety guardrail
- `docs:` documentation updates
- `perf:` query or runtime optimization
- `test:` test additions or updates
- `chore:` tooling, `.gitignore`, or maintenance scripts
