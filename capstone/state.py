"""Persisted run state: job IDs, finished records, and resume fingerprints."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path


class RunStopped(RuntimeError):
    """A hard limit was reached. The run must end and cancel its Jobs."""


def write_json(path: Path, data: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


class RunState:
    def __init__(self, path: Path, run_id: str, record_ids: list[str]) -> None:
        self.path = path
        if path.is_file():
            self.data = read_json(path)
            if self.data.get("run_id") != run_id:
                raise ValueError("saved state belongs to a different run")
        else:
            self.data = {
                "run_id": run_id,
                "record_ids": record_ids,
                "jobs": [],
                "finished": [],
                "interrupted": False,
                "fingerprints_before_resume": {},
                "regenerated": [],
            }
            self.save()

    def save(self) -> None:
        write_json(self.path, self.data)

    def add_job(self, job_id: str, record_ids: list[str], purpose: str, stage: str | None = None) -> None:
        job = {"job_id": job_id, "record_ids": record_ids, "purpose": purpose, "status": "submitted"}
        if stage:
            job["stage"] = stage
            job["submitted_at"] = datetime.now(UTC).isoformat()
        self.data["jobs"].append(job)
        self.save()

    def set_job_status(self, job_id: str, status: str) -> None:
        for job in self.data["jobs"]:
            if job["job_id"] == job_id:
                job["status"] = status
        self.save()

    def mark_finished(self, record_ids: list[str]) -> None:
        finished = list(dict.fromkeys([*self.data["finished"], *record_ids]))
        self.data["finished"] = finished
        self.save()

    def missing(self) -> list[str]:
        done = set(self.data["finished"])
        return [record_id for record_id in self.data["record_ids"] if record_id not in done]

    def job(self, job_id: str) -> dict:
        for job in self.data["jobs"]:
            if job["job_id"] == job_id:
                return job
        raise KeyError(job_id)
