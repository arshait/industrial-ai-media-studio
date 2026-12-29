"""Regression gate for one capstone run.

The gate checks the system, agent and media layers, then compares the golden-set
result with the saved baseline. The first ACTUAL run writes that baseline.
A later run fails if a required check fails or if judge agreement falls.
"""

from __future__ import annotations

import json
from pathlib import Path

from evaluate import compare, read_labels


def _fail(failures: list[str], ok: bool, message: str) -> None:
    if not ok:
        failures.append(message)


def evaluate_gate(
    *,
    summary: dict,
    state: dict,
    reviews: dict,
    labels_path: Path,
    baseline_path: Path | None = None,
) -> dict:
    failures: list[str] = []
    jobs = state.get("jobs") or []
    job_ids = [job.get("job_id") for job in jobs if job.get("job_id")]
    fingerprints = state.get("fingerprints_before_resume") or {}
    regenerated = state.get("regenerated") or []

    _fail(failures, summary.get("status") == "ACTUAL", "run status is not ACTUAL")
    _fail(failures, summary.get("finished") == summary.get("records") == 100, "batch is not 100 finished records")
    _fail(failures, bool((summary.get("slo") or {}).get("met")), "predeclared SLO is not met")
    _fail(failures, len(job_ids) >= 2, "fewer than two Job IDs are saved")
    _fail(failures, bool(state.get("interrupted")), "interrupt was not recorded")
    _fail(failures, len(fingerprints) >= 1, "resume fingerprints are missing")
    _fail(failures, regenerated == [], "resume regenerated finished records")

    missing_media = [
        record_id
        for record_id, review in reviews.items()
        if review.get("image") not in {"PASS", "RETRY"} or review.get("audio") not in {"PASS", "RETRY"}
    ]
    _fail(failures, len(reviews) == 100, "media reviews do not cover 100 records")
    _fail(failures, not missing_media, "a media review is missing a PASS or RETRY verdict")

    labels = read_labels(labels_path)
    human_eval = compare(labels, reviews)
    _fail(failures, human_eval.get("golden") == 20, "golden set is not 20 labelled records")

    baseline = None
    if baseline_path and baseline_path.is_file():
        baseline = json.loads(baseline_path.read_text(encoding="utf-8"))
        for layer in ("image", "audio"):
            previous = float(baseline[layer]["agreement"])
            current = float(human_eval[layer]["agreement"])
            _fail(
                failures,
                current + 1e-9 >= previous,
                f"{layer} agreement {current} is below the baseline {previous}",
            )

    human_image_pass = sum(1 for row in labels if row["human_image"] == "PASS")
    human_audio_pass = sum(1 for row in labels if row["human_audio"] == "PASS")
    return {
        "passed": not failures,
        "failures": failures,
        "system": {
            "finished": summary.get("finished"),
            "success_rate": summary.get("success_rate"),
            "p95_asset_s": summary.get("p95_asset_s"),
            "slo_met": bool((summary.get("slo") or {}).get("met")),
        },
        "agent": {
            "job_ids": job_ids,
            "interrupted": bool(state.get("interrupted")),
            "resume_fingerprints": len(fingerprints),
            "regenerated": regenerated,
        },
        "media": {"reviewed": len(reviews), "missing_verdicts": missing_media},
        "evaluation": human_eval,
        "baseline_compared": baseline is not None,
        "go_nogo": {
            "engineering_run": "GO" if not failures else "NO-GO",
            "campaign_media": "NO-GO" if human_image_pass == 0 or human_audio_pass == 0 else "GO",
            "reason": (
                "The engineering checks can pass while the golden-set media is still RETRY. "
                "Campaign use needs a later media pass."
            ),
        },
    }


def write_baseline(path: Path, human_eval: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(human_eval, indent=2) + "\n", encoding="utf-8")
