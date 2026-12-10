# Run every offline test. No network, no credentials, no cloud resource: live tests are
# deselected by pyproject.toml and the tests force IAMS_ALLOW_LIVE=0.
#
#   powershell -ExecutionPolicy Bypass -File scripts\test-offline.ps1

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

$env:IAMS_ALLOW_LIVE = "0"
.venv\Scripts\python.exe scripts\build_notebooks.py
if ($LASTEXITCODE -ne 0) { throw "notebook build failed: an official anchor changed" }
.venv\Scripts\python.exe -m pytest -v @args
exit $LASTEXITCODE
