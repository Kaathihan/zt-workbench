param(
    [string]$DbPath = "$env:TEMP\zt-workbench-demo.db",
    [string]$OutPath = "$env:TEMP\offboarding-report.md"
)

$ErrorActionPreference = "Stop"
if (Test-Path $DbPath) { Remove-Item $DbPath -Force }

& .venv\Scripts\zt-workbench.exe init-demo --db $DbPath

Write-Host "=== Verify SHA-256 Audit Chain ==="
& .venv\Scripts\zt-workbench.exe verify-audit --db $DbPath

Write-Host "=== Export Markdown Sign-Off Report (OFF-2026-014) ==="
& .venv\Scripts\zt-workbench.exe export-report --run-id OFF-2026-014 --format md --output $OutPath --db $DbPath
Get-Content $OutPath
