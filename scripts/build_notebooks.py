"""Build the homework notebooks.

homework-02: starts from the official course notebooks in homework-02/official/ (copied unchanged)
and applies only the edits Homework 2 asks for, plus evidence cells and a live-run guard. Every
edit is matched against an exact anchor in the official code, so a changed course notebook
fails the build instead of producing a silently different homework.

homework-01: writes generate_assets.ipynb, a thin notebook over run_hw1.py.

    python scripts/build_notebooks.py
"""

from __future__ import annotations

from pathlib import Path

import nbformat
from nbformat.v4 import new_code_cell, new_markdown_cell, new_notebook

ROOT = Path(__file__).resolve().parents[1]
HW1 = ROOT / "homework-01"
HW2 = ROOT / "homework-02"
OFFICIAL = HW2 / "official"

LEO_IDEA = '''IDEA = (
    "Leo's birthday card. Leo, 9, wished for a red bicycle. Show the bicycle with a big bow "
    "on its handlebars, on a green lawn on a sunny morning, with balloons tied to a fence "
    "behind it, in a whimsical children's-book style. "
    "No people, no faces, no text, no logos."
)'''
FULL_MUST_NOT = "Must not show: people or faces, readable text or letters, logos or brand names"
SHORT_MUST_NOT = "Must not show: people or faces"


def read(name: str):
    return nbformat.read(OFFICIAL / name, as_version=4)


def one(nb, text: str, kind: str = "code"):
    """The one cell of this kind whose source contains text."""
    found = [c for c in nb.cells if c.cell_type == kind and text in c.source]
    assert len(found) == 1, f"expected one {kind} cell with {text!r}, found {len(found)}"
    return found[0]


def replace(source: str, old: str, new: str) -> str:
    assert source.count(old) == 1, f"anchor not found exactly once: {old!r}"
    return source.replace(old, new)


def code(source: str):
    return new_code_cell(source.strip("\n"))


def md(source: str):
    return new_markdown_cell(source.strip("\n"))


def copy_cell(cell):
    """An official cell, source byte-for-byte."""
    return new_code_cell(cell.source) if cell.cell_type == "code" else new_markdown_cell(cell.source)


ENV_AND_GUARD = '''
# Homework addition: also read the project's root .env (without overriding homework-02/.env),
# then stop here unless this run is meant to be live.
dotenv.load_dotenv(CODE.parent / ".env")

from hw2_evidence import RecordingCallback, require_live_notebook, save_actual

ALLOW_LIVE = False  # set True only when you mean to pay for {what}
require_live_notebook(ALLOW_LIVE, "{label}", needs={needs})
'''


# --- homework-02/gpu_tools.ipynb: Q1-Q3 ------------------------------------------------------


