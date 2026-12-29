"""Compare judge verdicts with human labels. Empty labels are refused, not filled in."""

from __future__ import annotations

import csv
from pathlib import Path

ALLOWED = {"PASS", "RETRY"}


def read_labels(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as stream:
        rows = list(csv.DictReader(stream))
    if not rows:
        raise ValueError("no human labels")
    filled = []
    for row in rows:
        image = (row.get("human_image") or "").strip().upper()
        audio = (row.get("human_audio") or "").strip().upper()
        if not image and not audio:
            continue
        if image not in ALLOWED or audio not in ALLOWED:
            raise ValueError(f"{row.get('id')}: human labels must be PASS or RETRY")
        filled.append(
            {
                "id": row["id"],
                "human_image": image,
                "human_audio": audio,
                "notes": row.get("notes") or "",
            }
        )
    if not filled:
        raise ValueError(
            "human labels are empty. Label the golden set after the images and audio exist. "
            "This project does not invent human verdicts."
        )
    return filled


def compare(labels: list[dict[str, str]], judge: dict[str, dict]) -> dict:
    """Agreement and a majority-class baseline on the labelled golden set."""
    image_pairs = []
    audio_pairs = []
    missing = []
    for row in labels:
        verdicts = judge.get(row["id"])
        if not verdicts:
            missing.append(row["id"])
            continue
        image_pairs.append((row["human_image"], verdicts["image"]))
        audio_pairs.append((row["human_audio"], verdicts["audio"]))
    if missing:
        raise ValueError(f"judge verdicts missing for {missing}")

    def score(pairs: list[tuple[str, str]]) -> dict:
        matches = sum(1 for human, judged in pairs if human == judged)
        human_pass = sum(1 for human, _ in pairs if human == "PASS")
        majority = "PASS" if human_pass >= (len(pairs) - human_pass) else "RETRY"
        baseline = sum(1 for human, _ in pairs if human == majority)
        return {
            "n": len(pairs),
            "agreement": round(matches / len(pairs), 4),
            "matches": matches,
            "majority_baseline_label": majority,
            "majority_baseline_agreement": round(baseline / len(pairs), 4),
        }

    return {
        "golden": len(labels),
        "image": score(image_pairs),
        "audio": score(audio_pairs),
    }
