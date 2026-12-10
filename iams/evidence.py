"""Result files that say where their numbers came from.

Every result carries a status:

- ACTUAL:  measured on a live run on Nebius. Only live code paths write it.
- MOCK:    produced offline by tests or dry runs with fake GPUs or scripted LLMs. Not a result.
- PENDING: a template waiting for a live run.

A MOCK result can't be written into a homework results/ folder, and its file name must say MOCK,
so a simulated number can't be mistaken for a homework answer.
"""

from __future__ import annotations

import csv
import json
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path


class Status(StrEnum):
    ACTUAL = "ACTUAL"
    MOCK = "MOCK"
    PENDING = "PENDING"


RESULTS_DIR_NAMES = {"results"}


def now_utc() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _check_destination(path: Path, status: Status) -> None:
    in_results = any(part in RESULTS_DIR_NAMES for part in path.parent.parts)
    if status is Status.MOCK:
        if in_results:
            raise ValueError(f"MOCK results can't go into a results/ folder: {path}")
        if "MOCK" not in path.name.upper():
            raise ValueError(f"A MOCK result file needs MOCK in its name: {path.name}")


def write_result(path: str | Path, status: Status | str, data: dict, *, source: str) -> Path:
    """Write one JSON result with its status, the time and what produced it."""
    path = Path(path)
    status = Status(status)
    _check_destination(path, status)
    record = {
        "status": status.value,
        "recorded_at_utc": now_utc(),
        "source": source,
        **({"warning": "SIMULATED: not a homework result"} if status is Status.MOCK else {}),
        "data": data,
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(record, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    return path


def read_result(path: str | Path) -> dict:
    record = json.loads(Path(path).read_text(encoding="utf-8"))
    Status(record["status"])  # raises on a file without a valid status
    return record


def write_rows_csv(path: str | Path, status: Status | str, rows: list[dict]) -> Path:
    """Write per-asset rows as CSV; every row gets the status column first."""
    path = Path(path)
    status = Status(status)
    _check_destination(path, status)
    if not rows:
        raise ValueError("No rows to write")
    fields = ["status", *[k for k in rows[0] if k != "status"]]
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        for row in rows:
            writer.writerow({"status": status.value, **row})
    return path
