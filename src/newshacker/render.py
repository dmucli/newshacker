"""Build site/index.html from state.json."""

from __future__ import annotations

import time
from datetime import datetime, timezone
from urllib.parse import urlparse

from jinja2 import Environment, FileSystemLoader, select_autoescape

from . import config
from .wiki import Link, linkify


def age(timestamp: int, now: float) -> str:
    minutes = max(0, int((now - timestamp) / 60))
    if minutes < 60:
        return f"{minutes} min ago"
    hours = minutes // 60
    return f"{hours} h ago" if hours < 48 else f"{hours // 24} days ago"


def story_view(story: dict, now: float) -> dict:
    summary = story.get("summary")
    url = story.get("url")
    domain = (urlparse(url).hostname or "").removeprefix("www.") if url else ""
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
    }
    if summary:
        links = [Link(**link) for link in summary.get("links", [])]
        view["headline"] = summary["headline"]
        view["summary_html"] = linkify(summary["paragraphs"], links)
        view["unchecked"] = summary.get("unchecked", False)
        view["show_hn_title"] = summary["headline"].strip().lower() != story["title"].strip().lower()
    return view


def render(state: dict, over_budget: bool = False, now: float | None = None) -> str:
    now = now or time.time()
    env = Environment(loader=FileSystemLoader(config.TEMPLATES_DIR),
                      autoescape=select_autoescape(["html"]))
    stories = [state["stories"][str(i)] for i in state["front_page"] if str(i) in state["stories"]]
    return env.get_template("index.html").render(
        stories=[story_view(s, now) for s in stories],
        updated=datetime.fromtimestamp(now, timezone.utc).strftime("%d %b %Y, %H:%M UTC"),
        article_model=config.ARTICLE_MODEL,
        discussion_model=config.DISCUSSION_MODEL,
        over_budget=over_budget,
    )


def write_site(state: dict, over_budget: bool = False) -> None:
    config.SITE_DIR.mkdir(exist_ok=True)
    (config.SITE_DIR / "index.html").write_text(render(state, over_budget))
