"""Report which live-run settings and tools are in place, without printing any secret value."""

import os
import shutil
import sys
from pathlib import Path

import dotenv

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from iams.safety import LIVE_ENV, mask  # noqa: E402

dotenv.load_dotenv(ROOT / "homework-02" / ".env")
dotenv.load_dotenv(ROOT / ".env")

for name in ["NEBIUS_API_KEY", "BUCKET"]:
    print(f"{name:<16}{mask(os.environ.get(name))}")
print(f"{LIVE_ENV:<16}{os.environ.get(LIVE_ENV, '0')}  (1 allows paid runs)")
for tool in ["nebius", "aws"]:
    print(f"{tool + ' CLI':<16}{'found' if shutil.which(tool) else 'MISSING (needed for GPU runs)'}")
