"""The structured creative brief: what every candidate image must show and must not show.

The product is the same fictional switch as Homework 1 (homework-01/prompts.json), so the agent
and the HW1 images describe one design. "Must show" and "Must not show" are things a judge can
check in one image; style words stay in the idea, out of the checklist (lesson 2.4).
"""

from __future__ import annotations

import json
from pathlib import Path

from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parents[1]
HW1_PROMPTS = ROOT / "homework-01" / "prompts.json"


class ShotBrief(BaseModel):
    shot_id: str = Field(pattern=r"^[a-z0-9-]+$")
    idea: str
    product: str
    scene: str
    must_show: list[str] = Field(min_length=1)
    must_not_show: list[str] = Field(min_length=1)
    negative_prompt: str = ""
    width: int = 1024
    height: int = 1024

    def as_text(self) -> str:
        """The brief as the judge and the agent read it (the lesson 2.4 format)."""
        return (
            f"Idea: {self.idea}\nProduct: {self.product}\nScene: {self.scene}\n\n"
            f"Must show: {', '.join(self.must_show)}\n"
            f"Must not show: {', '.join(self.must_not_show)}"
        )


PRODUCT_CHECKS = [
    "one industrial Ethernet switch as the clear main subject",
    "a row of RJ45 network ports on its front",
    "small green status LEDs",
    "an orange accent stripe along its top edge",
]
MUST_NOT = [
    "people or faces",
    "readable text or letters",
    "logos or brand names",
    "certification marks",
]

SCENES = {
    "01-hero": ("a premium product hero shot on a dark steel plinth with dramatic rim lighting",
                ["a dark plinth or pedestal under the switch"]),
    "04-control-cabinet": ("mounted on a DIN rail inside an open industrial control cabinet with cables",
                           ["the switch mounted inside a control cabinet", "network cables plugged into it"]),
    "10-trade-exhibition": ("on an illuminated pedestal at an industrial trade exhibition booth",
                            ["an exhibition booth setting"]),
}


def load_brief(shot_id: str = "01-hero") -> ShotBrief:
    hw1 = json.loads(HW1_PROMPTS.read_text(encoding="utf-8"))
    scene, extra = SCENES[shot_id]
    return ShotBrief(
        shot_id=shot_id,
        idea=("A marketing image of a fictional, unbranded industrial Ethernet switch for an industrial "
              "automation audience. Professional advertising photography."),
        product=hw1["product"],
        scene=scene,
        must_show=PRODUCT_CHECKS + extra,
        must_not_show=MUST_NOT,
        negative_prompt=hw1["negative_prompt"],
        width=hw1["width"],
        height=hw1["height"],
    )
