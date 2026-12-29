"""Capstone runner: offline by default, MOCK simulation, live only behind the project guards.

    python capstone/run.py
    python capstone/run.py --simulate
    python capstone/run.py --live --stage generate --price-per-hour <USD/h>
    python capstone/run.py --live --stage agent --sample --price-per-hour <USD/h>

The default command validates the 100 records and prints the Job it would create.
`--simulate` runs the agent against the MOCK backend, including an interrupt and resume.
`--live` starts paid Nebius work and is refused unless IAMS_ALLOW_LIVE=1 and the typed
confirmation are both present. Live results are not written by the offline commands.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import math
import re
import shutil
import signal
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

from dotenv import load_dotenv
from pydantic_ai import AgentRunError, RunUsage, UsageLimits

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HERE))

from studio_agent import Batch, build_agent, live_agent_model, simulation_model  # noqa: E402
from backend import TERMINAL, LiveBackend, MockBackend, bucket_from_env, dry_run_command  # noqa: E402
from evaluate import compare, read_labels  # noqa: E402
from judge import judge_cost, live_judge as build_live_judge, review_image  # noqa: E402
from live_steps import (  # noqa: E402
    LiveMedia,
    download_run,
    finished_ids,
    finished_images,
    job_seconds,
    submit_rows,
    write_media_summary,
)
from media import audio_checks, fingerprint  # noqa: E402
from records import read_csv, write_csv, write_default_inputs  # noqa: E402
from regression import evaluate_gate, write_baseline  # noqa: E402
from report import build_report, local_reviews  # noqa: E402
from state import RunState, RunStopped, write_json  # noqa: E402
from iams.safety import LiveRunRefused, check_env, require_live  # noqa: E402

SETTINGS = json.loads((HERE / "settings.json").read_text(encoding="utf-8"))


def load_settings_records(sample: bool) -> list[dict[str, str]]:
    data = HERE / "data"
    if not (data / "records.csv").is_file():
        write_default_inputs()
    path = data / ("sample.csv" if sample else "records.csv")
    return read_csv(path)


def dry_run(sample: bool) -> None:
    rows = load_settings_records(sample)
    command = dry_run_command(SETTINGS)
    print(f"Track: {SETTINGS['track']}")
    print(f"Records: {len(rows)} from {'sample.csv' if sample else 'records.csv'}")
    print(f"Image model: {SETTINGS['image_model']}")
    print(f"Audio model: {SETTINGS['audio_model']}")
    print("Dry run: no Job, no Token Factory call, no object written.")
    print("nebius " + " ".join(command))
    print("Configure Token Factory with NEBIUS_API_KEY and the OpenAI-compatible base URL")
    print(SETTINGS["token_factory_base_url"])
    print("Configure object storage with BUCKET and S3_ENDPOINT_URL", SETTINGS["s3_endpoint_default"])


async def simulate(out_dir: Path, interrupt_after: int) -> dict:
    rows = load_settings_records(sample=False)
    records = {row["id"]: row for row in rows}
    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True)
    state = RunState(out_dir / "state.json", "MOCK-capstone", [row["id"] for row in rows])
    backend = MockBackend(out_dir, interrupt_after=interrupt_after)
    batch = Batch(state=state, backend=backend, records=records, out_dir=out_dir)
    agent = build_agent(simulation_model(batch))
    result = await agent.run("Produce the campaign batch.", deps=batch)
    finished_before = list(backend.interrupted_finished)
    if finished_before:
        state.data["fingerprints_before_resume"] = backend.interrupted_fingerprints
        state.data["interrupted"] = True
        state.save()
    reviews = local_reviews(out_dir, rows)
    for review in reviews.values():
        review["image_source"] = "MOCK"
        review["image"] = "PASS"
    summary = build_report(
        out_dir=out_dir,
        records=rows,
        state=state.data,
        settings=SETTINGS,
        gpu_usd=0.0,
        judge_usd=0.0,
        reviews=reviews,
        status="MOCK",
    )
    summary["agent_output"] = str(result.output)
    summary["finished_before_interrupt"] = finished_before
    write_json(out_dir / "summary.json", summary)
    print(result.output)
    print(f"MOCK finished {summary['finished']} / {summary['records']}")
    print(f"MOCK regenerated {summary['regenerated']}")
    return summary


def wait_for_finished(
    backend: LiveBackend,
    job_id: str,
    bucket: str,
    run_id: str,
    out_dir: Path,
    record_ids: list[str],
    needed: int,
    guard=None,
) -> list[str]:
    deadline = time.monotonic() + 3600
    while time.monotonic() < deadline:
        if guard:
            try:
                guard()
            except RuntimeError:
                backend.cancel(job_id)
                raise
        download_run(bucket, run_id, out_dir)
        done = finished_ids(out_dir, record_ids)
        status = backend.status(job_id)["status"]
        print(f"{job_id} {status} finished {len(done)}/{len(record_ids)}", flush=True)
        if len(done) >= needed:
            return done
        if status in TERMINAL:
            # The Job may have written its last files after the sync above.
            download_run(bucket, run_id, out_dir)
            return finished_ids(out_dir, record_ids)
        time.sleep(5)
    backend.cancel(job_id)
    raise TimeoutError(job_id)


def wait_for_images(
    backend: LiveBackend,
    job_id: str,
    bucket: str,
    run_id: str,
    out_dir: Path,
    record_ids: list[str],
    needed: int,
    guard=None,
) -> list[str]:
    deadline = time.monotonic() + 3600
    while time.monotonic() < deadline:
        if guard:
            try:
                guard()
            except RuntimeError:
                backend.cancel(job_id)
                raise
        download_run(bucket, run_id, out_dir)
        done = finished_images(out_dir, record_ids)
        status = backend.status(job_id)["status"]
        print(f"{job_id} {status} images {len(done)}/{len(record_ids)}", flush=True)
        if len(done) >= needed:
            return done
        if status in TERMINAL:
            download_run(bucket, run_id, out_dir)
            return finished_images(out_dir, record_ids)
        time.sleep(5)
    backend.cancel(job_id)
    raise TimeoutError(job_id)


def live_generate(price_per_hour: float, sample: bool) -> None:
    require_live(True, "capstone generate")
    check_env(["BUCKET"])
    if shutil.which("nebius") is None or shutil.which("aws") is None:
        raise SystemExit("Live generate needs the nebius and aws CLIs. Run it from WSL Ubuntu.")
    rows = load_settings_records(sample)
    stamp = datetime.now(UTC).strftime("%Y%m%d-%H%M%S")
    run_id = f"cap-{stamp}"
    run_dir = HERE / "runs" / run_id
    out_dir = HERE / "outputs" / run_id
    run_dir.mkdir(parents=True)
    out_dir.mkdir(parents=True)
    bucket = bucket_from_env()
    state = RunState(run_dir / "state.json", run_id, [row["id"] for row in rows])
    backend = LiveBackend(bucket=bucket, run_id=run_id, run_dir=run_dir, settings=SETTINGS)
    records_path = run_dir / "records.csv"
    write_csv(records_path, rows)
    active_jobs: list[str] = []

    pause_after = 0 if sample else SETTINGS["interrupt_after"]
    budget = min(float(SETTINGS["budget_usd"]), 2.0)
    started = time.monotonic()

    def spent() -> float:
        return (time.monotonic() - started) * price_per_hour / 3600

    def guard() -> None:
        if spent() >= budget:
            raise RuntimeError(f"budget_limit ${budget:.2f}")

    def start_job(label: str, job_rows: list[dict[str, str]], stage: str, pause: int, purpose: str) -> str:
        job_id = submit_rows(backend, run_dir, label, job_rows, stage, pause)
        active_jobs.append(job_id)
        state.add_job(job_id, [row["id"] for row in job_rows], purpose)
        print(f"submitted {job_id} {stage} {label}", flush=True)
        return job_id

    try:
        image_job = start_job("g01", rows, "image", pause_after, "generate")
        if sample:
            wait_for_images(
                backend, image_job, bucket, run_id, out_dir, state.data["record_ids"], len(rows), guard
            )
            backend.cancel(image_job)
            if len(finished_images(out_dir, state.data["record_ids"])) < len(rows):
                raise RuntimeError(f"{image_job} stopped before every sample image")
            audio_job = start_job("a01", rows, "audio", 0, "audio")
            wait_for_finished(
                backend, audio_job, bucket, run_id, out_dir, state.data["record_ids"], len(rows), guard
            )
            backend.cancel(audio_job)
        else:
            wait_for_images(
                backend, image_job, bucket, run_id, out_dir, state.data["record_ids"], pause_after, guard
            )
            drawn = finished_images(out_dir, state.data["record_ids"])
            if len(drawn) < pause_after:
                raise RuntimeError(f"{image_job} stopped with {len(drawn)} images")
            backend.cancel(image_job)
            state.set_job_status(image_job, backend.status(image_job)["status"])
            first_rows = [row for row in rows if row["id"] in set(drawn[:pause_after])]
            audio_job = start_job("a01", first_rows, "audio", 0, "audio")
            wait_for_finished(
                backend,
                audio_job,
                bucket,
                run_id,
                out_dir,
                state.data["record_ids"],
                pause_after,
                guard,
            )
            backend.cancel(audio_job)
            before = finished_ids(out_dir, state.data["record_ids"])
            if len(before) < pause_after:
                raise RuntimeError(f"{audio_job} stopped with {len(before)} finished records")
            prints = {record_id: fingerprint(out_dir / "assets" / record_id) for record_id in before}
            state.data["fingerprints_before_resume"] = prints
            state.data["interrupted"] = True
            state.mark_finished(before)
            state.save()
            missing_images = [
                row for row in rows if row["id"] not in set(finished_images(out_dir, state.data["record_ids"]))
            ]
            guard()
            if missing_images:
                resume_id = start_job("g02", missing_images, "image", 0, "resume")
                print(f"resume {resume_id} remaining images {len(missing_images)}", flush=True)
                wait_for_images(
                    backend,
                    resume_id,
                    bucket,
                    run_id,
                    out_dir,
                    state.data["record_ids"],
                    len(state.data["record_ids"]),
                    guard,
                )
                backend.cancel(resume_id)
            missing_pairs = [row for row in rows if row["id"] not in set(before)]
            audio_resume = start_job("a02", missing_pairs, "audio", 0, "audio-resume")
            print(f"resume {audio_resume} remaining clips {len(missing_pairs)}", flush=True)
            wait_for_finished(
                backend,
                audio_resume,
                bucket,
                run_id,
                out_dir,
                state.data["record_ids"],
                len(state.data["record_ids"]),
                guard,
            )
            backend.cancel(audio_resume)
            download_run(bucket, run_id, out_dir)
            after = {
                record_id: fingerprint(out_dir / "assets" / record_id) for record_id in before
            }
            regenerated = [
                record_id for record_id in before if after.get(record_id) != prints.get(record_id)
            ]
            state.data["regenerated"] = regenerated
            state.save()
    finally:
        for running_id in active_jobs:
            try:
                backend.cancel(running_id)
            except Exception as exc:
                print(f"cleanup {running_id}: {exc}", flush=True)

    state.mark_finished(finished_ids(out_dir, state.data["record_ids"]))
    gpu_seconds = 0.0
    for job in list(state.data["jobs"]):
        info = backend.status(job["job_id"])
        state.set_job_status(job["job_id"], info["status"])
        gpu_seconds += job_seconds(info)
    summary = write_media_summary(
        out_dir=out_dir,
        rows=rows,
        state=state,
        gpu_seconds=gpu_seconds,
        price_per_hour=price_per_hour,
        status="ACTUAL-media-pending-judge",
        extra={
            "note": (
                "GPU media and Job cost are recorded. Image verdicts stay pending until the judge stage. "
                "Accepted-asset cost uses the later judge PASS set."
            )
        },
    )
    print(json.dumps({"run_id": run_id, "finished": summary["finished"], "jobs": state.data["jobs"]}, indent=2))


AGENT_RUN_ID = re.compile(r"agent-\d{8}-\d{6}")


def live_agent(
    price_per_hour: float, sample: bool, run_id: str | None = None, budget_usd: float | None = None
) -> dict:
    """The agent starts, checks and resumes the Jobs through its tools. Limits are enforced in code."""
    limits = SETTINGS["agent_run"]
    if not (math.isfinite(price_per_hour) and price_per_hour > 0):
        raise SystemExit("--price-per-hour must be above 0")
    if budget_usd is not None and not 0 < budget_usd <= limits["budget_usd"]:
        raise SystemExit(f"--budget-usd must be above 0 and at most {limits['budget_usd']:.2f}")
    if run_id and not AGENT_RUN_ID.fullmatch(run_id):
        raise SystemExit("--stage agent resumes only its own runs: agent-YYYYMMDD-HHMMSS")
    try:
        # interactive=True: the phrase is needed even when stdin is not a terminal.
        require_live(True, "capstone agent (GPU Jobs and Token Factory)", interactive=True)
    except EOFError as exc:
        raise LiveRunRefused("capstone agent: not confirmed. Nothing was started.") from exc
    check_env(["BUCKET", "NEBIUS_API_KEY"])
    if shutil.which("nebius") is None or shutil.which("aws") is None:
        raise SystemExit("The live agent needs the nebius and aws CLIs. Run it from WSL Ubuntu.")

    resuming = run_id is not None
    run_id = run_id or f"agent-{datetime.now(UTC).strftime('%Y%m%d-%H%M%S')}"
    run_dir = HERE / "runs" / run_id
    out_dir = HERE / "outputs" / run_id
    if resuming:
        if not (run_dir / "state.json").is_file():
            raise SystemExit(f"no saved state for {run_id}")
        rows = read_csv(run_dir / "records.csv")
    else:
        rows = load_settings_records(sample)
        run_dir.mkdir(parents=True)
        out_dir.mkdir(parents=True)
        write_csv(run_dir / "records.csv", rows)
    lock = run_dir / "agent.lock"
    try:
        lock.touch(exist_ok=False)
    except FileExistsError:
        raise SystemExit(f"{lock} exists. Delete it only if no other process is running {run_id}.") from None
    try:
        return _run_live_agent(run_id, run_dir, out_dir, rows, price_per_hour, sample, budget_usd, limits)
    finally:
        lock.unlink()


def _run_live_agent(
    run_id: str,
    run_dir: Path,
    out_dir: Path,
    rows: list[dict[str, str]],
    price_per_hour: float,
    sample: bool,
    budget_usd: float | None,
    limits: dict,
) -> dict:
    state = RunState(run_dir / "state.json", run_id, [row["id"] for row in rows])
    budget = budget_usd or state.data.get("budget_usd") or limits["sample_budget_usd" if sample else "budget_usd"]
    state.data["budget_usd"] = budget
    # The spot price can change between two processes. Count the whole run at the higher one.
    price_per_hour = max(price_per_hour, state.data.get("price_per_hour", 0.0))
    state.data["price_per_hour"] = price_per_hour
    state.save()
    settings = {**SETTINGS, "job_timeout": limits["job_timeout"]}
    media = LiveMedia(
        backend=LiveBackend(bucket=bucket_from_env(), run_id=run_id, run_dir=run_dir, settings=settings),
        state=state,
        out_dir=out_dir,
        price_per_hour=price_per_hour,
        budget_usd=budget,
        max_checks=limits["max_checks"],
        poll_s=limits["poll_s"],
    )
    batch = Batch(
        state=state,
        backend=media,
        records={row["id"]: row for row in rows},
        out_dir=out_dir,
        max_jobs=limits["max_jobs"],
    )
    usage_limits = UsageLimits(
        request_limit=limits["request_limit"],
        tool_calls_limit=limits["tool_calls_limit"],
        total_tokens_limit=limits["total_tokens_limit"],
    )
    usage = RunUsage()
    print(f"agent run {run_id}: {len(rows)} records, GPU budget ${budget:.2f}", flush=True)

    def stop(signum, frame):
        raise KeyboardInterrupt

    # SIGHUP is a closed terminal. Windows does not have it.
    names = [name for name in ("SIGTERM", "SIGHUP") if hasattr(signal, name)]
    previous = {getattr(signal, name): signal.signal(getattr(signal, name), stop) for name in names}
    previous[signal.SIGINT] = signal.getsignal(signal.SIGINT)
    result = None
    try:
        agent = build_agent(live_agent_model(limits))
        result = asyncio.run(
            agent.run("Produce the campaign batch.", deps=batch, usage_limits=usage_limits, usage=usage)
        )
    except (RunStopped, AgentRunError) as exc:
        print(f"agent stopped: {exc}", flush=True)
    finally:
        for number in previous:
            signal.signal(number, signal.SIG_IGN)  # a second Ctrl+C must not stop the cancellation
        left_running = batch.close()
        for number, handler in previous.items():
            signal.signal(number, handler)
        for job_id in left_running:
            print(f"WARNING {job_id} may still be running. Cancel it: nebius ai job cancel {job_id}", flush=True)
        try:
            media.sync()
            batch.refresh_finished()
        except (RuntimeError, OSError) as exc:
            print(f"last download failed: {exc}", flush=True)
        if state.missing():
            print(f"unfinished: {len(state.missing())}. Continue with --run-id {run_id}", flush=True)

    state.data["regenerated"] = batch.changed_records()
    state.save()
    summary = write_media_summary(
        out_dir=out_dir,
        rows=rows,
        state=state,
        gpu_seconds=media.gpu_seconds(),
        price_per_hour=price_per_hour,
        status="ACTUAL-agent-media-pending-judge",
        extra={
            "driver": "PydanticAI agent tools",
            "agent_models": [limits["model"], limits["fallback_model"]],
            "agent_usage": {
                "requests": usage.requests,
                "tool_calls": usage.tool_calls,
                "input_tokens": usage.input_tokens,
                "output_tokens": usage.output_tokens,
            },
            "agent_output": str(result.output) if result else None,
            "note": "Agent model tokens are counted but not priced. Image verdicts are pending.",
        },
    )
    print(json.dumps({"run_id": run_id, "finished": summary["finished"], "gpu_usd": summary["gpu_usd"]}, indent=2))
    problems = {
        "agent stopped early": result is None,
        "records unfinished": state.missing(),
        "finished files changed": state.data["regenerated"],
        "Jobs not confirmed as stopped": left_running,
    }
    if any(problems.values()):
        raise SystemExit(f"{run_id} failed: " + ", ".join(name for name, found in problems.items() if found))
    return summary


def live_judge_stage(run_id: str) -> None:
    require_live(True, "capstone judge")
    check_env(["NEBIUS_API_KEY"])
    out_dir = HERE / "outputs" / run_id
    rows = load_settings_records(sample=False)
    if not out_dir.is_dir():
        raise SystemExit(f"no outputs for {run_id}")
    asyncio.run(review_batch(out_dir, rows, run_id))


async def review_batch(out_dir: Path, rows: list[dict[str, str]], run_id: str) -> None:
    judge = build_live_judge()
    reviews = {}
    tokens_in = 0
    tokens_out = 0
    for row in rows:
        image_path = out_dir / "assets" / row["id"] / "image.png"
        cache = HERE / "runs" / run_id / "reviews" / f"{row['id']}.jsonl"
        image = await review_image(judge, row["brief"], image_path, cache)
        audio = audio_checks(out_dir / "assets" / row["id"] / "audio.wav", row["narration"])
        tokens_in += int(image.get("tokens_in") or 0)
        tokens_out += int(image.get("tokens_out") or 0)
        if judge_cost(tokens_in, tokens_out) > 0.50:
            raise RuntimeError("judge budget_limit $0.50")
        reviews[row["id"]] = {
            "image": image["verdict"],
            "audio": audio["verdict"],
            "audio_problems": audio["problems"],
            "image_source": "nvidia/Nemotron-3.5-Super-VL",
            "problems": image.get("problems") or [],
        }
        print(f"review {row['id']} image {image['verdict']} audio {audio['verdict']}", flush=True)
    write_json(out_dir / "reviews.json", reviews)
    state = json.loads((HERE / "runs" / run_id / "state.json").read_text(encoding="utf-8"))
    previous = json.loads((out_dir / "summary.json").read_text(encoding="utf-8"))
    summary = build_report(
        out_dir=out_dir,
        records=rows,
        state=state,
        settings=SETTINGS,
        gpu_usd=float(previous.get("gpu_usd") or 0),
        judge_usd=judge_cost(tokens_in, tokens_out),
        reviews=reviews,
        status="ACTUAL",
    )
    labels_path = HERE / "data" / "golden-labels.csv"
    if labels_path.is_file():
        try:
            summary["human_eval"] = compare(read_labels(labels_path), reviews)
        except ValueError as exc:
            summary["human_eval"] = {"pending": str(exc)}
    else:
        summary["human_eval"] = {
            "pending": "Label data/golden-labels.csv after looking at and listening to r001-r020."
        }
    write_json(out_dir / "summary.json", summary)
    print(json.dumps({"run_id": run_id, "accepted": summary["accepted"], "slo": summary["slo"]}, indent=2))


def eval_labels(path: Path, reviews_path: Path) -> None:
    labels = read_labels(path)
    reviews = json.loads(reviews_path.read_text(encoding="utf-8"))
    print(json.dumps(compare(labels, reviews), indent=2))


def run_gate(summary_path: Path, state_path: Path, reviews_path: Path, labels_path: Path, baseline_path: Path) -> None:
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    state = json.loads(state_path.read_text(encoding="utf-8"))
    reviews = json.loads(reviews_path.read_text(encoding="utf-8"))
    result = evaluate_gate(
        summary=summary,
        state=state,
        reviews=reviews,
        labels_path=labels_path,
        baseline_path=baseline_path if baseline_path.is_file() else None,
    )
    if result["passed"] and not baseline_path.is_file():
        write_baseline(baseline_path, result["evaluation"])
        result["baseline_written"] = str(baseline_path)
    print(json.dumps(result, indent=2))
    if not result["passed"]:
        raise SystemExit(1)


def main() -> None:
    load_dotenv(ROOT / ".env")
    parser = argparse.ArgumentParser(description="Industrial AI Media Studio capstone")
    parser.add_argument("--simulate", action="store_true")
    parser.add_argument("--sample", action="store_true", help="use the 3-record reviewer sample")
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--stage", choices=("generate", "agent", "judge"), default="generate")
    parser.add_argument("--price-per-hour", type=float)
    parser.add_argument("--budget-usd", type=float, help="GPU cap for --stage agent")
    parser.add_argument("--run-id")
    parser.add_argument("--eval", action="store_true")
    parser.add_argument("--gate", action="store_true")
    parser.add_argument("--labels", type=Path, default=HERE / "data" / "golden-labels.csv")
    parser.add_argument("--reviews", type=Path)
    parser.add_argument("--summary", type=Path)
    parser.add_argument("--state", type=Path)
    parser.add_argument("--baseline", type=Path, default=HERE / "evidence" / "baseline.json")
    args = parser.parse_args()

    if args.gate:
        if not (args.summary and args.state and args.reviews):
            raise SystemExit("--gate needs --summary, --state and --reviews")
        run_gate(args.summary, args.state, args.reviews, args.labels, args.baseline)
        return
    if args.eval:
        if args.reviews is None:
            raise SystemExit("--eval needs --reviews path to judge verdicts")
        eval_labels(args.labels, args.reviews)
        return
    if args.simulate:
        asyncio.run(simulate(HERE / "mock-out", SETTINGS["interrupt_after"]))
        return
    if args.live:
        if args.stage == "generate":
            if args.price_per_hour is None:
                raise SystemExit("--live --stage generate needs --price-per-hour from the spot price at run time")
            live_generate(args.price_per_hour, args.sample)
            return
        if args.stage == "agent":
            if args.price_per_hour is None:
                raise SystemExit("--live --stage agent needs --price-per-hour from the spot price at run time")
            live_agent(args.price_per_hour, args.sample, args.run_id, args.budget_usd)
            return
        if not args.run_id:
            raise SystemExit("--live --stage judge needs --run-id")
        live_judge_stage(args.run_id)
        return
    dry_run(args.sample)


if __name__ == "__main__":
    try:
        main()
    except LiveRunRefused as exc:
        raise SystemExit(str(exc)) from exc
