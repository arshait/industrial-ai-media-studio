# Set up the local environment: .venv from uv.lock, the Jupyter kernel, and a .env from the
# template. Offline apart from downloading packages; creates no cloud resource.
#
#   powershell -ExecutionPolicy Bypass -File scripts\setup.ps1

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
    throw "uv is not installed: https://docs.astral.sh/uv/getting-started/installation/"
}

uv sync --locked --extra notebooks --extra dev
if ($LASTEXITCODE -ne 0) { throw "uv sync failed" }

.venv\Scripts\python.exe -m ipykernel install --user --name iams --display-name "Python (iams)"
if ($LASTEXITCODE -ne 0) { throw "kernel install failed" }

if (-not (Test-Path .env)) {
    Copy-Item .env.example .env
    Write-Host "Created .env from .env.example: fill in your own values (it is git-ignored)."
}

.venv\Scripts\python.exe -c "import pydantic_ai, nebius_serverless, openai, PIL, dotenv; print('imports OK: pydantic-ai', pydantic_ai.__version__)"

foreach ($tool in "nebius", "aws", "git") {
    $found = [bool](Get-Command $tool -ErrorAction SilentlyContinue)
    Write-Host ("{0,-7} {1}" -f $tool, $(if ($found) { "found" } else { "MISSING" }))
}
Write-Host "The nebius CLI is needed only for live runs: see docs/nebius-activation.md."
