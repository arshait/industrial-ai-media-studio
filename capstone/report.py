"""Per-record traces, a metrics summary and a static dashboard."""

from __future__ import annotations

import json
from pathlib import Path

from media import audio_checks, record_done
from metrics import summarize
from state import write_json


def write_traces(out_dir: Path, records: list[dict], jobs: list[dict], reviews: dict) -> Path:
    path = out_dir / "traces.jsonl"
    job_for = {}
    for job in jobs:
        for record_id in job["record_ids"]:
            job_for.setdefault(record_id, []).append(job["job_id"])
    with path.open("w", encoding="utf-8") as stream:
        for row in records:
            folder = out_dir / "assets" / row["id"]
            done = {}
            done_path = folder / "done.json"
            if done_path.is_file():
                done = json.loads(done_path.read_text(encoding="utf-8"))
            review = reviews.get(row["id"], {})
            trace = {
                "id": row["id"],
                "scene": row["scene"],
                "job_ids": job_for.get(row["id"], []),
                "finished": record_done(folder),
                "image_s": done.get("image_s"),
                "audio_s": done.get("audio_s"),
                "asset_s": done.get("asset_s"),
                "why_this_long": (
                    "asset_s is image generation plus audio generation for this record. "
                    "Job startup and model load are paid once per Job and are not inside asset_s."
                ),
                "image_verdict": review.get("image"),
                "audio_verdict": review.get("audio"),
                "why_this_cost": (
                    "GPU cost is Job elapsed seconds times the spot price, split across finished "
                    "records. Judge cost is Token Factory tokens for this record."
                ),
                "mock": bool(done.get("mock")),
            }
            stream.write(json.dumps(trace) + "\n")
    return path


def local_reviews(out_dir: Path, records: list[dict], image_reviews: dict | None = None) -> dict:
    reviews = {}
    image_reviews = image_reviews or {}
    for row in records:
        folder = out_dir / "assets" / row["id"]
        audio = audio_checks(folder / "audio.wav", row["narration"])
        image = image_reviews.get(row["id"], {})
        reviews[row["id"]] = {
            "image": image.get("verdict") or "PENDING",
            "audio": audio["verdict"],
            "audio_problems": audio["problems"],
            "image_source": image.get("source") or "pending-live-judge",
        }
    return reviews


def build_report(
    *,
    out_dir: Path,
    records: list[dict],
    state: dict,
    settings: dict,
    gpu_usd: float,
    judge_usd: float,
    reviews: dict,
    status: str,
) -> dict:
    finished = [row["id"] for row in records if record_done(out_dir / "assets" / row["id"])]
    judged = all(reviews.get(record_id, {}).get("image") in {"PASS", "RETRY"} for record_id in finished)
    accepted = [
        record_id
        for record_id in finished
        if reviews.get(record_id, {}).get("image") == "PASS"
        and reviews.get(record_id, {}).get("audio") == "PASS"
    ] if judged else []
    asset_seconds = {}
    for record_id in finished:
        done = json.loads((out_dir / "assets" / record_id / "done.json").read_text(encoding="utf-8"))
        asset_seconds[record_id] = float(done["asset_s"])
    summary = summarize(
        record_ids=[row["id"] for row in records],
        finished_ids=finished,
        accepted_ids=accepted,
        asset_seconds=asset_seconds,
        gpu_usd=gpu_usd,
        judge_usd=judge_usd,
        slo=settings["slo"],
    )
    summary["status"] = status
    summary["run_id"] = state["run_id"]
    summary["jobs"] = state["jobs"]
    summary["regenerated"] = state.get("regenerated") or []
    traces = write_traces(out_dir, records, state["jobs"], reviews)
    summary["traces"] = str(traces.name)
    write_json(out_dir / "summary.json", summary)
    write_dashboard(out_dir / "dashboard.html", summary, status)
    return summary


def write_dashboard(path: Path, summary: dict, status: str) -> None:
    slo = summary["slo"]
    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <title>Capstone run dashboard</title>
  <style>
    body {{ font-family: sans-serif; margin: 2rem; color: #1b1b1b; }}
    .card {{ border: 1px solid #ccc; padding: 1rem; margin: 0.5rem 0; }}
  </style>
</head>
<body>
  <h1>Industrial AI Media Studio capstone</h1>
  <p>Status: {status}. MOCK runs are not submission evidence.</p>
  <div class="card">Success rate: {summary["success_rate"]}</div>
  <div class="card">p95 asset time: {summary["p95_asset_s"]} s</div>
  <div class="card">Cost per accepted asset: {summary["cost_per_accepted_usd"]}</div>
  <div class="card">SLO met: {slo["met"]} (success {slo["success_met"]}, p95 {slo["p95_met"]})</div>
  <p>Open traces.jsonl for one trace per input record.</p>
</body>
</html>
"""
    path.write_text(html, encoding="utf-8")
