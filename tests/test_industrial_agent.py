"""The custom industrial media agent, offline: MOCK backend, MOCK models."""

import pytest
from pydantic_ai import ModelRetry

from agent import build_agents, run_campaign, simulation_models
from backends import MockBackend
from brief import SCENES, load_brief
from campaign import Campaign, Review, gate
from hw2_evidence import RecordingCallback
from iams.scripted import scripted_model, text, tool, tool_returns


@pytest.mark.parametrize("shot", sorted(SCENES))
def test_briefs_are_checkable(shot):
    brief = load_brief(shot)
    t = brief.as_text()
    assert "Must show:" in t and "Must not show: people or faces" in t
    assert "certification marks" in brief.must_not_show and brief.width % 32 == 0


async def test_simulation_retries_once_then_selects(tmp_path):
    campaign = Campaign(brief=load_brief("01-hero"), backend=MockBackend(tmp_path))
    media_model, judge_model = simulation_models(campaign)
    media, campaign.judge = build_agents(media_model, judge_model, campaign.brief.as_text())
    callback = RecordingCallback(media)
    await run_campaign(media, campaign, event_stream_handler=callback)
    s = campaign.summary()
    assert s["batches"] == 2 and s["generated"] == 6 and s["selected"]
    assert campaign.reviews[s["selected"]].verdict == "PASS"
    assert all(r["status"] == "MOCK" and r["usd"] == 0 for r in s["gpu_runs"])
    assert callback.names().count("generate_candidates") == 2


async def test_batches_are_capped_even_if_the_agent_keeps_asking(tmp_path):
    campaign = Campaign(brief=load_brief("01-hero"), backend=MockBackend(tmp_path), max_batches=2)

    def greedy(messages, info):  # MOCK agent that never reviews and keeps asking for batches
        calls = tool_returns(messages, "generate_candidates")
        if len(calls) < 4:
            return [tool("generate_candidates", prompts=[f"MOCK {len(calls)}"])]
        return [text("MOCK done")]

    media, campaign.judge = build_agents(scripted_model(greedy), scripted_model(lambda m, i: []), "MOCK")
    result = await run_campaign(media, campaign)
    returns = tool_returns(result.all_messages(), "generate_candidates")
    assert len(campaign.batches) == 2 and len(campaign.backend.runs) == 2
    assert returns[2].startswith("Stop: no batches left") and returns[3].startswith("Stop")


def test_gate_rules(tmp_path):
    c = Campaign(brief=load_brief("01-hero"), backend=MockBackend(tmp_path))
    c.batches[("MOCK",)] = ["a.png", "b.png"]
    c.reviews["a.png"] = Review(verdict="RETRY", problems=["MOCK"], fix="MOCK fix")
    c.reviews["b.png"] = Review(verdict="PASS", problems=[], fix="")
    assert "isn't one of" in gate(c, "z.png")
    assert "got RETRY" in gate(c, "a.png")
    assert gate(c, "b.png") is None
    c.selected = "b.png"
    assert "already selected" in gate(c, "b.png")


def test_prompt_cap_raises_modelretry(tmp_path):
    from campaign import generate_candidates

    class Ctx:
        deps = Campaign(brief=load_brief("01-hero"), backend=MockBackend(tmp_path))

    with pytest.raises(ModelRetry):
        generate_candidates(Ctx(), [f"MOCK {i}" for i in range(5)])
    assert Ctx.deps.backend.runs == []


async def test_cleanup_runs_when_the_agent_breaks(tmp_path):
    class BrokenBackend(MockBackend):
        cleaned = False

        def generate(self, *a, **k):
            raise RuntimeError("MOCK: GPU Job failed")

        def cleanup(self):
            BrokenBackend.cleaned = True
            return []

    campaign = Campaign(brief=load_brief("01-hero"), backend=BrokenBackend(tmp_path))
    media, campaign.judge = build_agents(
        scripted_model(lambda m, i: [tool("generate_candidates", prompts=["MOCK"])]), scripted_model(lambda m, i: []), "x")
    with pytest.raises(RuntimeError, match="MOCK: GPU Job failed"):
        await run_campaign(media, campaign)
    assert BrokenBackend.cleaned
