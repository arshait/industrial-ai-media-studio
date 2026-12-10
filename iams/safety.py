"""Guards in front of everything that costs money.

Live runs need all three: IAMS_ALLOW_LIVE=1 in the environment, an explicit --live flag (or
allow_live=True in a notebook) and, in a terminal, typing the confirmation phrase.
Credential checks report only whether a value is set, never the value.
"""

from __future__ import annotations

import os
import shutil
import sys

LIVE_ENV = "IAMS_ALLOW_LIVE"
CONFIRM_PHRASE = "I ACCEPT GPU AND API CHARGES"
PLACEHOLDER_MARKERS = ("your-", "...", "<", "changeme", "xxx")


class LiveRunRefused(RuntimeError):
    """A live (paid) step was asked for without every opt-in in place."""


class MissingCredentials(RuntimeError):
    """A live step needs settings that aren't there. The message names them, never their values."""


def is_placeholder(value: str | None) -> bool:
    if value is None or not value.strip():
        return True
    v = value.strip().lower()
    return any(marker in v for marker in PLACEHOLDER_MARKERS)


def mask(value: str | None) -> str:
    """What is safe to print about a secret: set or not, and its length."""
    if value is None or not value.strip():
        return "<missing>"
    if is_placeholder(value):
        return "<placeholder>"
    return f"<set, {len(value)} chars>"


def check_env(names: list[str], env: dict | None = None) -> dict[str, str]:
    """Raise MissingCredentials listing the missing names; return {name: mask(value)}."""
    env = os.environ if env is None else env
    report = {name: mask(env.get(name)) for name in names}
    missing = [name for name, state in report.items() if state in ("<missing>", "<placeholder>")]
    if missing:
        raise MissingCredentials(
            "Missing or placeholder settings: " + ", ".join(missing)
            + ". Put them in .env (see .env.example). Nothing was started."
        )
    return report


def check_tools(tools: list[str]) -> dict[str, bool]:
    """Which command-line tools are on PATH (nebius, aws)."""
    return {tool: shutil.which(tool) is not None for tool in tools}


def require_live(allow_live: bool, what: str, *, env: dict | None = None,
                 interactive: bool | None = None, ask=input) -> None:
    """Raise LiveRunRefused unless every opt-in for a paid step is there."""
    env = os.environ if env is None else env
    if not allow_live:
        raise LiveRunRefused(f"{what}: offline mode. Pass --live (or allow_live=True) to run it live.")
    if env.get(LIVE_ENV) != "1":
        raise LiveRunRefused(f"{what}: set {LIVE_ENV}=1 for this session to allow paid runs.")
    if interactive is None:
        interactive = sys.stdin is not None and sys.stdin.isatty()
    if interactive:
        print(f"\n{what} will start paid resources on Nebius (GPU and/or Token Factory).")
        answer = ask(f'Type "{CONFIRM_PHRASE}" to continue: ')
        if answer.strip() != CONFIRM_PHRASE:
            raise LiveRunRefused(f"{what}: not confirmed. Nothing was started.")
