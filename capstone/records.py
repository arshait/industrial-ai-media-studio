"""Input records for the Standard capstone batch.

One record is one campaign item: a unique id, the fictional switch, a scene, a brief,
an image prompt and a spoken narration. Reviewers can run `data/sample.csv`.
The full batch is `data/records.csv` (100 rows). This module does not call Nebius.
"""

from __future__ import annotations

import csv
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
SETTINGS = json.loads((HERE / "settings.json").read_text(encoding="utf-8"))
FIELDS = (
    "id",
    "product_id",
    "product_name",
    "photo_url",
    "scene",
    "brief",
    "prompt",
    "narration",
)

# Short product clause. The previous prompt buried the faceplate inside a long spec,
# and Sana answered with server chassis, fake lettering and the wrong stripe colour.
PRODUCT = (
    "close front view of one small grey Ethernet switch, camera facing the front port panel, "
    "the front panel fills the frame, blank metal with no writing, exactly eight rectangular "
    "RJ45 jacks in one row and no other jacks, each jack a dark rectangle with a small clip notch, "
    "then two smaller rectangular SFP cages side by side at the right end of that same row, "
    "small green lights above the jacks, one orange stripe along the top edge"
)

SCENES = (
    (
        "hero",
        "premium hero scene",
        "The switch stands on a dark steel plinth under rim light.",
        "{product}, standing on a polished dark steel plinth, dramatic rim lighting, soft reflection, dark studio background",
    ),
    (
        "white-studio",
        "clean white studio",
        "The switch sits alone on a plain white background.",
        "{product}, centred on a seamless pure white background, soft diffuse light, gentle contact shadow",
    ),
    (
        "dark-cinematic",
        "dark cinematic scene",
        "A single spotlight falls on the switch against black.",
        "{product}, on a black surface, one hard spotlight from above, dark background, green status lights visible",
    ),
    (
        "control-cabinet",
        "open control cabinet",
        "The switch is mounted inside an open control cabinet.",
        "{product}, mounted on a DIN rail inside an open grey control cabinet, a few plain cables behind it, bright even cabinet light",
    ),
    (
        "smart-factory",
        "smart factory floor",
        "The switch sits in the foreground of a bright factory floor.",
        "{product}, in the foreground on a clean machine housing, bright factory floor softly blurred behind it",
    ),
    (
        "network",
        "network installation",
        "Plain network cables leave the switch toward a rack.",
        "{product}, plain cables leaving its ports toward a nearby rack, cool white technical light, no labels on the cables",
    ),
    (
        "blue-futuristic",
        "blue technology scene",
        "The switch rests in front of a deep blue light background.",
        "{product}, resting on a dark reflective surface, deep blue background with soft abstract light, no lettering",
    ),
    (
        "rugged",
        "rugged outdoor site",
        "The switch is mounted on a weathered steel frame outdoors.",
        "{product}, mounted on a weathered steel frame, overcast sky, a few rain droplets on the housing",
    ),
    (
        "catalogue",
        "plain catalogue view",
        "The switch is shown alone on a light grey background.",
        "{product}, straight front view, light grey background, flat even light, empty space around the housing",
    ),
    (
        "exhibition",
        "exhibition pedestal",
        "The switch stands on a plain pedestal in an exhibition hall.",
        "{product}, standing on a plain illuminated pedestal, blurred hall behind it, blank panels with no signs",
    ),
)

ANGLES = (
    ("front three-quarter view", "Front three-quarter view."),
    ("straight front view", "Straight front view."),
    ("slightly elevated view", "Slightly elevated view."),
    ("low camera angle", "Low camera angle."),
    ("close view of the ports", "Close view of the ports."),
    ("wide view with space around the housing", "Wide view with space around the housing."),
    ("left-side three-quarter view", "Left-side three-quarter view."),
    ("right-side three-quarter view", "Right-side three-quarter view."),
    ("eye-level front view", "Eye-level front view."),
    ("close view of the status lights and ports", "Close view of the status lights and ports."),
)


def build_records(count: int = 100) -> list[dict[str, str]]:
    """Deterministic campaign records. The same count always yields the same rows."""
    if count < 1:
        raise ValueError("count must be positive")
    rows = []
    for index in range(count):
        scene_id, scene_name, spoken_scene, prompt_tmpl = SCENES[index % len(SCENES)]
        angle, spoken_angle = ANGLES[index // len(SCENES)]
        number = index + 1
        record_id = f"r{number:03d}"
        prompt = (
            prompt_tmpl.format(product=PRODUCT)
            + f", {angle}, front port panel visible, not the back and not the side, photograph of one object, sharp focus, no text, no logo, no people"
        )
        brief = (
            f"Campaign still and spoken teaser for {SETTINGS['product_name']} "
            f"in a {scene_name}. Show the graphite housing, eight RJ45 ports, "
            f"two SFP slots, green status LEDs and the orange accent stripe. "
            f"Do not show logos, readable text, people or certifications."
        )
        # The record number is spoken first so a listener can tell neighbouring clips apart.
        narration = f"Record {number}. {spoken_scene} {spoken_angle}"
        rows.append(
            {
                "id": record_id,
                "product_id": SETTINGS["product_id"],
                "product_name": SETTINGS["product_name"],
                "photo_url": "",
                "scene": scene_id,
                "brief": brief,
                "prompt": prompt,
                "narration": narration,
            }
        )
    return rows


def write_csv(path: Path, rows: list[dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(FIELDS))
        writer.writeheader()
        writer.writerows(rows)


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as stream:
        rows = list(csv.DictReader(stream))
    validate(rows)
    return rows


def validate(rows: list[dict[str, str]]) -> None:
    if not rows:
        raise ValueError("no input records")
    seen: set[str] = set()
    for row in rows:
        missing = [name for name in FIELDS if name not in row or row[name] is None]
        if missing:
            raise ValueError(f"record missing fields: {missing}")
        record_id = row["id"].strip()
        if not record_id:
            raise ValueError("record id is empty")
        if record_id in seen:
            raise ValueError(f"duplicate record id {record_id}")
        seen.add(record_id)
        for name in ("product_id", "product_name", "scene", "brief", "prompt", "narration"):
            if not str(row[name]).strip():
                raise ValueError(f"{record_id}: {name} is empty")


def write_default_inputs() -> None:
    data = HERE / "data"
    write_csv(data / "records.csv", build_records(SETTINGS["batch_records"]))
    write_csv(data / "sample.csv", build_records(SETTINGS["sample_records"]))
    golden = data / "golden-labels.template.csv"
    with golden.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(
            stream,
            fieldnames=["id", "human_image", "human_audio", "notes"],
        )
        writer.writeheader()
        for row in build_records(SETTINGS["golden_records"]):
            writer.writerow({"id": row["id"], "human_image": "", "human_audio": "", "notes": ""})


if __name__ == "__main__":
    write_default_inputs()
    print(f"wrote {SETTINGS['batch_records']} records, sample, and empty golden-label template")
