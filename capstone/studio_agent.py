"""Multimodal capstone agent: submit a GPU Job, check it, resume unfinished records.

The tools return Job IDs and saved state. They do not block until every asset exists.
GPU generation uses two models: Z-Image-Turbo for the still and Kokoro for speech.
The rules that protect money and finished files are in `Batch`, not in the prompt.
"""

from __future__ import annotations

import os
import threading
from dataclasses import dataclass, field

from pydantic_ai import Agent, ModelRetry, RunContext, Tool

from backend import TERMINAL
from media import fingerprint, record_done
from state import RunState, RunStopped

INSTRUCTIONS = """
You produce one product still and one spoken teaser for each campaign record.

1. Call missing_records to see which ids still need media and whether a Job is active.
2. If a Job is active, call check_media_job with its ID until it stops.
3. If records are missing and no Job is active, call submit_media_job. It starts an image Job
   first, and an audio Job once the images exist. Keep the Job ID.
4. If a Job stopped before its records finished (FAILED, ERROR or CANCELLED), call
   resume_missing_job instead.
5. After a Job stops, call missing_records again. Repeat until nothing is missing.
6. Then say the batch is complete and list the Job IDs.

Call one tool at a time. Do not claim a real product, brand or certification.
""".strip()


@dataclass
class Batch:
    state: RunState
    backend: object
    records: dict[str, dict]
    out_dir: object
    max_jobs: int = 6
    submitted: list[str] = field(default_factory=list)
    closed: bool = False
    # Tools run in a worker thread, so close() must wait for a submit that is still in progress.
    lock: threading.Lock = field(default_factory=threading.Lock)

    def refresh_finished(self) -> list[str]:
        finished = [
            record_id
            for record_id in self.state.data["record_ids"]
            if record_done(self.out_dir / "assets" / record_id)
        ]
        self.state.mark_finished(finished)
        return finished

    def active_jobs(self) -> list[str]:
        active = []
        for job in self.state.data["jobs"]:
            if job["status"] in TERMINAL:
                continue
            status = self.backend.status(job["job_id"])["status"]
            self.state.set_job_status(job["job_id"], status)
            if status not in TERMINAL:
                active.append(job["job_id"])
        return active

    def start_job(self, record_ids: list[str] | None, purpose: str) -> dict | None:
        """Start one Job for the unfinished part of record_ids. None if nothing is unfinished."""
        with self.lock:
            if self.closed:
                raise RunStopped("the run is closing")
            unknown = [record_id for record_id in record_ids or [] if record_id not in self.records]
            if unknown:
                raise ModelRetry(f"Unknown record ids: {unknown}")
            self.backend.sync()
            finished = self.refresh_finished()
            wanted = [
                record_id
                for record_id in self.state.missing()
                if record_ids is None or record_id in record_ids
            ]
            if not wanted:
                return None
            active = self.active_jobs()
            if active:
                raise ModelRetry(f"{active[0]} is still active. Call check_media_job with that ID.")
            if len(self.state.data["jobs"]) >= self.max_jobs:
                raise RunStopped(f"job_limit {self.max_jobs} Jobs")
            prints = self.state.data["fingerprints_before_resume"]
            for record_id in finished:
                prints.setdefault(record_id, fingerprint(self.out_dir / "assets" / record_id))
            stage, job_ids = self.backend.plan(wanted)
            job_id = self.backend.submit(job_ids, self.records, purpose=purpose, stage=stage)
            if any(job["status"] in TERMINAL - {"COMPLETED"} for job in self.state.data["jobs"]):
                self.state.data["interrupted"] = True
            self.state.add_job(job_id, job_ids, purpose, stage)
            self.submitted.append(job_id)
        return {"job_id": job_id, "stage": stage, "record_ids": job_ids, "status": "submitted"}

    def changed_records(self) -> list[str]:
        """Records that were finished before a later Job and whose files are different now."""
        return [
            record_id
            for record_id, prints in self.state.data["fingerprints_before_resume"].items()
            if fingerprint(self.out_dir / "assets" / record_id) != prints
        ]

    def close(self) -> list[str]:
        """Refuse new Jobs, cancel every active one and return the IDs that did not stop."""
        left = []
        with self.lock:
            self.closed = True
            for job in self.state.data["jobs"]:
                if job["status"] in TERMINAL:
                    continue
                try:
                    status = self.backend.cancel(job["job_id"])["status"]
                    self.state.set_job_status(job["job_id"], status)
                except Exception as exc:
                    print(f"cleanup {job['job_id']}: {exc}", flush=True)
                    left.append(job["job_id"])
        return left


