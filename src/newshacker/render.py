"""Build the site: front page, one page per past day, and a list of past days.

    site/index.html              current front page
    site/archive/index.html      list of days
    site/archive/2026-12-08.html every story seen on the front page that day
"""

from __future__ import annotations

import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

from jinja2 import Environment, FileSystemLoader, select_autoescape

from . import archive, config
from .wiki import Link, linkify


def age(timestamp: int, now: float) -> str:
    minutes = max(0, int((now - timestamp) / 60))
    if minutes < 60:
        return f"{minutes} min ago"
    hours = minutes // 60
    return f"{hours} h ago" if hours < 48 else f"{hours // 24} days ago"


def day_label(day: str) -> str:
    date = datetime.strptime(day, "%Y-%m-%d")
    return f"{date:%A} {date.day} {date:%B %Y}"


def story_view(story: dict, now: float) -> dict:
    summary = story.get("summary")
    url = story.get("url")
    domain = (urlparse(url).hostname or "").removeprefix("www.") if url else ""
    embed_url = story.get("embed_url")
    view = {
        "id": story["id"],
        "title": story["title"],
        "headline": story["title"],
        "link": url or story["hn_url"],
        "hn_url": story["hn_url"],
        "domain": domain,
        "score": story.get("score", 0),
        "comments": story.get("comments", 0),
        "age": age(story.get("time", now), now),
        "summary_html": None,
        "partial": story.get("article_status") == "partial",
        "unchecked": False,
        "show_hn_title": False,
        "no_summary_reason": story.get("no_summary_reason") or "No summary yet",
        "discussion": story.get("discussion"),
        "image": story.get("image"),
        "embed_url": embed_url,
        "is_video": bool(embed_url and "youtube" in embed_url),
    }
    if summary:
        links = [Link(**link) for link in summary.get("links", [])]
        view["headline"] = summary["headline"]
        view["summary_html"] = linkify(summary["paragraphs"], links)
        view["unchecked"] = summary.get("unchecked", False)
        view["show_hn_title"] = summary["headline"].strip().lower() != story["title"].strip().lower()
    return view


def _env() -> Environment:
    return Environment(loader=FileSystemLoader(config.TEMPLATES_DIR), autoescape=select_autoescape(["html"]))


def _common(now: float) -> dict:
    return {"article_model": config.ARTICLE_MODEL, "discussion_model": config.DISCUSSION_MODEL,
            "updated": datetime.fromtimestamp(now, timezone.utc).strftime("%d %b %Y, %H:%M UTC")}


def render(state: dict, over_budget: bool = False, now: float | None = None) -> str:
    """The front page."""
    now = now or time.time()
    stories = [state["stories"][str(i)] for i in state["front_page"] if str(i) in state["stories"]]
    common = _common(now)
    return _env().get_template("index.html").render(
        **common,
        page_title="newshacker",
        subtitle=f"The Hacker News front page in plain English. Updated {common['updated']}. "
                 "Dotted links go to Wikipedia.",
        section="front", root="",
        stories=[story_view(s, now) for s in stories],
        over_budget=over_budget,
    )


def render_day(record: dict, previous_day: str | None, next_day: str | None, now: float) -> str:
    day = record["day"]
    return _env().get_template("index.html").render(
        **_common(now),
        page_title=f"newshacker, {day_label(day)}",
        subtitle=f"Every story that reached the Hacker News front page on {day_label(day)} (UTC), "
                 "best-ranked first.",
        section="archive", root="../",
        stories=[story_view(s, now) for s in archive.ordered(record)],
        previous_day=previous_day, previous_day_label=previous_day and day_label(previous_day),
        next_day=next_day, next_day_label=next_day and day_label(next_day),
        over_budget=False,
    )


def render_archive_index(day_list: list[dict], now: float) -> str:
    return _env().get_template("archive.html").render(
        **_common(now),
        page_title="newshacker, past days",
        subtitle=f"The last {config.HISTORY_DAYS} days. Each page lists the stories that reached the front page that day.",
        section="archive", root="../",
        days=day_list,
    )


def write_site(state: dict, over_budget: bool = False, now: float | None = None,
               site_dir: Path = config.SITE_DIR, archive_dir: Path = config.ARCHIVE_DIR) -> None:
    now = now or time.time()
    (site_dir / "archive").mkdir(parents=True, exist_ok=True)
    (site_dir / "index.html").write_text(render(state, over_budget, now))

    all_days = archive.days(archive_dir)  # newest first
    listing = []
    for i, day in enumerate(all_days):
        record = archive.load_day(day, archive_dir)
        newer = all_days[i - 1] if i > 0 else None
        older = all_days[i + 1] if i + 1 < len(all_days) else None
        (site_dir / "archive" / f"{day}.html").write_text(render_day(record, older, newer, now))
        listing.append({"day": day, "label": day_label(day), "count": len(record["stories"])})
    (site_dir / "archive" / "index.html").write_text(render_archive_index(listing, now))
