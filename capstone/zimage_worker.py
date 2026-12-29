"""Z-Image-Turbo sample worker. Runs inside vllm/vllm-omni:v0.24.0.

This sample writes one PNG per record. Kokoro audio is unchanged from the
approved sample and is not regenerated here. The bucket mount rejects some
random-write seeks, so each PNG is written locally and then copied out.
"""

from __future__ import annotations

import csv
import json
import shutil
import signal
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

PNG_END = bytes.fromhex("00000000 49454e44 ae426082")
MODEL = "Tongyi-MAI/Z-Image-Turbo"


def now() -> str:
    return datetime.now(timezone.utc).isoformat()  # noqa: UP017


def log(message: str) -> None:
    print(f"{now()} {message}", flush=True)


def png_complete(path: Path) -> bool:
    if not path.is_file() or path.stat().st_size < 24:
        return False
    return path.read_bytes().endswith(PNG_END)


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


def read_records(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as stream:
        rows = list(csv.DictReader(stream))
    if not rows:
        raise SystemExit("request records file is empty")
    return rows


def first_image(outputs: object):
    for output in outputs or []:
        images = getattr(output, "images", None)
        if images:
            return images[0]
        request_output = getattr(output, "request_output", None)
        images = getattr(request_output, "images", None) if request_output is not None else None
        if images:
            return images[0]
    raise RuntimeError("Z-Image returned no image")


def main(request_path: str) -> None:
    request = json.loads(Path(request_path).read_text(encoding="utf-8"))
    records = read_records(Path(request["records"]))
    out = Path(request["out"])
    out.mkdir(parents=True, exist_ok=True)
    pause_after = int(request.get("pause_after") or 0)
    log(f"z-image worker: {len(records)} records -> {out}")

    from vllm_omni.entrypoints.omni import Omni
    from vllm_omni.inputs.data import OmniDiffusionSamplingParams
    from vllm_omni.model_extras import build_text_to_image_prompt, get_model_class_name

    load_started = time.monotonic()
    omni = Omni(model=MODEL, mode="text-to-image")
    model_class_name = get_model_class_name(omni)
    load_s = time.monotonic() - load_started
    log(f"image model loaded in {load_s:.1f} s")

    latency = {}
    finished_this_job = 0
    for row in records:
        folder = out / "assets" / row["id"]
        image_path = folder / "image.png"
        if png_complete(image_path):
            log(f"skip finished {row['id']}")
            continue
        seed = int(request["seed"]) + int(str(row["id"]).lstrip("r"))
        prompt = build_text_to_image_prompt(
            model_class_name=model_class_name,
            prompt=row["prompt"],
            negative_prompt=request.get("negative_prompt") or None,
            height=int(request["height"]),
            width=int(request["width"]),
        )
        params = OmniDiffusionSamplingParams(
            height=int(request["height"]),
            width=int(request["width"]),
            seed=seed,
            guidance_scale=0.0,
            num_inference_steps=9,
            num_outputs_per_prompt=1,
        )
        started = time.monotonic()
        outputs = omni.generate(prompt, sampling_params_list=[params])
        image = first_image(outputs)
        image_s = time.monotonic() - started
        with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tmp:
            local_png = Path(tmp.name)
        image.save(local_png)
        if not png_complete(local_png):
            local_png.unlink(missing_ok=True)
            raise RuntimeError(f"{row['id']}: generated PNG is incomplete")
        copy_out(local_png, image_path)
        local_png.unlink(missing_ok=True)
        done = {
            "id": row["id"],
            "seed": seed,
            "model": MODEL,
            "image_s": round(image_s, 3),
            "finished_at": now(),
        }
        write_json(folder / "image.json", done)
        latency[row["id"]] = {"image_s": done["image_s"], "seed": seed}
        finished_this_job += 1
        log(f"{row['id']} image {image_s:.2f}s seed {seed}")
        if pause_after and finished_this_job >= pause_after:
            log(f"paused after {finished_this_job} new images for the interrupt demo")
            signal.pause()

    write_json(
        out / "metrics.json",
        {
            "kind": "capstone-zimage-sample",
            "image_model": MODEL,
            "width": request["width"],
            "height": request["height"],
            "seed": request["seed"],
            "steps": 9,
            "guidance_scale": 0.0,
            "image_load_s": round(load_s, 3),
            "latency_s": latency,
            "finished_at": now(),
        },
    )
    log(f"finished: {out}")


if __name__ == "__main__":
    main(sys.argv[1])
