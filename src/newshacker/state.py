"""state.json: what has been summarized already, and what it cost.

It's committed back to the repository after each run, so the next run (on a fresh
GitHub machine) knows what to skip.
"""

from __future__ import annotations

import json
import time
from pathlib import Path

from . import config


def load(path: Path = config.STATE_FILE) -> dict:
    if path.exists():
        data = json.loads(path.read_text())
    else:
        data = {}
    data.setdefault("stories", {})
    data.setdefault("spend_usd", {})
    data.setdefault("front_page", [])
    data.setdefault("wikipedia", {})
    data.setdefault("wikipedia_fr", {})
    return data


def save(data: dict, path: Path = config.STATE_FILE) -> None:
    prune(data)
    path.write_text(json.dumps(data, indent=1, ensure_ascii=False, sort_keys=True) + "\n")


def prune(data: dict, now: float | None = None) -> None:
    now = now or time.time()
    cutoff = now - config.FORGET_AFTER_DAYS * 86400
    front = set(str(i) for i in data.get("front_page", []))
    data["stories"] = {
        key: story for key, story in data["stories"].items()
        if key in front or story.get("last_seen", now) >= cutoff
    }
    # Keep 60 days of spending history.
    days = sorted(data["spend_usd"])
    for day in days[:-60]:
        del data["spend_usd"][day]
