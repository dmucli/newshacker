"""Build the site from state.json and archive/.

    site/index.html                 Hacker News front page now
    site/archive/index.html         Hacker News, list of past days
    site/archive/2026-12-08.html    every story seen on the front page that day
    site/wikipedia/index.html       Wikipedia's most-read articles, latest day
    site/wikipedia/2026-12-07.html  same, for each of the last 7 days
    site/about.html                 how it works
"""

from __future__ import annotations

import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

from markupsafe import Markup
from jinja2 import Environment, FileSystemLoader, select_autoescape

from . import archive, config
from .wiki import Link, linkify

HN_DESCRIPTION = "The Hacker News front page, summarized in plain English, with technical terms explained."
WIKI_DESCRIPTION = "Why people read these Wikipedia articles yesterday, explained in plain English."


def age(timestamp: int, now: float) -> str:
    minutes = max(0, int((now - timestamp) / 60))
    if minutes < 60:
        return f"{minutes} min ago"
    hours = minutes // 60
    return f"{hours} h ago" if hours < 48 else f"{hours // 24} days ago"


def day_label(day: str) -> str:
    date = datetime.strptime(day, "%Y-%m-%d")
    return f"{date:%A} {date.day} {date:%B %Y}"


def short_number(n: int) -> str:
    if n >= 1_000_000:
        return f"{n / 1_000_000:.1f}".rstrip("0").rstrip(".") + "M"
    if n >= 1_000:
        return f"{n / 1_000:.0f}k"
    return str(n)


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
        "read_note_html": None,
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
        view["read_note_html"] = read_note(summary, story)
    return view


def read_note(summary: dict, story: dict) -> Markup | None:
    """Say where the text came from when the site itself refused us."""
    if summary.get("via") == "coverage":
        sources = [Markup('<a href="{}">{}</a>').format(src["url"], src["label"])
                   for src in summary.get("sources", []) if src.get("url", "").startswith("http")]
        note = Markup("The site blocked our reader, so this is based on other reporting")
        return note + (Markup(": ") + Markup(", ").join(sources) + Markup(".") if sources else Markup("."))
    if story.get("read_via") == "archive" and story.get("read_via_url"):
        return Markup('Read from the <a href="{}">Internet Archive\'s copy</a> of the page.').format(
            story["read_via_url"])
    return None


def wiki_view(article: dict) -> dict:
    view = dict(article)
    view["views_label"] = short_number(article.get("views", 0))
    summary = article.get("summary")
    if summary:
        links = [Link(**link) for link in summary.get("links", [])]
        why_html, about_html = linkify([summary["why"], summary["about"]], links)
        view["why_html"], view["about_html"] = why_html, about_html
    return view


class Site:
    def __init__(self, now: float, over_budget: bool = False):
        self.now = now
        self.over_budget = over_budget
        self.env = Environment(loader=FileSystemLoader(config.TEMPLATES_DIR),
                               autoescape=select_autoescape(["html"]))
        updated = datetime.fromtimestamp(now, timezone.utc)
        self.common = {
            "updated": updated.strftime("%d %b, %H:%M UTC"),
            "updated_iso": updated.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "article_model": config.ARTICLE_MODEL,
            "discussion_model": config.DISCUSSION_MODEL,
            "wiki_top_n": config.WIKI_TOP_N,
            "over_budget": over_budget,
        }

    def page(self, template: str, **values) -> str:
        return self.env.get_template(template).render(**self.common, **values)

    # --- Hacker News ----------------------------------------------------------

    def front_page(self, state: dict) -> str:
        stories = [state["stories"][str(i)] for i in state["front_page"] if str(i) in state["stories"]]
        return self.page("index.html", page_title="newshacker: Hacker News in plain English",
                         description=HN_DESCRIPTION, section="hn", root="",
                         intro="The Hacker News front page right now.",
                         stories=[story_view(s, self.now) for s in stories])

    def hn_day(self, record: dict, older: str | None, newer: str | None) -> str:
        day = record["day"]
        return self.page("index.html", page_title=f"newshacker: Hacker News, {day_label(day)}",
                         description=HN_DESCRIPTION, section="hn", root="../", is_day_page=True,
                         intro=f"Every story on the front page on {day_label(day)} (UTC), best-ranked first.",
                         stories=[story_view(s, self.now) for s in archive.ordered(record)],
                         previous_day=older, previous_day_label=older and day_label(older),
                         next_day=newer, next_day_label=newer and day_label(newer))

    def hn_days(self, listing: list[dict]) -> str:
        return self.page("archive.html", page_title="newshacker: Hacker News, past days",
                         description=HN_DESCRIPTION, section="hn", root="../",
                         intro=f"The last {config.HISTORY_DAYS} days of the Hacker News front page.",
                         days=listing)

    # --- Wikipedia ------------------------------------------------------------

    def wiki_day(self, record: dict | None, older: str | None, newer: str | None, root: str) -> str:
        day = record["day"] if record else None
        intro = (f"Wikipedia's most-read articles on {day_label(day)}, and why people looked them up."
                 if day else "Wikipedia's most-read articles of the previous day, and why people looked them up.")
        return self.page("wikipedia.html", page_title="newshacker: Wikipedia's most read" +
                         (f", {day_label(day)}" if day else ""),
                         description=WIKI_DESCRIPTION, section="wikipedia", root=root, intro=intro,
                         day=day, articles=[wiki_view(a) for a in (record or {}).get("articles", [])],
                         previous_day=older, previous_day_label=older and day_label(older),
                         next_day=newer, next_day_label=newer and day_label(newer))

    def about(self) -> str:
        return self.page("about.html", page_title="newshacker: how it works", description=HN_DESCRIPTION,
                         section="about", root="")


def render(state: dict, over_budget: bool = False, now: float | None = None) -> str:
    """The Hacker News front page alone (used by tests)."""
    return Site(now or time.time(), over_budget).front_page(state)


def write_site(state: dict, over_budget: bool = False, now: float | None = None,
               site_dir: Path = config.SITE_DIR, archive_dir: Path = config.ARCHIVE_DIR) -> None:
    site = Site(now or time.time(), over_budget)
    for sub in ("archive", "wikipedia"):
        (site_dir / sub).mkdir(parents=True, exist_ok=True)
    (site_dir / "index.html").write_text(site.front_page(state))
    (site_dir / "about.html").write_text(site.about())

    # Hacker News history, newest first.
    hn_days = archive.days(archive_dir)
    listing = []
    for i, day in enumerate(hn_days):
        record = archive.load_day(day, archive_dir)
        newer = hn_days[i - 1] if i > 0 else None
        older = hn_days[i + 1] if i + 1 < len(hn_days) else None
        (site_dir / "archive" / f"{day}.html").write_text(site.hn_day(record, older, newer))
        listing.append({"day": day, "label": day_label(day), "count": len(record["stories"])})
    (site_dir / "archive" / "index.html").write_text(site.hn_days(listing))

    # Wikipedia, newest first. index.html shows the latest day.
    wiki = state.get("wikipedia", {})
    wiki_days = sorted(wiki, reverse=True)
    for i, day in enumerate(wiki_days):
        newer = wiki_days[i - 1] if i > 0 else None
        older = wiki_days[i + 1] if i + 1 < len(wiki_days) else None
        (site_dir / "wikipedia" / f"{day}.html").write_text(site.wiki_day(wiki[day], older, newer, "../"))
    latest = wiki[wiki_days[0]] if wiki_days else None
    older = wiki_days[1] if len(wiki_days) > 1 else None
    (site_dir / "wikipedia" / "index.html").write_text(site.wiki_day(latest, older, None, "../"))
