# Capstone inputs and labels

- `records.csv`: the 100 campaign records of run `cap-20261226-071128`, with unique ids from `r001` to `r100`.
- `sample.csv`: the first 3 records, for a reviewer run.
- `golden-labels.csv`: the human labels for `r001`–`r020` of run `cap-20261226-071128`, confirmed on 29 Dec 2026. Images: 20 `RETRY`, with a reason for each. Audio: 20 `PASS`. The [capstone README](../README.md#evaluation) says how the labels were made.
- `golden-labels.cap-20261223-120711.csv`: the human labels for the previous run. Every image and clip is `RETRY`.
- `golden-labels.template.csv`: an empty label sheet for `r001`–`r020`.

`photo_url` is blank on purpose. The product is specified in the brief and prompt.

Each narration is unique. It starts with the record number, then names the scene and the camera view.

`python capstone/records.py` writes `records.csv`, `sample.csv` and the empty template again. The same code always gives the same rows.
