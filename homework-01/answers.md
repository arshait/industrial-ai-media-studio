# Homework 1 answers

Status: **partial**. Q1 is the creative idea and is ready. Q2–Q7 describe the run, and the run is pending credit
activation. Nothing below Q1 is filled in until `results/hw1-<run>.json` exists with status ACTUAL.

Form: https://datatalks.club/courses/production-ai-agents-generative-media/2026/homework/module1
(deadline 2026-12-07 passed; late and partial submissions are open).

## Q1. What is the creative idea behind your asset? Why did you choose this topic?

**READY**

> My creative idea is to generate professional marketing images of industrial Ethernet switches using generative AI.
> I chose this topic to explore how AI-powered media generation can help industrial automation and engineering
> companies create consistent, scalable and cost-effective product advertisements across different environments and
> visual styles.

## Q2. Which model did you use?

**PENDING (planned, not run):** `Efficient-Large-Model/Sana_1600M_1024px_diffusers`.
Confirm from `metrics.json` → `model` after the run.

## Q3. Which modality?

**PENDING (planned, not run):** Image. Confirm once the images exist.

## Q4. How did you run it?

**PENDING (planned, not run):** Job. Confirm from `job_record.json`.

## Q5. Which GPU did you run on?

**PENDING (planned, not run):** H100, spot. Confirm from `metrics.json` → `gpu`.

## Q6. What was your median generation time per media asset, in seconds?

**PENDING: not measured.** From `results/hw1-<run>.json` → `median_generation_s`.

## Q7. What is your projected cost per asset at N = 1000, in USD?

**PENDING: not measured.** From `results/hw1-<run>.json` → `projected_usd_per_asset_at_n1000`, at the price your run
paid (`price_per_hour_usd` in the same file).

## Evidence to link

- Code: the repository link, after you review and push it.
- `homework-01/outputs/<run>/`: the 10 images, `metrics.json`, `job_record.json`.
- `homework-01/results/hw1-<run>.json` and `-assets.csv`.
- Learning in public post: [docs/learning-in-public.md](../docs/learning-in-public.md).
