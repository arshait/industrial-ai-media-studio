"""Live steps shared by the fixed batch command and the agent run, and the agent's limits.

The functions sync files, start Jobs and measure them. `LiveMedia` is what the agent tools
call in a live run: it wraps `LiveBackend` and enforces the budget and the poll limit in code.
"""

from __future__ import annotations

import asyncio
import json
import os
import subprocess
import time
from datetime import UTC, datetime
from pathlib import Path

from backend import TERMINAL, LiveBackend, cli
from media import png_complete, record_done
from records import read_csv, write_csv
from report import build_report, local_reviews
from state import RunState, RunStopped, write_json

HERE = Path(__file__).resolve().parent
SETTINGS = json.loads((HERE / "settings.json").read_text(encoding="utf-8"))
S3_ENDPOINT = os.getenv("S3_ENDPOINT_URL", SETTINGS["s3_endpoint_default"])


def download_run(bucket: str, run_id: str, out_dir: Path) -> None:
    prefix = f"s3://{bucket}/{SETTINGS['s3_prefix']}/{run_id}"
    out_dir.mkdir(parents=True, exist_ok=True)
    result = subprocess.run(
        ["aws", "s3", "sync", prefix, str(out_dir), "--endpoint-url", S3_ENDPOINT],
        capture_output=True,
        text=True,
    )
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or "aws s3 sync failed")


def finished_ids(out_dir: Path, record_ids: list[str]) -> list[str]:
    return [record_id for record_id in record_ids if record_done(out_dir / "assets" / record_id)]


def finished_images(out_dir: Path, record_ids: list[str]) -> list[str]:
    return [
        record_id
        for record_id in record_ids
        if png_complete(out_dir / "assets" / record_id / "image.png")
    ]


def submit_rows(
    backend: LiveBackend, run_dir: Path, label: str, rows: list[dict[str, str]], stage: str, pause: int = 0
) -> str:
    path = run_dir / f"{label}.csv"
    write_csv(path, rows)
    return backend.submit(label, path, pause_after=pause, stage=stage)


def cancel_finished_at(job_id: str) -> str | None:
    payload = json.loads(cli("ai", "job", "operation", "list", "--resource-id", job_id, "--format", "json"))
    for op in payload.get("operations") or payload.get("items") or []:
        if str(op.get("description") or "").lower() == "cancel job" and op.get("finished_at"):
            return op["finished_at"]
    return None


def job_seconds(info: dict, submitted_at: str | None = None) -> float:
    """Seconds from Job creation to its end, or to now while it has no end time."""
    created = info.get("created_at") or submitted_at
    if not created:
        return 0.0
    finished = info.get("finished_at")
    if not finished and info["status"] in {"CANCELLED", "CANCELED"}:
        finished = cancel_finished_at(info["job_id"])
    start = datetime.fromisoformat(created.replace("Z", "+00:00"))
    end = datetime.fromisoformat(str(finished).replace("Z", "+00:00")) if finished else datetime.now(UTC)
    return max(0.0, (end - start).total_seconds())


def write_media_summary(
    *,
    out_dir: Path,
    rows: list[dict[str, str]],
    state: RunState,
    gpu_seconds: float,
    price_per_hour: float,
    status: str,
    extra: dict,
) -> dict:
    """Report a generate run. Image verdicts stay pending until a judge stage."""
    summary = build_report(
        out_dir=out_dir,
        records=rows,
        state=state.data,
        settings=SETTINGS,
        gpu_usd=gpu_seconds * price_per_hour / 3600,
        judge_usd=0.0,
        reviews=local_reviews(out_dir, rows),
        status=status,
    )
    summary["price_per_hour_usd"] = price_per_hour
    summary["gpu_seconds"] = round(gpu_seconds, 3)
    summary.update(extra)
    write_json(out_dir / "summary.json", summary)
    return summary


def timeout_seconds(value: str) -> int:
    return int(value[:-1]) * {"s": 1, "m": 60, "h": 3600}[value[-1]]


