"""The live agent command, offline: the real tools, the real LiveBackend and the real command line.

Only the outside is faked: the `nebius` and `aws` commands, the GPU workers and the language
model. Nothing here is a Nebius result."""

from __future__ import annotations

import csv
import io
import json
import shutil
import signal
import subprocess
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from conftest import ROOT

sys.path.insert(0, str(ROOT / "capstone"))

import run as capstone_run  # noqa: E402
import studio_agent  # noqa: E402
from backend import PNG_1X1, write_mock_wav  # noqa: E402
from iams.safety import CONFIRM_PHRASE, LiveRunRefused  # noqa: E402
from iams.scripted import last_retry, retries, scripted_model, text, tool, tool_returns  # noqa: E402
from media import fingerprint  # noqa: E402

LIMITS = capstone_run.SETTINGS.get("agent_run", {})
BUCKET = "fake-bucket"
ENDED = {"COMPLETED", "FAILED", "CANCELLED"}


class FakeCloud:
    """The `nebius` and `aws` commands on a local folder. Any other command fails the test."""

    def __init__(self, remote: Path) -> None:
        self.remote = remote
        self.calls: list[list[str]] = []
        self.jobs: dict[str, dict] = {}
        self.written: list[str] = []
        self.per_poll = 2  # files a running Job writes between two status reads
        self.fail_after: dict[int, int] = {}  # Job number: files it writes before it fails
        self.interrupt_in_job = 0  # Job number whose second status read is hit by Ctrl+C
        self.age = timedelta(0)

    def __call__(self, command, **kwargs):
        command = [str(part) for part in command]
        self.calls.append(command)
        handler = {"nebius": self.nebius, "aws": self.aws}[command[0]]
        return subprocess.CompletedProcess(command, 0, stdout=handler(command[1:]), stderr="")

    def nebius(self, args: list[str]) -> str:
        if args[:2] == ["profile", "current"]:
            return "fake-profile"
        if args[:3] == ["config", "get", "parent-id"]:
            return "fake-project"
        if args[:3] == ["storage", "bucket", "get-by-name"]:
            return json.dumps({"metadata": {"id": "fake-bucket-id"}, "status": {"region": "eu-north1"}})
        if args[:4] == ["ai", "job", "operation", "list"]:
            ended = self.jobs[args[args.index("--resource-id") + 1]]["finished_at"]
            return json.dumps({"operations": [{"description": "Cancel Job", "finished_at": ended}]})
        action, rest = args[2], args[3:]
        assert args[:2] == ["ai", "job"]
        if action == "create":
            return self.create(rest)
        job = self.jobs[rest[0]]
        if action == "cancel":
            if job["state"] not in ENDED:
                self.end(job, "CANCELLED")
            return ""
        assert action == "get"
        self.work(job)
        return json.dumps(
            {
                "metadata": {"created_at": job["created_at"]},
                # Nebius gives no finish time for a cancelled Job.
                "status": {
                    "state": job["state"],
                    "finished_at": job["finished_at"] if job["state"] != "CANCELLED" else None,
                },
            }
        )

    def create(self, args: list[str]) -> str:
        if "--dry-run" in args:
            return ""
        assert "--async" in args
        assert not [job for job in self.jobs.values() if job["state"] not in ENDED], "two Jobs at once"
        files = [args[i + 1] for i, part in enumerate(args) if part == "--inject-file"]
        request = json.loads(Path(files[1].removesuffix(":/job/request.json")).read_text(encoding="utf-8"))
        job_id = f"fakejob-{len(self.jobs) + 1}"
        self.jobs[job_id] = {
            "number": len(self.jobs) + 1,
            "stage": "audio" if "audio_worker.py" in files[0] else "image",
            "rows": self.path(request["records"]),
            "out": self.path(request["out"]),
            "state": "RUNNING",
            "polls": 0,
            "wrote": 0,
            "created_at": (datetime.now(UTC) - self.age).isoformat(),
            "finished_at": None,
        }
        return json.dumps({"resource_id": job_id})

    def path(self, mounted: str) -> Path:
        return self.remote / mounted.removeprefix("/data/")

    def end(self, job: dict, state: str) -> None:
        job["state"] = state
        job["finished_at"] = datetime.now(UTC).isoformat()

    def work(self, job: dict) -> None:
        """Write a few files as the GPU workers do, and skip the ones that are there."""
        if job["state"] in ENDED:
            return
        job["polls"] += 1
        if job["number"] == self.interrupt_in_job and job["polls"] >= 2:
            if job["polls"] == 2:
                raise KeyboardInterrupt
            return
        with job["rows"].open(newline="", encoding="utf-8") as stream:
            ids = [row["id"] for row in csv.DictReader(stream)]
        name = "image.png" if job["stage"] == "image" else "audio.wav"
        todo = [record_id for record_id in ids if not (job["out"] / "assets" / record_id / name).is_file()]
        for record_id in todo[: self.per_poll]:
            if job["wrote"] == self.fail_after.get(job["number"]):
                return self.end(job, "FAILED")
            folder = job["out"] / "assets" / record_id
            folder.mkdir(parents=True, exist_ok=True)
            if job["stage"] == "image":
                (folder / name).write_bytes(PNG_1X1)
            else:
                assert (folder / "image.png").is_file(), "audio Job started before its image"
                write_mock_wav(folder / name)
                done = {"id": record_id, "asset_s": 2.0, "job": job["number"]}
                (folder / "done.json").write_text(json.dumps(done), encoding="utf-8")
            job["wrote"] += 1
            self.written.append(f"{record_id}/{name}")
        if len(todo) <= self.per_poll:
            self.end(job, "COMPLETED")

    def aws(self, args: list[str]) -> str:
        prefix = f"s3://{BUCKET}/"

        def local(value: str) -> Path:
            return self.remote / value.removeprefix(prefix) if value.startswith(prefix) else Path(value)

        source, target = local(args[2]), local(args[3])
        if args[1] == "sync":
            if source.is_dir():
                shutil.copytree(source, target, dirs_exist_ok=True)
        else:
            assert args[1] == "cp"
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, target)
        return ""

    def created(self) -> list[tuple[str, list[str]]]:
        found = []
        for job in self.jobs.values():
            with job["rows"].open(newline="", encoding="utf-8") as stream:
                found.append((job["stage"], [row["id"] for row in csv.DictReader(stream)]))
        return found


