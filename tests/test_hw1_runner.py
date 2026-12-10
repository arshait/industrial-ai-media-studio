"""Homework 1 runner with a fake Nebius Job and a fake bucket. Every number here is MOCK."""

import json
import subprocess
import sys

import pytest

import hw1_prompts
import run_hw1
from conftest import HW1, FakeJob
from iams.evidence import Status, read_result

MOCK_LATENCY = {"01-hero": 5.0, "02-white-studio": 1.0, "03-dark-cinematic": 1.0, "04-control-cabinet": 1.0,
                "05-smart-factory": 1.0, "06-network-infrastructure": 1.0, "07-blue-futuristic": 1.0,
                "08-rugged-environment": 1.0, "09-minimal-catalogue": 1.0, "10-trade-exhibition": 2.0}


def fake_copy(src, dst):
    if dst.name == "metrics.json":
        dst.write_text(json.dumps({"model": "MOCK", "gpu": "MOCK GPU", "load_s": 60.0,
                                   "started_at": "2026-12-10T10:02:31+00:00", "latency_s": MOCK_LATENCY}))
    else:
        dst.write_bytes(b"MOCK")


def run(fake_ns, tmp_path, **kw):
    config = hw1_prompts.load()
    return run_hw1.run_live(config, hw1_prompts.validate(config), ns=fake_ns, bucket="MOCK-bucket",
                            price_per_hour=3.6, gpu="h100", pricing="spot", run_name="MOCK-run",
                            out_dir=tmp_path / "out", results_dir=tmp_path / "mock-results",
                            copy=fake_copy, status=Status.MOCK, **kw)


def test_one_job_ten_assets_and_lesson05_costs(fake_ns, tmp_path):
    data = run(fake_ns, tmp_path)
    assert len(FakeJob.created) == 1  # one startup, one model load
    request = json.loads((tmp_path / "out" / "request.json").read_text())
    assert len(request["prompts"]) == 10 and request["width"] == 1024
    assert data["startup_s"] == pytest.approx(150.5)  # created_at -> started_at of the fake record
    assert data["median_generation_s"] == 1.0
    assert data["projected_usd_per_asset_at_n1000"] == pytest.approx(0.001 * (150.5 + 60) / 1000 + 0.001)
    record = read_result(tmp_path / "mock-results" / "MOCK-hw1-MOCK-run.json")
    assert record["status"] == "MOCK"
    assert (tmp_path / "mock-results" / "MOCK-hw1-MOCK-run-assets.csv").read_text().count("MOCK,") == 10


def test_a_job_that_breaks_is_cancelled(fake_ns, tmp_path):
    FakeJob.hang = True
    with pytest.raises(RuntimeError, match="MOCK: the run broke"):
        run(fake_ns, tmp_path)
    assert FakeJob.created[0].cancelled
    assert not (tmp_path / "mock-results").exists()  # nothing recorded


def test_preempted_job_records_nothing_and_is_not_retried(fake_ns, tmp_path):
    FakeJob.end_state, FakeJob.state_code = "ERROR", "Preempted"
    with pytest.raises(RuntimeError, match="preempted"):
        run(fake_ns, tmp_path)
    assert len(FakeJob.created) == 1 and not (tmp_path / "mock-results").exists()


def test_missing_startup_is_not_invented(fake_ns, tmp_path, monkeypatch):
    monkeypatch.setattr(FakeJob, "wait", lambda self, *a, **k: setattr(self, "status", "COMPLETED")
                        or setattr(self, "record", {"status": {"state": "COMPLETED"}}))

    def copy_without_start(src, dst):
        fake_copy(src, dst)
        if dst.name == "metrics.json":
            m = json.loads(dst.read_text())
            m.pop("started_at")
            dst.write_text(json.dumps(m))

    config = hw1_prompts.load()
    with pytest.raises(RuntimeError, match="Startup time not found"):
        run_hw1.run_live(config, hw1_prompts.validate(config), ns=sys.modules["nebius_serverless"],
                         bucket="MOCK-bucket", price_per_hour=3.6, gpu="h100", pricing="spot", run_name="MOCK-run",
                         out_dir=tmp_path / "out", results_dir=tmp_path / "mock-results",
                         copy=copy_without_start, status=Status.MOCK)


def test_offline_default_creates_nothing():
    out = subprocess.run([sys.executable, str(HW1 / "run_hw1.py"), "--run-name", "MOCK-preview"],
                         capture_output=True, text=True, timeout=120, env={**__import__("os").environ, "BUCKET": ""})
    assert out.returncode == 0, out.stderr
    assert "OFFLINE dry run: nothing is created" in out.stdout and "nebius ai job create" in out.stdout


def test_live_flag_is_refused_without_the_switch():
    out = subprocess.run([sys.executable, str(HW1 / "run_hw1.py"), "--live", "--price-per-hour", "1"],
                         capture_output=True, text=True, timeout=120,
                         env={**__import__("os").environ, "IAMS_ALLOW_LIVE": "0"})
    assert out.returncode != 0 and "IAMS_ALLOW_LIVE" in out.stderr
