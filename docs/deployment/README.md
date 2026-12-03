# Deployment & Automatic Git Backup Workflow

## Automated Git Backup Script
Use [scripts/git_backup.ps1](../../scripts/git_backup.ps1) after every completed and verified milestone or task:

```powershell
powershell -ExecutionPolicy Bypass -File scripts/git_backup.ps1 -CommitMessage "feat: describe verified change"
```

### Workflow Safeguards
1. Verifies the repository is on `main` (or current non-detached branch) and checks changed/untracked files.
2. Runs security checks to block `.env`, keys, datasets (`data/`), model binaries, logs, or exposed secrets from being staged.
3. Runs backend tests (`pytest backend/tests/`), TypeScript check (`tsc --noEmit`), and Vite production build (`vite build`).
4. Commits staged verified files and pushes to `origin/main` without `--force`.
5. Confirms `git rev-parse HEAD` matches `git ls-remote origin refs/heads/main`.
