# Agent & Automation Rules — Retail Sales BI Analytics Platform

## Permanent Synchronization & Verification Rule
"Every completed and verified development milestone must be documented, security-checked, committed and synchronized with the authorized GitHub repository. Unfinished or unverified work must never be pushed to the main branch."

## Repository & Architecture Guardrails
- **GitHub Repository:** `https://github.com/Suri1107/Retail-Sales-BI-Analytics.git` (branch: `main`)
- **Stack Preservation:** React + TypeScript (`dashboard/`), FastAPI + Python (`backend/`), MySQL 8.4 (`sql/`, `retail_sales_db`).
- **Database Safeguards:**
  - Never access `surajdb`.
  - Never modify original Bronze (`retail_transactions`, `541,909` records) or committed Silver (`silver_retail_transactions`, `541,877` valid records) rows outside governed stored procedures.
  - Never modify the 10 baseline `v_gold_*` views or execute live DDL migrations without explicit user approval.
- **Security & Privacy:**
  - Never commit `.env`, database passwords, JWT secrets, API keys, personal authentication details, raw datasets (`data/`), database dumps, `.venv/`, `node_modules/`, `scratch/`, logs, or trained model binaries.
  - Inspect `git status` and `git diff --cached` before every commit.

## Mandatory Post-Milestone Workflow
1. Run verification (`pytest backend/tests/`, `tsc --noEmit`, `vite build`, and relevant integration checks).
2. Update project documentation (`README.md`, `CHANGELOG.md`, `docs/PROJECT_STATUS.md`, and relevant `docs/` files).
3. Run `scripts/git_backup.ps1 -CommitMessage "<type>: <summary>"` (never `--force`, never empty/duplicate commits).
4. Verify remote `origin/main` matches local `HEAD` before marking the milestone complete.
5. If authentication, certificate revocation/network policies, merge conflicts, or test failures block synchronization, preserve local commits, never disable SSL verification/revocation checks, and report the exact blocker.
