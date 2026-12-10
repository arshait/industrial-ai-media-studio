# AGENTS.md

Instructions for AI coding agents and contributors working in this repository.

## Hard rules

- **Never start paid resources** (GPU Jobs, Endpoints, DevLabs, Token Factory calls) unless the user explicitly asks
  in this session. Every live path needs `IAMS_ALLOW_LIVE=1`, `--live` / `ALLOW_LIVE = True` and the typed phrase;
  don't bypass or weaken these guards, and don't set `IAMS_ALLOW_LIVE=1` yourself.
- **Never commit or print secrets.** `.env`, keys, CLI profiles (`.nebius/`, `.aws/`) and service-account files are
  git-ignored. Report settings only through `iams.safety.mask` (`<set, N chars>`, `<missing>`, `<placeholder>`).
- **Never fabricate results.** Homework answers come only from `results/*.json` with `"status": "ACTUAL"`. Don't
  infer answers from multiple-choice options or from course example numbers. No placeholder images.
- **Label simulations MOCK.** Use `iams.evidence.write_result(..., Status.MOCK, ...)`; it refuses `results/`
  folders and requires MOCK in the file name. Scripted models come from `iams.scripted` (names start with `MOCK-`).
- **Don't edit the official course copies**: `homework-02/{gen,agent_utils,gpu_utils,job_gen}.py`,
  `homework-02/official/`, `homework-02/judge-fixtures/`. Change homework notebooks only through
  `scripts/build_notebooks.py`, which matches every edit to an exact anchor.
- **Don't commit or push** without the user's review.
- The official course repository next to this one (`../production-ai-agents-for-media-generation`) is read-only.

## Commands

```powershell
powershell -ExecutionPolicy Bypass -File scripts\setup.ps1         # .venv from uv.lock, kernel, .env from template
powershell -ExecutionPolicy Bypass -File scripts\test-offline.ps1  # rebuild notebooks + all offline tests
.venv\Scripts\python.exe -m pytest -q                              # tests only
.venv\Scripts\python.exe scripts\check_settings.py                 # which settings are set, masked
powershell -ExecutionPolicy Bypass -File scripts\cleanup.ps1       # list what could still bill
```

Tests marked `live` are deselected by default (`pyproject.toml`). The test fixtures force `IAMS_ALLOW_LIVE=0` and a
fake key, and replace `nebius_serverless` with fakes.

## Conventions

- Python 3.12, dependencies pinned in `uv.lock` (`pydantic-ai-slim==2.71.0` as in the course).
- Cost math: `iams/costs.py` (`calculate_cost` is the course function, unchanged).
- Every live run wraps resources in `try/finally` cleanup.
- Comments state constraints the code can't show; keep them short.
