"""Homework 1 runner: ten Sana images in one Nebius Serverless Job, then the lesson 05 costs.

Offline (default): checks the prompts, writes the request locally and prints the exact
`nebius ai job create` command. Nothing is created, nothing is billed.

    python homework-01/run_hw1.py

Live: one Job on a spot H100: one startup, one model load, ten generations. Needs
IAMS_ALLOW_LIVE=1, BUCKET in .env, the nebius and aws CLIs, --live, the price your run pays,
and the typed confirmation.

    python homework-01/run_hw1.py --live --price-per-hour <USD/h at run time>

The Job stops by itself; `finally` cancels it if anything breaks while it runs. Results go to
homework-01/outputs/<run>/ (images, metrics.json) and homework-01/results/ (ACTUAL JSON + CSV).
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HERE))

import hw1_prompts  # noqa: E402
from iams.costs import hw1_summary  # noqa: E402
from iams.evidence import Status, write_result, write_rows_csv  # noqa: E402
from iams.job_times import startup_from_record  # noqa: E402
from iams.safety import check_env, check_tools, require_live  # noqa: E402

WORKER_IMAGE = "docker.io/mnrozhkov/santa-worker:v0.1.0"  # the course's Module 1 worker: Sana inside
FINAL = {"COMPLETED", "FAILED", "ERROR", "CANCELLED"}  # a Job in one of these states won't change
S3_ENDPOINT = os.getenv("S3_ENDPOINT_URL", "https://storage.eu-north1.nebius.cloud")


def build_request(config: dict, prompts: list[dict], run_name: str) -> dict:
    return {
        "prompts": [{"id": p["id"], "prompt": p["prompt"]} for p in prompts],
        "negative_prompt": config.get("negative_prompt", ""),
        "width": config["width"],
        "height": config["height"],
        "seed": config["seed"],
        "out": f"/data/hw1/{run_name}",
    }


def build_job(ns, run_name: str, request_path: Path, bucket: str, gpu: str, pricing: str):
    return ns.Job(
        name=run_name,
        image=WORKER_IMAGE,
        command=["python", "/job/hw1_job.py", "/job/request.json"],
        gpu=gpu,
        pricing=pricing,  # spot: cheaper, but Nebius can take the GPU back
        timeout="1h",  # the shortest allowed; if anything hangs, the Job stops anyway
        disk="500Gi",
        volumes=[f"s3://{bucket}:/data"],
        inject_files=[
            f"{HERE / 'hw1_job.py'}:/job/hw1_job.py",
            f"{request_path.resolve()}:/job/request.json",
        ],
    )


def s3_copy(src: str, dst: Path) -> None:
    subprocess.run(["aws", "s3", "cp", src, str(dst), "--endpoint-url", S3_ENDPOINT],
                   check=True, capture_output=True, text=True)


def cancel_if_running(job) -> bool:
    """Cancel the Job if it hasn't ended. Returns whether it was cancelled."""
    if job is None or job.id is None:
        return False
    job.get(quiet=True)
    if job.status in FINAL:
        return False
    job.cancel()
    return True


def preempted(job) -> bool:
    details = (job.record or {}).get("status", {}).get("state_details") or {}
    return job.status == "ERROR" and details.get("code") == "Preempted"


