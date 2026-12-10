# Homework 2 answers

Status: **all PENDING**. Every answer comes from a live run of the notebooks and is read from
`homework-02/results/hw2-<question>.json` (status ACTUAL). None is inferred from the answer options, from the lesson
pages' example numbers, or from the offline tests (those use MOCK models and prove only that the code paths work).

Due 2026-12-14 23:59 UTC. Form: https://datatalks.club/courses/production-ai-agents-generative-media/2026/homework/module2

| Q | Question | Notebook | Evidence file | Field | Answer |
|---|---|---|---|---|---|
| 1 | How many tool calls did the agent make? | gpu_tools | `results/hw2-q1.json` | `tool_call_count` | PENDING |
| 2 | How many images did the Jobs make (`len(options)`)? | gpu_tools | `results/hw2-q2.json` | `len_options` | PENDING |
| 3 | What did one image from the Q2 Job cost, in USD? | gpu_tools | `results/hw2-q3.json` | `jobs[].cost_per_image_usd` (one entry per Job that made images) | PENDING |
| 4 | How many of the 3 images got PASS? | judge_loop | `results/hw2-q4.json` | `pass_count` | PENDING |
| 5 | How many of the 15 verdicts match the reference? | judge_loop | `results/hw2-q5.json` | `matches` | PENDING |
| 6 | How many reviews are in `card.reviews` after the run? | judge_loop | `results/hw2-q6.json` | `review_count` (and `clips`) | PENDING |

The homework says answers may not match exactly and to pick the closest option. Record the measured value here first,
then the option you chose.

## Q1

Measured: PENDING. Option chosen: PENDING.

## Q2

Measured: PENDING. Option chosen: PENDING.

## Q3

Measured: PENDING (`seconds` = PENDING, `len(paths)` = PENDING, rate $2.07/h). Option chosen: PENDING.

## Q4

Measured: PENDING. Option chosen: PENDING.

## Q5

Measured: PENDING. Option chosen: PENDING.

## Q6

Measured: PENDING. Also note whether `card.clips` has a video: PENDING.

## Links

- Code: the notebooks with their run outputs (`homework-02/gpu_tools.ipynb`, `homework-02/judge_loop.ipynb`).
- Learning in public: [docs/learning-in-public.md](../docs/learning-in-public.md).
