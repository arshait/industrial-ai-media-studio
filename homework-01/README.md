# Homework 1: GPU Media Worker

Industrial Ethernet switch marketing images: one fictional, unbranded switch in ten scenes, generated with Sana in
**one Nebius Job on a spot H100** (one startup, one model load, ten generations), costed with the lesson 05 method.

**Status: GPU and Token Factory execution pending credit activation.** No image has been generated and no time
measured. Q1 is ready; Q2–Q7 wait for the run: [answers.md](answers.md).

| File | What it does |
|---|---|
| `prompts.json` | The product description, 10 prompts (one per required style), negative prompt, seed 7, 1024×1024 |
| `hw1_prompts.py` | Loads and validates the prompts (10, unique, no brands or certification marks, size multiple of 32) |
| `hw1_job.py` | Runs **on the GPU**: loads Sana once, makes the 10 images, writes `metrics.json` (load and per-image times) |
| `run_hw1.py` | Offline preview by default; `--live` creates the Job, copies results, computes costs |
| `cost_calculator.py` | Recomputes the lesson 05 costs from a `metrics.json` |
| `generate_assets.ipynb` | The same flow as a notebook (offline until `ALLOW_LIVE = True`) |
| `outputs/` | Created by a live run: `outputs/<run>/` images, `metrics.json`, `job_record.json` |
| `results/` | Created by a live run: `hw1-<run>.json`, `hw1-<run>-assets.csv`, status ACTUAL |

`outputs/` and `results/` hold only a README: there are no placeholder images or sample results.

## Run

```powershell
powershell -ExecutionPolicy Bypass -File scripts\run-hw1.ps1                                  # offline, free
powershell -ExecutionPolicy Bypass -File scripts\run-hw1.ps1 -Live -PricePerHour <USD/h now>  # PAID
```

The live run also needs `IAMS_ALLOW_LIVE=1`, `BUCKET`, the Nebius CLI and the AWS CLI. See
[docs/execution-guide.md](../docs/execution-guide.md).

## The ten styles

`01-hero` premium hero, `02-white-studio`, `03-dark-cinematic`, `04-control-cabinet`, `05-smart-factory`,
`06-network-infrastructure`, `07-blue-futuristic`, `08-rugged-environment`, `09-minimal-catalogue`,
`10-trade-exhibition`.

Every prompt uses the same product text and the same seed, so the product design stays the same and only the scene
changes. The switch is fictional: no real brand, logo, certification or verified specification.
