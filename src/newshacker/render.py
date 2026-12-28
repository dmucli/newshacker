"""Build the site from state.json and archive/.

    site/index.html                 one feed: Hacker News, Wikipedia's most read and the daily
                                    features (space picture, chart, artwork...), mixed together
    site/archive/index.html         list of past days
    site/archive/2026-12-08.html    the same feed for that day: every story seen on the front
                                    page, the Wikipedia list shown that day, that day's features
    site/about.html                 how it works
    site/fr/...                     the same pages in French (Wikipedia: French Wikipedia's own list)

The old tab addresses (wikipedia/index.html, today/index.html) send readers to the feed.
"""

from __future__ import annotations

import json
import random
import shutil
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import quote, urlparse

from markupsafe import Markup
from jinja2 import Environment, FileSystemLoader, select_autoescape

from . import archive, config, feed, i18n, sources, today, wikitop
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


def today_view(record: dict, lang: str = "en", local: set[str] = frozenset()) -> list[dict]:
    """One dict per section, in page order, in the page's language where a translation exists.

    An item whose English text still waits for its translation has "untranslated" set.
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
        pending.append(key.split(".")[0])
        return english

    items = []
    for name in sources.ORDER:
        s = sections.get(sources.stored_name(name, lang))
        if not s:
            continue
        note = s.get("note") or {}
        item = {"kind": name, "kicker": t["kicker"][name], "url": s.get("url"), "meta": [], "paragraphs": [],
                "image": s.get("image"), "alt": s.get("alt") or "", "credit": "", "flag": note.get("unchecked"),
                "track": f"td-{record.get('day', '')}-{name}"}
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
        elif name == "word":
            item["title"] = s["word"]
            item["senses"] = [{"pos": t["pos"].get(sense["pos"], sense["pos"]),
                               "definitions": [tr(f"word.{i}.{j}", d) for j, d in enumerate(sense["definitions"])]}
                              for i, sense in enumerate(s["senses"])]
            item["source"] = t["source"]["word"]
        elif name in sources.SHARED or name in sources.PER_EDITION:
            new_item(item, name, s, note, t, tr, lang)
        items.append(item)
    for item in items:
        item["meta"] = [Markup.escape(m) if not isinstance(m, Markup) else m for m in item["meta"]]
        item["untranslated"] = item["kind"] in pending
    return items


def trend_views(record: dict, lang: str = "en") -> list[dict]:
    """One card per top Google search of the day, in traffic order."""
    t = STRINGS[lang]
    section = (record or {}).get("sections", {}).get(sources.stored_name("trends", lang))
    if not section:
        return []
    views = []
    for rank, s in enumerate(section.get("items", []), start=1):
        summary = s.get("summary")
        read = s.get("read") or (s.get("news") or [{}])[0] or {}
        link = read.get("url") or s.get("news_url") or f"https://www.google.com/search?q={quote(s['query'])}"
        views.append({
            "query": s["query"],
            "kicker": t["trend_kicker"].get(section.get("geo"), t["trend_kicker"]["US"]).format(n=rank),
            "headline": summary["headline"] if summary else (s.get("headline") or s["query"]),
            "link": link,
            "source": read.get("source") or s.get("news_source", ""),
            "traffic_label": f"{s['traffic_label']} {t['searches']}" if s.get("traffic_label") else "",
            "summary_html": linkify(summary["paragraphs"], [Link(**l) for l in summary.get("links", [])]) if summary else None,
            "unchecked": bool(summary and summary.get("unchecked")),
            "no_summary": t["trend_no_summary"] if s.get("no_summary_reason") else t["no_summary_yet"],
            "image": s.get("image") if str(s.get("image", "")).startswith("https://") else None,
            "trends_url": section.get("url", "https://trends.google.com/trending"),
            "track": f"gs-{record.get('day', '')}-{s['query']}",
        })
    return views


def number(n: int | float, lang: str) -> str:
    text = f"{round(n):,}"
    return text.replace(",", "\u202f") if lang == "fr" else text


def vote_view(s: dict, t: dict, lang: str) -> dict:
    total = s["for"] + s["against"] + s["abstain"] or 1
    return {"adopted": s["result"].startswith("adopt"),
            "result": t["adopted"] if s["result"].startswith("adopt") else t["rejected"],
            "counts": [(key, t[key], number(s[key], lang), round(100 * s[key] / total, 1))
                       for key in ("for", "against", "abstain")],
            "groups": [{"short": g["short"], "name": g.get("name", ""),
                        "position": t["position"].get(g.get("position", ""), g.get("position", "")),
                        "class": {"pour": "for", "contre": "against"}.get(g.get("position", ""), "abstain")}
                       for g in s["groups"] if g["for"] + g["against"] + g["abstain"]]}


def new_item(item: dict, name: str, s: dict, note: dict, t: dict, tr, lang: str) -> None:
    """Fills a card for one of the sections in sources.py."""
    item["source"] = t["source"].get(name, "")
    if name.startswith("grimper"):
        noted = [note["text"]] if note.get("text") else []   # English only; French shows Grimper's words
    else:
        noted = [tr(f"{name}.text", note["text"])] if note.get("text") else []
    if name == "xkcd":
        item["title"] = tr("xkcd.title", s["title"])
        item["alt"] = s["title"]
        if s.get("alt"):
            item["caption"] = f"{t['alt_text']}: {tr('xkcd.alt', s['alt'])}"
        item["meta"] = [day_label(s["date"], lang)] if s.get("date") else []
    elif name == "atlas":
        item["title"] = tr("atlas.headline", note.get("headline")) or s["title"]
        item["meta"] = [x for x in (s["title"] if note.get("headline") else "", tr("atlas.place", s.get("place", ""))) if x]
        item["paragraphs"] = noted or [first_words(s["text"])]
        item["alt"] = s["title"]
    elif name in ("songs", "podcasts"):
        item["title"] = s["items"][0]["name"] + (f" · {s['items'][0]['artist']}" if name == "songs" else "")
        item["chart"] = [{**e, "move_label": t["chart_new"] if e.get("move") == "new"
                          else t["chart_up"].format(n=e["move"]) if isinstance(e.get("move"), int) and e["move"] > 0
                          else t["chart_down"].format(n=-e["move"]) if isinstance(e.get("move"), int) and e["move"] < 0
                          else "",
                          "move_class": "new" if e.get("move") == "new" else
                          "up" if isinstance(e.get("move"), int) and e["move"] > 0 else "down"}
                         for e in s["items"][:config.SONGS_SHOWN if name == "songs" else None]]
        item["apple_label"] = t["open_apple_music" if name == "songs" else "open_apple_podcasts"]
        item["spotify_label"] = t["open_spotify"]
        item["image"] = None
    elif name == "books":
        item["title"] = tr("books.headline", note.get("headline")) or s["title"]
        byline = s["title"] + (f", {t['by'].format(author=s['author'])}" if s.get("author") else "")
        item["meta"] = [byline] + ([t["first_published"].format(year=s["year"])] if s.get("year") else [])
        item["paragraphs"] = noted or ([first_words(s["description"], 60)] if s.get("description") else [])
        item["alt"] = s["title"]
        item["also"] = s.get("also", [])
        item["also_label"] = t["also_trending"]
    elif name in ("vote_an", "vote_eu"):
        item["title"] = tr(f"{name}.headline", note.get("headline")) or s["title"]
        item["meta"] = [day_label(s["date"], lang)] + ([s["title"]] if note.get("headline") and lang == "fr"
                                                      and name == "vote_an" else [])
        item["paragraphs"] = noted or ([s["dossier"]] if s.get("dossier") else s.get("points", [])[:3])
        item["vote"] = vote_view(s, t, lang)
        if s.get("needed"):
            item["vote"]["needed"] = t["votes_needed"].format(n=number(s["needed"], lang))
        item["groups_label"] = t["groups_voted"]
        item["image"] = None
    elif name == "polymarket":
        item["title"] = tr("polymarket.title", s["title"])
        item["meta"] = [t["poly_volume"].format(n=number(s["volume24h"], lang))] + \
            ([t["poly_ends"].format(day=day_label(s["ends"], lang))] if s.get("ends") else [])
        item["odds"] = [{"label": t["yes"] if o["label"] == "Yes" else t["no"] if o["label"] == "No"
                         else tr(f"polymarket.outcome.{i}", o["label"]),
                         "percent": round(100 * o["chance"]),
                         "change": round(100 * (o.get("change") or 0))} for i, o in enumerate(s["outcomes"])]
        item["note"] = t["poly_note"]
        item["image"] = None
    elif name == "conversation":
        item["title"] = s["title"]
        item["meta"] = [s["author"]] if s.get("author") else []
        item["paragraphs"] = [s["summary"]] + [first_words(p, 60) for p in s.get("excerpt", [])[:1]]
        item["alt"] = s["title"]
    elif name == "guardian":
        title = sources.guardian_title(s["title"])
        item["title"] = tr("guardian.headline", note.get("headline")) or title
        item["meta"] = [title] if note.get("headline") else []
        item["paragraphs"] = noted or ([s["standfirst"]] if s.get("standfirst") else [])
        item["note"] = t["editorial_note"]
        item["alt"] = s["title"]
    elif name in ("grimper", "grimper_video"):
        # English headline and note by Claude; the French title stays under it. The French
        # edition shows Grimper's own words.
        english = lang == "en" and note.get("headline")
        item["title"] = note["headline"] if english else s["title"]
        item["meta"] = [s["title"]] if english else []
        item["paragraphs"] = (noted if english and noted else [s["lead"]] if s.get("lead") else [])
        item["alt"] = s["title"]
    elif name == "factcheck":
        item["title"] = s["title"]
        item["paragraphs"] = [s["text"]] if s.get("text") else []
        item["source"] = s["source"]
        item["alt"] = s["title"]


def mix(*streams: tuple[str, list, float], seed: str | None = None) -> list[dict]:
    """Weave several lists into one feed, keeping each list's own order.

    streams: (kind, items, offset). Each list is spread evenly over the feed: item i of a
    list of n sits at (i + offset) / n, so every source reaches from the top to the end.
    Then, going down the feed, an item never follows one of the same kind, except Hacker
    News stories, at most two in a row. Until 28 December 2026 only stories could sit
    between the other items, which piled the daily finds up at the bottom.

    seed: with one (the day), each item moves a little up or down its slot, the same way
    all day, so the feed doesn't fall into the same rhythm every day.
    """
    rng = random.Random(seed) if seed is not None else None
    keyed = []
    for order, (kind, items, offset) in enumerate(streams):
        for i, item in enumerate(items):
            jitter = rng.uniform(-0.45, 0.45) if rng else 0.0
            keyed.append(((i + offset + jitter) / len(items), order, kind, i + 1, item))
    keyed.sort(key=lambda k: (k[0], k[1]))
    # The sort decides which kind goes in each slot; each kind's items then fill its slots
    # in their own order, so a shift never puts story 5 above story 4.
    queues: dict[str, list] = {}
    for _, _, kind, rank, item in sorted(keyed, key=lambda k: (k[1], k[3])):
        queues.setdefault(kind, []).append({"kind": kind, "rank": rank, "view": item})
    pending = [queues[kind].pop(0) for _, _, kind, _, _ in keyed]
    woven: list[dict] = []

    def fits(entry: dict) -> bool:
        if not woven or woven[-1]["kind"] != entry["kind"]:
            return True
        return entry["kind"] == "hn" and not (len(woven) > 1 and woven[-2]["kind"] == "hn")

    while pending:
        pick = next((i for i, entry in enumerate(pending) if fits(entry)), 0)
        woven.append(pending.pop(pick))
    return woven


def previous_day(day: str) -> str:
    return (datetime.strptime(day, "%Y-%m-%d") - timedelta(days=1)).strftime("%Y-%m-%d")


REDIRECT = """<!DOCTYPE html>
<html><head><meta charset="utf-8"><meta http-equiv="refresh" content="0; url={url}">
<link rel="canonical" href="{url}"><title>newshacker</title></head>
<body><p><a href="{url}">newshacker</a></p></body></html>
"""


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
            "top_n": config.TOP_N,
            "trends_top_n": config.TRENDS_TOP_N,
            "over_budget": over_budget,
        }

    def label(self, day: str | None) -> str | None:
        return day and day_label(day, self.lang)

    def page(self, template: str, path: str, switch_path: str | None = None, **values) -> str:
        """path: where the page sits inside its language's folder, e.g. "archive/2026-12-08.html"."""
        root = "../" * path.count("/")
        other = switch_path or path
        # The FR/EN button, only when both editions are built.
        switch_url = root + ("fr/" if self.lang == "en" else "../") + other if len(config.EDITIONS) > 1 else None
        static = root + ("" if self.lang == "en" else "../")   # icons, fonts, sw.js sit at the site's top
        return self.env.get_template(template).render(**self.common, root=root, static=static,
                                                      switch_url=switch_url, **values)

    def front_views(self, state: dict) -> list[dict]:
        stories = [state["stories"][str(i)] for i in state["front_page"] if str(i) in state["stories"]]
        return [story_view(s, self.now, self.lang) for s in stories]

    def wiki_views(self, record: dict | None) -> tuple[list[dict], list[dict]]:
        """The list's articles, and those folded under the feed (config.WIKI_FOLD).

        Checked here too, so days stored before the rule follow it.
        """
        shown, folded = [], []
        for article in (record or {}).get("articles", []):
            hidden = article.get("folded") or wikitop.folded(article, self.lang)
            (folded if hidden else shown).append(wiki_view(article, self.lang))
        folded.sort(key=lambda a: -a.get("views", 0))
        return shown, folded

    def feed(self, path: str, stories: list[dict], wiki: dict | None, features: dict | None,
             local: set[str] = frozenset(), day: str | None = None,
             older: str | None = None, newer: str | None = None) -> str:
        """The feed page. day is set for a past day's page and left out for the front page."""
        articles, folded = self.wiki_views(wiki)
        items = today_view(features or {}, self.lang, local)
        # The daily finds come in a different order each day (the same all day long).
        random.Random((features or {}).get("day", "")).shuffle(items)
        searches = trend_views(features or {}, self.lang)
        entries = mix(("hn", stories, 0), ("today", items, 0.15), ("trend", searches, 0.35), ("wiki", articles, 0.6),
                      seed=(features or {}).get("day") or day or "")
        fold_label = config.WIKI_FOLD_LABEL.get(self.lang, "")
        title = self.t["day_title"].format(day=self.label(day)) if day else self.t["feed_title"]
        return self.page("index.html", path, page_title=title, description=self.t["feed_description"],
                         is_day_page=bool(day), date=self.label(day), entries=entries,
                         wiki_day=(wiki or {}).get("day", ""),
                         folded=folded, fold_summary=self.t["fold_summary"].format(label=fold_label, n=len(folded)),
                         previous_day=older, previous_day_label=self.label(older),
                         next_day=newer, next_day_label=self.label(newer))

    def days(self, listing: list[dict]) -> str:
        return self.page("archive.html", "archive/index.html", page_title=self.t["days_title"],
                         description=self.t["feed_description"], days=listing)

    def about(self) -> str:
        template = "about.html" if self.lang == "en" else f"about_{self.lang}.html"
        return self.page(template, "about.html", page_title=self.t["about_title"],
                         description=self.t["feed_description"])


