# Cost analysis

No live run has happened, so **there are no measured costs yet**. This page gives the method and the formulas.
Example prices quoted from the course are labelled as such, and are not projections of this project's runs.

## Homework 1: the lesson 05 method

From one run of 10 assets:

\[
F = \frac{\text{rate}}{3600} \times (\text{startup}_s + \text{load}_s), \qquad
c = \frac{\text{rate}}{3600} \times \operatorname{median}(\text{generation}_s), \qquad
\text{cost per asset at } N = \frac{F}{N} + c
\]

- **startup**: Job `created_at` → `started_at` (`nebius ai job get --format json`), as lesson 05 measures it.
- **load**: Sana load time, written by `hw1_job.py` to `metrics.json`.
- **generation**: one time per image, in `metrics.json`; the median keeps the first image's warm-up out.
- **rate**: the price per hour your run paid: the spot price for H100 in eu-north1 **at the time of the run**.
- Q6 = median generation time; Q7 = \(F/1000 + c\).

`iams/costs.calculate_cost` is the course's function, copied unchanged; `hw1_summary` wraps it.
`homework-01/cost_calculator.py` recomputes from a `metrics.json`.

Course example prices (lesson 05, read 2026-11-15, **examples only**): H100 eu-north1 regular $4.50/h, spot $2.07/h
(snapshot 2026-11-14 15:05 UTC). Spot prices change every 15 minutes and aren't capped.

## Homework 2, Q3

The homework fixes the rate at **$2.07/h**, the H100 spot price from lesson 1.5:

```python
job_cost = seconds / 3600 * 2.07
cost_per_image = job_cost / len(paths)
```

`seconds` is how long the Job ran, measured inside `generate_keyframe_options`; `len(paths)` is how many images that
Job made. `iams/costs.hw2_cost_per_image` is the same formula; the notebook's Q3 cell uses the literal formula.

## Industrial agent

- GPU: per batch, Job seconds × the price you pass with `--price-per-hour`.
- Judge and media agent: token counts from PydanticAI's usage. Token Factory prices aren't hard-coded: convert with the
  price list on the day.

## What bills that these numbers leave out

- A Job that didn't complete still billed for the time it ran.
- Endpoints bill while `RUNNING`, idle or not.
- Bucket storage bills for what it holds.
- The real total is in the console, **Billing → Usage**, the next day. All numbers here are projections.