def build_gpu_tools() -> None:
    nb = read("03-gpu-tools.ipynb")
    cells = []
    header = md('''
# Homework 2, Q1–Q3: the 2.3 notebook with Leo's card

**Status: prepared, not run yet.** This is the official [`03-gpu-tools.ipynb`](official/03-gpu-tools.ipynb)
with only the changes Homework 2 asks for. Everything else, including the spot H100, Sana,
the 832×480 keyframe size, `MAX_OPTIONS = 4`, the seed in `gen.py` and `finally: stop_endpoints()`, is the course code.

Changes from the official notebook (built by `scripts/build_notebooks.py`):

1. A guard after Setup: nothing below it runs unless `ALLOW_LIVE = True` and `IAMS_ALLOW_LIVE=1`.
2. `IDEA` is Leo's birthday card (homework setup).
3. The runs use `RecordingCallback`: the official `NamedCallback`, printing the same `TOOL CALL` lines, that also keeps them.
4. Section 2: the first line of `job_instructions` asks for **6** prompts (Q2).
5. `generate_keyframe_options` records `seconds` and `len(paths)` in `job_runs` and prints them (Q3). Its checks are unchanged.
6. Evidence cells after each run save what happened to `results/` as `ACTUAL`.

> 💸 **Cost.** Section 1 starts a Sana Endpoint on a spot H100; section 2 starts a Job on a spot H100; the agents call Token Factory. Run **Clean up** at the end, even after a failed run.
''')
    for cell in nb.cells:
        src = cell.source
        if cell.cell_type == "markdown" and src.startswith("# 2.3 Starting and Stopping GPUs"):
            cells += [header, copy_cell(cell)]
            continue
        if cell.cell_type == "code" and 'dotenv.load_dotenv(CODE / ".env", override=True)' in src:
            cells += [copy_cell(cell), code(ENV_AND_GUARD.format(
                what="GPU Endpoints, GPU Jobs and Token Factory calls",
                label="Homework 2 Q1-Q3", needs='["NEBIUS_API_KEY", "BUCKET"]'))]
            continue
        if cell.cell_type == "code" and src.lstrip().startswith("IDEA = ("):
            end = src.index(")\n") + 1
            cells.append(code(replace(src, src[:end], LEO_IDEA)))
            continue
        if cell.cell_type == "code" and "event_stream_handler=NamedCallback(media_agent)" in src:
            new = replace(src, "try:\n    result = await media_agent.run(IDEA, event_stream_handler=NamedCallback(media_agent))",
                          "q1_callback = RecordingCallback(media_agent)  # prints the same TOOL CALL lines as NamedCallback\n"
                          "try:\n    result = await media_agent.run(IDEA, event_stream_handler=q1_callback)")
            assert "finally:\n    stop_endpoints()" in new
            cells += [md("### Q1. Run the Endpoint agent with Leo's idea"), code(new), code('''
# Q1 evidence: the TOOL CALL lines printed above, as the callback kept them
print(f"Q1: the agent made {q1_callback.count} tool calls: {q1_callback.names()}")
try:
    endpoints_left = [list(e) for e in agent_endpoints()]
except RuntimeError as e:
    endpoints_left = f"couldn't list: {e}"
save_actual("q1", {
    "idea": IDEA,
    "tool_call_count": q1_callback.count,
    "tool_calls": q1_callback.calls,
    "images": [list(i) for i in images],
    "agent_output": str(result.output),
    "agent_endpoints_after_stop": endpoints_left,
})''')]
            continue
        if cell.cell_type == "code" and "options = []  # (path, prompt)" in src:
            cells.append(code(src + "\njob_runs = []  # homework: seconds and len(paths) of every Job that made images (Q3)"))
            continue
        if cell.cell_type == "code" and "def generate_keyframe_options(prompts: list[str])" in src:
            assert "if not 1 <= len(prompts) <= MAX_OPTIONS:\n        raise ModelRetry" in src
            assert "MAX_OPTIONS = 4" in src
            new = replace(src, "    paths = [str(local / f) for f in files]\n",
                          "    paths = [str(local / f) for f in files]\n"
                          "    job_runs.append({\"job\": name, \"job_ids\": [j.id for j in jobs if j.name.startswith(name)],\n"
                          "                     \"seconds\": seconds, \"n_images\": len(paths), \"metrics\": metrics})\n"
                          "    print(f\"Job {name}: {seconds:.1f} s for {len(paths)} images\")  # homework Q3\n")
            cells.append(code(new))
            continue
        if cell.cell_type == "code" and src.startswith('job_instructions = """'):
            new = replace(src, "Write 4 different prompts for the idea and generate them with one call to\ngenerate_keyframe_options.",
                          "Write 6 different prompts for the idea and generate them with one call to\ngenerate_keyframe_options.")
            cells += [md("### Q2. Ask the Job agent for 6 prompts\n\nThe homework changes the first line of the task to 6 prompts. The tool still takes at most `MAX_OPTIONS = 4` and refuses more with a `ModelRetry`, before any Job is created."), code(new)]
            continue
        if cell.cell_type == "code" and "event_stream_handler=NamedCallback(job_agent)" in src:
            new = replace(src, "    result = await job_agent.run(IDEA, event_stream_handler=NamedCallback(job_agent))",
                          "    result = await job_agent.run(IDEA, event_stream_handler=q2_callback)")
            new = replace(new, "start = time.monotonic()\n",
                          "q2_callback = RecordingCallback(job_agent)  # prints the same TOOL CALL lines as NamedCallback\n"
                          "start = time.monotonic()\n")
            assert "finally:\n    for job in jobs:\n        cancel_job(job)" in new
            cells += [code(new), code('''
# Q2 evidence: every tool call with how many prompts it sent, the Jobs, and len(options)
prompts_per_call = [len(c["args"].get("prompts", [])) if isinstance(c["args"], dict) else None
                    for c in q2_callback.calls]
print(f"tool calls: {q2_callback.count}, prompts per call: {prompts_per_call}")
print(f"Jobs created: {len(jobs)}: {[(j.id, j.status) for j in jobs]}")
print(f"Q2: len(options) = {len(options)}")
save_actual("q2", {
    "job_instructions": job_instructions,
    "max_options": MAX_OPTIONS,
    "tool_calls": q2_callback.calls,
    "prompts_per_call": prompts_per_call,
    "jobs": [{"id": j.id, "name": j.name, "status": j.status} for j in jobs],
    "len_options": len(options),
    "options": [list(o) for o in options],
    "agent_output": [str(p) for p in result.output],
})'''), md("### Q3. Cost per image of the Q2 Job\n\n`seconds` is what `generate_keyframe_options` measured, from creating the Job to its end, both Jobs if it was preempted once. The rate is the homework's H100 spot price from 1.5."), code('''
q3 = []
for run in job_runs:
    seconds, paths_n = run["seconds"], run["n_images"]
    job_cost = seconds / 3600 * 2.07
    cost_per_image = job_cost / paths_n  # paths_n is len(paths) of that call
    print(f"{run['job']}: seconds = {seconds:.1f}, job_cost = ${job_cost:.4f}, "
          f"cost_per_image = ${cost_per_image:.4f} ({paths_n} images)")
    q3.append({"job": run["job"], "seconds": seconds, "len_paths": paths_n,
               "rate_usd_per_hour": 2.07, "job_cost_usd": job_cost, "cost_per_image_usd": cost_per_image,
               "worker_metrics": run["metrics"]})
save_actual("q3", {"jobs": q3})''')]
            continue
        if cell.cell_type == "code" and "delete_unfinished_jobs([job.id for job in jobs])" in src:
            cells += [copy_cell(cell), code('''
# Cleanup evidence: what is left after the Clean up cell
left = agent_endpoints()
print("agent-... Endpoints left:", left or "none")
job_states = []
for j in jobs:
    j.get(quiet=True)  # the Job's state now
    job_states.append({"id": j.id, "status": j.status})
print("Jobs of this run:", job_states)
save_actual("cleanup-gpu-tools", {"agent_endpoints_left": [list(e) for e in left], "jobs": job_states})
print("Now check in a terminal: nebius ai endpoint list; nebius ai job list")''')]
            continue
        cells.append(copy_cell(cell))
    return new_notebook(cells=cells, metadata=nb.metadata)


