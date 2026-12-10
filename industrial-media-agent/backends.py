"""Where candidate images come from: a real Nebius GPU Job, or a MOCK for offline runs.

NebiusJobBackend runs the Homework 1 worker (homework-01/hw1_job.py) in the course's worker
image: one Job per batch, Sana loaded once per Job, the images copied back from the bucket.
Every Job is recorded with its seconds and cost; cleanup() cancels any that hasn't ended.

MockBackend draws grey placeholder images stamped "MOCK" into a temporary folder. They are
never written to outputs/ and their cost is 0: they exist to test the control flow.
"""

from __future__ import annotations

import json
import subprocess
import tempfile
import time
from datetime import datetime
from pathlib import Path

from brief import ShotBrief

ROOT = Path(__file__).resolve().parents[1]
WORKER_IMAGE = "docker.io/mnrozhkov/santa-worker:v0.1.0"
WORKER_SCRIPT = ROOT / "homework-01" / "hw1_job.py"
FINAL = {"COMPLETED", "FAILED", "ERROR", "CANCELLED"}


class MockBackend:
    status = "MOCK"

    def __init__(self, out_dir: Path | None = None):
        self.out_dir = Path(out_dir or tempfile.mkdtemp(prefix="iams-MOCK-"))
        self.runs: list[dict] = []

    def generate(self, prompts: list[str], brief: ShotBrief, batch: int) -> list[str]:
        from PIL import Image, ImageDraw

        paths = []
        for i, _prompt in enumerate(prompts):
            path = self.out_dir / f"MOCK-{brief.shot_id}-b{batch}-{i}.png"
            image = Image.new("RGB", (256, 256), (128, 128, 128))
            ImageDraw.Draw(image).text((90, 120), "MOCK", fill=(255, 255, 255))
            image.save(path)
            paths.append(str(path))
        self.runs.append({"status": "MOCK", "batch": batch, "images": len(paths), "seconds": 0.0, "usd": 0.0})
        return paths

    def cleanup(self) -> list[str]:
        return []


class NebiusJobBackend:
    status = "ACTUAL"

    def __init__(self, *, bucket: str, price_per_hour: float, out_dir: Path, gpu: str = "h100",
                 pricing: str = "spot", s3_endpoint: str = "https://storage.eu-north1.nebius.cloud"):
        import nebius_serverless as ns

        self.ns = ns
        self.bucket, self.price, self.gpu, self.pricing = bucket, price_per_hour, gpu, pricing
        self.out_dir = Path(out_dir)
        self.s3_endpoint = s3_endpoint
        self.jobs: list = []
        self.runs: list[dict] = []

    def generate(self, prompts: list[str], brief: ShotBrief, batch: int) -> list[str]:
        name = f"iams-{brief.shot_id}-b{batch}-{datetime.now():%Y%m%d-%H%M%S}"
        local = self.out_dir / name
        local.mkdir(parents=True, exist_ok=True)
        ids = [f"{brief.shot_id}-b{batch}-{i}" for i in range(len(prompts))]
        request = local / "request.json"
        request.write_text(json.dumps({
            "prompts": [{"id": i, "prompt": p} for i, p in zip(ids, prompts, strict=True)],
            "negative_prompt": brief.negative_prompt, "width": brief.width, "height": brief.height,
            "seed": 7, "out": f"/data/iams/{name}",
        }))
        started = time.monotonic()
        job = self.ns.Job(
            name=name, image=WORKER_IMAGE, command=["python", "/job/hw1_job.py", "/job/request.json"],
            gpu=self.gpu, pricing=self.pricing, timeout="1h", disk="500Gi",
            volumes=[f"s3://{self.bucket}:/data"],
            inject_files=[f"{WORKER_SCRIPT}:/job/hw1_job.py", f"{request.resolve()}:/job/request.json"],
        ).create()
        self.jobs.append(job)
        job.wait()
        seconds = time.monotonic() - started
        usd = seconds / 3600 * self.price
        self.runs.append({"status": "ACTUAL", "batch": batch, "job_id": job.id, "job_status": job.status,
                          "images": len(prompts), "seconds": seconds, "usd": usd})
        if job.status != "COMPLETED":
            raise RuntimeError(f"Job {job.id} ended {job.status}: see nebius ai job logs {job.id}")
        for f in [f"{i}.png" for i in ids] + ["metrics.json"]:
            subprocess.run(["aws", "s3", "cp", f"s3://{self.bucket}/iams/{name}/{f}", str(local / f),
                            "--endpoint-url", self.s3_endpoint], check=True, capture_output=True, text=True)
        return [str(local / f"{i}.png") for i in ids]

    def cleanup(self) -> list[str]:
        """Cancel every Job of this campaign that hasn't ended. Returns the cancelled ids."""
        cancelled = []
        for job in self.jobs:
            try:
                job.get(quiet=True)
                if job.status not in FINAL:
                    job.cancel()
                    cancelled.append(job.id)
            except Exception as e:  # cleanup must never hide the original error
                print(f"couldn't check Job {job.id}: {e}. Run scripts/cleanup.ps1")
        return cancelled
