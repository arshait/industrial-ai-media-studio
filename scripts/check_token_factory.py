"""Check the Token Factory key and that the course models are available, without spending tokens.

    python scripts/check_token_factory.py

It calls only GET /v1/models, which lists models and runs no inference. The key is read from
.env and never printed. Exit code 0: the key works and MODEL_NAME is listed.
"""

import os
import sys
from pathlib import Path

import dotenv
import requests

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "homework-02"))

from agent_utils import FALLBACK_NAMES, MODEL_NAME  # noqa: E402
from iams.safety import is_placeholder, mask  # noqa: E402

BASE_URL = "https://api.tokenfactory.nebius.com/v1"

dotenv.load_dotenv(ROOT / "homework-02" / ".env")
dotenv.load_dotenv(ROOT / ".env")
key = os.environ.get("NEBIUS_API_KEY")
print(f"NEBIUS_API_KEY  {mask(key)}")
if is_placeholder(key):
    sys.exit("Put your Token Factory key in .env first.")

response = requests.get(f"{BASE_URL}/models", headers={"Authorization": f"Bearer {key}"}, timeout=30)
if response.status_code != 200:
    sys.exit(f"Token Factory answered HTTP {response.status_code}: check the key (its value isn't shown).")
listed = {m.get("id") for m in response.json().get("data", [])}
for name in (MODEL_NAME, *FALLBACK_NAMES):
    print(f"{'listed ' if name in listed else 'MISSING'}  {name}{'  (MODEL_NAME)' if name == MODEL_NAME else ''}")
sys.exit(0 if MODEL_NAME in listed else 1)
