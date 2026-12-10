"""Offline test setup. Nothing here reaches the network: Nebius, the bucket and Token Factory
are replaced by fakes and scripted (MOCK) models. Every simulated result is MOCK."""

from __future__ import annotations

import os
import sys
import types
from pathlib import Path

import nbformat
import pytest

ROOT = Path(__file__).resolve().parents[1]
HW1 = ROOT / "homework-01"
HW2 = ROOT / "homework-02"
AGENT = ROOT / "industrial-media-agent"
COURSE = ROOT.parent / "production-ai-agents-for-media-generation"  # optional: the official repo

for p in (ROOT, HW1, HW2, AGENT):
    sys.path.insert(0, str(p))

os.environ.setdefault("PYDANTIC_AI_NO_BANNER", "1")


@pytest.fixture(autouse=True)
def offline_env(monkeypatch):
    """No test may run live: no live switch and no real credentials in the environment."""
    monkeypatch.setenv("IAMS_ALLOW_LIVE", "0")
    monkeypatch.setenv("NEBIUS_API_KEY", "MOCK-not-a-key")
    monkeypatch.delenv("BUCKET", raising=False)


def notebook(path: Path):
    return nbformat.read(path, as_version=4)


def cell_source(path: Path, anchor: str) -> str:
    found = [c.source for c in notebook(path).cells if c.cell_type == "code" and anchor in c.source]
    assert len(found) == 1, f"{path.name}: expected one cell with {anchor!r}, found {len(found)}"
    return found[0]


def exec_cells(path: Path, anchors: list[str], namespace: dict) -> dict:
    """Run the notebook's own code cells (found by anchor) in namespace, in the given order."""
    for anchor in anchors:
        # dont_inherit: run the cell as Jupyter would, without this file's __future__ imports
        exec(compile(cell_source(path, anchor), f"{path.name}:{anchor[:30]}", "exec", dont_inherit=True),
             namespace)
    return namespace


class FakeJob:
    """Stands in for nebius_serverless.Job: records what would have been created, starts nothing."""

    created: list[FakeJob] = []
    end_state = "COMPLETED"
    end_states: list[str] = []  # per Job, in order; falls back to end_state
    state_code = None  # e.g. "Preempted"
    hang = False

    def __init__(self, **spec):
        self.spec = spec
        self.name = spec.get("name")
        self.id = None
        self.status = None
        self.record = None
        self.cancelled = False

    def create(self, **_):
        self.id = f"MOCK-job-{len(FakeJob.created)}"
        self.status = "PROVISIONING"
        FakeJob.created.append(self)
        return self

    def wait(self, *_, **__):
        if FakeJob.hang:
            raise RuntimeError("MOCK: the run broke while the Job was running")
        index = FakeJob.created.index(self)
        self.status = FakeJob.end_states[index] if index < len(FakeJob.end_states) else FakeJob.end_state
        details = {"code": FakeJob.state_code} if self.status == "ERROR" and FakeJob.state_code else None
        self.record = {"metadata": {"created_at": "2026-12-10T10:00:00.000000000Z"},
                       "status": {"state": self.status, "started_at": "2026-12-10T10:02:30.5Z",
                                  "state_details": details}}
        return self.record

    def get(self, **_):
        return self.record or {}

    def cancel(self, **_):
        self.cancelled = True
        self.status = "CANCELLED"
        return {}


class FakeEndpoint:
    """Stands in for nebius_serverless.Endpoint."""

    created: list[FakeEndpoint] = []

    def __init__(self, **spec):
        self.spec = spec
        self.id = None
        self.status = None
        self.url = "https://MOCK-endpoint.invalid"
        self.token = "MOCK-token"
        self.stopped = 0
        self.deleted = False

    def create(self, **_):
        self.id = f"MOCK-endpoint-{len(FakeEndpoint.created)}"
        FakeEndpoint.created.append(self)
        return self

    def wait(self, *_, until=None, **__):
        self.status = "STOPPED" if until == "stopped" else "RUNNING"

    def start(self):
        self.status = "STARTING"

    def stop(self):
        self.stopped += 1

    def delete(self):
        self.deleted = True


@pytest.fixture
def fake_ns(monkeypatch):
    FakeJob.created = []
    FakeJob.end_state = "COMPLETED"
    FakeJob.end_states = []
    FakeJob.state_code = None
    FakeJob.hang = False
    FakeEndpoint.created = []
    module = types.SimpleNamespace(Job=FakeJob, Endpoint=FakeEndpoint)
    monkeypatch.setitem(sys.modules, "nebius_serverless", module)
    return module


async def run_cell(path: Path, anchor: str, namespace: dict):
    """Run one notebook cell as Jupyter does, top-level await included."""
    import ast
    import inspect

    code = compile(cell_source(path, anchor), f"{path.name}:{anchor[:30]}", "exec",
                   flags=ast.PyCF_ALLOW_TOP_LEVEL_AWAIT, dont_inherit=True)
    result = eval(code, namespace)
    if inspect.iscoroutine(result):
        await result
