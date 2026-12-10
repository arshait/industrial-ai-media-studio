# Architecture

Four parts, sharing one small library, `iams/`, and one set of safety rules.

```text
industrial-ai-media-studio/
├── iams/                    shared: costs (lesson 05), evidence (ACTUAL/MOCK/PENDING), safety guards,
│                            Job time parsing, scripted MOCK models for tests
├── homework-01/             HW1: 10 Sana images in one Nebius Job, lesson 05 costs
├── homework-02/             HW2: official course files + notebooks built from the official ones
├── industrial-media-agent/  custom agent: brief → prompts → GPU candidates → judge → selection
├── scripts/                 PowerShell entry points, notebook builder, cleanup, settings check
├── tests/                   offline tests (no network, no credentials)
└── docs/
```

## Homework 1: one Job, ten assets

```mermaid
flowchart LR
    P[prompts.json<br/>10 styles, one product, seed 7] --> V[hw1_prompts.validate]
    V --> R[run_hw1.py]
    R -->|offline default| D[prints nebius ai job create<br/>writes request preview]
    R -->|--live + IAMS_ALLOW_LIVE=1 + typed phrase| J[ns.Job: spot H100<br/>worker image, bucket at /data]
    J --> W[hw1_job.py: load Sana once,<br/>10 generations, metrics.json]
    W --> B[(bucket)]
    B --> C[aws s3 cp → outputs/run/]
    C --> K[lesson 05: F, c, median,<br/>F/1000 + c]
    K --> RES[results/hw1-run.json + CSV<br/>status ACTUAL]
    J -.->|finally| X[cancel if not ended]
```

One startup, one model load, ten generations, as the homework asks. The startup comes from the Job record
(`created_at` → `started_at`), the load and the per-image times from `metrics.json`, which the worker writes.

## Homework 2: the official notebooks

`scripts/build_notebooks.py` reads `homework-02/official/*.ipynb` (copied unchanged from the course) and writes
`gpu_tools.ipynb` (Q1–Q3) and `judge_loop.ipynb` (Q4–Q6). Each edit is matched against an exact anchor, so if
the course notebook changes, the build fails instead of producing a different homework. Evidence cells save what
the notebook printed to `homework-02/results/hw2-<question>.json` with status ACTUAL.

## Industrial media agent

```mermaid
flowchart TD
    BR[ShotBrief<br/>must show / must not show] --> MA[media agent<br/>PydanticAI]
    MA -->|generate_candidates ≤ 4 prompts| GT{batch left?}
    GT -->|no| STOP[Stop: no batches left]
    GT -->|yes| BE[backend: MockBackend or NebiusJobBackend]
    BE --> IMG[candidate images]
    MA -->|review_image| JU[judge agent<br/>Review: PASS / RETRY]
    JU --> MA
    MA -->|select_asset| GATE{gate: reviewed + PASS?}
    GATE -->|no| RETRY[ModelRetry]
    GATE -->|yes| SEL[selected asset + cost summary]
    MA -.->|finally| CL[backend.cleanup: cancel unfinished Jobs]
```

- Bounded: at most `max_options` (4) prompts per batch and `max_batches` (2) batches; past that, the tool answers
  "Stop" instead of starting a Job.
- The gate refuses to select an image that hasn't been reviewed or didn't pass.
- GPU cost is recorded per batch (seconds × the price you pass); judge tokens are counted from the run's usage.
- No web frontend, no database: a CLI and JSON results.

## Safety layers

1. `IAMS_ALLOW_LIVE=1` in the environment (`.env.example` ships `0`).
2. An explicit `--live` flag, or `ALLOW_LIVE = True` in a notebook's guard cell.
3. In a terminal, typing `I ACCEPT GPU AND API CHARGES`.
4. Settings checked by name only: the output says `<set, N chars>`, `<missing>` or `<placeholder>`, never the value.
5. `try/finally` around every run: Endpoints stopped, unfinished Jobs cancelled.
6. Evidence files carry a status. MOCK files can't be written into a `results/` folder and must have MOCK in their
   name.
