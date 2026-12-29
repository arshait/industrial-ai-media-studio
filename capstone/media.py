"""Local checks for generated stills and spoken clips. No network."""

from __future__ import annotations

import hashlib
import wave
from pathlib import Path

PNG_END = bytes.fromhex("00000000 49454e44 ae426082")


def png_complete(path: Path) -> bool:
    if not path.is_file() or path.stat().st_size < 24:
        return False
    return path.read_bytes().endswith(PNG_END)


def wav_complete(path: Path) -> bool:
    if not path.is_file() or path.stat().st_size < 44:
        return False
    try:
        with wave.open(str(path), "rb") as handle:
            return handle.getnframes() > 0 and handle.getframerate() > 0
    except wave.Error:
        return False


def wav_seconds(path: Path) -> float:
    with wave.open(str(path), "rb") as handle:
        return handle.getnframes() / float(handle.getframerate())


def record_done(folder: Path) -> bool:
    return (
        (folder / "done.json").is_file()
        and png_complete(folder / "image.png")
        and wav_complete(folder / "audio.wav")
    )


def fingerprint(folder: Path) -> dict[str, str]:
    digest = {}
    for name in ("image.png", "audio.wav", "done.json"):
        path = folder / name
        digest[name] = hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else ""
    return digest


def audio_checks(path: Path, narration: str) -> dict:
    """Format checks for a spoken clip. This is not a listening test."""
    problems = []
    if not wav_complete(path):
        problems.append("audio file is missing or unreadable")
        return {"verdict": "RETRY", "problems": problems, "seconds": None}
    seconds = wav_seconds(path)
    if seconds < 1.0:
        problems.append("spoken clip is shorter than 1 second")
    if seconds > 20.0:
        problems.append("spoken clip is longer than 20 seconds")
    if not narration.strip():
        problems.append("narration text is empty")
    return {
        "verdict": "PASS" if not problems else "RETRY",
        "problems": problems,
        "seconds": round(seconds, 3),
    }