def manifest(lang: str) -> str:
    """Web app manifest: lets the site be installed on a phone's home screen."""
    t = STRINGS[lang]
    icons = "" if lang == "en" else "../"
    return json.dumps({
        "id": "./index.html", "name": "newshacker", "short_name": "newshacker", "lang": lang,
        "description": t["feed_description"], "start_url": "./index.html",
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
    """The front page feed built from state.json alone (used by tests)."""
    site = Site(now or time.time(), over_budget, lang)
    key = "wikipedia" if lang == "en" else f"wikipedia_{lang}"
    wiki, features = state.get(key, {}), state.get("today", {})
    return site.feed("index.html", site.front_views(state), wiki[max(wiki)] if wiki else None,
                     features[max(features)] if features else None)


def write_site(state: dict, over_budget: bool = False, now: float | None = None,
               site_dir: Path = config.SITE_DIR, archive_dir: Path = config.ARCHIVE_DIR) -> None:
    now = now or time.time()
    hn_days = archive.days(archive_dir)
    records = {day: archive.load_day(day, archive_dir) for day in hn_days}
    features = state.get("today", {})
    local = {p.name for p in (site_dir / "today" / "media").glob("*.jpg")}
    # One page per day that has stories or daily features, newest first.
    days = sorted(set(hn_days) | set(features), reverse=True)
    site_dir.mkdir(parents=True, exist_ok=True)
    if config.STATIC_DIR.exists():
        shutil.copytree(config.STATIC_DIR, site_dir, dirs_exist_ok=True)
    if "fr" not in config.EDITIONS:
        # The French edition is off: its old address forwards to the English feed.
        (site_dir / "fr").mkdir(parents=True, exist_ok=True)
        (site_dir / "fr" / "index.html").write_text(REDIRECT.format(url="../index.html"))
    for lang in config.EDITIONS:
        site = Site(now, over_budget, lang)
        out = site_dir if lang == "en" else site_dir / lang
        wiki = state.get("wikipedia" if lang == "en" else f"wikipedia_{lang}", {})
        for sub in ("archive", "wikipedia", "today"):
            (out / sub).mkdir(parents=True, exist_ok=True)

        # The front page: the stories on Hacker News now, the latest Wikipedia list, today's features.
        front = site.front_views(state)
        (out / "index.html").write_text(site.feed(
            "index.html", front, wiki[max(wiki)] if wiki else None,
            features[max(features)] if features else None, local))
        (out / "feed.xml").write_text(feed.build(front, now, lang))
        (out / "manifest.webmanifest").write_text(manifest(lang))
        (out / "about.html").write_text(site.about())

        # Past days. Wikipedia publishes a day's list the next day, so day D shows the list for D - 1.
        listing = []
        for i, day in enumerate(days):
            newer = days[i - 1] if i > 0 else None
            older = days[i + 1] if i + 1 < len(days) else None
            stories = [story_view(s, now, lang) for s in archive.ordered(records[day])] if day in records else []
            record = wiki.get(previous_day(day))
            (out / "archive" / f"{day}.html").write_text(site.feed(
                f"archive/{day}.html", stories, record, features.get(day), local, day, older, newer))
            count = (len(stories) + len(site.wiki_views(record)[0]) + len(today_view(features.get(day) or {}, lang))
                     + len(trend_views(features.get(day) or {}, lang)))
            listing.append({"day": day, "label": day_label(day, lang), "count": count})
        (out / "archive" / "index.html").write_text(site.days(listing))

        # The old tabs' addresses, kept so bookmarks and installed apps still land on the feed.
        for sub in ("wikipedia", "today"):
            (out / sub / "index.html").write_text(REDIRECT.format(url="../index.html"))
