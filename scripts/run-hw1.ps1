# Homework 1. Offline by default: validates the prompts and prints the exact Job command.
#
#   powershell -ExecutionPolicy Bypass -File scripts\run-hw1.ps1
#
# Live (PAID: one spot H100 Job), only after docs/nebius-activation.md is done:
#
#   powershell -ExecutionPolicy Bypass -File scripts\run-hw1.ps1 -Live -PricePerHour <USD/h now>
#
# Live also needs IAMS_ALLOW_LIVE=1 and BUCKET in .env, the typed confirmation, and the nebius CLI,
# which on Windows exists only in WSL: run the live step there (docs/execution-guide.md, section B).

param(
    [switch]$Live,
    [double]$PricePerHour = 0,
    [string]$RunName = ""
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

$cmd = @("homework-01\run_hw1.py")
if ($RunName) { $cmd += @("--run-name", $RunName) }
if ($Live) {
    if ($PricePerHour -le 0) { throw "-Live needs -PricePerHour: the spot price your run pays (docs/cost-analysis.md)" }
    Write-Host "LIVE: this creates a GPU Job on Nebius and costs money." -ForegroundColor Yellow
    $cmd += @("--live", "--price-per-hour", "$PricePerHour")
}
.venv\Scripts\python.exe @cmd
exit $LASTEXITCODE
