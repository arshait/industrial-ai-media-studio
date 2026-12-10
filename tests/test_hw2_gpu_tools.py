"""Homework 2 Q1-Q3 control flow, on the notebook's own cells, with fake GPUs and MOCK models.

These tests check behaviour: validation, ModelRetry, no Job for a refused call, tool-call
recording, cleanup in finally. The scripted agents deliberately don't follow the homework's
path, and nothing here predicts or produces a homework answer.
"""

import json
import os
import time
from datetime import datetime
from pathlib import Path

import pytest
from pydantic_ai import Agent, ModelRetry

from conftest import HW2, FakeEndpoint, FakeJob, exec_cells, run_cell
from hw2_evidence import RecordingCallback
from iams.scripted import final, last_retry, retries, scripted_model, text, tool, tool_returns

NB = HW2 / "gpu_tools.ipynb"


def fake_s3(*args):
    _cp, _src, dst = args
    dst = Path(dst)
    if dst.name == "metrics.json":
        dst.write_text(json.dumps({"kind": "images", "load_s": 0.0, "latency_s": [0.0], "status": "MOCK"}))
    else:
        dst.write_bytes(b"MOCK-not-an-image")


@pytest.fixture
def job_tool(fake_ns, monkeypatch, tmp_path):
    monkeypatch.setenv("BUCKET", "MOCK-bucket")
    monkeypatch.chdir(tmp_path)  # the tool writes out/jobs/ in the working directory
    ns = {"os": os, "time": time, "Path": Path, "datetime": datetime, "CODE": HW2,
          "ModelRetry": ModelRetry, "ns": fake_ns}
    exec_cells(NB, ["IDEA = (", "options = []  # (path, prompt)", "def generate_keyframe_options(prompts"], ns)
    ns["s3"] = fake_s3  # after the cell's own `from gpu_utils import s3`: no AWS call
    return ns


@pytest.mark.parametrize("n", [0, 5, 6, 10])
def test_out_of_range_prompts_raise_modelretry_and_start_no_job(job_tool, n):
    with pytest.raises(ModelRetry, match="between 1 and 4"):
        job_tool["generate_keyframe_options"]([f"MOCK prompt {i}" for i in range(n)])
    assert FakeJob.created == [] and job_tool["options"] == [] and job_tool["job_runs"] == []


def test_valid_call_is_one_spot_h100_job_with_the_official_settings(job_tool):
    paths = job_tool["generate_keyframe_options"](["MOCK a", "MOCK b", "MOCK c"])
    assert len(FakeJob.created) == 1
    spec = FakeJob.created[0].spec
    assert spec["gpu"] == "h100" and spec["pricing"] == "spot" and spec["timeout"] == "1h"
    assert spec["image"] == "docker.io/mnrozhkov/santa-worker:v0.1.0"
    request = json.loads(Path(spec["inject_files"][1].rsplit(":", 1)[0]).read_text())
    assert (request["width"], request["height"]) == (832, 480)
    assert len(paths) == 3 and len(job_tool["options"]) == 3
    run = job_tool["job_runs"][0]
    assert run["n_images"] == 3 and run["seconds"] >= 0


def test_preempted_job_is_created_once_more_only_once(job_tool):
    FakeJob.end_state, FakeJob.state_code = "ERROR", "Preempted"
    with pytest.raises(RuntimeError, match="ended ERROR"):
        job_tool["generate_keyframe_options"](["MOCK a"])
    assert len(FakeJob.created) == 2


def test_failed_job_is_not_retried(job_tool):
    FakeJob.end_state = "FAILED"
    with pytest.raises(RuntimeError, match="ended FAILED"):
        job_tool["generate_keyframe_options"](["MOCK a"])
    assert len(FakeJob.created) == 1


