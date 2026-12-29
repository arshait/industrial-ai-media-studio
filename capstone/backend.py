"""MOCK and live GPU backends.

The MOCK backend writes labelled placeholder files. It is for tests and the offline
simulation only. Live submission uses the Nebius CLI and is refused unless the
project live guards pass. This module never prints secrets.
"""

from __future__ import annotations

import json
import os
import struct
import subprocess
import time
import wave
from pathlib import Path

from media import fingerprint, record_done
from state import write_json

HERE = Path(__file__).resolve().parent
WORKER_IMAGE = "docker.io/mnrozhkov/santa-worker:v0.1.0"
TERMINAL = {"COMPLETED", "FAILED", "ERROR", "CANCELLED", "CANCELED"}
PNG_1X1 = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
    b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc\xf8\xcf\xc0"
    b"\x00\x00\x00\x03\x00\x01\x00\x05\xfe\xd4\xef\x00\x00\x00\x00IEND\xaeB`\x82"
)


def write_mock_wav(path: Path, seconds: float = 1.2) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    rate = 24000
    frames = int(rate * seconds)
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(rate)
        handle.writeframes(struct.pack("<" + "h" * frames, *([0] * frames)))


class MockBackend:
    """Offline stand-in. Files are marked MOCK and are not submission evidence."""

    def __init__(self, out_dir: Path, interrupt_after: int = 0) -> None:
        self.out_dir = out_dir
        self.interrupt_after = interrupt_after
        self.jobs: dict[str, dict] = {}
        self.generated: list[str] = []
        self.interrupted_finished: list[str] = []
        self.interrupted_fingerprints: dict[str, dict[str, str]] = {}
        self._next = 1

    def sync(self) -> None:
        """MOCK files are already local."""

    def plan(self, record_ids: list[str]) -> tuple[str, list[str]]:
        """One MOCK Job writes the image and the audio of a record."""
        return "pair", list(record_ids)

    def submit(
        self, record_ids: list[str], records: dict[str, dict], purpose: str, stage: str = "pair"
    ) -> str:
        del stage
        job_id = f"MOCK-job-{self._next}"
        self._next += 1
        self.jobs[job_id] = {
            "record_ids": list(record_ids),
            "purpose": purpose,
            "status": "RUNNING",
            "records": records,
            "produced": [],
        }
        return job_id

    def advance(self, job_id: str, limit: int | None = None) -> dict:
        job = self.jobs[job_id]
        produced = 0
        for record_id in job["record_ids"]:
            folder = self.out_dir / "assets" / record_id
            if record_done(folder):
                continue
            if limit is not None and produced >= limit:
                break
            if (
                self.interrupt_after
                and job["purpose"] == "generate"
                and len(self.generated) >= self.interrupt_after
            ):
                job["status"] = "CANCELLED"
                self.interrupted_finished = [
                    record_id
                    for record_id in job["record_ids"]
                    if record_done(self.out_dir / "assets" / record_id)
                ]
                self.interrupted_fingerprints = self.fingerprints(self.interrupted_finished)
                return self.status(job_id)
            folder.mkdir(parents=True, exist_ok=True)
            (folder / "image.png").write_bytes(PNG_1X1)
            write_mock_wav(folder / "audio.wav")
            done = {
                "id": record_id,
                "image_s": 0.01,
                "audio_s": 0.01,
                "asset_s": 0.02,
                "mock": True,
            }
            write_json(folder / "done.json", done)
            job["produced"].append(record_id)
            self.generated.append(record_id)
            produced += 1
        if all(record_done(self.out_dir / "assets" / record_id) for record_id in job["record_ids"]):
            job["status"] = "COMPLETED"
        return self.status(job_id)

    async def poll(self, job_id: str) -> dict:
        if self.jobs[job_id]["status"] == "RUNNING":
            return self.advance(job_id)
        return self.status(job_id)

    def status(self, job_id: str) -> dict:
        job = self.jobs[job_id]
        finished = [
            record_id
            for record_id in job["record_ids"]
            if record_done(self.out_dir / "assets" / record_id)
        ]
        return {
            "job_id": job_id,
            "status": job["status"],
            "finished": finished,
            "mock": True,
        }

    def cancel(self, job_id: str) -> dict:
        self.jobs[job_id]["status"] = "CANCELLED"
        return self.status(job_id)

    def fingerprints(self, record_ids: list[str]) -> dict[str, dict[str, str]]:
        return {
            record_id: fingerprint(self.out_dir / "assets" / record_id) for record_id in record_ids
        }


def cli(*args: str) -> str:
    result = subprocess.run(["nebius", *args], capture_output=True, text=True)
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or result.stdout.strip() or "nebius command failed")
    return result.stdout.strip()


def job_create_command(
    *,
    name: str,
    project: str,
    bucket_id: str,
    worker_path: Path,
    request_path: Path,
    records_path: Path,
    settings: dict,
    stage: str = "image",
) -> list[str]:
    del records_path
    if stage == "audio":
        image = settings["audio_worker_image"]
        remote_worker = "/job/audio_worker.py"
        disk = settings["disk"]
        shm = None
    else:
        image = settings["worker_image"]
        remote_worker = "/job/zimage_worker.py"
        disk = settings.get("image_disk") or settings["disk"]
        shm = settings.get("image_shm")
    command = [
        "ai",
        "job",
        "create",
        "--parent-id",
        project,
        "--name",
        name,
        "--image",
        image,
        "--container-command",
        "python",
        "--args",
        f"{remote_worker} /job/request.json",
        "--platform",
        settings["gpu_platform"],
        "--preset",
        settings["gpu_preset"],
        "--preemptible",
        "--follows-spot-price",
        "--disk-size",
        disk,
        "--timeout",
        settings["job_timeout"],
        "--restart-policy",
        "never",
        "--inject-file",
        f"{worker_path.resolve()}:{remote_worker}",
        "--inject-file",
        f"{request_path.resolve()}:/job/request.json",
        "--volume",
        f"{bucket_id}:/data:rw",
    ]
    if shm:
        command.extend(["--shm-size", shm])
    return command


