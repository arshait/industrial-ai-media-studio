"""Homework 2 Q4-Q6 control flow on the notebook's own cells, with MOCK judges and agents.

Checks: the Review type and its validator, the official gate test, one review per image,
Card(max_batches=1) refusing a second batch and a video without a PASS. The scripted
verdicts are arbitrary MOCK values, not predictions of the real judge.
"""

import asyncio
from pathlib import Path

import pytest
from pydantic import ValidationError
from pydantic_ai import Agent, BinaryContent

from conftest import HW2, cell_source, exec_cells, run_cell
from hw2_evidence import RecordingCallback
from iams.scripted import final, retries, scripted_model, text, tool, tool_returns

NB = HW2 / "judge_loop.ipynb"
FIXTURES = HW2 / "judge-fixtures"


@pytest.fixture
def judge_ns():
    ns = {"Path": Path, "Agent": Agent, "BinaryContent": BinaryContent, "FIXTURES": FIXTURES, "asyncio": asyncio}
    exec_cells(NB, ["class Review(BaseModel):", "async def judge(agent: Agent, image: Path", "CASES = {"], ns)
    return ns


def test_review_validator(judge_ns):
    Review = judge_ns["Review"]
    assert Review.model_validate_json('{"verdict": "PASS", "problems": [], "fix": ""}').verdict == "PASS"
    with pytest.raises(ValidationError):
        Review(verdict="RETRY", problems=[], fix="")
    with pytest.raises(ValidationError):
        Review(verdict="RETRY", problems=["a person"], fix="  ")
    with pytest.raises(ValidationError):
        Review(verdict="MAYBE", problems=[], fix="")


def test_cases_are_the_official_three_fixtures(judge_ns):
    cases = judge_ns["CASES"]
    assert cases == {"02-first-image.png": "PASS", "2b_gift_under_stars.webp": "RETRY",
                     "h100_k01_illustration.png": "RETRY"}
    assert all((FIXTURES / name).is_file() for name in cases)


def test_q4_and_q5_briefs():
    q4, q5 = [c for c in _code_cells() if c.startswith('brief = """')]
    assert "Must not show: people or faces\n" in q4 and "logos" not in q4
    assert "Must not show: people or faces, readable text or letters, logos or brand names" in q5
    judge_cells = [c for c in _code_cells() if c.startswith("image_judge = image_judge_for(")]
    assert judge_cells == ['image_judge = image_judge_for(token_factory_model(MODEL_NAME))\nprint("Judge model:", MODEL_NAME)'] * 2


def _code_cells():
    import nbformat
    return [c.source for c in nbformat.read(NB, as_version=4).cells if c.cell_type == "code"]


async def test_judge_verdict_parsing_through_the_output_tool(judge_ns):
    def policy(messages, info):
        return [final(info, {"verdict": "RETRY", "problems": ["MOCK: corner signature"], "fix": "MOCK: no signature"})]

    judge_ns["brief"] = "MOCK brief"
    # Q4 and Q5 each repeat this cell, so take the one official copy
    exec_cells(HW2 / "official" / "04-judge-loop.ipynb", ['IMAGE_JUDGE = f"""'], judge_ns)
    image_judge = judge_ns["image_judge_for"](scripted_model(policy, "judge"))
    assert "MOCK brief" in judge_ns["IMAGE_JUDGE"]
    result = await judge_ns["judge"](image_judge, FIXTURES / "h100_k01_illustration.png")
    assert result.output.verdict == "RETRY" and result.output.problems == ["MOCK: corner signature"]


@pytest.fixture
def loop_ns(judge_ns):
    exec_cells(NB, ["class Card:", "def generate_keyframe_options(ctx: RunContext[Card]",
                    "async def review_image(ctx: RunContext[Card]", "def gate(card: Card, keyframe: str)",
                    "def generate_video(ctx: RunContext[Card]"], judge_ns)
    return judge_ns


def test_official_gate_test_passes_offline(loop_ns):
    exec_cells(NB, ["test = Card()"], loop_ns)  # the notebook's own asserts, no LLM


async def test_one_batch_card_refuses_second_batch_and_unpassed_video(loop_ns):
    judged = []

    def judge_policy(messages, info):
        judged.append(1)
        return [final(info, {"verdict": "RETRY", "problems": ["MOCK problem"], "fix": "MOCK fix"})]

    def media_policy(messages, info):  # MOCK: review the first option twice, then try to go on
        options = tool_returns(messages, "generate_keyframe_options")
        reviews = tool_returns(messages, "review_image")
        if not options:
            return [tool("generate_keyframe_options", prompts=["MOCK p1", "MOCK p2"])]
        if len(reviews) < 2:
            return [tool("review_image", image=options[0][0])]
        if len(options) < 2:
            return [tool("generate_keyframe_options", prompts=["MOCK p3"])]
        if not retries(messages, "generate_video"):
            return [tool("generate_video", prompt="MOCK motion", keyframe=options[0][0])]
        return [text("MOCK: no keyframe passed, so there is no video.")]

    loop_ns["image_judge"] = Agent(model=scripted_model(judge_policy, "judge"), output_type=loop_ns["Review"])
    loop_ns.update(model=scripted_model(media_policy, "media"), RecordingCallback=RecordingCallback,
                   brief="MOCK brief with logos or brand names")
    exec_cells(NB, ['media_instructions = """'], loop_ns)
    await run_cell(NB, "card = Card(max_batches=1)", loop_ns)

    card, callback = loop_ns["card"], loop_ns["q6_callback"]
    assert card.max_batches == 1 and len(card.batches) == 1
    assert card.clips is None  # no video without a PASS
    assert list(card.reviews) == ["2b_gift_under_stars.webp"] and len(judged) == 1  # asked twice, judged once
    assert callback.names() == ["generate_keyframe_options", "review_image", "review_image",
                                "generate_keyframe_options", "generate_video"]
    messages = loop_ns["result"].all_messages()
    assert tool_returns(messages, "generate_keyframe_options")[1].startswith("Stop: no keyframe batches left")
    assert len(retries(messages, "generate_video")) == 1  # the gate's ModelRetry
