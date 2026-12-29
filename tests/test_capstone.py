"""Capstone offline tests. MOCK files only; nothing here is a Nebius result."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

from conftest import ROOT

CAPSTONE = ROOT / "capstone"
sys.path.insert(0, str(CAPSTONE))

import evaluate  # noqa: E402
import media  # noqa: E402
import metrics  # noqa: E402
import records  # noqa: E402
import regression  # noqa: E402
import run as capstone_run  # noqa: E402
from backend import MockBackend  # noqa: E402
from media import fingerprint, record_done  # noqa: E402
from state import RunState  # noqa: E402


def test_default_batch_has_100_unique_records():
    rows = records.build_records(100)
    records.validate(rows)
    assert len(rows) == 100
    assert rows[0]["id"] == "r001"
    assert rows[-1]["id"] == "r100"
    assert len({row["id"] for row in rows}) == 100
    assert all(row["prompt"] and row["narration"] for row in rows)


def test_sample_is_a_prefix_reviewers_can_run():
    sample = records.build_records(3)
    records.validate(sample)
    assert [row["id"] for row in sample] == ["r001", "r002", "r003"]


def test_each_record_has_a_distinct_spoken_line_and_prompt():
    rows = records.build_records(100)
    narrations = [row["narration"] for row in rows]
    prompts = [row["prompt"] for row in rows]
    assert len(set(narrations)) == 100
    assert len(set(prompts)) == 100
    assert rows[0]["narration"].startswith("Record 1.")
    assert rows[1]["narration"].startswith("Record 2.")
    assert "white background" in rows[1]["narration"]
    assert "dark steel plinth" in rows[0]["narration"]
    assert rows[0]["narration"] != rows[1]["narration"]
    assert "front port panel" in rows[0]["prompt"]
    assert "eight rectangular RJ45 jacks" in rows[0]["prompt"]
    assert "two smaller rectangular SFP cages" in rows[0]["prompt"]


def test_duplicate_ids_are_rejected():
    rows = records.build_records(2)
    rows[1]["id"] = rows[0]["id"]
    with pytest.raises(ValueError, match="duplicate"):
        records.validate(rows)


def test_mock_interrupt_resume_does_not_redraw_finished_records(tmp_path):
    rows = records.build_records(12)
    out = tmp_path / "out"
    backend = MockBackend(out, interrupt_after=8)
    state = RunState(tmp_path / "state.json", "MOCK-run", [row["id"] for row in rows])
    job = backend.submit([row["id"] for row in rows], {row["id"]: row for row in rows}, "generate")
    state.add_job(job, [row["id"] for row in rows], "generate")
    status = backend.advance(job)
    assert status["status"] == "CANCELLED"
    finished = [record_id for record_id in state.data["record_ids"] if record_done(out / "assets" / record_id)]
    assert len(finished) == 8
    before = {record_id: fingerprint(out / "assets" / record_id) for record_id in finished}
    missing = [record_id for record_id in state.data["record_ids"] if record_id not in finished]
    resume = backend.submit(missing, {row["id"]: row for row in rows}, "resume")
    backend.advance(resume)
    after = [record_id for record_id in state.data["record_ids"] if record_done(out / "assets" / record_id)]
    assert after == state.data["record_ids"]
    assert {record_id: fingerprint(out / "assets" / record_id) for record_id in finished} == before
    assert backend.generated[:8] == finished
    assert set(backend.generated[8:]) == set(missing)


@pytest.mark.asyncio
async def test_agent_simulation_uses_job_ids_and_resumes(tmp_path):
    summary = await capstone_run.simulate(tmp_path / "mock", interrupt_after=8)
    assert summary["status"] == "MOCK"
    assert summary["finished"] == 100
    assert summary["jobs"]
    assert all(job["job_id"].startswith("MOCK-job-") for job in summary["jobs"])
    assert len(summary["finished_before_interrupt"]) == 8
    state = json.loads((tmp_path / "mock" / "state.json").read_text(encoding="utf-8"))
    for record_id, prints in state["fingerprints_before_resume"].items():
        assert fingerprint(tmp_path / "mock" / "assets" / record_id) == prints
    traces = (tmp_path / "mock" / "traces.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(traces) == 100
    assert json.loads(traces[0])["id"] == "r001"
    assert (tmp_path / "mock" / "dashboard.html").is_file()


def test_empty_human_labels_are_refused(tmp_path):
    path = tmp_path / "labels.csv"
    path.write_text("id,human_image,human_audio,notes\nr001,,,\n", encoding="utf-8")
    with pytest.raises(ValueError, match="human labels are empty"):
        evaluate.read_labels(path)


def test_judge_is_compared_with_human_labels():
    labels = [
        {"id": "r001", "human_image": "PASS", "human_audio": "PASS", "notes": ""},
        {"id": "r002", "human_image": "RETRY", "human_audio": "PASS", "notes": ""},
    ]
    judge = {
        "r001": {"image": "PASS", "audio": "PASS"},
        "r002": {"image": "PASS", "audio": "RETRY"},
    }
    result = evaluate.compare(labels, judge)
    assert result["image"]["matches"] == 1
    assert result["audio"]["matches"] == 1
    assert result["image"]["majority_baseline_label"] in {"PASS", "RETRY"}


def test_slo_uses_predeclared_thresholds():
    summary = metrics.summarize(
        record_ids=["r001", "r002"],
        finished_ids=["r001", "r002"],
        accepted_ids=["r001"],
        asset_seconds={"r001": 1.0, "r002": 2.0},
        gpu_usd=0.2,
        judge_usd=0.0,
        slo={"success_rate_min": 0.95, "p95_asset_s_max": 8.0},
    )
    assert summary["success_rate"] == 1.0
    assert summary["cost_per_accepted_usd"] == 0.2
    assert summary["slo"]["met"] is True


def test_audio_check_rejects_missing_file(tmp_path):
    result = media.audio_checks(tmp_path / "missing.wav", "hello")
    assert result["verdict"] == "RETRY"


def test_dry_run_prints_placeholders_and_creates_nothing(capsys):
    capstone_run.dry_run(sample=True)
    out = capsys.readouterr().out
    assert "Dry run" in out
    assert "<NEBIUS_PROJECT_ID>" in out
    assert "hexgrad/Kokoro-82M" in out
    assert "Z-Image-Turbo" in out
    assert "vllm/vllm-omni:v0.24.0" in out


def test_live_generate_is_refused_without_the_live_switch():
    with pytest.raises(Exception):
        capstone_run.live_generate(2.0, sample=True)


def test_zimage_sample_dry_run_creates_nothing(capsys):
    import zimage_sample

    zimage_sample.dry_run()
    out = capsys.readouterr().out
    assert "dry run" in out
    assert "Tongyi-MAI/Z-Image-Turbo" in out
    assert "$1.00" in out


def test_zimage_sample_live_is_refused_without_the_live_switch():
    import zimage_sample

    with pytest.raises(Exception):
        zimage_sample.live_sample(2.2)


def test_regression_gate_records_layers_and_rejects_a_drop(tmp_path):
    labels = tmp_path / "labels.csv"
    labels.write_text(
        "id,human_image,human_audio,notes\n"
        + "\n".join(f"r{i:03d},RETRY,RETRY," for i in range(1, 21))
        + "\n",
        encoding="utf-8",
    )
    reviews = {
        f"r{i:03d}": {"image": "RETRY", "audio": "PASS"}
        for i in range(1, 101)
    }
    summary = {
        "status": "ACTUAL",
        "records": 100,
        "finished": 100,
        "success_rate": 1.0,
        "p95_asset_s": 1.2,
        "slo": {"met": True},
    }
    state = {
        "jobs": [{"job_id": "aijob-1"}, {"job_id": "aijob-2"}],
        "interrupted": True,
        "fingerprints_before_resume": {"r001": {"image.png": "abc"}},
        "regenerated": [],
    }
    result = regression.evaluate_gate(
        summary=summary,
        state=state,
        reviews=reviews,
        labels_path=labels,
    )
    assert result["passed"] is True
    assert result["go_nogo"]["campaign_media"] == "NO-GO"
    baseline = tmp_path / "baseline.json"
    regression.write_baseline(baseline, result["evaluation"])
    reviews["r001"]["image"] = "PASS"
    dropped = regression.evaluate_gate(
        summary=summary,
        state=state,
        reviews=reviews,
        labels_path=labels,
        baseline_path=baseline,
    )
    assert dropped["passed"] is False
    assert any("image agreement" in item for item in dropped["failures"])
