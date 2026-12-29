"""Capstone audio worker: one Kokoro narration per record.

Runs inside docker.io/mnrozhkov/santa-worker:v0.1.0, which already has Kokoro and
the Module 1 helpers in /app. The Job injects this file and request.json.

A record is finished only when image.png and audio.wav are both complete and
done.json exists. A later Job skips those records and does not respeak them.
"""

from __future__ import annotations

import csv
import json
import shutil
import sys
import tempfile
import time
import wave
from datetime import datetime, timezone
from pathlib import Path

PNG_END = bytes.fromhex("00000000 49454e44 ae426082")


def now() -> str:
    return datetime.now(timezone.utc).isoformat()  # noqa: UP017


def log(message: str) -> None:
    print(f"{now()} {message}", flush=True)


def png_complete(path: Path) -> bool:
    if not path.is_file() or path.stat().st_size < 24:
        return False
    return path.read_bytes().endswith(PNG_END)


def wav_complete(path: Path) -> bool:
    if not path.is_file() or path.stat().st_size < 44:
        return False
    try:
        with wave.open(str(path), "rb") as handle:
            return handle.getnframes() > 0 and handle.getframerate() > 0
    except wave.Error:
        return False


def record_done(folder: Path) -> bool:
    return (
        (folder / "done.json").is_file()
        and png_complete(folder / "image.png")
        and wav_complete(folder / "audio.wav")
    )


def copy_out(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(src, dst)


def write_json(path: Path, data: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as tmp:
        json.dump(data, tmp, indent=2)
        tmp.write("\n")
        local = Path(tmp.name)
    copy_out(local, path)
    local.unlink(missing_ok=True)


def image_seconds(folder: Path) -> float:
    path = folder / "image.json"
    if not path.is_file():
        return 0.0
    data = json.loads(path.read_text(encoding="utf-8"))
    return float(data.get("image_s") or 0.0)


def main(request_path: str) -> None:
    request = json.loads(Path(request_path).read_text(encoding="utf-8"))
    with Path(request["records"]).open(newline="", encoding="utf-8") as stream:
        records = list(csv.DictReader(stream))
    if not records:
        raise SystemExit("request records file is empty")
    out = Path(request["out"])
    out.mkdir(parents=True, exist_ok=True)
    log(f"audio worker: {len(records)} records -> {out}")

    sys.path.insert(0, "/app")
    from batch_inference import load_voice, speak

    load_started = time.monotonic()
    voice = load_voice()
    audio_load_s = time.monotonic() - load_started
    log(f"audio model loaded in {audio_load_s:.1f} s")

    latency = {}
    for row in records:
        folder = out / "assets" / row["id"]
        if record_done(folder):
            log(f"skip finished {row['id']}")
            continue
        if not png_complete(folder / "image.png"):
            raise RuntimeError(f"{row['id']}: image.png is missing")
        started = time.monotonic()
        if not wav_complete(folder / "audio.wav"):
            speak(voice, row["narration"], folder / "audio.wav")
        audio_s = time.monotonic() - started
        if not wav_complete(folder / "audio.wav"):
            raise RuntimeError(f"{row['id']}: generated WAV is incomplete")
        image_s = image_seconds(folder)
        done = {
            "id": row["id"],
            "narration": row["narration"],
            "image_s": round(image_s, 3),
            "audio_s": round(audio_s, 3),
            "asset_s": round(image_s + audio_s, 3),
            "finished_at": now(),
        }
        write_json(folder / "done.json", done)
        latency[row["id"]] = {
            "image_s": done["image_s"],
            "audio_s": done["audio_s"],
            "asset_s": done["asset_s"],
        }
        log(f"{row['id']} audio {audio_s:.2f}s")

    write_json(
        out / "audio-metrics.json",
        {
            "kind": "capstone-audio",
            "audio_model": request.get("audio_model"),
            "audio_load_s": round(audio_load_s, 3),
            "latency_s": latency,
            "finished_at": now(),
        },
    )
    log(f"finished: {out}")


if __name__ == "__main__":
    main(sys.argv[1])
