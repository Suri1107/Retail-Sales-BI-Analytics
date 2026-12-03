<#
.SYNOPSIS
    Safe, verified Git commit and GitHub backup workflow for Retail Sales BI Analytics Platform.

.DESCRIPTION
    1. Checks current Git branch and working tree changes.
    2. Runs security and exclusion checks (never stages .env, keys, datasets, logs, caches, or ML binaries).
    3. Displays files to be committed.
    4. Runs backend tests, TypeScript checks, and frontend production build (unless -SkipValidation is set).
    5. Commits staged verified changes with a descriptive message.
    6. Pushes to origin/main (never --force) and verifies remote commit parity.
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [ValidateNotNullOrEmpty()]
    [string]$CommitMessage,

    [switch]$SkipValidation,
    [switch]$DryRun
)

$ErrorActionPreference = "Stop"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
Set-Location $RepoRoot

function Resolve-GitBinary {
    $cmd = Get-Command git -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }

    $candidates = @(
        "$env:LOCALAPPDATA\Programs\Git\cmd\git.exe",
        "C:\Program Files\Git\cmd\git.exe",
        "C:\Program Files (x86)\Git\cmd\git.exe"
    )
    foreach ($path in $candidates) {
        if (Test-Path $path) { return $path }
    }
    throw "Git executable not found. Install Git for Windows or add git.exe to PATH."
}

$GitExe = Resolve-GitBinary

Write-Host "============================================================" -ForegroundColor Cyan
Write-Host "  RETAIL SALES BI ANALYTICS - VERIFIED GIT BACKUP" -ForegroundColor Cyan
Write-Host "============================================================" -ForegroundColor Cyan

# 1. Check current Git branch
$branch = (& $GitExe rev-parse --abbrev-ref HEAD).Trim()
if ($LASTEXITCODE -ne 0 -or [string]::IsNullOrWhiteSpace($branch) -or $branch -eq "HEAD") {
    throw "Repository is in detached HEAD state or not initialized."
}
Write-Host "[1/8] Active branch: $branch"

# 2. Check for changed and untracked files
$statusOutput = & $GitExe status --porcelain
if (-not $statusOutput) {
    Write-Host "[2/8] Working tree is clean. Nothing to commit." -ForegroundColor Yellow
    exit 0
}
Write-Host "[2/8] Pending changes detected:"
$statusOutput | ForEach-Object { Write-Host "  $_" }

# 3. Stage files cleanly respecting .gitignore, then run security & exclusion checks
& $GitExe add -A
$stagedFiles = & $GitExe diff --cached --name-only

$forbiddenPatterns = @(
    '^\.env($|\.)',
    '\.(pem|key|secret|log|tmp|tsbuildinfo|ibd|frm|MYD|MYI|sqlite|db|dump|pkl|joblib|onnx|pt|pth|h5|csv|xlsx|xls|parquet)$',
    '^(data|\.venv|\.tools|scratch|models|artifacts|logs)/',
    'dashboard/(node_modules|dist)/',
    '__pycache__/'
)

foreach ($file in $stagedFiles) {
    if ($file -eq ".env.example") { continue }
    foreach ($pattern in $forbiddenPatterns) {
        if ($file -match $pattern) {
            & $GitExe reset HEAD -- $file | Out-Null
            throw "SECURITY BLOCK: Forbidden file '$file' matched exclusion rule '$pattern'. Unstaged."
        }
    }
}

