"""Homework 2 evidence: keep what the official notebooks print, and save it as ACTUAL results.

RecordingCallback is the official NamedCallback (agent_utils.py), unchanged in what it prints,
that also keeps every TOOL CALL it printed, so a count comes from the run itself.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from pydantic_ai.messages import FunctionToolCallEvent

from agent_utils import NamedCallback

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from iams.evidence import Status, write_result  # noqa: E402
from iams.safety import LIVE_ENV, LiveRunRefused, check_env  # noqa: E402

RESULTS = HERE / "results"


class RecordingCallback(NamedCallback):
    """NamedCallback that also records (tool_name, args) for every TOOL CALL line it prints."""

    def __init__(self, agent):
        super().__init__(agent)
        self.calls: list[dict] = []

    async def print_function_calls(self, ctx, event):
        if isinstance(event, FunctionToolCallEvent):
            args = event.part.args
            if isinstance(args, str):
                try:
                    args = json.loads(args)
                except json.JSONDecodeError:
                    pass
            self.calls.append({"tool": event.part.tool_name, "args": args})
        return await super().print_function_calls(ctx, event)

    @property
    def count(self) -> int:
        return len(self.calls)

    def names(self) -> list[str]:
        return [c["tool"] for c in self.calls]


def require_live_notebook(allow_live: bool, what: str, needs: list[str]) -> dict:
    """Stop a notebook's Run All here unless ALLOW_LIVE is True and IAMS_ALLOW_LIVE=1."""
    import os

    if not allow_live:
        raise LiveRunRefused(f"{what}: offline. Set ALLOW_LIVE = True in this cell to run it live.")
    if os.environ.get(LIVE_ENV) != "1":
        raise LiveRunRefused(f"{what}: set {LIVE_ENV}=1 in .env to allow paid runs.")
    report = check_env(needs)
    print(f"LIVE run allowed: {what}. Settings: {report}")
    return report


def save_actual(question: str, data: dict) -> Path:
    """Save one question's measured result as homework-02/results/hw2-<question>.json."""
    path = write_result(RESULTS / f"hw2-{question}.json", Status.ACTUAL, data,
                        source=f"homework-02 notebook, {question}")
    print(f"saved {path.relative_to(HERE)}")
    return path
