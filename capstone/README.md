# Capstone: Standard track

Industrial AI Media Studio, Standard track for [Capstone Project (Attempt 0)](https://datatalks.club/courses/production-ai-agents-generative-media/2026/project/capstone0).

A marketing operator at a fictional industrial-automation vendor starts from a campaign record and needs two assets: a product still of the fictional NX-1 Ethernet switch, and a short spoken teaser. The operator uses those files in a catalogue page, a booth screen or a social post. The switch is fictional. The media shows no real brand, certification or verified specification.

**Status: the live run `cap-20261226-071128` finished 100 image and audio pairs on Nebius Serverless AI. The engineering run is a GO. The images are not ready for a campaign: all 20 images checked by a person need a retry.** Reviewer evidence is in [`evidence/`](evidence/). MOCK simulation output is not submission evidence.

This project covers image and audio. It does not include video.

## What one run produces

Each input record has a unique id, product id, product name, scene, brief, image prompt and narration. `photo_url` is empty because this campaign specifies the product in text rather than from a photograph.

| Records in | Media out |
| --- | --- |
| `data/records.csv` (100 rows) | `image.png` from Z-Image-Turbo and `audio.wav` from Kokoro, stored in object storage |
| `data/sample.csv` (3 rows) | The same path, small enough for a reviewer to run |

Each model runs in its own Nebius Serverless GPU Job:

| Step | Model | Container | Settings used |
| --- | --- | --- | --- |
| Image, `zimage_worker.py` | `Tongyi-MAI/Z-Image-Turbo` | `vllm/vllm-omni:v0.24.0` | 1024×1024, 9 steps, guidance 0.0, seed 21 plus the record number |
| Audio, `audio_worker.py` | `hexgrad/Kokoro-82M`, voice `af_bella` | `docker.io/mnrozhkov/santa-worker:v0.1.0` | one clip per record, 24 kHz WAV |

The image Job writes `image.png` and `image.json`. The audio Job then writes `audio.wav` and `done.json` for the same record.

## Agent and orchestration

`studio_agent.py` is a PydanticAI agent with four tools:

1. `missing_records`: downloads new files, then returns the ids that still need a finished image and audio pair, and any active Job ID
2. `submit_media_job`: starts one asynchronous GPU Job and returns its Job ID
3. `check_media_job`: reads the current status of a Job by its ID
4. `resume_missing_job`: starts a new Job only for unfinished records

**What ran where:** fixed batch code, not the agent, drove the published 100-record paid run. That code is `live_generate` in `run.py`. No LLM chose a tool in that run.

The agent has two ways to run:

- **Offline simulation**, `--simulate`: a scripted model and a MOCK backend.
- **Live**, `--live --stage agent`: a Token Factory model calls the same four tools, and they start real Nebius Jobs. This path was added after the published 100-record run. It has made one paid run, of 3 records; see [Live agent run](#live-agent-run-3-records). The offline tests use the real tools, the real `LiveBackend` and the real command line, with a fake cloud and a scripted model.

In a live agent run the model chooses which tool to call. The code decides what a call may do:

- It starts the image Job first, and the audio Job once those images exist.
- It sends only unfinished records to a Job, and refuses a second Job while one is active.
- Before each submit it adds the GPU cost so far to the cost of a full 20-minute Job. If the sum is over the budget, the run stops. The default budget is $2.00, or $1.00 with `--sample`, and it covers every process that continues the same run.
- It limits a run to 6 Jobs. Each process may make 60 status checks, 80 model requests, 80 tool calls and use 400,000 tokens.
- On an error, a limit, Ctrl+C or a closed terminal it cancels the Jobs that are still running.
- The agent cannot end the run as complete while records are missing. The command also checks this itself, and compares the fingerprints of finished files.

These limits are in `settings.json` under `agent_run`. The model is `zai-org/GLM-5.3-Flash`, with `nvidia/Nemotron-3.5-Super-VL` as the fallback. The budget covers GPU time only; model tokens are limited by count.

A record is finished only when `image.png`, `audio.wav` and `done.json` are all present.

## Live run

| Item | Value |
| --- | --- |
| Run id | `cap-20261226-071128` (26 Dec 2026) |
| Image Job | `aijob-e00ffptc97wwwh5tap`, cancelled on purpose after `r001`–`r008` |
| Audio Job | `aijob-e00bwg4vpenn26ynsz`, `r001`–`r008` |
| Image resume Job | `aijob-e00b28ymbdshsashgh`, completed `r009`–`r100` |
| Audio resume Job | `aijob-e00q8me7t2p7wqdd8r`, completed `r009`–`r100` |
| GPU | H100, spot, $1.211 per hour at run time |
| Finished pairs | 100 / 100 |
| Asset time | median 2.033 s, p95 2.062 s, maximum 4.476 s |

Success rate counts finished image and audio pairs. It does not mean a person accepted the media.

Object storage holds the full batch at `s3://<bucket>/capstone/cap-20261226-071128/assets/`. The bucket is private. Reviewers can open three of the pairs in `evidence/samples/`.

### Interrupt and resume

The runner cancelled the first image Job after 8 images, gave those 8 records their audio, and saved a SHA-256 fingerprint of every finished file. It then started new Jobs for the other 92 records only. The 8 finished records kept the same fingerprints, so `evidence/state.json` records `regenerated: []`.

There is a gap of about 48 minutes between the end of the image resume Job (13:06 IST) and the start of the audio resume Job (13:54 IST). The laptop that ran the batch command was asleep from 13:02 to 13:54, according to its Windows event log. The image Job kept running in the cloud. When the laptop woke, the same process downloaded the images and started the audio Job. Its terminal log shows one process from start to end, with no restart and no manual step. This was not the planned interrupt described above.

### Cost report

| Item | Value |
| --- | --- |
| GPU Job time | 1,683.676 s across the four Jobs, from Job creation to finish |
| GPU cost | $0.5664 |
| GPU cost per finished pair | $0.0057 |
| Judge cost | $0.1144 |
| Total cost | $0.6808 |
| Judge-accepted pairs | 6 (`r004`, `r034`, `r044`, `r082`, `r088`, `r094`) |
| Cost per judge-accepted pair | $0.1135 |

GPU cost is Job seconds times the hourly spot price: 1,683.676 × 1.211 / 3600. It is calculated from Job times, not read from an invoice. Most of it is Job startup and model load: generating all 100 pairs took about 2 seconds each. `evidence/summary.pre-judge.json` holds the price, the seconds and the cost.

Judge cost is 149,190 input and 77,405 output tokens at $0.30 and $0.90 per million, the Token Factory prices read on 23 Dec 2026.

"Judge-accepted" means the image judge and the audio check both said `PASS`. No person has accepted these six pairs, and the owner labelled the image of one of them, `r004`, `RETRY`.

## Live agent run, 3 records

On 29 Dec 2026 the agent itself drove a separate live run, `agent-20261229-123240`, with the 3 sample records. The model chose every tool call. The run finished on the first attempt, in about 12 minutes, with no retry and no change by hand while it ran.

| Item | Value |
| --- | --- |
| Model that answered | `zai-org/GLM-5.3-Flash`, all 22 replies; the fallback model was not used |
| Tool calls | 21: `missing_records` 3, `submit_media_job` 2, `check_media_job` 16 |
| Image Job | `aijob-e00e4gyrd8aht1m35k`, completed, 392.034 s |
| Audio Job | `aijob-e00g75arbkgytm2znz`, completed, 229.833 s |
| Finished pairs | 3 / 3; all 3 clips pass the audio format check |
| GPU cost | $0.3693, H100 spot at $2.138 per hour, with a GPU budget of $1.25 |
| Model tokens | 40,942 input and 1,828 output, about $0.0071 |
| Total cost | about $0.3764 |

This shows that the agent can find missing records, start the image Job and then the audio Job, get each Job ID back without waiting for the Job, and check until both end. The images were not written again after the image Job.

What it does not show:

- **Resume by the agent:** no Job stopped early, so the agent did not need to resume. That path is tested offline only. The live interrupt and resume above was done by the batch code.
- **A larger batch:** the agent has not driven 100 records.
- **Image quality:** no person has labelled these 3 images, and the image judge did not run. They are not part of the golden set or the regression gate.

The assistant that started the command entered the typed confirmation through a script, after the project owner approved the cost. A small script outside this repository saved the agent's messages; `run.py` itself was unchanged. The evidence is in [`evidence/agent-live-sample/`](evidence/agent-live-sample/).

## Evaluation

The golden set is the first 20 records. `data/golden-labels.csv` holds one label per still and per clip, with the reason for each image label:

- Images: 20 `RETRY`
- Audio: 20 `PASS`

How the image labels were made:

1. The project owner's first pass gave 16 `PASS` and 4 `RETRY`.
2. An AI-assisted check then compared each image with its brief, without seeing the judge's verdicts. It found wrong port or SFP slot counts, or missing features.
3. The owner confirmed all 20 images as `RETRY`.

The audio labels are the owner's own listening verdicts.

The image judge is `nvidia/Nemotron-3.5-Super-VL` on Token Factory. The audio check in `media.py` tests that the WAV is readable and lasts 1 to 20 seconds. It does not listen to the speech; the human label does that.

Over the full batch the judge gave 6 `PASS` and 94 `RETRY`. The audio check passed all 100 clips.

| Golden-set check | Agreement with the human labels | Majority baseline |
| --- | --- | --- |
| Image judge | 19 / 20 = 0.95 | 1.0, by always answering `RETRY` |
| Audio format check | 20 / 20 = 1.0 | 1.0, by always answering `PASS` |

The image judge disagreed on `r004`: it said `PASS`, the human label is `RETRY`.

Read the 0.95 with care. Every golden image is `RETRY`, so a judge that rejects everything would score 1.0. The golden set has no good image in it, so it cannot show that the judge recognises one. In the same way, the audio score shows only that the format check and the listener both passed every clip.

### Regression gate

`regression.py` checks three layers:

- system: 100 finished records and the SLO
- agent: saved Job IDs, the interrupt and no regenerated records
- media: a verdict for all 100 records, and golden-set agreement no lower than `evidence/baseline.json`

The baseline comes from the previous run: image agreement 0.95, audio 0.0. That run used a different image model and other labels. Agreement measures how well the checks match a person, not how good the media is.

**The gate passed** with no failures; the result is in `evidence/gate.json`. Image agreement is 0.95 against a baseline of 0.95, so one more disagreement would have failed it. Audio agreement is 1.0 against 0.0.

### Go / no-go

- Engineering run: **GO**. All 100 records finished, the SLO was met, and the resume did not redo finished work.
- Campaign media: **NO-GO**. The spoken clips passed. The images did not: most golden images show the wrong number of RJ45 ports or SFP slots, and some miss other features from the brief. An operator should not publish them as they are.

## SLO

Both thresholds are in `settings.json` and are the same as in the previous run:

| Target | Result | Met |
| --- | --- | --- |
| At least 0.95 of records finish as an image and audio pair | 1.0 | yes |
| p95 of image seconds plus audio seconds at most 8.0 | 2.062 | yes |

Asset time leaves out Job startup and model load. The image resume Job took 169.8 s to load its model.

## Traces and dashboard

`evidence/traces.jsonl` has one line per record with its Job IDs, image and audio seconds, both verdicts, and how its time and cost are worked out. Records `r009`–`r100` also list the cancelled first Job, because it was asked for all 100. `evidence/dashboard.html` shows the run metrics. The container logs of the Jobs were not saved in this repository.

## What the previous run showed

The first full run, `cap-20261223-120711`, used Sana for images. Its evidence is kept in [`evidence/previous-cap-20261223-120711/`](evidence/previous-cap-20261223-120711/). A person labelled all 20 golden images and all 20 golden clips `RETRY`:

- The images missed the product brief.
- The narration repeated: 100 records shared 10 scene sentences.

For this run, Z-Image-Turbo replaced Sana, the image prompts became shorter, and every record got its own narration that starts with its record number.

## What is pinned and what is not

Pinned: the input CSV files, the seeds, the image settings in the worker, and the local Python packages in `uv.lock`.

Not truly pinned:

- **Z-Image-Turbo:** the worker loads the model by name, without a revision. `image_revision` in `settings.json` is a label, not a commit.
- **Kokoro:** the voice is loaded by name through a helper inside the container, without a revision.
- **Both containers:** they are referenced by tag, not by digest.
- **`num_inference_steps`** in `settings.json` says 20, but the image worker uses 9.

On 29 Dec 2026 the public registries showed the versions below. Each was last changed before the run, so they are very likely what the run used. The Jobs did not record or enforce them.

| Item | Version | Last changed |
| --- | --- | --- |
| `Tongyi-MAI/Z-Image-Turbo` | commit `f332072aa78be7aecdf3ee76d5c247082da564a6` | 30 Jan 2026 |
| `hexgrad/Kokoro-82M` | commit `f3ff3571791e39611d31c381e3a41a3af07b4987` | 10 Apr 2025 |
| `vllm/vllm-omni:v0.24.0` | `sha256:566d89d7eaba08dd313dab2464e67fe984825d281c77437582e3008a917bbf7c` | 7 Jul 2026 |
| `mnrozhkov/santa-worker:v0.1.0` | `sha256:64aae5c286fa3e1d7f018591050db17087ce080595d160759f792492375d6bc0` | 16 Nov 2026 |

## Configure the model API and object storage

Copy `.env.example` to `.env`. Do not commit `.env`.

| Setting | Purpose |
| --- | --- |
| `NEBIUS_API_KEY` | Token Factory key for the OpenAI-compatible API at `https://api.tokenfactory.nebius.com/v1/` |
| `BUCKET` | Object Storage bucket name, no `s3://` prefix |
| `S3_ENDPOINT_URL` | S3-compatible endpoint, default `https://storage.eu-north1.nebius.cloud` |
| `IAMS_ALLOW_LIVE` | Must be `1` for a paid run |

The Nebius CLI profile stays in the user Nebius config. Object Storage keys stay in the AWS CLI profile. Neither belongs in the repository.

Jobs mount the bucket at `/data` and write `s3://<bucket>/capstone/<run-id>/`. The 100-row CSV is uploaded to that prefix because a Job inject-file cannot exceed 64 KiB.

## Run

Set up once, from the repository root:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\setup.ps1
```

Offline, no cloud charge:

```powershell
.venv\Scripts\python.exe capstone\run.py              # check the inputs and print the Job it would create
.venv\Scripts\python.exe capstone\run.py --sample     # the same for the 3-record sample
.venv\Scripts\python.exe capstone\run.py --simulate   # MOCK agent run with an interrupt and resume
```

Live, paid. Generate needs the `nebius` and `aws` CLIs, so run it from WSL or Linux, with a Linux virtual environment and a spot price read at run time. Add `--sample` for 3 records.

```bash
export IAMS_ALLOW_LIVE=1
.venv-linux/bin/python capstone/run.py --live --stage generate --price-per-hour <USD/h>
.venv-linux/bin/python capstone/run.py --live --stage judge --run-id <run-id>
```

To let the agent drive the Jobs instead, use the agent stage. Continue an unfinished run with its ID:

```bash
.venv-linux/bin/python capstone/run.py --live --stage agent --sample --price-per-hour <USD/h>
.venv-linux/bin/python capstone/run.py --live --stage agent --run-id agent-<date>-<time> --price-per-hour <USD/h>
```

Agent runs get their own `agent-...` ID and folders, and the command refuses any other run ID, so it cannot change the published run. `--budget-usd` sets a different GPU budget, up to $2.00.

If the process is killed outright, or the computer sleeps or loses its connection, it cannot cancel a running Job. The 20-minute Job timeout is then the limit. A killed process also leaves `runs/<run-id>/agent.lock`; delete that file before you continue the run.

The judge stage reads a full 100-record run. Each paid command asks for a typed confirmation. The generate stage stops at an estimated $2.00 of GPU cost, and the judge stage at $0.50.

Compare with the human labels and run the gate, offline:

```powershell
.venv\Scripts\python.exe capstone\run.py --eval --reviews capstone\evidence\reviews.json
.venv\Scripts\python.exe capstone\run.py --gate --summary capstone\evidence\summary.json --state capstone\evidence\state.json --reviews capstone\evidence\reviews.json
```

## Files

- `run.py`: offline checks, simulation, live stages, evaluation and gate
- `studio_agent.py`, `state.py`, `backend.py`: agent, saved state, MOCK and Nebius backends
- `live_steps.py`: live steps shared by the batch command and the agent, and the agent's budget and poll limits
- `zimage_worker.py`, `audio_worker.py`: the two GPU workers of this run
- `worker.py`: the Sana and Kokoro worker of the previous run, kept for reference
- `zimage_sample.py`: 3-image Z-Image trial
- `judge.py`, `evaluate.py`, `regression.py`: image judge, label comparison, gate
- `metrics.py`, `report.py`, `media.py`: metrics and SLO, traces and dashboard, file checks
- [`data/`](data/): inputs and human labels
- [`evidence/`](evidence/): what the live run produced

Licence: MIT, see the repository [`LICENSE`](../LICENSE) file.
