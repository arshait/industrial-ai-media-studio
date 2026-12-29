# Previous run: cap-20261223-120711

This is the evidence of the first full run, kept for comparison. It used Sana for images. The current run is described in [`../README.md`](../README.md).

A person labelled all 20 golden images and all 20 golden clips of this run `RETRY`: the images missed the brief, and the narration repeated across records.

- `summary.json`, `metrics.json`, `dashboard.html`: batch counts, timings, cost and SLO
- `traces.jsonl`: one trace per record
- `reviews.json`: image-judge verdicts and audio format checks
- `state.json`: Job IDs, interrupt, and resume fingerprints
- `baseline.json`, `gate.json`: golden-set baseline and regression gate
- `samples/r001`, `samples/r002`, `samples/r003`: image, audio and `done.json`

The human labels of this run are now in [`../../data/golden-labels.cap-20261223-120711.csv`](../../data/golden-labels.cap-20261223-120711.csv). `summary.json` still names their old path, `capstone/data/golden-labels.csv`, which now holds the labels of the current run.
