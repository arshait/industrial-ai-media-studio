"""The campaign's memory, its tools and the rules that protect the paid steps.

The pattern is the course's lesson 2.4 (Card, review_image, gate), adapted from the official
02-multi-agent-media-workflows/code/04-judge-loop.ipynb
(https://github.com/DataTalksClub/production-ai-agents-for-media-generation),
Copyright (c) 2026 Nebius and DataTalks.Club, MIT License: see THIRD_PARTY_NOTICES.md.
Here the expensive step guarded by the gate is the selection of the final asset, and the
generation tool is a real GPU Job backend (or a MOCK backend offline).

Rules in code, not in the prompt:
- at most max_options prompts per batch, and at most max_batches new batches (bounded retry);
- one saved judge verdict per image: asking again returns the same Review;
- an image can be selected only if it came from this campaign and got PASS, and only once.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

from pydantic import BaseModel, model_validator
from pydantic_ai import Agent, BinaryContent, ModelRetry, RunContext

from brief import ShotBrief


class Review(BaseModel):
    """The judge's typed answer, as in lesson 2.4."""

    verdict: Literal["PASS", "RETRY"]
    problems: list[str]
    fix: str

    @model_validator(mode="after")
    def retry_says_what_to_change(self):
        if self.verdict == "RETRY" and not (self.problems and self.fix.strip()):
            raise ValueError("A RETRY needs at least one problem and a fix for the prompt.")
        return self


@dataclass
class Campaign:
    brief: ShotBrief
    backend: object  # backends.NebiusJobBackend or backends.MockBackend
    judge: Agent | None = None
    max_options: int = 4
    max_batches: int = 2
    batches: dict[tuple, list[str]] = field(default_factory=dict)  # prompts -> image paths
    prompts_for: dict[str, str] = field(default_factory=dict)  # image path -> its prompt
    reviews: dict[str, Review] = field(default_factory=dict)
    selected: str | None = None
    judge_tokens: int = 0

    def options(self) -> list[str]:
        return [p for batch in self.batches.values() for p in batch]

    def gpu_usd(self) -> float:
        return sum(r["usd"] for r in self.backend.runs)

    def summary(self) -> dict:
        passed = [p for p, r in self.reviews.items() if r.verdict == "PASS"]
        return {
            "shot_id": self.brief.shot_id,
            "batches": len(self.batches),
            "generated": len(self.options()),
            "reviewed": len(self.reviews),
            "passed": len(passed),
            "pass_rate": len(passed) / len(self.reviews) if self.reviews else None,
            "selected": self.selected,
            "gpu_runs": self.backend.runs,
            "gpu_usd": self.gpu_usd(),
            "gpu_usd_per_accepted_asset": self.gpu_usd() if self.selected else None,
            "judge_tokens": self.judge_tokens,
            "reviews": {p: r.model_dump() for p, r in self.reviews.items()},
        }


def gate(campaign: Campaign, image: str) -> str | None:
    """Why this image can't be selected, or None if it can."""
    if campaign.selected is not None:
        return f"{campaign.selected} is already selected. Tell the user and stop."
    if image not in campaign.options():
        return f"{image} isn't one of this campaign's candidate images."
    review = campaign.reviews.get(image)
    if review is None:
        return f"{image} hasn't been reviewed. Check it with review_image first."
    if review.verdict != "PASS":
        return f"{image} got RETRY: {'; '.join(review.problems)}. Fix for the prompt: {review.fix}"
    return None


# --- tools ------------------------------------------------------------------------------------


def generate_candidates(ctx: RunContext[Campaign], prompts: list[str]) -> list[str] | str:
    """
    Generate one image per prompt for the shot, all in one GPU Job, and return their paths.
    Send 2 to 4 different prompts for the same brief, then check each image with review_image.
    """
    c = ctx.deps
    if not 1 <= len(prompts) <= c.max_options:
        raise ModelRetry(f"Send between 1 and {c.max_options} prompts.")
    key = tuple(prompts)
    if key in c.batches:  # the same prompts again: the same images, no new Job
        return c.batches[key]
    if len(c.batches) >= c.max_batches:
        return "Stop: no batches left. Select an image that got PASS, or tell the user none did."
    paths = c.backend.generate(prompts, c.brief, batch=len(c.batches) + 1)
    c.batches[key] = paths
    c.prompts_for.update(zip(paths, prompts, strict=True))
    return paths


async def review_image(ctx: RunContext[Campaign], image: str) -> Review:
    """
    Check a candidate image against the brief. Pass one of the paths generate_candidates returned.
    Returns PASS, or RETRY with the problems and a fix for the prompt.
    """
    c = ctx.deps
    if image not in c.options():
        raise ModelRetry("Pass one of the paths generate_candidates returned.")
    if image not in c.reviews:  # one review per image: asking again is no second vote
        result = await c.judge.run(["Review this image.", image_content(image)], usage=ctx.usage)
        c.reviews[image] = result.output
        c.judge_tokens += result.usage.total_tokens or 0
    return c.reviews[image]


def select_asset(ctx: RunContext[Campaign], image: str) -> str:
    """Select the final marketing asset: an image that got PASS from review_image."""
    c = ctx.deps
    refusal = gate(c, image)
    if refusal:
        raise ModelRetry(refusal)
    c.selected = image
    return f"Selected {image}"


def image_content(path: str) -> BinaryContent:
    suffix = path.rsplit(".", 1)[-1].lower()
    with open(path, "rb") as f:
        return BinaryContent(data=f.read(), media_type=f"image/{'jpeg' if suffix == 'jpg' else suffix}")