def careful(messages, info):
    """A scripted model that knows only what the tools returned, as a real one does."""
    seen = tool_returns(messages, "missing_records")
    parts = [part for message in messages for part in message.parts if getattr(part, "tool_name", None)]
    last = parts[-1] if parts else None
    if last is None:
        return [tool("missing_records")]
    if last.tool_name == "missing_records":
        if seen[-1]["active_jobs"]:
            return [tool("check_media_job", job_id=seen[-1]["active_jobs"][0])]
        if not seen[-1]["missing"]:
            return [text("The batch is complete.")]
        checks = tool_returns(messages, "check_media_job")
        failed = checks and checks[-1]["status"] != "COMPLETED"
        return [tool("resume_missing_job" if failed else "submit_media_job")]
    if last.content.get("active", "stage" in last.content):
        return [tool("check_media_job", job_id=last.content["job_id"])]
    return [tool("missing_records")]


def test_live_model_is_the_token_factory_one_from_settings():
    model = studio_agent.live_agent_model(LIMITS)
    assert [item.model_name for item in model.models] == [LIMITS["model"], LIMITS["fallback_model"]]
    assert {str(item.base_url) for item in model.models} == {"https://api.tokenfactory.nebius.com/v1/"}


@pytest.fixture
def cloud(tmp_path, monkeypatch):
    """A fake cloud, a temporary capstone folder and every live opt-in in place."""
    fake = FakeCloud(tmp_path / "remote")
    home = tmp_path / "capstone"
    home.mkdir()
    shutil.copytree(ROOT / "capstone" / "data", home / "data")
    monkeypatch.setattr(capstone_run, "HERE", home)
    monkeypatch.setattr(capstone_run, "load_dotenv", lambda path: None)
    monkeypatch.setattr(subprocess, "run", fake)
    monkeypatch.setattr(shutil, "which", lambda name: f"/fake/{name}")
    monkeypatch.setenv("IAMS_ALLOW_LIVE", "1")
    monkeypatch.setenv("BUCKET", BUCKET)
    monkeypatch.setitem(LIMITS, "poll_s", 0)
    fake.home = home
    return fake


