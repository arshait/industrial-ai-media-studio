"""Three-record Z-Image-Turbo sample. Offline by default.

    python capstone/zimage_sample.py
    python capstone/zimage_sample.py --live --price-per-hour <USD/h>

`--live` starts one paid Nebius Job and is refused unless the project live
guards pass. The sample stops if the estimated GPU cost reaches $1.00.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

from dotenv import load_dotenv

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HERE))

from backend import LiveBackend, bucket_from_env, cli  # noqa: E402
from media import png_complete  # noqa: E402
from records import read_csv, write_csv  # noqa: E402
from state import write_json  # noqa: E402
from iams.safety import LiveRunRefused, check_env, require_live  # noqa: E402

SETTINGS = json.loads((HERE / "settings.json").read_text(encoding="utf-8"))
IMAGE = "vllm/vllm-omni:v0.24.0"
MODEL = "Tongyi-MAI/Z-Image-Turbo"
BUDGET_USD = 1.00
DISK = "500Gi"
S3_ENDPOINT = os.getenv("S3_ENDPOINT_URL", SETTINGS["s3_endpoint_default"])
TERMINAL = {"COMPLETED", "FAILED", "ERROR", "CANCELLED", "CANCELED"}


def sample_rows() -> list[dict[str, str]]:
    return read_csv(HERE / "data" / "sample.csv")


def job_command(*, name: str, project: str, bucket_id: str, worker: Path, request: Path) -> list[str]:
    return [
        "ai",
        "job",
        "create",
        "--parent-id",
        project,
        "--name",
        name,
        "--image",
        IMAGE,
        "--container-command",
        "python",
        "--args",
        "/job/zimage_worker.py /job/request.json",
        "--platform",
        SETTINGS["gpu_platform"],
        "--preset",
        SETTINGS["gpu_preset"],
        "--preemptible",
        "--follows-spot-price",
        "--disk-size",
        DISK,
        "--shm-size",
        "16Gi",
        "--timeout",
        "25m",
        "--restart-policy",
        "never",
        "--inject-file",
        f"{worker.resolve()}:/job/zimage_worker.py",
        "--inject-file",
        f"{request.resolve()}:/job/request.json",
        "--volume",
        f"{bucket_id}:/data:rw",
    ]


def dry_run() -> None:
    rows = sample_rows()
    print("Z-Image sample dry run: no Job, no object written.")
    print(f"Records: {len(rows)} from sample.csv")
    print(f"Image model: {MODEL}")
    print(f"Container: {IMAGE}")
    print(f"Budget cap: ${BUDGET_USD:.2f}")
    print("Audio: reuse the approved Kokoro clips; this sample writes images only.")


def download(bucket: str, run_id: str, out_dir: Path) -> None:
    prefix = f"s3://{bucket}/{SETTINGS['s3_prefix']}/{run_id}"
    out_dir.mkdir(parents=True, exist_ok=True)
    result = subprocess.run(
        ["aws", "s3", "sync", prefix, str(out_dir), "--endpoint-url", S3_ENDPOINT],
        capture_output=True,
        text=True,
    )
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or "aws s3 sync failed")


def finished_images(out_dir: Path, record_ids: list[str]) -> list[str]:
    return [
        record_id
        for record_id in record_ids
        if png_complete(out_dir / "assets" / record_id / "image.png")
    ]


def live_sample(price_per_hour: float) -> None:
    require_live(True, "capstone z-image sample")
    check_env(["BUCKET"])
    if shutil.which("nebius") is None or shutil.which("aws") is None:
        raise SystemExit("Live sample needs the nebius and aws CLIs. Run it from WSL Ubuntu.")
    rows = sample_rows()
    stamp = datetime.now(UTC).strftime("%Y%m%d-%H%M%S")
    run_id = f"zimg-{stamp}"
    run_dir = HERE / "runs" / run_id
    out_dir = HERE / "outputs" / run_id
    run_dir.mkdir(parents=True)
    out_dir.mkdir(parents=True)
    bucket = bucket_from_env()
    backend = LiveBackend(bucket=bucket, run_id=run_id, run_dir=run_dir, settings=SETTINGS)
    records_path = run_dir / "records.csv"
    write_csv(records_path, rows)
    records_remote = backend.upload_records(records_path, "z01")
    request = {
        "records": records_remote,
        "out": backend.out,
        "width": SETTINGS["width"],
        "height": SETTINGS["height"],
        "seed": SETTINGS["seed"],
        "negative_prompt": SETTINGS["negative_prompt"],
        "image_model": MODEL,
    }
    request_path = run_dir / "request.json"
    write_json(request_path, request)
    command = job_command(
        name=f"{run_id}-z01",
        project=backend.project,
        bucket_id=backend.bucket_id,
        worker=HERE / "zimage_worker.py",
        request=request_path,
    )
    started = time.monotonic()
    job_id = None

    def spent() -> float:
        return (time.monotonic() - started) * price_per_hour / 3600

    try:
        cli(*command, "--dry-run")
        operation = json.loads(cli(*command, "--async", "--format", "json"))
        job_id = operation.get("resource_id") or (operation.get("metadata") or {}).get("id")
        if not job_id:
            raise RuntimeError("Job create returned no Job ID")
        write_json(run_dir / "z01-job.json", {"job_id": job_id, "name": f"{run_id}-z01"})
        print(f"submitted {job_id}", flush=True)
        record_ids = [row["id"] for row in rows]
        while True:
            if spent() >= BUDGET_USD:
                backend.cancel(job_id)
                raise RuntimeError(f"budget_limit ${BUDGET_USD:.2f}")
            download(bucket, run_id, out_dir)
            done = finished_images(out_dir, record_ids)
            status = backend.status(job_id)["status"]
            print(f"{job_id} {status} images {len(done)}/{len(record_ids)} spent ${spent():.3f}", flush=True)
            if len(done) == len(record_ids) or status in TERMINAL:
                break
            time.sleep(10)
        download(bucket, run_id, out_dir)
    finally:
        if job_id:
            try:
                backend.cancel(job_id)
            except Exception as exc:
                print(f"cleanup {job_id}: {exc}", flush=True)

    info = backend.status(job_id) if job_id else {}
    created = info.get("created_at")
    finished = info.get("finished_at") or datetime.now(UTC).isoformat()
    gpu_seconds = 0.0
    if created:
        start = datetime.fromisoformat(created.replace("Z", "+00:00"))
        end = datetime.fromisoformat(str(finished).replace("Z", "+00:00"))
        gpu_seconds = max(0.0, (end - start).total_seconds())
    done = finished_images(out_dir, [row["id"] for row in rows])
    summary = {
        "status": "ACTUAL-zimage-sample",
        "run_id": run_id,
        "job_id": job_id,
        "image_model": MODEL,
        "records": len(rows),
        "finished_images": done,
        "price_per_hour_usd": price_per_hour,
        "gpu_seconds": round(gpu_seconds, 3),
        "gpu_usd": round(gpu_seconds * price_per_hour / 3600, 4),
        "budget_usd": BUDGET_USD,
        "note": "Image-only sample. Approved Kokoro clips are not regenerated.",
    }
    write_json(out_dir / "summary.json", summary)
    print(json.dumps(summary, indent=2))
    if len(done) != len(rows):
        raise SystemExit(f"sample finished {len(done)}/{len(rows)} images")


def main() -> None:
    load_dotenv(ROOT / ".env")
    parser = argparse.ArgumentParser(description="Z-Image-Turbo capstone sample")
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--price-per-hour", type=float)
    args = parser.parse_args()
    if not args.live:
        dry_run()
        return
    if args.price_per_hour is None:
        raise SystemExit("--live needs --price-per-hour from the spot price at run time")
    live_sample(args.price_per_hour)


if __name__ == "__main__":
    try:
        main()
    except LiveRunRefused as exc:
        raise SystemExit(str(exc)) from exc