def run_live(config, prompts, *, ns, bucket, price_per_hour, gpu, pricing, run_name,
             out_dir: Path, results_dir: Path, copy=s3_copy, startup_override=None,
             status: Status = Status.ACTUAL) -> dict:
    """status is ACTUAL for a real Nebius run; tests that pass fakes for ns and copy use MOCK."""
    out_dir.mkdir(parents=True, exist_ok=True)
    request_path = out_dir / "request.json"
    request_path.write_text(json.dumps(build_request(config, prompts, run_name), indent=2))

    job = None
    wall_start = time.monotonic()
    try:
        job = build_job(ns, run_name, request_path, bucket, gpu, pricing).create()
        print(f"Job {job.id} created: {run_name}")
        job.wait()
    finally:
        if cancel_if_running(job):  # whatever happened, no Job of this run keeps running
            print(f"cancelled Job {job.id}")
    wall_s = time.monotonic() - wall_start

    if job.status != "COMPLETED":
        reason = "preempted: rerun the whole run" if preempted(job) else f"see nebius ai job logs {job.id}"
        raise RuntimeError(f"Job {job.id} ended {job.status} ({reason}). No results recorded.")

    files = [f"{p['id']}.png" for p in prompts] + ["metrics.json"]
    for f in files:
        copy(f"s3://{bucket}/hw1/{run_name}/{f}", out_dir / f)
    metrics = json.loads((out_dir / "metrics.json").read_text())
    (out_dir / "job_record.json").write_text(json.dumps(job.record, indent=2, default=str))

    if startup_override is not None:
        startup = {"startup_s": startup_override, "source": "--startup-s (from nebius ai job get)"}
    else:
        startup = startup_from_record(job.record, metrics.get("started_at"))
    if startup["startup_s"] is None:
        raise RuntimeError("Startup time not found in the Job record. Read created_at and started_at in "
                           f"`nebius ai job get --id {job.id} --format json`, then run cost_calculator.py.")

    latency = metrics["latency_s"]
    summary = hw1_summary(startup["startup_s"], metrics["load_s"], list(latency.values()), price_per_hour)
    data = {
        "run_name": run_name,
        "job_id": job.id,
        "execution": "Nebius Serverless Job",
        "gpu_requested": gpu,
        "gpu_reported_by_worker": metrics.get("gpu"),
        "pricing": pricing,
        "model": metrics.get("model"),
        "modality": "image",
        "startup_source": startup["source"],
        "laptop_wall_clock_s": round(wall_s, 1),
        "worker_metrics": metrics,
        **summary,
    }
    prefix = "MOCK-" if status is Status.MOCK else ""
    write_result(results_dir / f"{prefix}hw1-{run_name}.json", status, data, source="homework-01/run_hw1.py")
    rows = [{"asset": f"{k}.png", "generation_s": v} for k, v in latency.items()]
    write_rows_csv(results_dir / f"{prefix}hw1-{run_name}-assets.csv", status, rows)
    return data


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--live", action="store_true", help="create the Job (costs money)")
    parser.add_argument("--price-per-hour", type=float, help="USD/h your run pays (spot price at run time)")
    parser.add_argument("--gpu", default="h100", choices=["h100", "h200", "l40s"])
    parser.add_argument("--pricing", default="spot", choices=["spot", "on-demand"])
    parser.add_argument("--startup-s", type=float, help="override: created_at -> started_at from nebius ai job get")
    parser.add_argument("--run-name", default=f"hw1-{datetime.now():%Y%m%d-%H%M%S}")
    args = parser.parse_args()

    from dotenv import load_dotenv

    load_dotenv(ROOT / ".env")
    config = hw1_prompts.load()
    prompts = hw1_prompts.validate(config)
    print(f"{len(prompts)} prompts OK: {', '.join(p['id'] for p in prompts)}")

    import nebius_serverless as ns

    out_dir = HERE / "outputs" / args.run_name
    if not args.live:
        preview = Path(os.getenv("TEMP", "/tmp")) / f"{args.run_name}-request.json"
        preview.write_text(json.dumps(build_request(config, prompts, args.run_name), indent=2))
        bucket = os.getenv("BUCKET") or "<your-bucket>"
        print("\nOFFLINE dry run: nothing is created. The live run would execute:\n")
        print(build_job(ns, args.run_name, preview, bucket, args.gpu, args.pricing).to_cli())
        print(f"\nrequest preview: {preview}")
        print("Tools on PATH:", check_tools(["nebius", "aws"]))
        return

    require_live(True, "Homework 1 GPU Job")
    if args.price_per_hour is None:
        sys.exit("--price-per-hour is required for a live run: read the spot price at run time "
                 "(curl -s https://api.nebius.cloud/billing/v1alpha1/spot-price).")
    check_env(["BUCKET"])
    missing = [t for t, ok in check_tools(["nebius", "aws"]).items() if not ok]
    if missing:
        sys.exit(f"Install and configure first: {', '.join(missing)} (docs/setup.md)")

    data = run_live(config, prompts, ns=ns, bucket=os.environ["BUCKET"], price_per_hour=args.price_per_hour,
                    gpu=args.gpu, pricing=args.pricing, run_name=args.run_name, out_dir=out_dir,
                    results_dir=HERE / "results", startup_override=args.startup_s)
    print(f"\nACTUAL: median {data['median_generation_s']:.3f} s per image, "
          f"${data['projected_usd_per_asset_at_n1000']:.6f} per asset at N=1000")
    print(f"Images: {out_dir}. Now check nothing is running: nebius ai job list")


if __name__ == "__main__":
    main()
