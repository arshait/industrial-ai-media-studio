"""Run the industrial media agent for one shot.

Offline simulation (default): MOCK models and MOCK images in a temp folder. Shows the tool
calls, the bounded retry and the gate. No network, nothing saved as a result.

    python industrial-media-agent/run_agent.py --shot 04-control-cabinet

Live: the media agent on Token Factory (the lesson model with fallbacks), the judge pinned to
MODEL_NAME, candidates from GPU Jobs on a spot H100. Needs IAMS_ALLOW_LIVE=1, NEBIUS_API_KEY,
BUCKET, the nebius and aws CLIs, --live, the price per hour and the typed confirmation.

    python industrial-media-agent/run_agent.py --live --price-per-hour <USD/h> --shot 01-hero
"""

from __future__ import annotations

import argparse
import asyncio
import os
import sys
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
for p in (HERE, ROOT, ROOT / "homework-02"):
    sys.path.insert(0, str(p))

from agent import build_agents, run_campaign, simulation_models  # noqa: E402
from backends import MockBackend, NebiusJobBackend  # noqa: E402
from brief import SCENES, load_brief  # noqa: E402
from campaign import Campaign  # noqa: E402

from iams.evidence import Status, write_result  # noqa: E402
from iams.safety import check_env, check_tools, require_live  # noqa: E402


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--shot", default="01-hero", choices=sorted(SCENES))
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--price-per-hour", type=float)
    parser.add_argument("--max-batches", type=int, default=2)
    args = parser.parse_args()
    os.environ.setdefault("PYDANTIC_AI_NO_BANNER", "1")

    from dotenv import load_dotenv

    load_dotenv(ROOT / ".env")
    from hw2_evidence import RecordingCallback  # the official NamedCallback, recording

    brief = load_brief(args.shot)
    run_name = f"{args.shot}-{datetime.now():%Y%m%d-%H%M%S}"

    if not args.live:
        campaign = Campaign(brief=brief, backend=MockBackend(), max_batches=args.max_batches)
        media_model, judge_model = simulation_models(campaign)
        print("MOCK simulation: scripted models, placeholder images, no network, no cost.\n")
    else:
        require_live(True, "Industrial media agent (GPU Jobs + Token Factory)")
        if args.price_per_hour is None:
            sys.exit("--price-per-hour is required: the H100 spot price at run time")
        check_env(["NEBIUS_API_KEY", "BUCKET"])
        missing = [t for t, ok in check_tools(["nebius", "aws"]).items() if not ok]
        if missing:
            sys.exit(f"Install and configure first: {', '.join(missing)}")
        from agent_utils import MODEL_NAME, lesson_model, token_factory_model

        backend = NebiusJobBackend(bucket=os.environ["BUCKET"], price_per_hour=args.price_per_hour,
                                   out_dir=HERE / "outputs" / run_name,
                                   s3_endpoint=os.getenv("S3_ENDPOINT_URL", "https://storage.eu-north1.nebius.cloud"))
        campaign = Campaign(brief=brief, backend=backend, max_batches=args.max_batches)
        media_model, judge_model = lesson_model(), token_factory_model(MODEL_NAME)

    media, judge = build_agents(media_model, judge_model, brief.as_text())
    campaign.judge = judge
    callback = RecordingCallback(media)
    result = await run_campaign(media, campaign, event_stream_handler=callback)
    print("\n" + str(result.output))

    summary = {**campaign.summary(), "tool_calls": callback.calls, "agent_output": str(result.output)}
    label = "ACTUAL" if args.live else "MOCK (scripted models, estimated tokens, no GPU)"
    print(f"\n{label}: batches {summary['batches']}, generated {summary['generated']}, passed {summary['passed']}, "
          f"selected {summary['selected']}, GPU ${summary['gpu_usd']:.4f}, judge tokens {summary['judge_tokens']}")
    if args.live:
        path = write_result(HERE / "results" / f"{run_name}.json", Status.ACTUAL, summary,
                            source="industrial-media-agent/run_agent.py --live")
        print(f"saved {path}")
    else:
        print(f"MOCK images (temporary, not results): {campaign.backend.out_dir}")


if __name__ == "__main__":
    asyncio.run(main())
