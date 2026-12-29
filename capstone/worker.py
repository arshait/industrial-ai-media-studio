"""Capstone GPU worker: one Sana still and one Kokoro narration per record.

Runs inside docker.io/mnrozhkov/santa-worker:v0.1.0, which already has Sana, Kokoro
and the Module 1 code in /app. The Job injects this file and request.json.

Resume rule: a record is finished only when image.png and audio.wav are both complete
and done.json exists. A later Job skips those records and does not redraw them.

The bucket mount rejects some random-write seeks, so media is written to a local
temp file and then copied to the output path.
"""

from __future__ import annotations

import csv
import json
import shutil
import signal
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


def read_records(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as stream:
        rows = list(csv.DictReader(stream))
    if not rows:
        raise SystemExit("request records file is empty")
    return rows


def write_json(path: Path, data: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as tmp:
        json.dump(data, tmp, indent=2)
        tmp.write("\n")
        local = Path(tmp.name)
    copy_out(local, path)
    local.unlink(missing_ok=True)


def main(request_path: str) -> None:
    request = json.loads(Path(request_path).read_text(encoding="utf-8"))
    records = read_records(Path(request["records"]))
    out = Path(request["out"])
    out.mkdir(parents=True, exist_ok=True)
    pause_after = int(request.get("pause_after") or 0)
    started_at = now()
    log(f"capstone worker: {len(records)} records -> {out}")

    sys.path.insert(0, "/app")
    import torch
    from batch_inference import load_voice, speak
    from common import load_pipeline
    from models import SANA

    spec = SANA.with_overrides(
        width=request["width"],
        height=request["height"],
        negative_prompt=request.get("negative_prompt", ""),
        seed=request.get("seed", SANA.seed),
    )

    load_started = time.monotonic()
    pipe = load_pipeline(spec)
    image_load_s = time.monotonic() - load_started
    log(f"image model loaded in {image_load_s:.1f} s")

    voice_started = time.monotonic()
    voice = load_voice()
    audio_load_s = time.monotonic() - voice_started
    log(f"audio model loaded in {audio_load_s:.1f} s")

    metrics_path = out / "metrics.json"
    previous = {}
    if metrics_path.is_file():
        previous = json.loads(metrics_path.read_text(encoding="utf-8"))
    latency = dict(previous.get("latency_s") or {})
    skipped = list(previous.get("skipped") or [])
    generated = list(previous.get("generated") or [])

    finished_this_job = 0
    for row in records:
        folder = out / "assets" / row["id"]
        folder.mkdir(parents=True, exist_ok=True)
        if record_done(folder):
            if row["id"] not in skipped:
                skipped.append(row["id"])
            log(f"skip finished {row['id']}")
            continue

        item_started = time.monotonic()
        image_s = 0.0
        audio_s = 0.0
        if not png_complete(folder / "image.png"):
            draw_started = time.monotonic()
            # Same base seed, plus the record number, so neighbouring stills are not redraws of one seed.
            record_seed = int(spec.seed) + int(str(row["id"]).lstrip("r"))
            generator = torch.Generator(device="cuda").manual_seed(record_seed)
            image = pipe(prompt=row["prompt"], **spec.params, generator=generator).images[0]
            image_s = time.monotonic() - draw_started
            with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tmp:
                local_png = Path(tmp.name)
            image.save(local_png)
            copy_out(local_png, folder / "image.png")
            local_png.unlink(missing_ok=True)
        if not wav_complete(folder / "audio.wav"):
            speak_started = time.monotonic()
            speak(voice, row["narration"], folder / "audio.wav")
            audio_s = time.monotonic() - speak_started

        done = {
            "id": row["id"],
            "seed": int(spec.seed) + int(str(row["id"]).lstrip("r")),
            "narration": row["narration"],
            "image_s": round(image_s, 3),
            "audio_s": round(audio_s, 3),
            "asset_s": round(time.monotonic() - item_started, 3),
            "finished_at": now(),
        }
        write_json(folder / "done.json", done)
        latency[row["id"]] = {
            "image_s": done["image_s"],
            "audio_s": done["audio_s"],
            "asset_s": done["asset_s"],
        }
        if row["id"] not in generated:
            generated.append(row["id"])
        finished_this_job += 1
        log(f"{row['id']} image {image_s:.2f}s audio {audio_s:.2f}s")

        snapshot = {
            "kind": "capstone-image-audio",
            "image_model": spec.model,
            "image_revision": spec.model_revision,
            "audio_model": request["audio_model"],
            "width": spec.width,
            "height": spec.height,
            "seed": spec.seed,
            "gpu": torch.cuda.get_device_name(0),
            "started_at": previous.get("started_at") or started_at,
            "updated_at": now(),
            "image_load_s": round(image_load_s, 3),
            "audio_load_s": round(audio_load_s, 3),
            "latency_s": latency,
            "generated": generated,
            "skipped": skipped,
        }
        write_json(metrics_path, snapshot)

        if pause_after and finished_this_job >= pause_after:
            log(f"paused after {finished_this_job} new records for the interrupt demo")
            signal.pause()

    snapshot = {
        "kind": "capstone-image-audio",
        "image_model": spec.model,
        "image_revision": spec.model_revision,
        "audio_model": request["audio_model"],
        "width": spec.width,
        "height": spec.height,
        "seed": spec.seed,
        "gpu": torch.cuda.get_device_name(0),
        "started_at": previous.get("started_at") or started_at,
        "finished_at": now(),
        "image_load_s": round(image_load_s, 3),
        "audio_load_s": round(audio_load_s, 3),
        "latency_s": latency,
        "generated": generated,
        "skipped": skipped,
    }
    write_json(metrics_path, snapshot)
    log(f"finished: {out}")


if __name__ == "__main__":
    main(sys.argv[1])
