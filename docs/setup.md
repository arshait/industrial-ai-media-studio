# Local setup (offline, free)

Windows, PowerShell. Nothing here creates a cloud resource.

## Requirements

| Tool | Needed for | Status on this machine (2026-12-10) |
|---|---|---|
| Python 3.12 (uv installs it) | everything | 3.12.10 |
| [uv](https://docs.astral.sh/uv/getting-started/installation/) | the environment | 0.12.17 |
| git | version control | installed |
| AWS CLI | copying from the bucket (HW1, HW2 Q2–Q3) | Windows: installed; WSL: 2.43.6 |
| [Nebius CLI](https://docs.nebius.com/cli/install) | Jobs, Endpoints, cleanup | WSL Ubuntu 24.04: 0.12.317 (no Windows build exists) |

The GPU parts run in WSL Ubuntu, with their own environment `.venv-linux` (git-ignored) in this same folder:
see [nebius-activation.md](nebius-activation.md). This page covers the Windows side, which is enough for the offline
work and for HW2 Q4–Q6.

## Steps

```powershell
git clone https://github.com/arshait/industrial-ai-media-studio.git
cd industrial-ai-media-studio
powershell -ExecutionPolicy Bypass -File scripts\setup.ps1
powershell -ExecutionPolicy Bypass -File scripts\test-offline.ps1
```

`setup.ps1`:

1. `uv sync --locked --extra notebooks --extra dev`: the `.venv` from `uv.lock`. `pydantic-ai-slim` is pinned to
   2.71.0 and `openai` to 3.57.0, the versions in the course's `uv.lock`; `nebius-serverless` to 0.2.1.
2. Registers the Jupyter kernel **Python (iams)**.
3. Copies `.env.example` to `.env` if there is none. `.env` is git-ignored.
4. Checks the imports and which CLIs are on PATH.

## Settings

Edit `.env` (never commit it):

| Name | Used by | Value |
|---|---|---|
| `IAMS_ALLOW_LIVE` | every live path | `0` (offline). `1` only for the session you run live |
| `NEBIUS_API_KEY` | HW2, industrial agent | Token Factory API key |
| `BUCKET` | HW1, HW2 Q2–Q3, agent live | bucket name, no `s3://` |
| `S3_ENDPOINT_URL` | optional | only if the bucket isn't in eu-north1 |

The Nebius CLI keeps its profile in `%USERPROFILE%\.nebius`; the AWS CLI keeps its key in `%USERPROFILE%\.aws`.
Neither is in this project.

Check what's set without showing values:

```powershell
.venv\Scripts\python.exe scripts\check_settings.py
```

## Jupyter

```powershell
.venv\Scripts\python.exe -m jupyter lab
```

Pick the **Python (iams)** kernel. The homework notebooks stop at their guard cell unless you set
`ALLOW_LIVE = True` there and `IAMS_ALLOW_LIVE=1` in `.env`.

## Rebuilding the homework notebooks

```powershell
.venv\Scripts\python.exe scripts\build_notebooks.py
```

This overwrites `homework-01/generate_assets.ipynb`, `homework-02/gpu_tools.ipynb` and
`homework-02/judge_loop.ipynb` **including their outputs**. Don't run it after a live run unless you saved the
outputs first.