class LiveMedia:
    """The agent's live backend: staged Jobs on `LiveBackend`, a budget and a poll limit."""

    def __init__(
        self,
        *,
        backend: LiveBackend,
        state: RunState,
        out_dir: Path,
        price_per_hour: float,
        budget_usd: float,
        max_checks: int,
        poll_s: float,
    ) -> None:
        self.backend = backend
        self.state = state
        self.out_dir = out_dir
        self.price_per_hour = price_per_hour
        self.budget_usd = budget_usd
        self.max_checks = max_checks
        self.poll_s = poll_s
        self.checks = 0
        self._polled: set[str] = set()
        self._adopt_unsaved_jobs()

    def _adopt_unsaved_jobs(self) -> None:
        """A process can die after Nebius returned a Job ID but before state.json was saved."""
        known = {job["job_id"] for job in self.state.data["jobs"]}
        for receipt in sorted(self.backend.run_dir.glob("*-job.json")):
            saved = json.loads(receipt.read_text(encoding="utf-8"))
            if saved["job_id"] in known:
                continue
            rows = read_csv(self.backend.run_dir / f"{saved['label']}.csv")
            stage = saved["label"].rsplit("-", 1)[-1]
            self.state.add_job(saved["job_id"], [row["id"] for row in rows], "recovered", stage)

    def _read(self, call):
        """Retry a call that is safe to repeat, so one network error does not end a paid run."""
        for attempt in range(3):
            try:
                return call()
            except (RuntimeError, OSError, ValueError):
                if attempt == 2:
                    raise
                time.sleep(min(10, self.poll_s))

    def sync(self) -> None:
        self._read(lambda: download_run(self.backend.bucket, self.backend.run_id, self.out_dir))

    def gpu_seconds(self) -> float:
        """Time of every Job of this run, including Jobs started by an earlier process."""
        total = 0.0
        for job in self.state.data["jobs"]:
            if "seconds" not in job:
                info = self.status(job["job_id"])
                seconds = self._read(lambda info=info, job=job: job_seconds(info, job.get("submitted_at")))
                if info["status"] not in TERMINAL:
                    total += seconds
                    continue
                job["seconds"] = round(seconds, 3)
                self.state.save()
            total += job["seconds"]
        return total

    def spent_usd(self) -> float:
        return self.gpu_seconds() * self.price_per_hour / 3600

    def check_budget(self, next_job: bool = False) -> None:
        """Before a submit, also reserve what the new Job costs if it runs to its timeout."""
        spent = self.spent_usd()
        reserve = 0.0
        if next_job:
            reserve = timeout_seconds(self.backend.settings["job_timeout"]) * self.price_per_hour / 3600
        if spent + reserve > self.budget_usd:
            raise RunStopped(
                f"budget_limit ${self.budget_usd:.2f}: ${spent:.2f} used, ${reserve:.2f} needed for a new Job"
            )

    def plan(self, record_ids: list[str]) -> tuple[str, list[str]]:
        """Images first. Audio starts once every requested record has its image."""
        drawn = set(finished_images(self.out_dir, record_ids))
        undrawn = [record_id for record_id in record_ids if record_id not in drawn]
        return ("image", undrawn) if undrawn else ("audio", list(record_ids))

    def submit(self, record_ids: list[str], records: dict[str, dict], purpose: str, stage: str) -> str:
        del purpose
        self.check_budget(next_job=True)
        label = f"j{len(self.state.data['jobs']) + 1:02d}-{stage}"
        rows = [records[record_id] for record_id in record_ids]
        return submit_rows(self.backend, self.backend.run_dir, label, rows, stage)

    def status(self, job_id: str) -> dict:
        return self._read(lambda: self.backend.status(job_id))

    async def poll(self, job_id: str) -> dict:
        if self.checks >= self.max_checks:
            raise RunStopped(f"poll_limit {self.max_checks} checks")
        self.checks += 1
        if job_id in self._polled:
            await asyncio.sleep(self.poll_s)
        self._polled.add(job_id)
        info = self.status(job_id)
        # Sync after the status: a Job that just ended has already written its last files.
        self.sync()
        if info["status"] not in TERMINAL:
            self.check_budget()
        return info

    def cancel(self, job_id: str) -> dict:
        info = self._read(lambda: self.backend.cancel(job_id))
        try:
            self.gpu_seconds()  # save the Job time now: a cancelled Job can have no finish time later
        except (RuntimeError, OSError, ValueError) as exc:
            print(f"Job time of {job_id} not saved yet: {exc}", flush=True)
        return info