async def test_job_agent_recovers_from_modelretry_and_counts_calls(job_tool, capsys):
    def policy(messages, info):  # MOCK: 6 prompts, refused; then 3 prompts
        done = tool_returns(messages, "generate_keyframe_options")
        if done:
            return [final(info, done[-1])]
        if last_retry(messages):
            return [tool("generate_keyframe_options", prompts=["MOCK x", "MOCK y", "MOCK z"])]
        return [tool("generate_keyframe_options", prompts=[f"MOCK {i}" for i in range(6)])]

    job_tool.update(Agent=Agent, model=scripted_model(policy, "job-agent"), RecordingCallback=RecordingCallback)
    exec_cells(NB, ['job_instructions = """', "def cancel_job(job)"], job_tool)
    assert "Write 6 different prompts" in job_tool["job_instructions"]
    await run_cell(NB, "q2_callback = RecordingCallback(job_agent)", job_tool)

    callback = job_tool["q2_callback"]
    assert callback.count == 2 and callback.names() == ["generate_keyframe_options"] * 2
    assert len(callback.calls[0]["args"]["prompts"]) == 6  # the refused call is a TOOL CALL too
    assert len(FakeJob.created) == 1 and len(job_tool["options"]) == 3
    assert capsys.readouterr().out.count("TOOL CALL (job_agent)") == 2


async def test_run_that_breaks_still_cancels_the_running_job(job_tool):
    FakeJob.hang = True

    def policy(messages, info):
        return [tool("generate_keyframe_options", prompts=["MOCK a"])]

    job_tool.update(Agent=Agent, model=scripted_model(policy, "job-agent"), RecordingCallback=RecordingCallback)
    exec_cells(NB, ['job_instructions = """', "def cancel_job(job)"], job_tool)
    with pytest.raises(RuntimeError, match="MOCK: the run broke"):
        await run_cell(NB, "q2_callback = RecordingCallback(job_agent)", job_tool)
    assert FakeJob.created[0].cancelled  # finally: cancel_job(job)


class FakeImageGenerator:
    fail = False

    def __init__(self, endpoint, model, token=None, size="1024x1024"):
        self.size = size

    def generate_image_tool(self, prompt):
        if FakeImageGenerator.fail:
            raise RuntimeError("MOCK: the image request failed")
        return f"out/quickstart/MOCK-{self.size}.png"


@pytest.fixture
def endpoint_agent(fake_ns, monkeypatch):
    import gen

    FakeImageGenerator.fail = False
    monkeypatch.setattr(gen, "ImageGenerator", FakeImageGenerator)

    def policy(messages, info):  # MOCK: an image before the Endpoint is up, refused; then the lesson path
        if not retries(messages) and not tool_returns(messages, "start_endpoint"):
            return [tool("generate_image", prompt="MOCK bicycle")]
        if not tool_returns(messages, "start_endpoint"):
            return [tool("start_endpoint", model="sana")]
        if not tool_returns(messages, "generate_image"):
            return [tool("generate_image", prompt="MOCK bicycle")]
        if not tool_returns(messages, "stop_endpoint"):
            return [tool("stop_endpoint", model="sana")]
        return [text("MOCK keyframe: out/quickstart/MOCK.png")]

    ns = {"time": time, "Agent": Agent, "model": scripted_model(policy, "media-agent"),
          "RecordingCallback": RecordingCallback}
    exec_cells(NB, ["IDEA = (", "def start_endpoint(", "def stop_endpoint(", "def generate_image(",
                    'media_instructions = """'], ns)
    return ns


async def test_endpoint_agent_tool_calls_are_recorded(endpoint_agent, capsys):
    await run_cell(NB, "q1_callback = RecordingCallback(media_agent)", endpoint_agent)
    callback = endpoint_agent["q1_callback"]
    assert callback.names() == ["generate_image", "start_endpoint", "generate_image", "stop_endpoint"]
    assert capsys.readouterr().out.count("TOOL CALL (media_agent)") == callback.count
    endpoint = FakeEndpoint.created[0]
    assert endpoint.spec["gpu"] == "h100" and endpoint.spec["pricing"] == "spot"
    assert endpoint_agent["images"] == [("out/quickstart/MOCK-832x480.png", "MOCK bicycle")]


async def test_endpoint_is_stopped_in_finally_when_the_run_breaks(endpoint_agent):
    FakeImageGenerator.fail = True
    with pytest.raises(RuntimeError, match="MOCK: the image request failed"):
        await run_cell(NB, "q1_callback = RecordingCallback(media_agent)", endpoint_agent)
    assert FakeEndpoint.created[0].stopped >= 1  # finally: stop_endpoints()
