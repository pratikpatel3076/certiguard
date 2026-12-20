# CertiGuard: one-command setup and start (Windows PowerShell).
#
#   .\start.ps1            set up anything missing, then start the API and the website
#   .\start.ps1 -Reset     also wipe the demo data and reseed it (old database kept as a backup)
#
# Needs: Python 3.12+, Node 20+, Tesseract OCR, and Ganache (GUI on 127.0.0.1:7545).
param([switch]$Reset)
$ErrorActionPreference = "Stop"
$root = $PSScriptRoot
$py = Join-Path $root "venv\Scripts\python.exe"
$backend = Join-Path $root "backend"
$frontend = Join-Path $root "frontend"

function Step($text) { Write-Host "`n== $text" -ForegroundColor Cyan }

# 1. Python environment
Step "Python environment"
if (-not (Test-Path $py)) {
    python -m venv (Join-Path $root "venv")
    & $py -m pip install --upgrade pip
    & $py -m pip install -r (Join-Path $backend "requirements.txt")
} else { Write-Host "venv ready" }

# 2. Website packages
Step "Website packages"
if (-not (Test-Path (Join-Path $frontend "node_modules"))) {
    npm install --prefix $frontend
} else { Write-Host "node_modules ready" }

# 3. Settings (.env) with fresh secrets
Step "Settings"
$envFile = Join-Path $root ".env"
if (-not (Test-Path $envFile)) {
    $secret = & $py -c "import secrets; print(secrets.token_urlsafe(48))"
    $demo = & $py -c "import secrets; print(secrets.token_urlsafe(9))"
    (Get-Content (Join-Path $root ".env.example")) `
        -replace '^CERTIGUARD_JWT_SECRET=.*', "CERTIGUARD_JWT_SECRET=$secret" `
        -replace '^CERTIGUARD_DEMO_PASSWORD=.*', "CERTIGUARD_DEMO_PASSWORD=$demo" |
        Set-Content -Encoding utf8 $envFile
    Write-Host "Created .env with new secrets. The demo password is CERTIGUARD_DEMO_PASSWORD in .env."
} else { Write-Host ".env present" }

# 4. Ganache, contract and demo data
Step "Blockchain and demo data"
Push-Location $backend
try {
    & $py -m scripts.doctor
    $state = $LASTEXITCODE
    if ($state -eq 2) {
        Write-Host "Starting Ganache... open the 'subdued-produce' workspace (or Quickstart) when it appears." -ForegroundColor Yellow
        Start-Process "explorer.exe" "shell:AppsFolder\GanacheUI_rb4352f0jd4m2!GanacheUI" -ErrorAction SilentlyContinue
        for ($i = 0; $i -lt 60 -and $state -eq 2; $i++) {
            Start-Sleep -Seconds 3
            & $py -m scripts.doctor *> $null
            $state = $LASTEXITCODE
        }
        if ($state -eq 2) { throw "Ganache is not reachable on 127.0.0.1:7545. Start it, then run .\start.ps1 again." }
    }
    if ($Reset -or $state -eq 3) {
        $db = Join-Path $backend "data\certiguard.db"
        if (Test-Path $db) {
            $backup = Join-Path $backend ("data\certiguard.backup-" + (Get-Date -Format "yyyyMMdd-HHmm") + ".db")
            Copy-Item $db $backup
            Remove-Item $db
            Write-Host "Old database kept as $backup"
        }
        & $py -m scripts.deploy_contract
        if ($LASTEXITCODE -ne 0) { throw "Contract deploy failed." }
        & $py -m scripts.seed_demo
        if ($LASTEXITCODE -ne 0) { throw "Seeding the demo failed." }
    }
} finally { Pop-Location }

# 5. Start both servers in their own windows
Step "Starting servers"
Start-Process powershell -ArgumentList "-NoExit", "-Command", "& '$py' -m uvicorn app.main:app --app-dir '$backend' --host 127.0.0.1 --port 8000"
Start-Process powershell -ArgumentList "-NoExit", "-Command", "npm run dev --prefix '$frontend'"
for ($i = 0; $i -lt 30; $i++) {
    try { Invoke-WebRequest "http://127.0.0.1:8000/api/health" -UseBasicParsing -TimeoutSec 2 | Out-Null; break } catch { Start-Sleep 1 }
}
Write-Host "`nCertiGuard is running:" -ForegroundColor Green
Write-Host "  Website  http://localhost:5173"
Write-Host "  API docs http://127.0.0.1:8000/docs"
Start-Process "http://localhost:5173"
