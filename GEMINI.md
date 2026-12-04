# Workspace Rules — Retail Sales BI Analytics Platform

## 1. Permanent Synchronization Rule
"Every completed and verified development milestone must be documented, security-checked, committed and synchronized with the authorized GitHub repository. Unfinished or unverified work must never be pushed to the main branch."

## 2. Architecture & Database Safeguards
- Preserve the existing stack: **React + TypeScript** (`dashboard/`), **FastAPI + Python** (`backend/`), and **MySQL 8.4** (`sql/`, `retail_sales_db`).
- **Strictly Forbidden:** Never access `surajdb`. Never modify original Bronze (`retail_transactions`, `541,909` rows) or committed Silver (`silver_retail_transactions`, `541,877` valid rows) outside governed stored procedures. Never modify the 10 baseline `v_gold_*` views without explicit user approval.
- Never hardcode database credentials, JWT secrets, or personal authentication emails/user IDs in source files; always load secrets from environment variables (`.env`).

## 3. Permanent Git & GitHub Backup Workflow
Remote repository: `https://github.com/Suri1107/Retail-Sales-BI-Analytics.git` (primary branch: `main`).

After **every completed and verified** development task or milestone:
1. Run required validation before committing (`pytest backend/tests/`, `tsc --noEmit`, `vite build`, and any relevant syntax/integration checks).
2. Update relevant documentation (`CHANGELOG.md`, `docs/PROJECT_STATUS.md`, and milestone records).
3. Inspect `git status` and staged diffs (`git diff --cached`) to confirm zero `.env`, credentials, personal auth details, datasets (`data/`), logs, caches, or binary model artifacts are staged.
4. Commit meaningful, verified changes with a descriptive conventional message (`feat:`, `fix:`, `docs:`, `perf:`, `test:`, `security:`, `refactor:`, `chore:`) and push to `origin/main` (never `--force`, never `git reset --hard`), using `scripts/git_backup.ps1` or equivalent verified Git commands.
5. Verify the remote branch contains the pushed commit before reporting completion.

## 4. Intelligent Commit Discipline & Network/TLS Safeguards
- **Never** commit on application startup, shutdown, runtime activity, or database queries.
- **Never** commit failed tests, incomplete milestones, or temporary debugging scripts in `scratch/`.
- **Never** disable SSL verification or certificate revocation checking (`sslVerify`, `schannelCheckRevoke`) to work around network/firewall policies.
- If validation fails, a merge conflict occurs, authentication is needed, or a network/TLS/security concern is detected, stop immediately, preserve changes locally, and report the exact issue.
