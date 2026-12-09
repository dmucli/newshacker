"""Build the site from state.json and archive/.

    site/index.html                 front page: a bit of everything
    site/hn/index.html              Hacker News front page now
    site/archive/index.html         Hacker News, list of past days
    site/archive/2026-12-08.html    every story seen on the front page that day
    site/wikipedia/index.html       Wikipedia's most-read articles, latest day
    site/wikipedia/2026-12-07.html  same, for each of the last 7 days
    site/today/index.html           the Today tab: seven daily features
    site/today/2026-12-09.html      same, for each of the last 7 days
    site/about.html                 how it works
    site/fr/...                     the same pages in French (Wikipedia: French Wikipedia's own list)
"""

from __future__ import annotations

import json
import shutil
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

from markupsafe import Markup
from jinja2 import Environment, FileSystemLoader, select_autoescape

from . import archive, config, feed, i18n, today, wikitop
from .i18n import STRINGS, day_label
from .wiki import Link, linkify


def age(timestamp: int, now: float, lang: str = "en") -> str:
    t = STRINGS[lang]
    minutes = max(0, int((now - timestamp) / 60))
    if minutes < 60:
        return t["ago_min"].format(n=minutes)
    hours = minutes // 60
    return t["ago_h"].format(n=hours) if hours < 48 else t["ago_d"].format(n=hours // 24)


def short_number(n: int, lang: str = "en") -> str:
    if n >= 1_000_000:
        text = f"{n / 1_000_000:.1f}".rstrip("0").rstrip(".")
        return (text.replace(".", ",") + " M") if lang == "fr" else text + "M"
    if n >= 1_000:
        return f"{n / 1_000:.0f}" + (" k" if lang == "fr" else "k")
    return str(n)


def story_view(story: dict, now: float, lang: str = "en") -> dict:
    t = STRINGS[lang]
    url = story.get("url")
    domain = (urlparse(url).hostname or "").removeprefix("www.") if url else ""
    embed_url = story.get("embed_url")
    summary, discussion = story.get("summary"), story.get("discussion")
    untranslated = False
    if lang != "en":
        translated = story.get(lang) or {}
        if summary and translated.get("summary"):
            summary = {**summary, **translated["summary"]}
        elif summary:
            untranslated = True
        if discussion and translated.get("discussion"):
            discussion = {**discussion, **translated["discussion"]}
        elif discussion:
            untranslated = True
    view = {
        "id": story["id"],
        "title": story["title"],
        "headline": story["title"],
        "link": url or story["hn_url"],
        "hn_url": story["hn_url"],
        "domain": domain,
        "score": story.get("score", 0),
        "comments": story.get("comments", 0),
        "age": age(story.get("time", now), now, lang),
        "time": story.get("time", now),
        "summary_html": None,
        "read_note_html": None,
        "partial": story.get("article_status") == "partial",
        "unchecked": False,
        "show_hn_title": False,
        "no_summary_reason": i18n.reason(story.get("no_summary_reason") or t["no_summary_yet"], lang),
        "discussion": discussion,
        "untranslated": untranslated,
        "image": story.get("image"),
        "embed_url": embed_url,
        "is_video": bool(embed_url and "youtube" in embed_url),
        "topics": [{"key": key, "label": t["topics"][key]} for key in story.get("topics", []) if key in t["topics"]],
    }
    if summary:
        links = [Link(**link) for link in summary.get("links", [])]
        view["headline"] = summary["headline"]
        view["summary_html"] = linkify(summary["paragraphs"], links)
        view["unchecked"] = summary.get("unchecked", False)
        view["show_hn_title"] = summary["headline"].strip().lower() != story["title"].strip().lower()
        view["read_note_html"] = read_note(summary, story, lang)
    return view


def topic_chips(views: list[dict], lang: str = "en") -> list[dict]:
    """The filter buttons: topics present on the page, in a fixed order, with counts."""
    labels = STRINGS[lang]["topics"]
    counts: dict[str, int] = {}
    for view in views:
        for topic in view["topics"]:
            counts[topic["key"]] = counts.get(topic["key"], 0) + 1
    return [{"key": key, "label": label, "count": counts[key]} for key, label in labels.items() if key in counts]


def read_note(summary: dict, story: dict, lang: str = "en") -> Markup | None:
    """Say where the text came from when the site itself refused us."""
    t = STRINGS[lang]
    if summary.get("via") == "coverage":
        sources = [Markup('<a href="{}">{}</a>').format(src["url"], src["label"])
                   for src in summary.get("sources", []) if src.get("url", "").startswith("http")]
        note = Markup.escape(t["blocked_note"])
        separator = Markup(" : ") if lang == "fr" else Markup(": ")
        return note + (separator + Markup(", ").join(sources) + Markup(".") if sources else Markup("."))
    if story.get("read_via") == "archive" and story.get("read_via_url"):
        return Markup(t["archive_note"].replace("{url}", "{}")).format(story["read_via_url"])
    return None


def sparkline(values: list[int], width: int = 64, height: int = 18) -> dict | None:
    """Points for a small line chart of daily views, or None when there's nothing to draw."""
    if len(values) < 2 or max(values) <= 0:
        return None
    top, pad = max(values), 2
    step = (width - 2 * pad) / (len(values) - 1)
    points = [(pad + i * step, height - pad - (v / top) * (height - 2 * pad)) for i, v in enumerate(values)]
    return {"points": " ".join(f"{x:.1f},{y:.1f}" for x, y in points),
            "last_x": f"{points[-1][0]:.1f}", "last_y": f"{points[-1][1]:.1f}", "width": width, "height": height}


def wiki_view(article: dict, lang: str = "en") -> dict:
    view = dict(article)
    view["views_label"] = short_number(article.get("views", 0), lang)
    trend = article.get("trend") or []
    view["spark"] = sparkline(trend)
    if view["spark"]:
        view["spark_label"] = STRINGS[lang]["spark_label"].format(
            days=len(trend), first=short_number(trend[0], lang), last=short_number(trend[-1], lang),
            peak=short_number(max(trend), lang))
    summary = article.get("summary")
    if summary:
        links = [Link(**link) for link in summary.get("links", [])]
        why_html, about_html = linkify([summary["why"], summary["about"]], links)
        view["why_html"], view["about_html"] = why_html, about_html
    return view


def first_words(text: str, n: int = 80) -> str:
    """The first n words, cut at a sentence end when possible (for texts shown without a note)."""
    words = text.split()
    if len(words) <= n:
        return text
    cut = " ".join(words[:n])
    end = max(cut.rfind(". "), cut.rfind(".\n"))
    return cut[:end + 1] if end > len(cut) // 2 else cut + "..."


def today_view(record: dict, lang: str = "en", local: set[str] = frozenset()) -> tuple[list[dict], bool]:
    """One dict per section, in page order, in the page's language where a translation exists.

    Also says whether any English text is still waiting for its translation.
    local: names of the pictures saved on this site (today/media/), used instead of the source's address.
    """
    t = STRINGS[lang]
    french = record.get("fr", {}) if lang != "en" else {}
    sections = record.get("sections", {})
    pending = []

    def tr(key: str, english: str) -> str:
        if lang == "en" or not english:
            return english
        entry = french.get(key)
        if entry and entry.get("en") == english:
            return entry["fr"]
        pending.append(key)
        return english

    items = []
    for name in today.SECTIONS:
        s = sections.get(name)
        if not s:
            continue
        note = s.get("note") or {}
        item = {"kind": name, "kicker": t["kicker"][name], "url": s.get("url"), "meta": [], "paragraphs": [],
                "image": s.get("image"), "alt": s.get("alt") or "", "credit": "", "flag": note.get("unchecked")}
        saved = today.local_image_name(record.get("day", ""), name)
        if saved in local:
            item["local_image"] = f"today/media/{saved}"   # relative to the site's top folder
        if name == "space":
            item["title"] = tr("space.headline", note.get("headline")) or tr("space.title", s["title"])
            item["paragraphs"] = [tr("space.text", note["text"])] if note.get("text") else [first_words(s["text"])]
            if note.get("headline") and s["title"]:
                item["meta"].append(tr("space.title", s["title"]))
            item["alt"] = s["title"]
            item["credit"] = f"{t['image_credit']}: {s['credit']}" if s.get("credit") else ""
            item["source"] = t["source"][s.get("source", "apod")]
        elif name == "chart":
            item["title"] = tr("chart.title", s["title"])
            item["paragraphs"] = [tr(f"chart.text.{i}", p) for i, p in enumerate(s["text"])]
            item["credit"] = ", ".join(a for a in s.get("authors", []) if a)
            item["source"] = f"{t['source']['chart']}, {t['cc_by']}"
        elif name == "nature":
            item["title"] = tr("nature.headline", note.get("headline")) or s["common"][:1].upper() + s["common"][1:] or s["name"]
            item["meta"] = [Markup("<i>{}</i>").format(s["name"])]
            if s.get("place"):
                item["meta"].append(t["seen_in"].format(place=s["place"]))
            item["paragraphs"] = [tr("nature.text", note["text"])] if note.get("text") else []
            item["alt"] = s["common"] or s["name"]
            item["credit"] = s.get("credit", "")
            item["source"] = t["source"]["nature"]
        elif name == "art":
            item["title"] = tr("art.title", s["title"])
            item["meta"] = [x for x in (s["artist"], s["date"], s["medium"]) if x]
            item["paragraphs"] = ([tr("art.text", note["text"])] if note.get("text")
                                  else [first_words(s["about"])] if s.get("about") else [])
            item["alt"] = item["alt"] or s["title"]
            museum = "art_cleveland" if s.get("museum") == "cleveland" else "art"
            item["source"] = f"{t['source'][museum]}, {t['public_domain']}"
        elif name == "history":
            caption = t["front_page_of"].format(paper=s["paper"], day=day_label(s["date"], lang))
            if note.get("found"):
                item["title"] = tr("history.headline", note["headline"])
                item["paragraphs"] = [tr("history.text", note["text"])]
                item["meta"] = [caption]
            else:
                item["title"] = caption
                item["note"] = t["story_unread"]
            item["alt"] = caption
            item["source"] = f"{t['source']['history']}, {t['public_domain']}"
        elif name == "word":
            item["title"] = s["word"]
            item["senses"] = [{"pos": t["pos"].get(sense["pos"], sense["pos"]),
                               "definitions": [tr(f"word.{i}.{j}", d) for j, d in enumerate(sense["definitions"])]}
                              for i, sense in enumerate(s["senses"])]
            item["source"] = t["source"]["word"]
        elif name == "chess":
            try:
                item["board"] = today.board(s["fen"], s.get("last_move", ""))
                item["solution"] = ", ".join(today.solution_text(s["fen"], s.get("solution", [])))
            except (ValueError, IndexError, KeyError):
                continue
            side = t["white_to_move"] if item["board"]["to_move"] == "white" else t["black_to_move"]
            item["title"] = side
            item["board_label"] = t["board_label"].format(side=side)
            item["meta"] = [t["rating"].format(n=s["rating"])] if s.get("rating") else []
            item["source"] = t["source"]["chess"]
        items.append(item)
    for item in items:
        item["meta"] = [Markup.escape(m) if not isinstance(m, Markup) else m for m in item["meta"]]
    return items, bool(pending)


class Site:
    def __init__(self, now: float, over_budget: bool = False, lang: str = "en"):
        self.now = now
        self.lang = lang
        self.t = STRINGS[lang]
        self.env = Environment(loader=FileSystemLoader(config.TEMPLATES_DIR),
                               autoescape=select_autoescape(["html"]))
        updated = datetime.fromtimestamp(now, timezone.utc)
        self.common = {
            "t": self.t,
            "updated": i18n.updated_label(updated, lang),
            "updated_iso": updated.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "article_model": config.ARTICLE_MODEL,
            "discussion_model": config.DISCUSSION_MODEL,
            "wiki_top_n": config.WIKI_TOP_N,
            "over_budget": over_budget,
        }

    def label(self, day: str | None) -> str | None:
        return day and day_label(day, self.lang)

    def page(self, template: str, path: str, switch_path: str | None = None, **values) -> str:
        """path: where the page sits inside its language's folder, e.g. "archive/2026-12-08.html"."""
        root = "../" * path.count("/")
        other = switch_path or path
        switch_url = root + ("fr/" if self.lang == "en" else "../") + other
        static = root + ("" if self.lang == "en" else "../")   # icons, fonts, sw.js sit at the site's top
        return self.env.get_template(template).render(**self.common, root=root, static=static,
                                                      switch_url=switch_url, **values)

    # --- Hacker News ----------------------------------------------------------

    def front_views(self, state: dict) -> list[dict]:
        stories = [state["stories"][str(i)] for i in state["front_page"] if str(i) in state["stories"]]
        return [story_view(s, self.now, self.lang) for s in stories]

    def front_page(self, state: dict) -> str:
        views = self.front_views(state)
        return self.page("index.html", "hn/index.html", page_title=self.t["hn_title"],
                         description=self.t["hn_description"], section="hn", intro=self.t["hn_intro"],
                         stories=views, chips=topic_chips(views, self.lang))

    def hn_day(self, record: dict, older: str | None, newer: str | None) -> str:
        day = record["day"]
        views = [story_view(s, self.now, self.lang) for s in archive.ordered(record)]
        return self.page("index.html", f"archive/{day}.html",
                         page_title=self.t["hn_day_title"].format(day=self.label(day)),
                         description=self.t["hn_description"], section="hn", is_day_page=True,
                         intro=self.t["hn_day_intro"].format(day=self.label(day)),
                         stories=views, chips=topic_chips(views, self.lang),
                         previous_day=older, previous_day_label=self.label(older),
                         next_day=newer, next_day_label=self.label(newer))

    def hn_days(self, listing: list[dict]) -> str:
        return self.page("archive.html", "archive/index.html", page_title=self.t["hn_days_title"],
                         description=self.t["hn_description"], section="hn",
                         intro=self.t["hn_days_intro"].format(n=config.HISTORY_DAYS), days=listing)

    # --- Wikipedia ------------------------------------------------------------

    def wiki_day(self, record: dict | None, older: str | None, newer: str | None, path: str) -> str:
        day = record["day"] if record else None
        # Pages matching config.WIKI_FOLD (Indian film and TV on English Wikipedia) are
        # folded under the list. Checked here too, so days stored before the rule follow it.
        shown, folded = [], []
        for article in (record or {}).get("articles", []):
            hidden = article.get("folded") or wikitop.folded(article, self.lang)
            (folded if hidden else shown).append(wiki_view(article, self.lang))
        folded.sort(key=lambda a: -a.get("views", 0))
        fold_label = config.WIKI_FOLD_LABEL.get(self.lang, "")
        intro = self.t["wiki_intro"].format(day=self.label(day)) if day else self.t["wiki_intro_none"]
        # The two languages list different articles, so the switch always goes to the other latest list.
        return self.page("wikipedia.html", path, switch_path="wikipedia/index.html",
                         page_title=self.t["wiki_title"] + (f", {self.label(day)}" if day else ""),
                         description=self.t["wiki_description"], section="wikipedia", intro=intro,
                         day=day, articles=shown, folded=folded,
                         fold_summary=self.t["fold_summary"].format(label=fold_label, n=len(folded)),
                         previous_day=older, previous_day_label=self.label(older),
                         next_day=newer, next_day_label=self.label(newer))

    # --- Front page: a bit of everything ----------------------------------------

    def home(self, state: dict, local: set[str] = frozenset()) -> str:
        stories = self.front_views(state)
        wiki = state.get("wikipedia" if self.lang == "en" else f"wikipedia_{self.lang}", {})
        wiki_record = wiki[max(wiki)] if wiki else None
        reads = [wiki_view(a, self.lang) for a in (wiki_record or {}).get("articles", [])
                 if not (a.get("folded") or wikitop.folded(a, self.lang))]
        days = state.get("today", {})
        items, _ = today_view(days[max(days)] if days else {}, self.lang, local)
        pictures = sorted((i for i in items if i["kind"] in config.HOME_PICTURES and (i.get("image") or i.get("local_image"))),
                          key=lambda i: config.HOME_PICTURES.index(i["kind"]))
        extras = [i for i in items if i["kind"] in ("word", "history", "chess")]
        for item in extras:
            if item["kind"] == "word":
                item["line"] = item["senses"][0]["definitions"][0] if item.get("senses") else ""
            elif item["kind"] == "chess":
                item["line"] = " · ".join(str(m) for m in item["meta"])
            else:
                item["line"] = ""
        return self.page("home.html", "index.html", page_title=self.t["home_title"],
                         description=self.t["home_description"], section="home", intro=self.t["home_intro"],
                         stories=stories[:config.HOME_STORIES], story_count=len(stories),
                         reads=reads[:config.HOME_WIKI], wiki_day=self.label(wiki_record["day"]) if wiki_record else None,
                         pictures=pictures, extras=extras)

    # --- Today ----------------------------------------------------------------

    def today_day(self, record: dict | None, older: str | None, newer: str | None, path: str,
                  local: set[str] = frozenset()) -> str:
        day = record["day"] if record else None
        items, untranslated = today_view(record or {}, self.lang, local)
        return self.page("today.html", path, page_title=self.t["today_title"] + (f", {self.label(day)}" if day else ""),
                         description=self.t["today_description"], section="today",
                         intro=self.t["today_intro"].format(day=self.label(day)) if day else self.t["today_none"],
                         items=items, untranslated=untranslated and self.lang != "en",
                         previous_day=older, previous_day_label=self.label(older),
                         next_day=newer, next_day_label=self.label(newer))

    def about(self) -> str:
        template = "about.html" if self.lang == "en" else f"about_{self.lang}.html"
        return self.page(template, "about.html", page_title=self.t["about_title"],
                         description=self.t["hn_description"], section="about")


def manifest(lang: str) -> str:
    """Web app manifest: lets the site be installed on a phone's home screen."""
    t = STRINGS[lang]
    icons = "" if lang == "en" else "../"
    return json.dumps({
        "id": "./index.html", "name": "newshacker", "short_name": "newshacker", "lang": lang,
        "description": t["hn_description"], "start_url": "./index.html",
        "scope": "./" if lang == "en" else "../", "display": "standalone",
        "background_color": "#fdfdfb", "theme_color": "#fdfdfb",
        "icons": [
            {"src": f"{icons}icon-192.png", "sizes": "192x192", "type": "image/png"},
            {"src": f"{icons}icon-512.png", "sizes": "512x512", "type": "image/png"},
            {"src": f"{icons}icon-maskable-512.png", "sizes": "512x512", "type": "image/png", "purpose": "maskable"},
            {"src": f"{icons}icon.svg", "sizes": "any", "type": "image/svg+xml"},
        ],
    }, ensure_ascii=False, indent=1)


def render(state: dict, over_budget: bool = False, now: float | None = None, lang: str = "en") -> str:
    """The Hacker News front page alone (used by tests)."""
    return Site(now or time.time(), over_budget, lang).front_page(state)


def write_site(state: dict, over_budget: bool = False, now: float | None = None,
               site_dir: Path = config.SITE_DIR, archive_dir: Path = config.ARCHIVE_DIR) -> None:
    now = now or time.time()
    hn_days = archive.days(archive_dir)
    records = {day: archive.load_day(day, archive_dir) for day in hn_days}
    site_dir.mkdir(parents=True, exist_ok=True)
    if config.STATIC_DIR.exists():
        shutil.copytree(config.STATIC_DIR, site_dir, dirs_exist_ok=True)
    for lang in i18n.LANGS:
        site = Site(now, over_budget, lang)
        out = site_dir if lang == "en" else site_dir / lang
        for sub in ("archive", "wikipedia", "today"):
            (out / sub).mkdir(parents=True, exist_ok=True)
        local = {p.name for p in (site_dir / "today" / "media").glob("*.jpg")}
        (out / "hn").mkdir(parents=True, exist_ok=True)
        (out / "index.html").write_text(site.home(state, local))
        (out / "hn" / "index.html").write_text(site.front_page(state))
        (out / "feed.xml").write_text(feed.build(site.front_views(state), now, lang))
        (out / "manifest.webmanifest").write_text(manifest(lang))
        (out / "about.html").write_text(site.about())

        # Hacker News history, newest first.
        listing = []
        for i, day in enumerate(hn_days):
            newer = hn_days[i - 1] if i > 0 else None
            older = hn_days[i + 1] if i + 1 < len(hn_days) else None
            (out / "archive" / f"{day}.html").write_text(site.hn_day(records[day], older, newer))
            listing.append({"day": day, "label": day_label(day, lang), "count": len(records[day]["stories"])})
        (out / "archive" / "index.html").write_text(site.hn_days(listing))

        # Wikipedia, newest first. index.html shows the latest day.
        wiki = state.get("wikipedia" if lang == "en" else f"wikipedia_{lang}", {})
        wiki_days = sorted(wiki, reverse=True)
        for i, day in enumerate(wiki_days):
            newer = wiki_days[i - 1] if i > 0 else None
            older = wiki_days[i + 1] if i + 1 < len(wiki_days) else None
            (out / "wikipedia" / f"{day}.html").write_text(
                site.wiki_day(wiki[day], older, newer, f"wikipedia/{day}.html"))
        latest = wiki[wiki_days[0]] if wiki_days else None
        older = wiki_days[1] if len(wiki_days) > 1 else None
        (out / "wikipedia" / "index.html").write_text(site.wiki_day(latest, older, None, "wikipedia/index.html"))

        # Today, newest first. index.html shows the latest day.
        days = state.get("today", {})
        today_days = sorted(days, reverse=True)
        for i, day in enumerate(today_days):
            newer = today_days[i - 1] if i > 0 else None
            older = today_days[i + 1] if i + 1 < len(today_days) else None
            (out / "today" / f"{day}.html").write_text(site.today_day(days[day], older, newer, f"today/{day}.html", local))
        latest = days[today_days[0]] if today_days else None
        older = today_days[1] if len(today_days) > 1 else None
        (out / "today" / "index.html").write_text(site.today_day(latest, older, None, "today/index.html", local))
