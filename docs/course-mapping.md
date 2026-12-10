# Course mapping

How this project maps to the official course, [DataTalksClub/production-ai-agents-for-media-generation](https://github.com/DataTalksClub/production-ai-agents-for-media-generation).
The official repository is the source of truth. It was read from the local clone at
`../production-ai-agents-for-media-generation`, commit `67c1929` (2026-12-07, "Point course platform links to
datatalks.club (#29)"), and nothing in it was changed.

## Homework sources

| Homework | Instructions | Form definition | Due (yaml) |
|---|---|---|---|
| 1: GPU Media Worker | `cohorts/2026/homework/01-consistent-media-generation-on-serverless-gpus/homework.md` | `homework.yaml` (7 questions) | 2026-12-07T23:59:59Z, passed: late/partial submission |
| 2: Media Agent | `cohorts/2026/homework/02-multi-agent-media-workflows/homework.md` | `homework.yaml` (6 questions) | 2026-12-14T23:59:59Z |

Homework 2's yaml has `initial_state: closed` in the local clone. Check the
[form](https://datatalks.club/courses/production-ai-agents-generative-media/2026/homework/module2) to see whether it is open.

## Module 1 to Homework 1

| Course material | What it gives Homework 1 | Where it is used here |
|---|---|---|
| `01-landscape.md`, `01-consistency.md` | Picking a model, keeping assets consistent (fixed seed, shared product description) | `homework-01/prompts.json`: one product text, seed 7 for every prompt |
| `02-first-generation.md`, `code/models.py`, `code/common.py` | Sana spec and loader, the "easiest path" with the lesson 02 notebook | `hw1_job.py` loads Sana with the worker's `common.load_pipeline` and `SANA.with_overrides` |
| `03-containers.md` | The prebuilt worker image | `docker.io/mnrozhkov/santa-worker:v0.1.0` (lesson 04's pinned tag) |
| `04-serving-vs-batch.md` | Job on a spot GPU, bucket at `/data`, CLI and AWS CLI setup | `run_hw1.py` builds one `ns.Job` (H100, spot, 1 h timeout) |
| `05-measuring-costs.md`, `common.calculate_cost` | F = rate × (startup + load), c = rate × median, F/N + c; startup = Job `created_at` → `started_at` | `iams/costs.py` (copied unchanged), `iams/job_times.py`, `cost_calculator.py` |

The homework accepts any model, GPU and way of running. This project uses a **Job on a spot H100**, as you chose;
the homework names the lesson 02 notebook as the easiest path, not a requirement.

## Module 2 to Homework 2

| Course material | Homework 2 question | Where it is used here |
|---|---|---|
| `01-environment-preparation.md`, `code/gen.py` | Setup (seed 7 in `gen.py`) | `homework-02/gen.py`, copied unchanged |
| `02-agent.md`, `code/agent_utils.py` | `MODEL_NAME`, `NamedCallback`, fallbacks | `homework-02/agent_utils.py`, copied unchanged |
| `03-gpu-tools.md`, `code/03-gpu-tools.ipynb`, `gpu_utils.py`, `job_gen.py` | Q1 (Endpoint agent), Q2 (`MAX_OPTIONS = 4`, `ModelRetry`), Q3 (`seconds`, $2.07/h) | `homework-02/gpu_tools.ipynb`, built from the official notebook |
| `04-judge-loop.md`, `code/04-judge-loop.ipynb`, `assets/judge-fixtures/` | Q4 (short brief), Q5 (15 verdicts), Q6 (`Card(max_batches=1)`) | `homework-02/judge_loop.ipynb`, built from the official notebook |

`homework-02/official/` holds the two official notebooks unchanged. `scripts/build_notebooks.py` makes the homework
notebooks from them and applies only the edits the homework asks for, each matched against an exact anchor.
`tests/test_official_invariants.py` checks the copies byte for byte against the course repository and checks that
every other official cell is unchanged.

## Edits made to the official notebooks, and why

| Notebook | Edit | Required by |
|---|---|---|
| gpu_tools | `IDEA` replaced with Leo's birthday card, verbatim | Homework setup |
| gpu_tools | `job_instructions`: "Write 4 different prompts…" → "Write 6 different prompts…" | Q2 |
| gpu_tools | `NamedCallback(...)` → `RecordingCallback(...)`: same printed `TOOL CALL` lines, also keeps them | Q1, Q2 evidence |
| gpu_tools | `job_runs.append(...)` and a print inside `generate_keyframe_options`, before its `return` | Q3: the homework says to print `seconds`, a local variable of the tool |
| judge_loop | Brief's "Must not show" shortened for Q4, restored for Q5 | Q4, Q5 |
| judge_loop | `image_judge = image_judge_for(token_factory_model(MODEL_NAME))` | Q4, Q5 |
| judge_loop | The Q5 loop, verbatim from the homework | Q5 |
| judge_loop | `card = Card(max_batches=1)` and the run line from the homework | Q6 |
| both | A guard cell (`ALLOW_LIVE = False`), `.env` loading from the project root, evidence cells that save results as ACTUAL | Project safety and evidence |

The judge notebook leaves out its section 2 (comparing judge models), which no question uses.

## Differences between course documents

- `02-multi-agent-media-workflows/README.md` describes the Module 2 homework differently (a judge on 4 self-labelled
  assets, 5 assets with retries). `homework.md` and `homework.yaml` define the graded questions, so they are followed.
- Homework 2 calls "Write 4 different prompts…" "the first line of `job_instructions`". In the notebook it is the
  second line. The sentence is replaced wherever it is.
- `job_instructions` and the media instructions still say "animated Christmas card" for Leo's birthday card. The
  homework says to change only `IDEA`, so they are kept.
- In the official 2.3 notebook, `stop_endpoint` doesn't remove the model from `running_since`, so
  `finally: stop_endpoints()` may call `stop()` again on an Endpoint the agent already stopped. What Nebius answers to
  that could not be checked offline. It is kept as the homework says.
- The nesting of `created_at` / `started_at` in `nebius ai job get --format json` isn't documented in the course.
  `iams/job_times.py` searches the record for them and falls back to `metrics.json`'s `started_at`. If neither is
  there, it stops and reports this; it never invents a startup time.

## What each homework needs to run live

| Part | GPU | Token Factory | Bucket + AWS CLI | Nebius CLI |
|---|---|---|---|---|
| HW1 | yes (1 Job) | no | yes | yes |
| HW2 Q1 | yes (Endpoint) | yes | no | yes (cleanup, `nebius-serverless` profile) |
| HW2 Q2–Q3 | yes (Jobs) | yes | yes | yes |
| HW2 Q4–Q5 | no | yes | no | no |
| HW2 Q6 | no (replay) | yes | no | no |
