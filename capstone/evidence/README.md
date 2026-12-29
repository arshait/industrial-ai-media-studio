# Capstone evidence for run cap-20261226-071128

These files are the reviewer copy of the live Nebius run. The full 100 image and audio pairs stay in the private object-storage bucket under `capstone/cap-20261226-071128/assets/`.

## Measured by the GPU run

- `state.json`: the four Job IDs, the interrupt, the resume fingerprints and `regenerated: []`. The first Job lists all 100 records because it was asked for all of them; it was cancelled after 8.
- `summary.pre-judge.json`: counts, timings, SLO, GPU seconds, spot price and GPU cost, saved before any judge call. `accepted: 0` and `judge_usd: 0.0` in this file mean "not judged yet".
- `metrics.json`: image seconds and seeds for `r009`–`r100`, from the image resume Job. The cancelled Job did not write one.
- `audio-metrics.json`: image and audio seconds for `r009`–`r100`, from the audio resume Job.
- `samples/r001`, `samples/r002`, `samples/r003`: image, audio and `done.json`, readable without bucket credentials.

The SHA-256 hashes of the sample files are in `state.json`, because `r001`–`r003` finished before the interrupt.

## Written by the judge stage and the gate

- `reviews.json`: image-judge verdicts, the problems it named, and audio format checks
- `summary.json`: batch counts, cost including the judge, SLO and agreement with the human labels
- `traces.jsonl`: one trace per record
- `dashboard.html`: run metrics
- `gate.json`: regression gate result

## From the previous run

- `baseline.json`: the golden-set baseline that the gate compares against. It was saved by run `cap-20261223-120711`, not by this run.
- [`previous-cap-20261223-120711/`](previous-cap-20261223-120711/): all evidence of that run.

Human labels for this run are in [`../data/golden-labels.csv`](../data/golden-labels.csv).