def missing_records(ctx: RunContext[Batch]) -> dict:
    """Return the ids that still need a finished image and audio pair, and any active Job ID."""
    batch = ctx.deps
    batch.backend.sync()
    batch.refresh_finished()
    return {"missing": batch.state.missing(), "active_jobs": batch.active_jobs()}


def submit_media_job(ctx: RunContext[Batch], record_ids: list[str] | None = None) -> dict:
    """Start one asynchronous GPU Job and return its ID. Leave record_ids out for every unfinished record."""
    job = ctx.deps.start_job(record_ids, "generate")
    if job is None:
        raise ModelRetry("Every requested record is already finished. Call missing_records.")
    return job


async def check_media_job(ctx: RunContext[Batch], job_id: str) -> dict:
    """Read the current status of one Job from this run, without waiting for the Job to finish."""
    batch = ctx.deps
    try:
        batch.state.job(job_id)
    except KeyError as exc:
        raise ModelRetry(f"{job_id} is not a Job from this run.") from exc
    status = (await batch.backend.poll(job_id))["status"]
    batch.state.set_job_status(job_id, status)
    batch.refresh_finished()
    print(f"{job_id} {status} missing {len(batch.state.missing())}", flush=True)
    return {
        "job_id": job_id,
        "status": status,
        "active": status not in TERMINAL,
        "missing_count": len(batch.state.missing()),
    }


def resume_missing_job(ctx: RunContext[Batch]) -> dict:
    """Start a new GPU Job for records that are still unfinished after a Job stopped early."""
    job = ctx.deps.start_job(None, "resume")
    return job or {"job_id": None, "record_ids": [], "status": "nothing_to_resume"}


def build_agent(model) -> Agent:
    tools = [missing_records, submit_media_job, check_media_job, resume_missing_job]
    agent = Agent(
        name="capstone_media_agent",
        model=model,
        deps_type=Batch,
        # sequential: two calls in one model reply must not both submit or both write state.json.
        tools=[Tool(function, sequential=True) for function in tools],
        instructions=INSTRUCTIONS,
        retries=3,
    )

    @agent.output_validator
    def batch_is_complete(ctx: RunContext[Batch], output: str) -> str:
        missing = ctx.deps.state.missing()
        if missing:
            raise ModelRetry(f"{len(missing)} records are unfinished. Keep using the tools.")
        return output

    return agent


def live_agent_model(limits: dict):
    """The tool-calling model on Token Factory, and a second one if the first is overloaded."""
    from pydantic_ai.models.fallback import FallbackModel
    from pydantic_ai.models.openai import OpenAIChatModel
    from pydantic_ai.providers.openai import OpenAIProvider

    from judge import TOKEN_FACTORY_URL

    provider = OpenAIProvider(base_url=TOKEN_FACTORY_URL, api_key=os.environ["NEBIUS_API_KEY"])
    return FallbackModel(
        *(OpenAIChatModel(model_name=limits[name], provider=provider) for name in ("model", "fallback_model"))
    )


def simulation_model(batch: Batch):
    from iams.scripted import scripted_model, text, tool

    def policy(messages, info):
        del info
        called = []
        for message in messages:
            for part in getattr(message, "parts", []):
                name = getattr(part, "tool_name", None)
                if name:
                    called.append(name)
        batch.refresh_finished()
        missing = batch.state.missing()
        running = [
            job["job_id"]
            for job in batch.state.data["jobs"]
            if job["status"] in {"submitted", "RUNNING", "PROVISIONING", "STARTING"}
        ]
        if not called:
            return [tool("missing_records")]
        if missing and not running and "submit_media_job" not in called:
            return [tool("submit_media_job", record_ids=missing)]
        if running:
            job_id = running[-1]
            status = batch.backend.status(job_id)["status"]
            if status == "RUNNING":
                return [tool("check_media_job", job_id=job_id)]
            if missing:
                return [tool("resume_missing_job")]
        if missing and "resume_missing_job" not in called:
            return [tool("resume_missing_job")]
        if missing:
            return [tool("missing_records")]
        jobs = ", ".join(job["job_id"] for job in batch.state.data["jobs"])
        return [text(f"MOCK: batch complete. Jobs: {jobs}")]

    return scripted_model(policy)
