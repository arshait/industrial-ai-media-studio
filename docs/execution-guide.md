# Execution guide (live, paid)

Run only after [nebius-activation.md](nebius-activation.md) section 9 is ticked. Every step costs money and needs your
opt-in: `IAMS_ALLOW_LIVE=1` in `.env`, then `ALLOW_LIVE = True` in the notebook's guard cell or `--live`, then the
typed phrase `I ACCEPT GPU AND API CHARGES` in a terminal. Clean up after each part, also after a failure.

| Part | Needs | Runs on | Rough cost driver |
|---|---|---|---|
| HW2 Q4–Q6 | Token Factory | **Windows** | 3 + 15 judge calls + one review loop (tokens) |
| HW2 Q1–Q3 | Token Factory, H100 spot, bucket, CLI | **WSL** | one Endpoint run + one or more Jobs |
| HW1 | H100 spot, bucket, CLI | **WSL** | one Job: one startup, one load, 10 images |
| Industrial agent | all of the above | **WSL** | ≤ 2 Jobs + judge calls |

## Order

1. **HW2 Q4–Q6** as soon as Token Factory works: no GPU, due 2026-12-14.
2. When GPU access works: **HW1 first**. Its deadline (2026-12-07) has passed and late submissions are open now, but
   they may close at any time; it is one short Job. Then **HW2 Q1–Q3** the same session.
3. Industrial agent demo.
4. Fill in answers from `results/*.json`, then the posts.

If GPU access arrives late (close to 2026-12-14) and HW1's late window is still open, do HW2 Q1–Q3 first: HW2 has a
fixed deadline.

## A. HW2 Q4–Q6 (Windows)

```powershell
cd "D:\Zoomcamp\Production AI Agents\industrial-ai-media-studio"
.venv\Scripts\python.exe scripts\check_token_factory.py
# .env: IAMS_ALLOW_LIVE=1
powershell -ExecutionPolicy Bypass -File scripts\run-hw2.ps1      # opens JupyterLab
```

1. Open `homework-02/judge_loop.ipynb`, kernel **Python (iams)**. In the guard cell set `ALLOW_LIVE = True`.
2. **Run All.** Q4: short brief ("Must not show: people or faces"), judge `image_judge_for(token_factory_model(MODEL_NAME))`,
   once per image in `CASES`. Q5: full brief, 5 × 3 = 15 judge calls. Q6: `Card(max_batches=1)` on the replay.
3. Check `homework-02/results/hw2-q4.json`, `hw2-q5.json`, `hw2-q6.json` exist with `"status": "ACTUAL"`.
4. **Save the notebook** (outputs are the evidence). Set `IAMS_ALLOW_LIVE=0`.
5. Nothing to clean up on Nebius: no GPU ran.

## B. HW1 (WSL)

```bash
cd "/mnt/d/Zoomcamp/Production AI Agents/industrial-ai-media-studio"
export UV_PROJECT_ENVIRONMENT=.venv-linux UV_LINK_MODE=copy
.venv-linux/bin/python scripts/check_settings.py
nebius billing v1alpha1 spot-price list            # H100, eu-north1: note the USD/h
.venv-linux/bin/python homework-01/run_hw1.py      # offline preview: the exact Job
# .env: IAMS_ALLOW_LIVE=1
.venv-linux/bin/python homework-01/run_hw1.py --live --price-per-hour <USD/h>
```

- Type the confirmation phrase. The run creates **one** spot H100 Job (1 h timeout), waits, copies 10 PNGs and
  `metrics.json` to `homework-01/outputs/<run>/`, saves `job_record.json`, and writes
  `homework-01/results/hw1-<run>.json` + `-assets.csv` (ACTUAL).
- If it stops with "Startup time not found": `nebius ai job get --id <job-id> --format json`, read `created_at` and
  `started_at`, then
  `.venv-linux/bin/python homework-01/cost_calculator.py --metrics homework-01/outputs/<run>/metrics.json --startup-s <s> --price-per-hour <USD/h>`.
- Preempted: nothing is recorded and nothing retries. Decide yourself whether to rerun.
- Answers: Q6 `median_generation_s`, Q7 `projected_usd_per_asset_at_n1000`, Q2/Q5 from `model` and
  `gpu_reported_by_worker`.

## C. HW2 Q1–Q3 (WSL)

```bash
.venv-linux/bin/python -m jupyter lab --no-browser homework-02     # open the printed http://localhost URL on Windows
```

1. `homework-02/gpu_tools.ipynb`, set `ALLOW_LIVE = True` in the guard cell. Settings kept from the course:
   Endpoint image `cr.eu-north1.nebius.cloud/.../sana-serve:d315ae1`, `gpu="h100"`, `pricing="spot"`, `disk="500Gi"`;
   Job image `docker.io/mnrozhkov/santa-worker:v0.1.0`, `gpu="h100"`, `pricing="spot"`, `timeout="1h"`, bucket at
   `/data`; Sana 1600M, 832×480, seed 7, `MAX_OPTIONS = 4`.
2. Run the cells in order. **Q1**: the Endpoint agent inside `try … finally: stop_endpoints()`; the evidence cell saves
   `tool_call_count`. **Q2**: "Write 6 different prompts…": the first call is refused with `ModelRetry`, no Job for it;
   evidence saves `len_options`. **Q3**: `job_cost = seconds / 3600 * 2.07`, `cost_per_image = job_cost / len(paths)`.
3. Run the **Clean up** cell, then `.venv-linux/bin/python scripts/cleanup.py`.
4. Save the notebook with outputs. Set `IAMS_ALLOW_LIVE=0`.

## D. Industrial agent (WSL)

```bash
.venv-linux/bin/python industrial-media-agent/run_agent.py --live --price-per-hour <USD/h> --shot 01-hero
```

At most 2 batches × 4 images, one Job each; judge on Token Factory. Result: `industrial-media-agent/results/<run>.json`.

## E. After everything

1. `scripts/cleanup.py` lists nothing; console checks in [cleanup.md](cleanup.md); **Billing → Usage** next day.
2. `IAMS_ALLOW_LIVE=0`.
3. Copy the measured values into `homework-01/answers.md` and `homework-02/answers.md`.
4. Fill the posts in [learning-in-public.md](learning-in-public.md) from ACTUAL results only.
5. Commit the notebooks with outputs, `results/` and `outputs/` (review first: no keys or bucket names in outputs).
