"""Image judge for the capstone golden set and batch.

Gemma on Token Factory rejects two system messages, so the review schema is sent
through response_format rather than PromptedOutput. Reviews are cached per record.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, model_validator
from pydantic_ai import Agent, BinaryContent, RunUsage, UnexpectedModelBehavior

JUDGE_MODEL = "nvidia/Nemotron-3.5-Super-VL"
TOKEN_FACTORY_URL = "https://api.tokenfactory.nebius.com/v1/"
# Published Token Factory prices read 23 Dec 2026: $0.30 / $0.90 per million input/output tokens.
INPUT_PER_M = 0.30
OUTPUT_PER_M = 0.90

INSTRUCTIONS = (
    "Review the product still against the supplied brief. PASS only if the brief's "
    "must-show product features are visible and the image has no logo, readable text, "
    "people or certification mark. Otherwise RETRY, list the problems and suggest a fix."
)


class Review(BaseModel):
    verdict: Literal["PASS", "RETRY"]
    problems: list[str]
    fix: str

    @model_validator(mode="after")
    def retry_says_what_to_change(self):
        if self.verdict == "RETRY" and not (self.problems and self.fix.strip()):
            raise ValueError("A RETRY needs at least one problem and a fix for the prompt.")
        return self


def judge_cost(tokens_in: int, tokens_out: int) -> float:
    return (tokens_in * INPUT_PER_M + tokens_out * OUTPUT_PER_M) / 1_000_000


def live_judge() -> Agent:
    from pydantic_ai.models.openai import OpenAIChatModel
    from pydantic_ai.providers.openai import OpenAIProvider
    import os

    model = OpenAIChatModel(
        model_name=JUDGE_MODEL,
        provider=OpenAIProvider(
            base_url=TOKEN_FACTORY_URL,
            api_key=os.environ["NEBIUS_API_KEY"],
        ),
    )
    response_format = {
        "type": "json_schema",
        "json_schema": {"name": "review", "schema": Review.model_json_schema()},
    }
    return Agent(
        model,
        output_type=Review,
        instructions=INSTRUCTIONS,
        model_settings={"temperature": 0, "extra_body": {"response_format": response_format}},
    )


def receipts(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


async def review_image(judge: Agent, brief: str, image_path: Path, cache_path: Path) -> dict:
    previous = receipts(cache_path)
    if previous and previous[-1].get("review"):
        return previous[-1]["review"]
    usage = RunUsage()
    result = None
    try:
        try:
            run = await judge.run(
                [brief, BinaryContent(data=image_path.read_bytes(), media_type="image/png")],
                usage=usage,
            )
            result = {
                "verdict": run.output.verdict,
                "problems": run.output.problems,
                "fix": run.output.fix,
            }
        except UnexpectedModelBehavior as exc:
            result = {"verdict": "UNPARSEABLE", "problems": [str(exc)], "fix": ""}
        result["tokens_in"] = (usage.input_tokens or 0) + sum(item.get("tokens_in") or 0 for item in previous)
        result["tokens_out"] = (usage.output_tokens or 0) + sum(item.get("tokens_out") or 0 for item in previous)
        return result
    finally:
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        with cache_path.open("a", encoding="utf-8") as stream:
            stream.write(
                json.dumps(
                    {
                        "tokens_in": usage.input_tokens or 0,
                        "tokens_out": usage.output_tokens or 0,
                        "review": result,
                    }
                )
                + "\n"
            )
