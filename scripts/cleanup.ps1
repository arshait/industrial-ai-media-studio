# List what can still bill (agent-... Endpoints, Jobs that haven't ended). Read-only by default.
#
#   powershell -ExecutionPolicy Bypass -File scripts\cleanup.ps1          # list
#   powershell -ExecutionPolicy Bypass -File scripts\cleanup.ps1 -Apply   # delete / cancel, asks first
#
# Then do the console checks in docs/cleanup.md (bucket, quotas, billing).

param([switch]$Apply)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

$cmd = @("scripts\cleanup.py")
if ($Apply) { $cmd += "--apply" }
.venv\Scripts\python.exe @cmd
exit $LASTEXITCODE
