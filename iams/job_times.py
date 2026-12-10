"""Read a Job's startup time from what Nebius stored about it.

Lesson 05 defines the startup as Create -> container running: `created_at` -> `started_at`
in `nebius ai job get <job_ID> --format json`. The exact nesting of those fields in the record
isn't documented in the course, so this searches the record for them, and reports where the
number came from. If they aren't there, it returns None: the caller must not invent one.
"""

from __future__ import annotations

from datetime import datetime

CREATED_KEYS = ("created_at", "createdAt", "create_time", "createTime")
STARTED_KEYS = ("started_at", "startedAt", "start_time", "startTime")


def parse_time(value: str) -> datetime:
    text = value.strip().replace("Z", "+00:00")
    if "." in text:  # Nebius may send nanoseconds; Python parses up to microseconds
        head, _, tail = text.partition(".")
        digits = "".join(ch for ch in tail if ch.isdigit())
        zone = tail[len(digits):]
        text = f"{head}.{digits[:6]}{zone}"
    return datetime.fromisoformat(text)


def find_key(record, keys: tuple[str, ...], path: str = "") -> tuple[str, str] | None:
    """The first (path, value) whose key is in keys, depth-first."""
    if isinstance(record, dict):
        for key in keys:
            if isinstance(record.get(key), str) and record[key]:
                return f"{path}.{key}".lstrip("."), record[key]
        for key, value in record.items():
            found = find_key(value, keys, f"{path}.{key}")
            if found:
                return found
    elif isinstance(record, list):
        for i, value in enumerate(record):
            found = find_key(value, keys, f"{path}[{i}]")
            if found:
                return found
    return None


def startup_from_record(record: dict | None, worker_started_at: str | None = None) -> dict:
    """Startup seconds and their source. Fallback: the worker's own start time from metrics.json."""
    created = find_key(record or {}, CREATED_KEYS)
    started = find_key(record or {}, STARTED_KEYS)
    if created and started:
        seconds = (parse_time(started[1]) - parse_time(created[1])).total_seconds()
        return {"startup_s": seconds, "source": f"job record {created[0]} -> {started[0]}"}
    if created and worker_started_at:
        seconds = (parse_time(worker_started_at) - parse_time(created[1])).total_seconds()
        return {"startup_s": seconds,
                "source": f"job record {created[0]} -> worker metrics.json started_at"}
    return {"startup_s": None, "source": "not found: pass --startup-s from nebius ai job get"}
