"""Homework 1 GPU worker: ten Sana images in one Nebius Job, one model load.

Runs INSIDE the course's Module 1 worker image (docker.io/mnrozhkov/santa-worker:v0.1.0), which
already has Sana, its pinned libraries and the Module 1 code in /app. run_hw1.py injects this
file and a request.json into the Job, so no image of our own is needed.

Adapted from the official course file 02-multi-agent-media-workflows/code/job_gen.py
(https://github.com/DataTalksClub/production-ai-agents-for-media-generation).
Copyright (c) 2026 Nebius and DataTalks.Club, MIT License: see THIRD_PARTY_NOTICES.md.
Changes: per-prompt ids, a negative prompt, one fixed seed, and the GPU name and library
versions in metrics.json.

The request:

    {"prompts": [{"id": "01-hero", "prompt": "..."}, ...], "negative_prompt": "...",
     "width": 1024, "height": 1024, "seed": 7, "out": "/data/hw1/<run>"}

/data is the bucket. The Job writes <id>.png for every prompt and metrics.json with the model
load time and each image's generation time (load_s, latency_s), as Module 1's worker does.
"""

import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, "/app")  # the worker's own code: common.py, models.py


def now() -> str:
    # timezone.utc, not datetime.UTC: runs on the worker image's Python, whatever its version
    return datetime.now(timezone.utc).isoformat()  # noqa: UP017


def log(message: str) -> None:
    print(f"{now()} {message}", flush=True)  # shows up in `nebius ai job logs`


def main(request_path: str) -> None:
    request = json.loads(Path(request_path).read_text())
    out = Path(request["out"])
    out.mkdir(parents=True, exist_ok=True)
    started_at = now()
    log(f"hw1: {len(request['prompts'])} prompts -> {out}")

    import diffusers
    import torch

    from common import load_pipeline
    from models import SANA

    spec = SANA.with_overrides(  # Sana needs multiples of 32
        width=request["width"],
        height=request["height"],
        negative_prompt=request.get("negative_prompt", ""),
        seed=request.get("seed", SANA.seed),
    )

    start = time.monotonic()
    pipe = load_pipeline(spec)  # the one model load of the run
    load_s = time.monotonic() - start
    log(f"image model loaded in {load_s:.1f} s")

    latency = {}
    for item in request["prompts"]:
        start = time.monotonic()
        generator = torch.Generator(device="cuda").manual_seed(spec.seed)
        image = pipe(prompt=item["prompt"], **spec.params, generator=generator).images[0]
        latency[item["id"]] = time.monotonic() - start  # .images is on the CPU: the GPU is done
        image.save(out / f"{item['id']}.png")  # a PNG can be written to the bucket mount directly
        log(f"{item['id']}.png in {latency[item['id']]:.2f} s")

    metrics = {
        "kind": "hw1-images",
        "model": spec.model,
        "model_revision": spec.model_revision,
        "width": spec.width,
        "height": spec.height,
        "seed": spec.seed,
        "num_inference_steps": spec.num_inference_steps,
        "gpu": torch.cuda.get_device_name(0),
        "torch": torch.__version__,
        "diffusers": diffusers.__version__,
        "started_at": started_at,
        "finished_at": now(),
        "load_s": round(load_s, 3),
        "latency_s": {k: round(v, 3) for k, v in latency.items()},
    }
    (out / "metrics.json").write_text(json.dumps(metrics, indent=2))
    log(f"finished: {out}")


if __name__ == "__main__":
    main(sys.argv[1])