def command(monkeypatch, *extra: str, policy=careful, typed=CONFIRM_PHRASE + "\n") -> None:
    monkeypatch.setattr(sys, "stdin", io.StringIO(typed))
    monkeypatch.setattr(
        capstone_run, "live_agent_model", lambda limits: scripted_model(policy), raising=False
    )
    monkeypatch.setattr(sys, "argv", ["run.py", "--live", "--stage", "agent", "--price-per-hour", "1.2", *extra])
    capstone_run.main()


def saved(cloud) -> tuple[str, dict]:
    (path,) = (cloud.home / "runs").glob("*/state.json")
    return path.parent.name, json.loads(path.read_text(encoding="utf-8"))


def test_agent_starts_the_image_job_then_the_audio_job(cloud, monkeypatch):
    command(monkeypatch, "--sample")
    run_id, state = saved(cloud)
    ids = ["r001", "r002", "r003"]
    assert run_id.startswith("agent-")
    assert cloud.created() == [("image", ids), ("audio", ids)]
    assert [(job["job_id"], job["stage"], job["status"]) for job in state["jobs"]] == [
        ("fakejob-1", "image", "COMPLETED"),
        ("fakejob-2", "audio", "COMPLETED"),
    ]
    assert state["finished"] == ids
    assert state["interrupted"] is False
    summary = json.loads((cloud.home / "outputs" / run_id / "summary.json").read_text(encoding="utf-8"))
    assert summary["finished"] == 3
    assert summary["status"] == "ACTUAL-agent-media-pending-judge"
    assert summary["driver"] == "PydanticAI agent tools"
    assert summary["agent_usage"]["tool_calls"] > 4
    assert not list((cloud.home / "runs").glob("*/agent.lock"))


def test_interrupt_then_a_new_process_resumes_only_unfinished_records(cloud, monkeypatch):
    cloud.per_poll = 1
    cloud.interrupt_in_job = 2
    with pytest.raises(KeyboardInterrupt):
        command(monkeypatch, "--sample")
    run_id, state = saved(cloud)
    assert cloud.jobs["fakejob-2"]["state"] == "CANCELLED"
    assert [job["status"] for job in state["jobs"]] == ["COMPLETED", "CANCELLED"]
    assert state["finished"] == ["r001"]
    first = cloud.home / "outputs" / run_id / "assets" / "r001"
    before = fingerprint(first)

    # The second command shares no object with the first one. It reads state.json from disk.
    command(monkeypatch, "--run-id", run_id)
    _, state = saved(cloud)
    assert cloud.created()[2:] == [("audio", ["r002", "r003"])]
    assert state["finished"] == ["r001", "r002", "r003"]
    assert state["interrupted"] is True
    assert state["fingerprints_before_resume"]["r001"] == before == fingerprint(first)
    assert state["regenerated"] == []
    assert len(cloud.written) == len(set(cloud.written)) == 6


@pytest.mark.parametrize("number", [signal.SIGINT, signal.SIGTERM])
@pytest.mark.parametrize("moment", ["create", "work"])
def test_signal_cancels_the_job_even_during_a_submit(cloud, monkeypatch, number, moment):
    cloud.per_poll = 0
    original = getattr(cloud, moment)
    sent = []

    def send_signal(argument):
        result = original(argument)
        if cloud.jobs and not sent:
            sent.append(number)
            signal.raise_signal(number)
        return result

    monkeypatch.setattr(cloud, moment, send_signal)
    with pytest.raises(KeyboardInterrupt):
        command(monkeypatch, "--sample")
    assert sent
    assert [job["state"] for job in cloud.jobs.values()] == ["CANCELLED"]
    assert [job["status"] for job in saved(cloud)[1]["jobs"]] == ["CANCELLED"]