# --- homework-02/judge_loop.ipynb: Q4-Q6 -----------------------------------------------------


def build_judge_loop() -> None:
    nb = read("04-judge-loop.ipynb")
    setup = one(nb, "FIXTURES = next(")
    model = one(nb, "model = lesson_model()")
    review = one(nb, "class Review(BaseModel):")
    judge_fn = one(nb, "async def judge(agent: Agent, image: Path")
    cases = one(nb, "CASES = {")
    gallery = one(nb, "show_gallery([(FIXTURES / name")
    brief = one(nb, 'brief = """')
    image_judge = one(nb, 'IMAGE_JUDGE = f"""')
    card = one(nb, "class Card:")
    replay = one(nb, "def generate_keyframe_options(ctx: RunContext[Card]")
    review_tool = one(nb, "async def review_image(ctx: RunContext[Card]")
    gate = one(nb, "def gate(card: Card, keyframe: str)")
    gate_test = one(nb, "test = Card()")
    video = one(nb, "def generate_video(ctx: RunContext[Card]")
    agent = one(nb, 'media_instructions = """')
    show_reviews = one(nb, "def show_reviews(card: Card)")
    clip = one(nb, "from IPython.display import Video")

    assert FULL_MUST_NOT in brief.source
    short_brief = replace(brief.source, FULL_MUST_NOT, SHORT_MUST_NOT)
    set_judge = "image_judge = image_judge_for(token_factory_model(MODEL_NAME))\nprint(\"Judge model:\", MODEL_NAME)"

    cells = [
        md('''
# Homework 2, Q4–Q6: the 2.4 judge and the review-and-retry loop

**Status: prepared, not run yet.** Cells are the official [`04-judge-loop.ipynb`](official/04-judge-loop.ipynb),
in the order the homework uses them. No GPU: the generation tools replay the official fixtures.
The judge and the media agent make real Token Factory calls (about 3 + 15 + ~6 calls).

Changes from the official notebook (built by `scripts/build_notebooks.py`):

1. A guard after Setup: nothing below it runs unless `ALLOW_LIVE = True` and `IAMS_ALLOW_LIVE=1`.
2. The model comparison of section 2 is left out (the homework pins the judge to `MODEL_NAME`); it is in the official notebook.
3. Q4: the brief's "Must not show" line is shortened to `people or faces`; the judge is `MODEL_NAME`.
4. Q5: the full brief is back; the judge runs 5 times on each of the 3 `CASES`.
5. Q6: `Card(max_batches=1)`; the run uses `RecordingCallback` (the official `NamedCallback` that also keeps the calls).
6. Evidence cells save every verdict to `results/` as `ACTUAL`.
'''),
        copy_cell(setup),
        code(ENV_AND_GUARD.format(what="Token Factory calls (judge and agent)",
                                  label="Homework 2 Q4-Q6", needs='["NEBIUS_API_KEY"]')),
        copy_cell(model),
        md("## The judge's parts (official section 1)"),
        copy_cell(review),
        copy_cell(judge_fn),
        copy_cell(cases),
        copy_cell(gallery),
        md(f"## Q4. Judging with a shorter brief\n\nThe \"Must not show\" line is `{SHORT_MUST_NOT}`. Then the cells from the brief down to the judge run again, and the judge is pinned to `MODEL_NAME`."),
        code(short_brief),
        copy_cell(image_judge),
        code(set_judge),
        code('''
q4 = {}
for name in CASES:
    result = await judge(image_judge, FIXTURES / name)
    q4[name] = result.output
    print(f"{name}: {result.output.verdict}  problems={result.output.problems}  fix={result.output.fix!r}")

q4_pass = sum(r.verdict == "PASS" for r in q4.values())
print(f"Q4: {q4_pass} of {len(CASES)} images got PASS")
save_actual("q4", {"brief": brief, "judge_model": MODEL_NAME, "pass_count": q4_pass,
                   "reviews": {name: r.model_dump() for name, r in q4.items()}})'''),
        md("## Q5. Judge consistency\n\nThe full \"Must not show\" line is back. The cells from the brief down to the judge run again, the judge is `MODEL_NAME`, and it runs 5 times on each of the 3 images: 15 calls."),
        copy_cell(brief),
        copy_cell(image_judge),
        code(set_judge),
        code('''
assert "logos or brand names" in brief, "Q5 uses the full brief"
matches = 0
q5_verdicts = []
for name, expected in CASES.items():
    for _ in range(5):
        result = await judge(image_judge, FIXTURES / name)
        matches += result.output.verdict == expected
        q5_verdicts.append({"case": name, "expected": expected, **result.output.model_dump(),
                            "match": result.output.verdict == expected})
        print(f"{name}: {result.output.verdict} (reference {expected})")

print(f"Q5: {matches} of {len(q5_verdicts)} verdicts match the reference")
save_actual("q5", {"brief": brief, "judge_model": MODEL_NAME, "matches": int(matches),
                   "calls": len(q5_verdicts), "verdicts": q5_verdicts})'''),
        md("## Q6. Reviews with one batch (official sections 3 and 4)\n\nThe `Card`, the replayed tools, the gate and its offline test, as in the official notebook. The judge is still `MODEL_NAME` with the full brief from Q5."),
        copy_cell(card),
        copy_cell(replay),
        copy_cell(review_tool),
        copy_cell(gate),
        copy_cell(gate_test),
        copy_cell(video),
        copy_cell(agent),
        code('''
assert "logos or brand names" in brief, "Q6 runs with the full brief"
card = Card(max_batches=1)
q6_callback = RecordingCallback(media_agent)  # prints the same TOOL CALL lines as NamedCallback
result = await media_agent.run(brief, deps=card, event_stream_handler=q6_callback)
print(result.output)'''),
        code('''
print(f"Q6: len(card.reviews) = {len(card.reviews)}")
print(f"card.clips = {card.clips}")
save_actual("q6", {
    "max_batches": card.max_batches,
    "review_count": len(card.reviews),
    "reviews": {name: r.model_dump() for name, r in card.reviews.items()},
    "clips": card.clips,
    "batches": [{"prompts": list(k), "images": v} for k, v in card.batches.items()],
    "tool_calls": q6_callback.calls,
    "agent_output": str(result.output),
})'''),
        copy_cell(show_reviews),
        copy_cell(clip),
        md("No GPU ran in this notebook: the generation tools replay recorded fixtures. Nothing to clean up on Nebius."),
    ]
    return new_notebook(cells=cells, metadata=nb.metadata)


