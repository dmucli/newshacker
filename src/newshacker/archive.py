"""History: one JSON file per day (UTC) in archive/, committed to the repo.
Only the last HISTORY_DAYS days are kept; older files are deleted.

Each run adds or updates every story seen on the front page that day, with the
best rank it reached that day. Summaries are copied in, so a day's page keeps
working after state.json has forgotten the story.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import config

FIELDS = ("id", "title", "url", "hn_url", "by", "score", "comments", "time", "summary", "discussion",
          "no_summary_reason", "article_status", "image", "embed_url", "read_via", "read_via_url", "fr", "topics")


def day_of(timestamp: float) -> str:
    return datetime.fromtimestamp(timestamp, timezone.utc).strftime("%Y-%m-%d")


def path_for(day: str, directory: Path = config.ARCHIVE_DIR) -> Path:
    return directory / f"{day}.json"


def load_day(day: str, directory: Path = config.ARCHIVE_DIR) -> dict:
    path = path_for(day, directory)
    if path.exists():
        return json.loads(path.read_text())
    return {"day": day, "stories": {}}


def days(directory: Path = config.ARCHIVE_DIR) -> list[str]:
    """All archived days, newest first."""
    if not directory.exists():
        return []
    return sorted((p.stem for p in directory.glob("????-??-??.json")), reverse=True)


def update(data: dict, now: float, directory: Path = config.ARCHIVE_DIR) -> str:
    """Record today's stories from state into today's file. Returns the day."""
    day = day_of(now)
    record = load_day(day, directory)
    ranks = {str(story_id): rank for rank, story_id in enumerate(data.get("front_page", []), start=1)}
    for key, story in data["stories"].items():
        if day_of(story.get("last_seen", 0)) != day:
            continue
        previous = record["stories"].get(key, {})
        entry = {field: story[field] for field in FIELDS if story.get(field) is not None}
        candidates = [r for r in (previous.get("best_rank"), ranks.get(key)) if r]
        entry["best_rank"] = min(candidates) if candidates else config.TOP_N
        record["stories"][key] = entry
    directory.mkdir(exist_ok=True)
    path_for(day, directory).write_text(json.dumps(record, indent=1, ensure_ascii=False, sort_keys=True) + "\n")
    prune(day, directory)
    return day


def prune(today: str, directory: Path = config.ARCHIVE_DIR, keep: int = config.HISTORY_DAYS) -> None:
    """Delete day files older than the last `keep` days (today included)."""
    oldest = (datetime.strptime(today, "%Y-%m-%d") - timedelta(days=keep - 1)).strftime("%Y-%m-%d")
    for day in days(directory):
        if day < oldest:
            path_for(day, directory).unlink()


def ordered(record: dict) -> list[dict]:
    """A day's stories, best-ranked first, then by points."""
    return sorted(record["stories"].values(), key=lambda s: (s.get("best_rank", 99), -s.get("score", 0)))