def test_full_batch_resumes_after_a_failed_image_job(cloud, monkeypatch):
    cloud.per_poll = 20
    cloud.fail_after = {1: 8}
    command(monkeypatch)
    _, state = saved(cloud)
    created = cloud.created()
    assert [(stage, len(ids)) for stage, ids in created] == [("image", 100), ("image", 92), ("audio", 100)]
    assert created[1][1][0] == "r009"
    assert [job["purpose"] for job in state["jobs"]] == ["generate", "resume", "generate"]
    assert len(state["finished"]) == 100
    assert len(cloud.written) == len(set(cloud.written)) == 200


def test_changed_finished_file_fails_the_run(cloud, monkeypatch):
    cloud.per_poll = 1
    cloud.fail_after = {2: 1}
    write = cloud.work

    def redraw(job):
        write(job)
        if job["number"] == 3:
            (job["out"] / "assets" / "r001" / "image.png").write_bytes(b"other" + PNG_1X1)

    cloud.work = redraw
    with pytest.raises(SystemExit, match="finished files changed"):
        command(monkeypatch, "--sample")
    assert saved(cloud)[1]["regenerated"] == ["r001"]


def test_duplicate_submit_is_refused_while_a_job_is_active(cloud, monkeypatch):
    cloud.per_poll = 1
    refused = []

    def eager(messages, info):
        refused[:] = retries(messages, "submit_media_job")
        if not tool_returns(messages, "submit_media_job"):
            return [tool("submit_media_job"), tool("submit_media_job")]
        if last_retry(messages):
            return [tool("missing_records")]
        return careful(messages, info)

    command(monkeypatch, "--sample", policy=eager)
    assert len(refused) == 1
    assert "fakejob-1 is still active" in str(refused[0].content)
    assert [stage for stage, _ in cloud.created()] == ["image", "audio"]


def test_agent_cannot_stop_while_records_are_missing(cloud, monkeypatch):
    with pytest.raises(SystemExit, match="agent stopped early, records unfinished"):
        command(monkeypatch, "--sample", policy=lambda messages, info: [text("All done.")])
    assert cloud.jobs == {}


def test_budget_is_checked_before_a_job_is_created(cloud, monkeypatch, capsys):
    # A 20-minute Job at $1.20 per hour can cost $0.40.
    with pytest.raises(SystemExit, match="records unfinished"):
        command(monkeypatch, "--sample", "--budget-usd", "0.39")
    assert cloud.jobs == {}
    assert "budget_limit $0.39" in capsys.readouterr().out


def test_budget_counts_jobs_of_an_earlier_process(cloud, monkeypatch, capsys):
    cloud.per_poll = 1
    cloud.age = timedelta(minutes=20)
    cloud.interrupt_in_job = 1
    with pytest.raises(KeyboardInterrupt):
        command(monkeypatch, "--sample", "--budget-usd", "0.75")
    run_id, state = saved(cloud)
    assert state["jobs"][0]["seconds"] == pytest.approx(1200, abs=30)
    with pytest.raises(SystemExit, match="records unfinished"):
        command(monkeypatch, "--run-id", run_id)
    assert len(cloud.jobs) == 1
    assert "budget_limit $0.75: $0.40 used, $0.40 needed" in capsys.readouterr().out


def test_running_job_over_budget_is_cancelled(cloud, monkeypatch):
    cloud.per_poll = 0
    cloud.age = timedelta(hours=1)
    with pytest.raises(SystemExit, match="agent stopped early"):
        command(monkeypatch, "--sample")
    assert [job["state"] for job in cloud.jobs.values()] == ["CANCELLED"]


@pytest.mark.parametrize(
    ("limit", "message"),
    [("max_checks", "poll_limit 1"), ("request_limit", "request_limit of 1"), ("tool_calls_limit", "tool_calls_limit of 1")],
)
def test_limits_end_the_run_and_cancel_the_job(cloud, monkeypatch, capsys, limit, message):
    cloud.per_poll = 0
    monkeypatch.setitem(LIMITS, limit, 1)

    def submit_first(messages, info):
        return careful(messages, info) if messages[1:] else [tool("submit_media_job")]

    with pytest.raises(SystemExit, match="agent stopped early"):
        command(monkeypatch, "--sample", policy=submit_first)
    assert [job["state"] for job in cloud.jobs.values()] == ["CANCELLED"]
    assert message in capsys.readouterr().out