# --- homework-01/generate_assets.ipynb --------------------------------------------------------


def build_hw1() -> None:
    cells = [
        md('''
# Homework 1: GPU Media Worker — industrial Ethernet switch marketing images

**Status: prepared, not run yet.** Ten Sana images of one fictional industrial Ethernet switch, in one
Nebius Serverless Job on a spot H100: one startup, one model load, ten generations. The costs follow
Module 1, lesson 05: `F = rate × (startup + load)`, `c = rate × median generation`, cost per asset `F/N + c`.

The switch is fictional: no real product, brand, certification or verified specification.

> 💸 **Cost.** The live cell creates a GPU Job. It stops by itself; `finally` cancels it if the run breaks. Check `nebius ai job list` afterwards.
'''),
        code('''
import json
import os
import sys
from pathlib import Path

import dotenv

HERE = Path.cwd() if (Path.cwd() / "run_hw1.py").is_file() else Path.cwd() / "homework-01"
assert (HERE / "run_hw1.py").is_file(), "Open this notebook from homework-01/"
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE.parent))
dotenv.load_dotenv(HERE.parent / ".env")

import hw1_prompts
import nebius_serverless as ns
import run_hw1
from iams.safety import check_tools, require_live'''),
        md("## 1. The prompts\n\nOne product description, shared by all ten prompts; only the scene and style change. Same seed for every image."),
        code('''
config = hw1_prompts.load()
prompts = hw1_prompts.validate(config)
print(f"{len(prompts)} prompts, {config['width']}x{config['height']}, seed {config['seed']}")
for p in prompts:
    print(f"{p['id']:<28} {p['style']}")'''),
        md("## 2. Offline preview\n\nThe exact `nebius ai job create` command the live run sends. Nothing is created."),
        code('''
from datetime import datetime

RUN_NAME = f"hw1-{datetime.now():%Y%m%d-%H%M%S}"
preview = Path(os.getenv("TEMP", "/tmp")) / f"{RUN_NAME}-request.json"
preview.write_text(json.dumps(run_hw1.build_request(config, prompts, RUN_NAME), indent=2))
print(run_hw1.build_job(ns, RUN_NAME, preview, os.getenv("BUCKET") or "<your-bucket>", "h100", "spot").to_cli())
print("Tools on PATH:", check_tools(["nebius", "aws"]))'''),
        md('''
## 3. Live run (costs money)

Before you run it:

1. `IAMS_ALLOW_LIVE=1` and `BUCKET` in `.env`; the `nebius` CLI signed in; the AWS CLI configured for the bucket.
2. Read today's spot price for an H100 (`curl -s https://api.nebius.cloud/billing/v1alpha1/spot-price`) and put it in `PRICE_PER_HOUR`.
3. Set `ALLOW_LIVE = True`.
'''),
        code('''
ALLOW_LIVE = False      # True only when you mean to create the GPU Job
PRICE_PER_HOUR = None   # USD per hour your run pays: the H100 spot price at run time
GPU, PRICING = "h100", "spot"

require_live(ALLOW_LIVE, "Homework 1 GPU Job", interactive=False)
assert PRICE_PER_HOUR, "Set PRICE_PER_HOUR to the price your run pays"
out_dir = HERE / "outputs" / RUN_NAME
result = run_hw1.run_live(config, prompts, ns=ns, bucket=os.environ["BUCKET"], price_per_hour=PRICE_PER_HOUR,
                          gpu=GPU, pricing=PRICING, run_name=RUN_NAME, out_dir=out_dir,
                          results_dir=HERE / "results")'''),
        md("## 4. The images and the numbers"),
        code('''
from IPython.display import HTML
import base64

cells = []
for p in prompts:
    data = base64.b64encode((out_dir / f"{p['id']}.png").read_bytes()).decode()
    s = result["worker_metrics"]["latency_s"][p["id"]]
    cells.append(f'<figure style="margin:4px;width:220px"><img src="data:image/png;base64,{data}" style="width:100%">'
                 f'<figcaption style="font-size:12px">{p["id"]}: {s:.2f} s</figcaption></figure>')
HTML(f'<div style="display:flex;flex-wrap:wrap">{"".join(cells)}</div>')'''),
        code('''
from cost_calculator import print_summary

print(f"ACTUAL run {RUN_NAME}, Job {result['job_id']}, GPU {result['gpu_reported_by_worker']}, {PRICING}")
print(f"startup from: {result['startup_source']}")
print_summary(result)'''),
        md("## 5. Clean up\n\nThe Job ended by itself. Check that nothing is left, and delete the bucket copy when you have the images."),
        code('''
import subprocess
print(subprocess.run(["nebius", "ai", "job", "list"], capture_output=True, text=True).stdout)
print(subprocess.run(["nebius", "ai", "endpoint", "list"], capture_output=True, text=True).stdout)'''),
    ]
    return new_notebook(cells=cells, metadata={
        "kernelspec": {"display_name": "Python 3 (iams)", "language": "python", "name": "iams"},
        "language_info": {"name": "python"},
    })


BUILDS = {
    HW2 / "gpu_tools.ipynb": build_gpu_tools,
    HW2 / "judge_loop.ipynb": build_judge_loop,
    HW1 / "generate_assets.ipynb": build_hw1,
}

if __name__ == "__main__":
    for path, build in BUILDS.items():
        nb = build()
        nbformat.validate(nb)
        nbformat.write(nb, path)
        print(f"built {path.relative_to(ROOT)}")
