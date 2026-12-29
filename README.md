# Industrial AI Media Studio

Generative-AI marketing images for industrial automation: one fictional industrial Ethernet switch, shown
consistently across environments and visual styles, generated on serverless GPUs and checked by an AI judge.

Built for [Production AI Agents for Generative Media 2026](https://github.com/DataTalksClub/production-ai-agents-for-media-generation)
(DataTalks.Club and Nebius). Capstone track: **Standard**. Reviewers: start at [capstone/README.md](capstone/README.md).

> **Capstone reviewers: start at [capstone/README.md](capstone/README.md).**
> The Standard capstone live run `cap-20261226-071128` finished 100 image and audio pairs on Nebius Serverless AI,
> with Z-Image-Turbo for images and Kokoro for speech. It does not include video.
> Reviewer files are in `capstone/evidence/`. MOCK simulation output is not submission evidence.

| Part | State |
|---|---|
| Capstone (Standard) | Live 100-record run, separate 3-record run driven by the agent, resume proof, golden labels, judge comparison, regression gate and cost report |
| Homework folders | Earlier course work. Capstone review uses the capstone README and `capstone/evidence/` |
| Offline tests | Run `scripts\test-offline.ps1`. MOCK results are not submission evidence |

## How it fits together

These diagrams show the homework and `industrial-media-agent/`, which use Sana. The capstone flow is in
[capstone/README.md](capstone/README.md).

```mermaid
flowchart LR
    subgraph local["Laptop (offline by default)"]
        P[prompts + brief] --> R[runners and notebooks]
        G{{"guards: IAMS_ALLOW_LIVE=1<br/>+ --live / ALLOW_LIVE<br/>+ typed confirmation"}}
        R --> G
        RES[(results/*.json<br/>ACTUAL only)]
    end
    subgraph nebius["Nebius (paid, opt-in)"]
        J[Serverless Job<br/>spot H100, Sana]
        E[Serverless Endpoint<br/>HW2 Q1]
        TF[Token Factory<br/>agent + judge LLM]
        B[(Object Storage)]
    end
    G -->|live| J
    G -->|live| E
    G -->|live| TF
    J --> B --> RES
    E --> RES
    TF --> RES
```

```mermaid
flowchart TD
    A[brief] --> M[media agent]
    M -->|≤ 4 prompts, ≤ 2 batches| GPU[GPU Job: candidates]
    GPU --> M
    M -->|each image| JU[judge: PASS / RETRY]
    JU --> M
    M -->|select| GATE{reviewed and PASS?}
    GATE -->|no: ModelRetry| M
    GATE -->|yes| OUT[selected image + cost]
```

## Layout

```text
homework-01/             HW1: prompts, GPU worker script, Job runner, cost calculator, notebook, answers
homework-02/             HW2: official course files (unchanged), homework notebooks built from them, answers
capstone/                Standard capstone: records, agent, GPU workers, resume, eval, traces, SLO, evidence
industrial-media-agent/  the custom agent: brief, tools, judge, bounded retry, cost tracking, cleanup
iams/                    shared: lesson 05 costs, evidence status, safety guards, Job times, MOCK models
scripts/                 setup / test / run / cleanup (PowerShell), notebook builder
tests/                   offline tests
docs/                    setup, activation, execution, costs, cleanup, mapping, submission, posts
```

## Quick start (offline, free)

```powershell
powershell -ExecutionPolicy Bypass -File scripts\setup.ps1
powershell -ExecutionPolicy Bypass -File scripts\test-offline.ps1
powershell -ExecutionPolicy Bypass -File scripts\run-hw1.ps1          # prints the Job it would create
.venv\Scripts\python.exe industrial-media-agent\run_agent.py         # MOCK simulation
```

Going live: [docs/nebius-activation.md](docs/nebius-activation.md), then [docs/execution-guide.md](docs/execution-guide.md),
then [docs/cleanup.md](docs/cleanup.md).

## Docs

[Course mapping](docs/course-mapping.md) · [Architecture](docs/architecture.md) · [Setup](docs/setup.md) ·
[Nebius activation](docs/nebius-activation.md) · [Execution guide](docs/execution-guide.md) ·
[Cost analysis](docs/cost-analysis.md) · [Cleanup](docs/cleanup.md) · [Offline test report](docs/offline-test-report.md) ·
[Homework submission](docs/homework-submission.md) · [Learning in public](docs/learning-in-public.md)

## Evidence rules

- **ACTUAL**: measured in a live run, saved by the code to a `results/` folder.
- **MOCK**: simulated by tests or the agent simulation; never written to `results/`, always named and marked MOCK.
- **PENDING**: not run yet. Homework answers stay PENDING until an ACTUAL file backs them.

## Credits

Course code from [DataTalksClub/production-ai-agents-for-media-generation](https://github.com/DataTalksClub/production-ai-agents-for-media-generation),
MIT License, Copyright (c) 2026 Nebius and DataTalks.Club: see [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
The switch in the images is fictional and not affiliated with any manufacturer.
