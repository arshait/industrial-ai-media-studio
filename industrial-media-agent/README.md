# Industrial media agent

The Module 2 pattern applied to the Homework 1 idea: an agent writes prompts for a shot of the fictional industrial
Ethernet switch, generates candidates on a GPU, has a separate judge check each against a brief, and selects one
that passed, with a bounded retry and cost tracking. This is also Homework 2's learning-in-public part.

**Status: only the MOCK simulation has run.** Live execution is pending credit activation.

| File | |
|---|---|
| `brief.py` | `ShotBrief`: product (from `homework-01/prompts.json`), scene, must show, must not show |
| `creative_brief.md` | The brief in words |
| `campaign.py` | State and tools: `generate_candidates` (≤ 4 prompts, ≤ 2 batches), `review_image`, `select_asset` + gate |
| `backends.py` | `MockBackend` (grey PNGs marked MOCK, cost 0) and `NebiusJobBackend` (one spot Job per batch, `hw1_job.py`) |
| `agent.py` | The media agent and the judge (PydanticAI), `run_campaign` with `finally: backend.cleanup()` |
| `run_agent.py` | CLI: MOCK simulation by default, `--live` behind every guard |

## Run

```powershell
.venv\Scripts\python.exe industrial-media-agent\run_agent.py --shot 04-control-cabinet    # MOCK, offline
.venv\Scripts\python.exe industrial-media-agent\run_agent.py --live --price-per-hour <USD/h> --shot 01-hero  # PAID
```

The simulation uses scripted MOCK models (names start with `MOCK-`): it shows the tool calls, one rejected batch, the
retry and the gate. Its images and verdicts are not results, and nothing from it is saved to `results/`.

Live: media agent on Token Factory (`MODEL_NAME` with the course fallbacks), the judge pinned to `MODEL_NAME`, each
batch one Job on a spot H100. The run summary has the GPU USD (Job seconds × your price) and the judge tokens.

Shots: `01-hero`, `04-control-cabinet`, `10-trade-exhibition`.