class LiveBackend:
    """Submit and poll Nebius Jobs. Constructed only after live guards pass."""

    def __init__(self, *, bucket: str, run_id: str, run_dir: Path, settings: dict) -> None:
        self.bucket = bucket
        self.run_id = run_id
        self.run_dir = run_dir
        self.settings = settings
        self.profile = cli("profile", "current")
        self.project = cli("config", "get", "parent-id")
        info = json.loads(
            cli(
                "storage",
                "bucket",
                "get-by-name",
                "--name",
                bucket,
                "--parent-id",
                self.project,
                "--format",
                "json",
            )
        )
        self.bucket_id = info["metadata"]["id"]
        self.region = info["status"]["region"]
        self.out = f"/data/{settings['s3_prefix']}/{run_id}"

    def upload_records(self, records_path: Path, label: str) -> str:
        """Put the CSV on the bucket. Job inject-file cannot carry the 100-row batch."""
        import subprocess

        key = f"{self.settings['s3_prefix']}/{self.run_id}/{label}-records.csv"
        endpoint = os.getenv("S3_ENDPOINT_URL", self.settings["s3_endpoint_default"])
        subprocess.run(
            [
                "aws",
                "s3",
                "cp",
                str(records_path),
                f"s3://{self.bucket}/{key}",
                "--endpoint-url",
                endpoint,
            ],
            check=True,
            capture_output=True,
            text=True,
        )
        return f"/data/{key}"

    def write_request(self, records_path: Path, pause_after: int = 0, records_remote: str | None = None) -> Path:
        request = {
            "records": records_remote or "/job/records.csv",
            "out": self.out,
            "pause_after": pause_after,
            "width": self.settings["width"],
            "height": self.settings["height"],
            "seed": self.settings["seed"],
            "negative_prompt": self.settings["negative_prompt"],
            "audio_model": self.settings["audio_model"],
            "image_model": self.settings["image_model"],
        }
        path = self.run_dir / "request.json"
        write_json(path, request)
        return path

    def submit(self, label: str, records_path: Path, pause_after: int = 0, stage: str = "image") -> str:
        records_remote = self.upload_records(records_path, label)
        request_path = self.write_request(
            records_path, pause_after=pause_after, records_remote=records_remote
        )
        worker_name = "audio_worker.py" if stage == "audio" else "zimage_worker.py"
        command = job_create_command(
            name=f"{self.run_id}-{label}",
            project=self.project,
            bucket_id=self.bucket_id,
            worker_path=HERE / worker_name,
            request_path=request_path,
            records_path=records_path,
            settings=self.settings,
            stage=stage,
        )
        receipt = self.run_dir / f"{label}-job.json"
        if receipt.is_file():
            saved = json.loads(receipt.read_text(encoding="utf-8"))
            return saved["job_id"]
        cli(*command, "--dry-run")
        # --async returns as soon as Nebius accepts the Job. Without it, create can
        # block until the worker exits, and the interrupt pause would never be cancelled.
        operation = json.loads(cli(*command, "--async", "--format", "json"))
        job_id = operation.get("resource_id") or (operation.get("metadata") or {}).get("id")
        if not job_id:
            raise RuntimeError("Job create returned no Job ID")
        write_json(receipt, {"job_id": job_id, "label": label, "name": f"{self.run_id}-{label}"})
        return job_id

    def status(self, job_id: str) -> dict:
        payload = json.loads(cli("ai", "job", "get", job_id, "--format", "json"))
        return {
            "job_id": job_id,
            "status": payload["status"]["state"],
            "created_at": payload["metadata"].get("created_at"),
            "started_at": payload["status"].get("started_at"),
            "finished_at": payload["status"].get("finished_at"),
            "mock": False,
        }

    def cancel(self, job_id: str) -> dict:
        current = self.status(job_id)
        if current["status"] not in TERMINAL:
            cli("ai", "job", "cancel", job_id)
        deadline = time.monotonic() + 180
        while time.monotonic() < deadline:
            current = self.status(job_id)
            if current["status"] in TERMINAL:
                return current
            time.sleep(2)
        raise TimeoutError(f"{job_id} did not stop after cancel")

    def wait(self, job_id: str, timeout_s: float = 3600) -> dict:
        deadline = time.monotonic() + timeout_s
        while time.monotonic() < deadline:
            current = self.status(job_id)
            if current["status"] in TERMINAL:
                return current
            time.sleep(5)
        raise TimeoutError(f"{job_id} still running")


def dry_run_command(settings: dict) -> list[str]:
    """A command a reviewer can read. Placeholders only; nothing is created."""
    return job_create_command(
        name="capstone-dry-run",
        project="<NEBIUS_PROJECT_ID>",
        bucket_id="<BUCKET_ID>",
        worker_path=HERE / "zimage_worker.py",
        request_path=HERE / "request.example.json",
        records_path=HERE / "data" / "sample.csv",
        settings=settings,
    )



def bucket_from_env() -> str:
    return os.environ.get("BUCKET", "").strip()
