"""Multimodal capstone agent: submit a GPU Job, check it, resume unfinished records.

The tools return Job IDs and saved state. They do not block until every asset exists.
GPU generation uses two models: Z-Image-Turbo for the still and Kokoro for speech.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from pydantic_ai import Agent, ModelRetry, RunContext

from state import RunState

INSTRUCTIONS = """
You produce one product still and one spoken teaser for each campaign record.

1. Call missing_records to see which ids still need media.
2. Call submit_media_job once for those ids. Keep the Job ID.
3. Call check_media_job with that Job ID. If the Job is still running, check again.
4. If the Job stopped before every record finished, call resume_missing_job.
5. When missing_records is empty, say the batch is complete and list the Job IDs.

Do not claim a real product, brand or certification. Do not start a second Job for
records that are already finished.
""".strip()


@dataclass
class Batch:
    state: RunState
    backend: object
    records: dict[str, dict]
    out_dir: object
    submitted: list[str] = field(default_factory=list)

    def refresh_finished(self) -> list[str]:
        from media import record_done

        finished = [
            record_id
            for record_id in self.state.data["record_ids"]
            if record_done(self.out_dir / "assets" / record_id)
        ]
        self.state.mark_finished(finished)
        return finished


def missing_records(ctx: RunContext[Batch]) -> list[str]:
    """Return record ids that do not yet have a finished image and audio pair."""
    batch = ctx.deps
    batch.refresh_finished()
    return batch.state.missing()


def submit_media_job(ctx: RunContext[Batch], record_ids: list[str]) -> dict:
    """Start one asynchronous GPU Job for the given unfinished records and return its ID."""
    batch = ctx.deps
    batch.refresh_finished()
    missing = set(batch.state.missing())
    wanted = [record_id for record_id in record_ids if record_id in missing]
    if not wanted:
        raise ModelRetry("Every requested record is already finished. Call missing_records.")
    unknown = [record_id for record_id in record_ids if record_id not in batch.records]
    if unknown:
        raise ModelRetry(f"Unknown record ids: {unknown}")
    job_id = batch.backend.submit(wanted, batch.records, purpose="generate")
    batch.state.add_job(job_id, wanted, "generate")
    batch.submitted.append(job_id)
    return {"job_id": job_id, "record_ids": wanted, "status": "submitted"}


def check_media_job(ctx: RunContext[Batch], job_id: str) -> dict:
    """Read one Job ID from saved state and return its current status without waiting for the batch."""
    batch = ctx.deps
    try:
        batch.state.job(job_id)
    except KeyError as exc:
        raise ModelRetry(f"{job_id} is not a Job from this run.") from exc
    if hasattr(batch.backend, "advance") and batch.backend.status(job_id)["status"] == "RUNNING":
        status = batch.backend.advance(job_id)
    else:
        status = batch.backend.status(job_id)
    batch.state.set_job_status(job_id, status["status"])
    batch.refresh_finished()
    status["missing"] = batch.state.missing()
    return status


def resume_missing_job(ctx: RunContext[Batch]) -> dict:
    """Start a new GPU Job for records that are still unfinished after an interruption."""
    batch = ctx.deps
    batch.refresh_finished()
    missing = batch.state.missing()
    if not missing:
        return {"job_id": None, "record_ids": [], "status": "nothing_to_resume"}
    job_id = batch.backend.submit(missing, batch.records, purpose="resume")
    batch.state.add_job(job_id, missing, "resume")
    batch.submitted.append(job_id)
    return {"job_id": job_id, "record_ids": missing, "status": "submitted"}


def build_agent(model) -> Agent:
    return Agent(
        name="capstone_media_agent",
        model=model,
        deps_type=Batch,
        tools=[missing_records, submit_media_job, check_media_job, resume_missing_job],
        instructions=INSTRUCTIONS,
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
