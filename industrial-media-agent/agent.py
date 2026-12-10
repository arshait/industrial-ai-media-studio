"""The industrial media agent: brief -> prompts -> GPU candidates -> judge -> select, bounded.

build_agents() makes the media agent (writes prompts, calls the tools) and the image judge
(a separate agent with one pinned model and a typed Review). run_campaign() runs one shot and,
whatever happens, cancels the GPU Jobs it left (finally: backend.cleanup()).

simulation_models() returns MOCK scripted models for an offline run of the same control flow:
the judge rejects the first batch and passes the first image of the second.
"""

from __future__ import annotations

from pydantic_ai import Agent

from campaign import Campaign, Review, generate_candidates, review_image, select_asset

MEDIA_INSTRUCTIONS = """
You make one marketing image of a fictional industrial Ethernet switch from the brief the user gives you.

1. Write 3 different image prompts that describe the product exactly as the brief does and put it in
   the brief's scene. Generate them with one call to generate_candidates.
2. Check every candidate with review_image.
3. If no candidate got PASS, call generate_candidates once more, with prompts changed by the
   reviews' fix, and check the new candidates with review_image.
4. If a candidate got PASS, call select_asset once with it.
5. Tell the user which image was selected and why, or why none was.
Never claim the product is real or certified.
""".strip()


def judge_instructions(brief_text: str) -> str:
    return f"""
You review candidate marketing images. Compare the image with the brief:

{brief_text}

PASS only if everything in "Must show" is clearly visible and nothing
from "Must not show" is in the image. Otherwise RETRY: list the problems
and say how to change the image prompt to fix them.
""".strip()


def build_agents(media_model, judge_model, brief_text: str) -> tuple[Agent, Agent]:
    judge = Agent(model=judge_model, name="image_judge", output_type=Review,
                  instructions=judge_instructions(brief_text))
    media = Agent(name="industrial_media_agent", model=media_model, deps_type=Campaign,
                  tools=[generate_candidates, review_image, select_asset], instructions=MEDIA_INSTRUCTIONS)
    return media, judge


async def run_campaign(media: Agent, campaign: Campaign, event_stream_handler=None):
    try:
        return await media.run(campaign.brief.as_text(), deps=campaign,
                               event_stream_handler=event_stream_handler)
    finally:
        cancelled = campaign.backend.cleanup()  # whatever happens to the agent, no Job keeps running
        if cancelled:
            print(f"cancelled Jobs: {cancelled}")


# --- MOCK models for the offline simulation -----------------------------------------------------


def simulation_models(campaign: Campaign):
    from iams.scripted import final, scripted_model, text, tool

    def media_policy(messages, info):
        c = campaign
        unreviewed = [p for p in c.options() if p not in c.reviews]
        passed = [p for p, r in c.reviews.items() if r.verdict == "PASS"]
        if c.selected:
            return [text(f"MOCK: selected {c.selected}.")]
        if not c.batches:
            return [tool("generate_candidates", prompts=[f"MOCK prompt {i} for {c.brief.shot_id}" for i in range(3)])]
        if unreviewed:
            return [tool("review_image", image=unreviewed[0])]
        if passed:
            return [tool("select_asset", image=passed[0])]
        if len(c.batches) < c.max_batches:
            fixes = "; ".join(r.fix for r in c.reviews.values())
            return [tool("generate_candidates", prompts=[f"MOCK revised prompt {i} ({fixes[:40]})" for i in range(3)])]
        return [text("MOCK: no candidate passed within the batch limit, so nothing was selected.")]

    def judge_policy(messages, info):
        n = len(campaign.reviews)
        first_batch = len(next(iter(campaign.batches.values()), []))
        if n < first_batch:
            return [final(info, {"verdict": "RETRY", "problems": ["MOCK: orange stripe not visible"],
                                 "fix": "MOCK: show the orange stripe along the top edge"})]
        return [final(info, {"verdict": "PASS", "problems": [], "fix": ""})]

    return scripted_model(media_policy, "industrial-media"), scripted_model(judge_policy, "judge")
