# Execution guide (live, paid)

Only after [nebius-activation.md](nebius-activation.md) is complete. Every step below costs money and needs your
explicit opt-in. Run cleanup after each part, even if it failed.

Suggested order, cheapest and most time-critical first: **HW2 Q4–Q6** (Token Factory only), **HW2 Q1–Q3** (GPU),
then **HW1** (late submission), then the industrial agent.

## Turn live mode on for this session

In `.env`: `IAMS_ALLOW_LIVE=1`. Turn it back to `0` when you finish.

## Homework 2, Q4–Q6: `homework-02/judge_loop.ipynb`

Needs `NEBIUS_API_KEY`. No GPU.

1. `powershell -ExecutionPolicy Bypass -File scripts\run-hw2.ps1` opens JupyterLab.
2. In `judge_loop.ipynb`, set `ALLOW_LIVE = True` in the guard cell.
3. Run all. Q4 runs the judge 3 times with the short brief; Q5 runs it 15 times with the full brief; Q6 runs the
   review loop with `Card(max_batches=1)` on the replay (no GPU).
4. Results: `homework-02/results/hw2-q4.json`, `hw2-q5.json`, `hw2-q6.json` (status ACTUAL).
5. Save the notebook with its outputs: it is your homework code link.

## Homework 2, Q1–Q3: `homework-02/gpu_tools.ipynb`

Needs `NEBIUS_API_KEY`, `BUCKET`, the Nebius CLI and the AWS CLI. Starts a spot H100 Endpoint (Q1) and Jobs (Q2).

1. Set `ALLOW_LIVE = True` in the guard cell. Run the cells in order.
2. Q1: the Endpoint agent runs inside `try/finally: stop_endpoints()`. The evidence cell saves the `TOOL CALL`
   count to `results/hw2-q1.json`.
3. Q2: the Job agent with "Write 6 different prompts…". The evidence cell saves `len(options)` and the calls.
4. Q3: the evidence cell computes `job_cost = seconds / 3600 * 2.07`, `cost_per_image = job_cost / len(paths)`
   from what the Job tool recorded.
5. Run the **Clean up** cell, then `scripts\cleanup.ps1`.

## Homework 1: `homework-01`

Needs `BUCKET`, the Nebius CLI and the AWS CLI. One Job on a spot H100.

1. Read the spot price now: `curl -s https://api.nebius.cloud/billing/v1alpha1/spot-price` (H100, eu-north1).
2. Offline preview: `powershell -ExecutionPolicy Bypass -File scripts\run-hw1.ps1`.
3. Live: `powershell -ExecutionPolicy Bypass -File scripts\run-hw1.ps1 -Live -PricePerHour <USD/h>` and type the
   confirmation phrase.
4. Output: `homework-01/outputs/<run>/` (10 PNGs, `metrics.json`, `job_record.json`) and
   `homework-01/results/hw1-<run>.json` plus `-assets.csv`, status ACTUAL.
5. If the Job record has no `created_at`/`started_at`, the run stops before computing costs. Read them with
   `nebius ai job get --id <job> --format json` and rerun the cost step:
   `python homework-01/cost_calculator.py --metrics homework-01/outputs/<run>/metrics.json --startup-s <s> --price-per-hour <USD/h>`.
6. A preempted spot Job is not retried automatically: decide yourself whether to run again.

## Industrial media agent

```powershell
.venv\Scripts\python.exe industrial-media-agent\run_agent.py --live --price-per-hour <USD/h> --shot 01-hero
```

At most 2 batches of at most 4 images, each batch one Job; judge calls on Token Factory.

## After every live part

1. `powershell -ExecutionPolicy Bypass -File scripts\cleanup.ps1`, then `-Apply` if anything is listed.
2. [cleanup.md](cleanup.md) console checks.
3. Fill in the answers from `results/*.json`: [homework-submission.md](homework-submission.md).
