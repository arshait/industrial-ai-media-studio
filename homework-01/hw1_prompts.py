"""Homework 1 prompts: load prompts.json, fill in the product, and check the set before a run."""

from __future__ import annotations

import json
import re
from pathlib import Path

PROMPTS_FILE = Path(__file__).with_name("prompts.json")
EXPECTED_COUNT = 10  # the homework: 10 assets in one run
MAX_PROMPT_CHARS = 1200
# Claims a fictional product must not make, and names it must not borrow
FORBIDDEN = re.compile(
    r"\b(certified|certification|UL[- ]listed|CE[- ]marked|IEC ?\d+|ATEX|Cisco|Siemens|Hirschmann|"
    r"Moxa|Phoenix Contact|Rockwell|Schneider|Belden|Westermo|Advantech)\b",
    re.IGNORECASE,
)


def load(path: Path = PROMPTS_FILE) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def render(config: dict) -> list[dict]:
    """[{id, style, prompt}] with {product} filled in."""
    return [
        {"id": p["id"], "style": p["style"], "prompt": p["prompt"].format(product=config["product"])}
        for p in config["prompts"]
    ]


def validate(config: dict) -> list[dict]:
    """Rendered prompts, or ValueError naming every problem."""
    problems = []
    rendered = render(config)
    if len(rendered) != EXPECTED_COUNT:
        problems.append(f"need {EXPECTED_COUNT} prompts, got {len(rendered)}")
    ids = [p["id"] for p in rendered]
    if len(set(ids)) != len(ids):
        problems.append("prompt ids must be unique")
    if any(not re.fullmatch(r"[a-z0-9-]+", i) for i in ids):
        problems.append("prompt ids may use only a-z, 0-9 and '-' (they become file names)")
    texts = [p["prompt"] for p in rendered]
    if len(set(texts)) != len(texts):
        problems.append("prompts must be distinct")
    for p in rendered:
        if "{" in p["prompt"] or "}" in p["prompt"]:
            problems.append(f"{p['id']}: unfilled placeholder")
        if not p["prompt"].strip():
            problems.append(f"{p['id']}: empty prompt")
        if len(p["prompt"]) > MAX_PROMPT_CHARS:
            problems.append(f"{p['id']}: longer than {MAX_PROMPT_CHARS} characters")
        if config["product"] not in p["prompt"]:
            problems.append(f"{p['id']}: doesn't describe the shared product design")
        if FORBIDDEN.search(p["prompt"]):
            problems.append(f"{p['id']}: real brand or certification claim: {FORBIDDEN.search(p['prompt'])[0]}")
    for side in ("width", "height"):
        if config[side] % 32:
            problems.append(f"{side} must be a multiple of 32 for Sana")
    if problems:
        raise ValueError("; ".join(problems))
    return rendered