# Scan staged diff additions for hardcoded credentials, .env secret values, or token patterns
$stagedDiff = & $GitExe diff --cached -U0
$tokenRegex = '(ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|AKIA[0-9A-Z]{16}|-----BEGIN [A-Z ]*PRIVATE KEY-----)'
$envSecrets = @()
$envPath = Join-Path $RepoRoot ".env"
if (Test-Path $envPath) {
    foreach ($envLine in Get-Content $envPath) {
        if ($envLine -match '^\s*(MYSQL_PASSWORD|FASTAPI_DB_PASSWORD|JWT_SECRET_KEY|APP_INTERNAL_SECRET|GOLD_VIEW_DEFINER_PASSWORD|ADMIN_EMAIL)\s*=\s*(.+)$') {
            $val = $matches[2].Trim().Trim('"').Trim("'")
            if ($val.Length -ge 8) { $envSecrets += $val }
        }
    }
}
$addedLines = $stagedDiff | Where-Object { $_ -match '^\+[^+]' }
foreach ($line in $addedLines) {
    if ($line -match $tokenRegex) {
        throw "SECURITY BLOCK: Sensitive token/private-key pattern detected in staged diff!"
    }
    foreach ($secret in $envSecrets) {
        if ($line.Contains($secret)) {
            throw "SECURITY BLOCK: Secret value from .env detected in staged diff!"
        }
    }
}
Write-Host "[3/8] Security and exclusion checks PASSED." -ForegroundColor Green

# 4. Display files to be committed
Write-Host "[4/8] Staged files to commit ($($stagedFiles.Count)):"
$stagedFiles | ForEach-Object { Write-Host "  + $_" }

# 5. Run relevant validation
if (-not $SkipValidation) {
    Write-Host "[5/8] Running backend & frontend validation..."
    $pytestExe = Join-Path $RepoRoot ".venv\Scripts\pytest.exe"
    $nodeExe = Join-Path $RepoRoot ".tools\node\node.exe"
    $tscJs = Join-Path $RepoRoot "dashboard\node_modules\typescript\bin\tsc"
    $viteJs = Join-Path $RepoRoot "dashboard\node_modules\vite\bin\vite.js"

    if (Test-Path $pytestExe) {
        & $pytestExe backend/tests/
        if ($LASTEXITCODE -ne 0) { throw "Validation failed: pytest backend/tests/ failed." }
    }
    if ((Test-Path $nodeExe) -and (Test-Path $tscJs)) {
        & $nodeExe $tscJs --noEmit -p (Join-Path $RepoRoot "dashboard\tsconfig.json")
        if ($LASTEXITCODE -ne 0) { throw "Validation failed: TypeScript check failed." }
    }
    if ((Test-Path $nodeExe) -and (Test-Path $viteJs)) {
        Push-Location (Join-Path $RepoRoot "dashboard")
        try {
            & $nodeExe $viteJs build
            if ($LASTEXITCODE -ne 0) { throw "Validation failed: Vite build failed." }
        } finally {
            Pop-Location
        }
    }
    Write-Host "[5/8] All validation checks PASSED." -ForegroundColor Green
} else {
    Write-Host "[5/8] Validation skipped (-SkipValidation)." -ForegroundColor Yellow
}

if ($DryRun) {
    Write-Host "[DryRun] Skipping commit and push. Staged index preserved." -ForegroundColor Yellow
    exit 0
}

# 6. Commit meaningful verified changes
Write-Host "[6/8] Creating commit: $CommitMessage"
& $GitExe commit -m $CommitMessage
if ($LASTEXITCODE -ne 0) { throw "git commit failed." }
$localHead = (& $GitExe rev-parse HEAD).Trim()

# 7. Push to origin/main (never --force)
Write-Host "[7/8] Pushing $branch -> origin..."
& $GitExe push origin $branch
if ($LASTEXITCODE -ne 0) { throw "git push origin $branch failed." }

# 8. Verify remote commit
$remoteHeadLine = (& $GitExe ls-remote origin "refs/heads/$branch") | Select-Object -First 1
$remoteHash = ($remoteHeadLine -split "\s+")[0]
if ($remoteHash -ne $localHead) {
    throw "Verification mismatch! Local HEAD ($localHead) != remote ($remoteHash)."
}

Write-Host "[8/8] Verified remote origin/$branch matches commit $localHead" -ForegroundColor Green
Write-Host "Backup complete: https://github.com/Suri1107/Retail-Sales-BI-Analytics" -ForegroundColor Cyan