def test_job_limit_stops_repeated_failures(cloud, monkeypatch, capsys):
    monkeypatch.setitem(LIMITS, "max_jobs", 2)
    cloud.fail_after = {1: 0, 2: 0}
    with pytest.raises(SystemExit, match="records unfinished"):
        command(monkeypatch, "--sample")
    assert [job["state"] for job in cloud.jobs.values()] == ["FAILED", "FAILED"]
    assert "job_limit 2" in capsys.readouterr().out


def test_job_missing_from_saved_state_is_found_by_its_receipt(cloud, monkeypatch):
    cloud.per_poll = 1
    add_job = studio_agent.RunState.add_job

    def crash(*args, **kwargs):
        raise MemoryError

    monkeypatch.setattr(studio_agent.RunState, "add_job", crash)
    with pytest.raises(MemoryError):
        command(monkeypatch, "--sample")
    run_id, state = saved(cloud)
    assert state["jobs"] == []
    assert cloud.jobs["fakejob-1"]["state"] == "RUNNING"

    monkeypatch.setattr(studio_agent.RunState, "add_job", add_job)
    command(monkeypatch, "--run-id", run_id)
    assert [job["purpose"] for job in saved(cloud)[1]["jobs"]] == ["recovered", "generate"]
    assert [stage for stage, _ in cloud.created()] == ["image", "audio"]


def test_no_live_switch_or_phrase_means_no_cloud_call(cloud, monkeypatch):
    for typed in ("yes\n", ""):  # a wrong phrase, and no terminal to ask in
        with pytest.raises(LiveRunRefused):
            command(monkeypatch, "--sample", typed=typed)
    monkeypatch.setenv("IAMS_ALLOW_LIVE", "0")
    with pytest.raises(LiveRunRefused):
        command(monkeypatch, "--sample")
    monkeypatch.setattr(sys, "argv", ["run.py", "--stage", "agent", "--sample"])
    capstone_run.main()
    assert cloud.calls == []
    assert not (cloud.home / "runs").exists()


@pytest.mark.parametrize(
    "extra",
    [
        ["--run-id", "cap-20261226-071128"],
        ["--run-id", "../evidence"],
        ["--run-id", "agent-20261229-000000"],
        ["--budget-usd", "2.01"],
        ["--budget-usd", "nan"],
        ["--price-per-hour", "0"],
    ],
)
def test_bad_run_id_budget_or_price_is_refused(cloud, monkeypatch, extra):
    with pytest.raises(SystemExit):
        command(monkeypatch, *extra)
    assert cloud.calls == []


def test_two_processes_cannot_drive_one_run(cloud, monkeypatch):
    cloud.interrupt_in_job = 1
    cloud.per_poll = 1
    with pytest.raises(KeyboardInterrupt):
        command(monkeypatch, "--sample")
    run_id, _ = saved(cloud)
    (cloud.home / "runs" / run_id / "agent.lock").touch()
    calls = len(cloud.calls)
    with pytest.raises(SystemExit, match="agent.lock exists"):
        command(monkeypatch, "--run-id", run_id)
    assert len(cloud.calls) == calls


@pytest.mark.parametrize("sample", [True, False])
def test_fixed_batch_command_still_works(cloud, monkeypatch, sample):
    cloud.per_poll = 8
    monkeypatch.setattr(capstone_run.time, "sleep", lambda seconds: None)
    capstone_run.live_generate(1.2, sample=sample)
    run_id, state = saved(cloud)
    assert run_id.startswith("cap-")
    assert len(state["finished"]) == (3 if sample else 100)
    assert len(state["jobs"]) == (2 if sample else 4)
    assert state["regenerated"] == []
    assert len(cloud.written) == len(set(cloud.written))
