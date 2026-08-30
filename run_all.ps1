# ─────────────────────────────────────────────────────────────
#  AgentOS — One-Command Startup
#  Usage:  .\run_all.ps1
#          .\run_all.ps1 -SkipDemo
#          .\run_all.ps1 -SkipDashboard
# ─────────────────────────────────────────────────────────────
param(
    [switch]$SkipDemo,
    [switch]$SkipDashboard,
    [switch]$SkipTests
)

$ErrorActionPreference = "Stop"
$Root = $PSScriptRoot

function Write-Header($text) {
    Write-Host ""
    Write-Host "  $text" -ForegroundColor Cyan
    Write-Host "  $("-" * $text.Length)" -ForegroundColor DarkGray
}

function Write-OK($text)   { Write-Host "  [OK] $text"   -ForegroundColor Green  }
function Write-Warn($text) { Write-Host "  [!!] $text"   -ForegroundColor Yellow }
function Write-Fail($text) { Write-Host "  [XX] $text"   -ForegroundColor Red    }

# ── 0. Dependency check ───────────────────────────────────
Write-Header "AgentOS Startup"
Write-Host ""

if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
    Write-Fail "Python not found. Install Python 3.10+ and retry."; exit 1
}
Write-OK "Python found: $(python --version)"

if (-not (Get-Command uvicorn -ErrorAction SilentlyContinue)) {
    Write-Warn "uvicorn not found — installing..."
    pip install uvicorn fastapi pyyaml --quiet
}
Write-OK "uvicorn ready"

# ── 1. Run tests ──────────────────────────────────────────
if (-not $SkipTests) {
    Write-Header "Running Test Suite (44 tests)"
    $result = python -m pytest tests/ -q --tb=short 2>&1
    if ($LASTEXITCODE -ne 0) {
        Write-Fail "Tests FAILED. Fix failures before starting services."
        Write-Host $result
        exit 1
    }
    Write-OK "All tests passed"
}

# ── 2. Start FastAPI intercept server ────────────────────
Write-Header "Starting AgentOS Intercept Server (port 8000)"
$serverJob = Start-Job -ScriptBlock {
    param($root)
    Set-Location $root
    python -m uvicorn server.main:app --port 8000 --log-level warning
} -ArgumentList $Root

Start-Sleep -Seconds 3

try {
    $health = Invoke-WebRequest -Uri "http://localhost:8000/health" -UseBasicParsing -TimeoutSec 5
    $body   = $health.Content | ConvertFrom-Json
    Write-OK "Server healthy — version $($body.version)"
} catch {
    Write-Fail "Server did not start. Check that port 8000 is free."
    Stop-Job $serverJob; Remove-Job $serverJob
    exit 1
}

# ── 3. Run demo to seed events ────────────────────────────
if (-not $SkipDemo) {
    Write-Header "Running Demo (seeds agentos.db)"
    python demo.py 2>&1 | Select-String -NotMatch "^\s*$"
    if ($LASTEXITCODE -ne 0) {
        Write-Warn "Demo exited with errors — continuing anyway"
    } else {
        Write-OK "Demo complete — events written to agentos.db"
    }
}

# ── 4. Start Next.js dashboard ────────────────────────────
if (-not $SkipDashboard) {
    if (Test-Path "$Root\dashboard\package.json") {
        Write-Header "Starting Dashboard (port 3000)"

        $dashJob = Start-Job -ScriptBlock {
            param($root)
            Set-Location "$root\dashboard"
            npm run dev -- --port 3000
        } -ArgumentList $Root

        Start-Sleep -Seconds 5

        try {
            $pg = Invoke-WebRequest -Uri "http://localhost:3000" -UseBasicParsing -TimeoutSec 8
            if ($pg.StatusCode -eq 200) {
                Write-OK "Dashboard live at http://localhost:3000"
            }
        } catch {
            Write-Warn "Dashboard may still be starting. Open http://localhost:3000 in a moment."
        }
    } else {
        Write-Warn "Dashboard not found (run Sub-Phase 1.5 first). Skipping."
    }
}

# ── 5. Summary ────────────────────────────────────────────
Write-Host ""
Write-Host "  ==========================================" -ForegroundColor Cyan
Write-Host "    AgentOS is running" -ForegroundColor Green
Write-Host "  ==========================================" -ForegroundColor Cyan
Write-Host ""
Write-Host "    Intercept API  ->  http://localhost:8000"
Write-Host "    Dashboard      ->  http://localhost:3000"
Write-Host "    Events DB      ->  $Root\agentos.db"
Write-Host ""
Write-Host "    Press Ctrl+C to stop all services."
Write-Host ""

# ── 6. Keep running until Ctrl+C ─────────────────────────
try {
    while ($true) {
        Start-Sleep -Seconds 10
        # Heartbeat check
        $jobs = @($serverJob)
        foreach ($j in $jobs) {
            if ($j.State -eq "Failed") {
                Write-Warn "A background service crashed. Check logs."
            }
        }
    }
} finally {
    Write-Host ""
    Write-Host "  Shutting down..." -ForegroundColor Yellow
    if ($serverJob) { Stop-Job $serverJob -ErrorAction SilentlyContinue; Remove-Job $serverJob -ErrorAction SilentlyContinue }
    if ($dashJob)   { Stop-Job $dashJob   -ErrorAction SilentlyContinue; Remove-Job $dashJob   -ErrorAction SilentlyContinue }
    Write-Host "  Done." -ForegroundColor Green
}
