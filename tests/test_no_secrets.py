"""No secrets in the project files, and the ignore rules that keep them out."""

import re
import subprocess

from conftest import ROOT

SKIP_DIRS = {".venv", ".git", "__pycache__", ".pytest_cache", ".ipynb_checkpoints"}
BINARY = {".png", ".webp", ".mp4", ".jpg", ".jpeg", ".gif", ".pyc"}
SECRET_PATTERNS = {
    "private key": re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    "AWS access key id": re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    "bearer token": re.compile(r"Bearer\s+[A-Za-z0-9._\-]{24,}"),
    "OpenAI-style key": re.compile(r"\bsk-[A-Za-z0-9]{20,}\b"),
    "assigned secret": re.compile(
        r"(?i)\b(NEBIUS_API_KEY|TOKEN|VIDEO_TOKEN|AWS_SECRET_ACCESS_KEY|SECRET)\s*=\s*['\"]?(?!your-|\.\.\.|<)[A-Za-z0-9/+_\-]{20,}"),
}


def project_files():
    for path in ROOT.rglob("*"):
        if path.is_file() and not SKIP_DIRS & set(path.relative_to(ROOT).parts) and path.suffix not in BINARY:
            yield path


def test_no_secret_patterns_in_project_files():
    hits = []
    for path in project_files():
        text = path.read_text(encoding="utf-8", errors="ignore")
        for name, pattern in SECRET_PATTERNS.items():
            if pattern.search(text):
                hits.append(f"{path.relative_to(ROOT)}: {name}")
    assert not hits, hits


def test_env_files_are_ignored_and_example_is_not():
    def ignored(rel):
        return subprocess.run(["git", "check-ignore", "-q", rel], cwd=ROOT).returncode == 0

    for rel in [".env", "homework-02/.env", ".venv/x", "notebooks/.ipynb_checkpoints/x", "key.pem",
                "service-account.json", "model.safetensors"]:
        assert ignored(rel), rel
    assert not ignored(".env.example")


def test_env_example_has_only_placeholders():
    for line in (ROOT / ".env.example").read_text().splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            key, value = line.split("=", 1)
            assert value in ("0", "") or value.startswith(("your-", "https://...")), line
