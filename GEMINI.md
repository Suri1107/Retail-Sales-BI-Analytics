# Workspace Rules — Retail Sales BI Analytics Platform

## 1. Architecture & Database Safeguards
- Preserve the existing stack: **React + TypeScript** (`dashboard/`), **FastAPI + Python** (`backend/`), and **MySQL 8.4** (`sql/`, `retail_sales_db`).
- **Strictly Forbidden:** Never access `surajdb`. Never modify original Bronze (`retail_transactions`) or committed Silver (`silver_retail_transactions`) rows outside governed stored procedures. Never modify the 10 baseline `v_gold_*` views without explicit user approval.
- Never hardcode database credentials, JWT secrets, or personal authentication emails/user IDs in source files; always load secrets from environment variables (`.env`).

## 2. Permanent Git & GitHub Backup Workflow
Remote repository: `https://github.com/Suri1107/Retail-Sales-BI-Analytics.git` (primary branch: `main`).

After **every completed and verified** development task or milestone:
1. Run required validation before committing (`pytest backend/tests/`, `tsc --noEmit`, `vite build`, and any relevant syntax/integration checks).
2. Inspect `git status` and staged diffs (`git diff --cached`) to confirm zero `.env`, credentials, personal auth details, datasets (`data/`), logs, caches, or binary model artifacts are staged.
3. Commit meaningful, verified changes with a descriptive message (`feat:`, `fix:`, `docs:`, `perf:`, `test:`, `chore:`) and push to `origin/main` (never `--force`, never `git reset --hard`), using `scripts/git_backup.ps1` or equivalent verified Git commands.
4. Verify the remote branch contains the pushed commit before reporting completion.

## 3. Intelligent Commit Discipline
- **Never** commit on application startup, shutdown, runtime activity, or database queries.
- **Never** commit failed tests, incomplete milestones, or temporary debugging scripts in `scratch/`.
- If validation fails, a merge conflict occurs, authentication is needed, or a security concern is detected, stop immediately, preserve changes locally, and ask the user.
