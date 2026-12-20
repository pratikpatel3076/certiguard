# CertiGuard: run every test with one command (Windows PowerShell).
#
#   .\test.ps1
#
# 1. Backend unit and API tests with coverage (fails under 60%).
#    The blockchain tests need Ganache running; they use a throwaway contract,
#    so the demo data is never touched.
# 2. Website type check (also catches a missing Telugu or Hindi string).
# 3. End-to-end test in Chrome against the running servers (start them with
#    .\start.ps1). Skipped, with a note, if the website isn't running.
$ErrorActionPreference = "Stop"
$root = $PSScriptRoot
$py = Join-Path $root "venv\Scripts\python.exe"
$failed = @()

Write-Host "`n== Backend tests + coverage" -ForegroundColor Cyan
Push-Location (Join-Path $root "backend")
& $py -m pytest tests -q --cov=app --cov-report=term --cov-report=html:../docs/evidence/coverage --cov-fail-under=60
if ($LASTEXITCODE -ne 0) { $failed += "backend tests" }
Pop-Location

Write-Host "`n== Website type check" -ForegroundColor Cyan
npm run typecheck --prefix (Join-Path $root "frontend")
if ($LASTEXITCODE -ne 0) { $failed += "type check" }

Write-Host "`n== End-to-end test" -ForegroundColor Cyan
$up = $true
try { Invoke-WebRequest "http://localhost:5173" -UseBasicParsing -TimeoutSec 3 | Out-Null } catch { $up = $false }
if ($up) {
    Push-Location (Join-Path $root "frontend")
    npx playwright test
    if ($LASTEXITCODE -ne 0) { $failed += "end-to-end test" }
    Pop-Location
} else {
    Write-Host "Skipped: the website isn't running. Start it with .\start.ps1, then run .\test.ps1 again." -ForegroundColor Yellow
}

if ($failed.Count) { Write-Host "`nFAILED: $($failed -join ', ')" -ForegroundColor Red; exit 1 }
Write-Host "`nAll tests passed." -ForegroundColor Green
