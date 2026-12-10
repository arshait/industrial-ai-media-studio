# Offline test report

Run on 2026-12-10, Windows, Python 3.12.10, `scripts\test-offline.ps1` (rebuilds the notebooks, then
`pytest -v`). **84 passed, 0 failed, 0 skipped**, in about 4 s.

No network, no credentials, no cloud resource: the fixtures set `IAMS_ALLOW_LIVE=0` and
`NEBIUS_API_KEY=MOCK-not-a-key`, remove `BUCKET`, and replace `nebius_serverless` with fake `Job`/`Endpoint`
classes. LLMs are scripted PydanticAI `FunctionModel`s named `MOCK-…`. **Every number these tests produce is MOCK.**
The tests check that the code paths behave as intended; they say nothing about the homework answers.

| File | Tests | What it checks |
|---|---|---|
| `test_costs.py` | 12 | `calculate_cost` identical to the course's `common.py` and matching the lesson formula (F, c, F/N + c), median, input validation, breakeven; `hw1_summary`; HW2 Q3 formula at $2.07/h |
| `test_prompts.py` | 10 | 10 prompts, unique ids, distinct, shared product text, no brand/certification words, size multiple of 32, safe file names |
| `test_evidence_and_safety.py` | 9 | Result serialization (status, source, CSV status column, no NaN), MOCK refused in `results/` and named MOCK, missing credentials named but never printed, placeholders count as missing, live guard (flag, env, typed phrase), startup from the Job record or nowhere |
| `test_hw1_runner.py` | 6 | One Job for 10 assets; startup from `created_at`→`started_at`; median and N = 1000 projection; a broken run cancels the Job; a preempted Job records nothing and isn't retried; missing startup isn't invented; offline default creates nothing; `--live` refused without `IAMS_ALLOW_LIVE` |
| `test_hw2_gpu_tools.py` | 11 | Runs the built notebook's own cells with fakes: out-of-range prompt counts (incl. 6) raise `ModelRetry` and start no Job; a valid call is one spot H100 Job with the official settings; the official preemption retry (once) and no retry of a failed Job; the agent recovers from `ModelRetry` and its tool calls are counted; a broken run cancels its Job; Endpoint agent calls recorded and `stop_endpoints()` runs in `finally` when the run breaks |
| `test_hw2_judge.py` | 6 | Judge output parsing (`Review`), the Q4/Q5 cells, the Q6 `Card(max_batches=1)` loop: second batch and video without PASS refused |
| `test_industrial_agent.py` | 8 | Briefs, MOCK simulation (retry then select), batch cap even when the agent keeps asking, gate rules, prompt cap `ModelRetry`, cleanup in `finally` |
| `test_official_invariants.py` | 18 | Course copies byte-identical to the course repo (SHA-256); built notebooks up to date and output-free; every other official cell unchanged; Leo `IDEA` verbatim; spot H100, Sana, 832×480, seed 7, `MAX_OPTIONS = 4`, "Write 6…", `MODEL_NAME` |
| `test_no_secrets.py` | 3 | No key/token patterns in any file git would publish; `.env`, keys, `.venv`, checkpoints, weights git-ignored; `.env.example` placeholders only |
| `test_recording_callback.py` | 1 | `RecordingCallback` prints exactly what the official `NamedCallback` prints, and counts the calls |

The scripted test flows deliberately don't reproduce the homework's expected path (for example, the MOCK agents don't
make the number of calls a real run would), so the tests can't leak or suggest an answer.

## Other offline checks done

- `uv sync --locked`: environment matches `uv.lock`; `pydantic-ai 2.71.0` imports, with `nebius_serverless`,
  `openai`, `PIL`, `dotenv`.
- Jupyter kernel **Python (iams)** registered.
- All five notebooks pass `nbformat.validate`.
- `run_hw1.py` offline prints the exact `nebius ai job create` command and writes only a temp request preview.
- `run_agent.py` MOCK simulation: 2 batches, 6 MOCK images in a temp folder, GPU $0, output labelled MOCK.
- On Windows, `scripts\cleanup.ps1` reports that the Nebius CLI isn't on PATH and stops; `run-hw1.ps1 -Live` without
  a price stops.

## Linux (WSL Ubuntu 24.04), 2026-12-10

The same suite in `.venv-linux` (Python 3.12, same `uv.lock`), with the Nebius CLI 0.12.317 and AWS CLI on PATH:
83 passed and 1 failed on the first run. The failure was the secrets test scanning the new `.venv-linux` packages; it
now scans exactly the files git would publish (`git ls-files --cached --others --exclude-standard`), and passes on
both systems. Windows: 84 passed after the change.
- Official course repository: `git status` clean at `67c1929`.

## Not covered offline

- Anything Nebius actually answers: Job/Endpoint states, the exact JSON of `nebius ai job get`, preemption, quotas.
- Token Factory model availability and real LLM behaviour, so the real tool-call counts and verdicts.
- Sana on the GPU (`hw1_job.py` runs only inside the worker image) and `aws s3 cp` against the bucket.
- What Nebius does when `stop_endpoints()` stops an Endpoint that is already stopped.
