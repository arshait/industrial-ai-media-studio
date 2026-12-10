"""Find what can still bill: Endpoints and Jobs that haven't ended. Lists by default.

    python scripts/cleanup.py           # read-only: list them
    python scripts/cleanup.py --apply   # delete agent-... Endpoints, cancel and delete unfinished Jobs

It uses the course's own gpu_utils (lesson 2.3) and the `nebius` CLI profile. Listing is free;
--apply only removes resources, it never creates one. Storage in your bucket is not touched:
see docs/cleanup.md for the bucket and the console checks.
"""

from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "homework-02"))

import gpu_utils  # noqa: E402


def unfinished_jobs() -> list[tuple[str, str, str]]:
    """(ID, name, state) of every Job in the CLI profile's project that hasn't ended."""
    items = gpu_utils.nebius("ai", "job", "list").get("items", [])
    found = [(j["metadata"]["id"], j["metadata"].get("name", "?"), j.get("status", {}).get("state", "?"))
             for j in items]
    return [j for j in found if j[2] not in gpu_utils.FINAL]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--apply", action="store_true", help="delete/cancel what is listed (asks first)")
    args = parser.parse_args()

    if shutil.which("nebius") is None:
        print("The nebius CLI isn't on PATH here: nothing can be listed. On this PC it is in WSL Ubuntu: run "
              ".venv-linux/bin/python scripts/cleanup.py there, or check the console (docs/cleanup.md).")
        return 2

    endpoints = gpu_utils.agent_endpoint_states()
    jobs = unfinished_jobs()
    print("agent-... Endpoints:", endpoints or "none")
    print("Jobs that haven't ended:", jobs or "none")
    if not args.apply or not (endpoints or jobs):
        return 0

    answer = input("Delete these Endpoints and cancel/delete these Jobs? Type DELETE to go on: ")
    if answer.strip() != "DELETE":
        print("Nothing changed.")
        return 1
    if endpoints:
        gpu_utils.delete_agent_endpoints()
    if jobs:
        gpu_utils.delete_unfinished_jobs([job_id for job_id, _, _ in jobs])
    return 0


if __name__ == "__main__":
    sys.exit(main())
