"""Run one update: fetch the front page, summarize what's new, rebuild the page.

    python -m newshacker               normal run (needs ANTHROPIC_API_KEY)
    python -m newshacker --dry-run     no API calls, placeholder summaries, nothing saved
    python -m newshacker --limit 5     only the top 5 stories
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from dataclasses import asdict
from urllib.parse import urlparse
from datetime import date, timedelta

import anthropic
import httpx

from . import archive, config, extract, hn, render, sources, state as state_store, today, wiki, wikitop
from .budget import Budget
from .summarize import NoSummary, OverBudget, Summarizer

MAX_FETCH_ATTEMPTS = 2
READER_VERSION = 2  # bump when the reader learns new ways in, to retry stories that failed


def log(message: str) -> None:
    print(message, flush=True)


def needs_discussion(entry: dict, comments: int) -> bool:
    if comments <= config.COMMENT_THRESHOLD:
        return False
    previous = entry.get("discussion")
    if not previous:
        return True
    return (previous.get("passes", 1) < config.DISCUSSION_MAX_PASSES
            and comments >= previous["comment_count"] * config.DISCUSSION_REFRESH_FACTOR)


def remember_media(entry: dict, article: extract.Article) -> None:
    if article.image:
        entry["image"] = article.image
    if article.embed_url:
        entry["embed_url"] = article.embed_url
    entry["media_checked"] = True


def update_story(http: httpx.Client, summarizer, entry: dict, story: hn.Story,
                 discussions: bool, web_slots: dict | None = None) -> None:
    # --- Article -------------------------------------------------------------
    attempts = entry.get("fetch_attempts", 0)
    if entry.get("reader_version", 1) < READER_VERSION and entry.get("article_status") == "unavailable":
        attempts = 0  # the reader learned new routes since this story failed: try again
    article = None
    if "summary" not in entry and attempts < MAX_FETCH_ATTEMPTS:
        if not summarizer.budget.can_afford_call():
            raise OverBudget()
        article = extract.fetch_article(http, story)
        entry["fetch_attempts"] = attempts + 1
        entry["reader_version"] = READER_VERSION
        entry["article_status"] = article.status
        entry["read_via"], entry["read_via_url"] = article.via, article.via_url
        remember_media(entry, article)
        result = None
        if article.status == "unavailable":
            entry["no_summary_reason"] = f"Article not accessible ({article.reason.lower()})"
            log(f"  article: unavailable, {article.reason}")
            if article.retryable and web_slots is not None:
                if web_slots["left"] <= 0:
                    entry["fetch_attempts"] = attempts  # no turn left this run; doesn't count
                else:
                    web_slots["left"] -= 1
                    try:
                        result = summarizer.article_from_web(story)
                    except NoSummary as error:
                        entry["fetch_attempts"] = MAX_FETCH_ATTEMPTS
                        log(f"  article: Claude could not get it either, {error}")
                    except anthropic.APIError as error:
                        log(f"  article: Claude API error ({type(error).__name__}), will retry next run")
        else:
            try:
                result = summarizer.article(story, article)
            except NoSummary as error:
                entry["no_summary_reason"] = f"No summary ({error})"
                entry["fetch_attempts"] = MAX_FETCH_ATTEMPTS  # don't pay for it twice
                log(f"  article: no summary, {error}")
        if result is not None:
            try:
                links = wiki.verify(http, result.get("terms", []))
            except httpx.HTTPError as error:
                log(f"  wikipedia check failed ({type(error).__name__}), no links this time")
                links = []
            entry["summary"] = {
                "headline": result["headline"],
                "paragraphs": result["paragraphs"],
                "article_type": result["article_type"],
                "links": [asdict(link) for link in links],
                "unchecked": result["unchecked"],
                "problems": result["problems"],
                "model": result["model"],
                "via": result.get("via"),
                "sources": result.get("sources", []),
            }
            entry.pop("no_summary_reason", None)
            flag = " (UNCHECKED: " + "; ".join(result["problems"]) + ")" if result["unchecked"] else ""
            via = f" via {result['via']}" if result.get("via") else ""
            log(f"  article{via}: {result['headline']} [{len(links)} links]{flag}")

    # --- Picture and live preview (also fills in stories summarized before this existed) ---
    if "media_checked" not in entry:
        remember_media(entry, article or extract.fetch_article(http, story))

    # --- Discussion ----------------------------------------------------------
    if discussions and needs_discussion(entry, story.comments):
        tree = hn.fetch_comment_tree(http, story.id)
        comments_text, included = hn.select_comments(tree, story.kids)
        if included == 0:
            return
        try:
            result = summarizer.discussion(story, comments_text)
        except NoSummary as error:
            log(f"  discussion: no summary, {error}")
            return
        passes = entry.get("discussion", {}).get("passes", 0) + 1
        entry["discussion"] = {
            "main_view": result["main_view"],
            "disagreement": result["disagreement"],
            "additions": result["additions"],
            "links": result["links"],
            "unchecked": result["unchecked"],
            "problems": result["problems"],
            "model": result["model"],
            "comment_count": story.comments,
            "comments_read": included,
            "passes": passes,
        }
        log(f"  discussion: pass {passes}, {included} comments read")


def run(http: httpx.Client, summarizer, data: dict, limit: int | None = None,
        discussions: bool = True) -> bool:
    """Update `data` in place. Returns True if the daily budget ran out."""
    ids = hn.top_story_ids(http)[: limit or config.TOP_N]
    data["front_page"] = ids
    over_budget = False
    now = time.time()
    web_slots = {"left": config.WEB_FALLBACK_PER_RUN}
    for rank, story_id in enumerate(ids, start=1):
        try:
            story = hn.fetch_story(http, story_id)
        except httpx.HTTPError as error:
            log(f"{rank:>2}. #{story_id}: could not load ({type(error).__name__})")
            continue
        if story is None:
            continue
        entry = data["stories"].setdefault(str(story.id), {})
        entry.update(id=story.id, title=story.title, url=story.url, hn_url=story.hn_url, by=story.by,
                     score=story.score, comments=story.comments, time=story.time, last_seen=now,
                     best_rank=min(entry.get("best_rank", rank), rank))
        log(f"{rank:>2}. {story.title} ({story.comments} comments)")
        if over_budget:
            continue
        try:
            update_story(http, summarizer, entry, story, discussions, web_slots)
        except OverBudget:
            over_budget = True
            log("  daily budget reached, no more summaries today")
        except httpx.HTTPError as error:
            log(f"  network error ({type(error).__name__}), will retry next run")
    return over_budget


def fingerprint(source: dict) -> str:
    return hashlib.sha1(json.dumps(source, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:12]


def run_french(http: httpx.Client, summarizer, data: dict) -> bool:
    """Translate the front page's summaries. Returns True if the budget ran out."""
    entries = [data["stories"][str(i)] for i in data["front_page"] if str(i) in data["stories"]]
    todo = []
    for entry in entries:
        fr = entry.setdefault("fr", {})
        for kind in ("summary", "discussion"):
            source = entry.get(kind)
            if not source:
                continue
            mark = fingerprint(source)
            if fr.get(kind, {}).get("source") != mark and fr.get(f"{kind}_failed") != mark:
                todo.append((entry, kind, source, mark))
    if todo:
        log(f"\nFrench: {len(todo)} texts to translate")
    for entry, kind, source, mark in todo:
        fr = entry["fr"]
        try:
            if kind == "summary":
                result = summarizer.translate_article(source)
                links = french_links(http, source.get("links", []), result.get("terms", []))
                fr[kind] = {"headline": result["headline"], "paragraphs": result["paragraphs"],
                            "links": [asdict(link) for link in links]}
            else:
                result = summarizer.translate_discussion(source)
                fr[kind] = {"main_view": result["main_view"], "disagreement": result["disagreement"],
                            "additions": result["additions"],
                            "links": [{"url": link["url"], "label": label} for link, label
                                      in zip(source.get("links", []), result["link_labels"])]}
        except OverBudget:
            log("  daily budget reached, no more translations today")
            return True
        except NoSummary as error:
            fr[f"{kind}_failed"] = mark
            log(f"  {entry['title']}: no translation, {error}")
            continue
        except anthropic.APIError as error:
            log(f"  French stopped for this run, Claude API error: {error}")
            return False
        fr[kind].update(source=mark, unchecked=result["unchecked"], problems=result["problems"],
                        model=result["model"])
        log(f"  {kind}: {fr[kind].get('headline') or entry['title']}")
    return False


def run_topics(summarizer, data: dict) -> bool:
    """Tag front-page stories that have no topic yet, in one call. Returns True if the budget ran out."""
    todo = []
    for story_id in data["front_page"]:
        story = data["stories"].get(str(story_id))
        if not story or story.get("topics"):
            continue
        summary = story.get("summary") or {}
        url = story.get("url") or ""
        todo.append({"id": story["id"], "title": summary.get("headline") or story["title"],
                     "domain": urlparse(url).hostname if url else "",
                     "summary": (summary.get("paragraphs") or [""])[0]})
    if not todo:
        return False
    try:
        found = summarizer.topics(todo)
    except OverBudget:
        log("Topics: daily budget reached")
        return True
    except (NoSummary, anthropic.APIError) as error:
        log(f"Topics: skipped this run ({error})")
        return False
    for story_id, topics in found.items():
        data["stories"][str(story_id)]["topics"] = topics
    log(f"Topics: {len(found)} of {len(todo)} stories tagged")
    return False


def french_links(http: httpx.Client, english: list[dict], terms: list[dict]) -> list[wiki.Link]:
    """Point the French text's terms at French Wikipedia, or keep the English article if there's none."""
    french_words = {t["en_text"]: t["fr_text"] for t in terms if t.get("en_text") and t.get("fr_text")}
    try:
        titles = wiki.french_titles(http, [link["title"] for link in english])
    except httpx.HTTPError:
        titles = {}
    links = []
    for link in english:
        text = french_words.get(link["text"])
        if not text:
            continue
        title = titles.get(link["title"])
        links.append(wiki.Link(text, title, wiki.page_url(title, "fr")) if title
                     else wiki.Link(text, link["title"], link["url"]))
    return links


def fill_trends(http: httpx.Client, days: dict, lang: str = "en") -> None:
    """Views over the last two weeks for every stored article that doesn't have them yet. Free."""
    for record in days.values():
        for article in record["articles"]:
            if "trend" in article or not article.get("key"):
                continue
            try:
                article["trend"] = wikitop.trend(http, article["key"], record["day"], lang)
            except httpx.HTTPError:
                pass  # tried again next run


def recently_explained(data: dict, lang: str, day: str) -> set[str]:
    """Wikipedia pages given a place in the list in the WIKI_REPEAT_DAYS before day."""
    since = (date.fromisoformat(day) - timedelta(days=config.WIKI_REPEAT_DAYS)).isoformat()
    shown = data.get("wikipedia_shown" if lang == "en" else f"wikipedia_shown_{lang}", {})
    keys = {key for key, when in shown.items() if since <= when < day}
    for other, record in data.get("wikipedia" if lang == "en" else f"wikipedia_{lang}", {}).items():
        if since <= other < day:
            keys.update(a["key"] for a in record.get("articles", []) if not a.get("folded"))
    return keys


def remember_explained(data: dict, lang: str, record: dict) -> None:
    """Note the day's listed pages, kept WIKI_REPEAT_DAYS (the lists themselves keep 7 days)."""
    shown = data.setdefault("wikipedia_shown" if lang == "en" else f"wikipedia_shown_{lang}", {})
    for article in record["articles"]:
        if not article.get("folded"):
            shown[article["key"]] = record["day"]
    since = (date.fromisoformat(record["day"]) - timedelta(days=config.WIKI_REPEAT_DAYS)).isoformat()
    for key in [k for k, when in shown.items() if when < since]:
        del shown[key]


def run_wikipedia(http: httpx.Client, summarizer, data: dict, now=None, lang: str = "en") -> bool:
    """Explain yesterday's most-read Wikipedia articles, once. Returns True if the budget ran out."""
    days = data.setdefault("wikipedia" if lang == "en" else f"wikipedia_{lang}", {})
    name = "Wikipedia" if lang == "en" else f"Wikipedia ({lang})"
    latest = wikitop.latest_day(now)
    # Wikimedia publishes a day's list a few hours after midnight UTC. Until then,
    # fall back to the day before so the page never lags two days behind.
    day_before = (date.fromisoformat(latest) - timedelta(days=1)).isoformat()
    record = None
    for day in (latest, day_before):
        record = days.get(day)
        if record is not None:
            break
        try:
            picked = wikitop.pick(http, day, lang=lang, skip=recently_explained(data, lang, day))
        except httpx.HTTPError as error:
            detail = (f"{error.response.status_code} from {error.request.url}"
                      if isinstance(error, httpx.HTTPStatusError) else type(error).__name__)
            log(f"{name}: could not load the list ({detail}), will retry next run")
            return False
        if picked is not None:
            record = days[day] = {"day": day, "articles": picked}
            remember_explained(data, lang, record)
            break
        log(f"{name}: the list for {day} is not published yet")
    if record is None:
        return False
    fill_trends(http, days, lang)
    todo = [a for a in record["articles"]
            if "summary" not in a and not a.get("failed") and not a.get("folded")]
    if todo:
        log(f"\n{name}, {day}: {len(todo)} articles to explain")
    for article in todo:
        try:
            result = summarizer.trending(article, day, lang)
        except OverBudget:
            log("  daily budget reached, no more Wikipedia summaries today")
            return True
        except NoSummary as error:
            article["failed"] = str(error)
            log(f"  {article['title']}: no summary, {error}")
            continue
        except anthropic.APIError as error:
            # Never let this step break the Hacker News page. Retried on the next run.
            log(f"  {name} stopped for this run, Claude API error: {error}")
            return False
        try:
            links = wiki.verify(http, result.get("terms", []), lang)
        except httpx.HTTPError:
            links = []
        article["summary"] = {key: result[key] for key in
                              ("headline", "why", "about", "confidence", "sources", "unchecked", "problems", "model")}
        article["summary"]["links"] = [asdict(link) for link in links]
        log(f"  {article['title']}: {result['headline']} ({result['confidence']})")
    for old_day in sorted(days)[:-config.HISTORY_DAYS]:
        del days[old_day]
    return False


def replace_artwork(http: httpx.Client, record: dict, path) -> None:
    """Today's artwork was picked before the switch to a museum whose pictures can be shown: pick again."""
    try:
        section = today.art(http, record["day"])
    except Exception as error:
        log(f"  art: could not pick another work ({type(error).__name__}: {error})")
        return
    record["sections"]["art"] = section
    record.get("note_tries", {}).pop("art", None)
    for key in [k for k in record.get("fr", {}) if k.startswith("art.")]:
        del record["fr"][key]
    log(f"  art: replaced with {section['title']} ({section['museum']})")
    try:
        size = today.download_image(http, section["image"], path)
        log(f"  art picture: saved on the site ({size // 1000} kB)")
    except Exception as error:
        log(f"  art picture: could not download this one either ({type(error).__name__})")


def run_trends(http: httpx.Client, summarizer, data: dict, now: float | None = None) -> bool:
    """Summarize a news article for each of the day's top Google searches. Returns True if over budget.

    The searches come from the daily finds (trends_en). Each news link Google gives is tried
    in turn until one can be read; no Claude web fallback here, to keep the cost down.
    """
    day = today.today(now)
    sections = data.get("today", {}).get(day, {}).get("sections", {})
    for lang in config.EDITIONS:
        section = sections.get(sources.stored_name("trends", lang))
        if not section or lang != "en":   # the summaries are written in English
            continue
        todo = [s for s in section["items"] if "summary" not in s and s.get("attempts", 0) < MAX_FETCH_ATTEMPTS]
        if todo:
            log(f"\nGoogle searches ({section['geo']}): {len(todo)} to summarize")
        for search in todo:
            if not summarizer.budget.can_afford_call():
                log("  daily budget reached, no more search summaries today")
                return True
            search["attempts"] = search.get("attempts", 0) + 1
            article, news = None, None
            # Searches stored before 28 December 2026 kept only their first news link.
            links = search.get("news") or ([{"title": search.get("headline", ""), "url": search["news_url"],
                                             "source": search.get("news_source", "")}] if search.get("news_url") else [])
            for candidate in links:
                story = hn.Story(id=0, title=candidate["title"], url=candidate["url"], text=None, by="",
                                 score=0, comments=0, time=0)
                try:
                    found = extract.fetch_article(http, story)
                except httpx.HTTPError:
                    continue
                if found.status != "unavailable":
                    article, news = found, candidate
                    break
            if article is None:
                if not links:
                    search["attempts"] = MAX_FETCH_ATTEMPTS   # Google gave no link: nothing to try later
                search["no_summary_reason"] = "No news article could be read"
                log(f"  {search['query']}: no readable news article")
                continue
            try:
                result = summarizer.search_trend(search["query"], "the US" if lang == "en" else "France", news, article)
            except OverBudget:
                log("  daily budget reached, no more search summaries today")
                return True
            except NoSummary as error:
                search["no_summary_reason"] = f"No summary ({error})"
                search["attempts"] = MAX_FETCH_ATTEMPTS
                log(f"  {search['query']}: no summary, {error}")
                continue
            except anthropic.APIError as error:
                log(f"  Google searches stopped for this run, Claude API error: {error}")
                return False
            try:
                links = wiki.verify(http, result.get("terms", []))
            except httpx.HTTPError:
                links = []
            search["summary"] = {"headline": result["headline"], "paragraphs": result["paragraphs"],
                                 "links": [asdict(link) for link in links], "unchecked": result["unchecked"],
                                 "problems": result["problems"], "model": result["model"]}
            search["read"] = news
            if article.image:
                search["image"] = article.image
            search.pop("no_summary_reason", None)
            log(f"  {search['query']}: {result['headline']}")
    return False


def run_today(http: httpx.Client, summarizer, data: dict, now: float | None = None, site_dir=None) -> bool:
    """Daily finds: fetch the day's features, write the notes, translate. Returns True if over budget.

    Each section is fetched on its own. One that fails is tried again on the next run.
    """
    site_dir = site_dir or config.SITE_DIR
    days = data.setdefault("today", {})
    day = today.today(now)
    record = days.setdefault(day, {"day": day, "sections": {}})
    sections = record["sections"]
    seen = {d["sections"]["nature"]["id"] for d in days.values() if "nature" in d.get("sections", {})}
    charts_shown = {d["sections"]["chart"].get("url") for k, d in days.items()
                    if k != day and "chart" in d.get("sections", {})}
    missing = [name for name in today.SECTIONS if name not in sections]
    log(f"\nDaily finds, {day}" + (f": fetching {', '.join(missing)}" if missing else ""))
    for name in missing:
        try:
            if name == "nature":
                section = today.nature(http, day, seen)
                section["wiki_extract"] = today.wikipedia_extract(http, section["wikipedia"])
            elif name == "chart":
                section = today.chart(http, day, charts_shown)
            else:
                section = today.FETCHERS[name](http, day)
        except Exception as error:  # one bad source never stops the others
            detail = (f"{error.response.status_code} from {error.request.url.host}"
                      if isinstance(error, httpx.HTTPStatusError) else f"{type(error).__name__}: {error}")
            log(f"  {name}: not available ({detail}), will retry next run")
            continue
        sections[name] = section
        if section.get("fallback_reason"):
            log(f"  {name}: first choice failed ({section['fallback_reason']}), used the fallback")
        log(f"  {name}: {section.get('title') or section.get('common') or section.get('word') or 'ok'}")
    for name, lang in sources.fetch_list():
        if name in sections:
            continue
        try:
            section = sources.fetch(http, name, lang, day, sources.context(days, day, name))
        except sources.NothingNew as reason:
            log(f"  {name}: nothing new today ({reason})")
            continue
        except Exception as error:  # one bad source never stops the others
            detail = (f"{error.response.status_code} from {error.request.url.host}"
                      if isinstance(error, httpx.HTTPStatusError) else f"{type(error).__name__}: {error}")
            log(f"  {name}: not available ({detail}), will retry next run")
            continue
        sections[name] = section
        first = (section.get("items") or [{}])[0]
        log(f"  {name}: {section.get('title') or first.get('name') or first.get('query') or 'ok'}")

    # Pictures served from this site (the site is rebuilt from scratch on each run).
    for record_day, stored in sorted(days.items()):
        for name in today.LOCAL_IMAGES:
            section = stored.get("sections", {}).get(name)
            path = site_dir / "today" / "media" / today.local_image_name(record_day, name)
            if not section or not section.get("image") or path.exists():
                continue
            try:
                size = today.download_image(http, section["image"], path)
                if record_day == day:
                    log(f"  {name} picture: saved on the site ({size // 1000} kB)")
            except Exception as error:  # the page falls back to the source's own address
                detail = (f"{error.response.status_code}" if isinstance(error, httpx.HTTPStatusError)
                          else f"{type(error).__name__}: {error}")
                log(f"  {name} picture for {record_day}: could not download ({detail})")
                if name == "art" and record_day == day and "museum" not in section:
                    replace_artwork(http, stored, path)


    # Notes, in one call for every section that has none yet.
    tries = record.setdefault("note_tries", {})
    todo = [n for n in today.NOTED if n in sections and "note" not in sections[n]
            and tries.get(n, 0) < config.TODAY_NOTE_TRIES]
    if todo:
        try:
            result = summarizer.today_notes({n: today.note_source(n, sections[n]) for n in todo}, day)
        except OverBudget:
            log("  daily budget reached, no notes today")
            return True
        except (NoSummary, anthropic.APIError) as error:
            result = None
            log(f"  notes: skipped this run ({error})")
        for name in todo:
            tries[name] = tries.get(name, 0) + 1
        result = result or {"notes": {}}
        for name, note in result["notes"].items():
            sections[name]["note"] = {**note, "unchecked": result["unchecked"]}
            log(f"  {name} note: {note['headline'] or '(main story not readable)'}")

    # French: translate whatever English text is new or changed since the last run.
    french = record.setdefault("fr", {})
    texts = today.english_texts(record)
    todo_fr = {k: v for k, v in texts.items() if french.get(k, {}).get("en") != v} if "fr" in config.EDITIONS else {}
    mark = fingerprint(todo_fr)
    if todo_fr and record.get("fr_failed") != mark:
        try:
            translated = summarizer.translate_today(todo_fr)
        except OverBudget:
            log("  daily budget reached, no French today")
            return True
        except (NoSummary, anthropic.APIError) as error:
            record["fr_failed"] = mark
            log(f"  French: skipped ({error})")
            translated = {}
        for key, text in translated.items():
            french[key] = {"en": todo_fr[key], "fr": text}
        if translated:
            log(f"  French: {len(translated)} of {len(todo_fr)} texts translated")

    for old_day in sorted(days)[:-config.HISTORY_DAYS]:
        del days[old_day]
    return False


class DryRunSummarizer:
    """Stands in for Claude so the whole pipeline can be tested for free."""

    def __init__(self):
        self.budget = Budget({})

    def article(self, story, article):
        first = article.text[:400].rsplit(" ", 1)[0]
        return {"headline": story.title, "paragraphs": [f"[Dry run, no API call] {first}..."],
                "article_type": "other", "terms": [], "unchecked": False, "problems": [], "model": "dry-run"}

    def article_from_web(self, story):
        raise NoSummary("dry run: no web fetch")

    def search_trend(self, query, country, news, article):
        first = article.text[:400].rsplit(" ", 1)[0]
        return {"headline": news["title"] or query, "paragraphs": [f"[Dry run, no API call] {first}..."],
                "article_type": "other", "terms": [], "unchecked": False, "problems": [], "model": "dry-run"}

    def translate_article(self, summary):
        return {"headline": f"[FR] {summary['headline']}", "paragraphs": summary["paragraphs"], "terms": [],
                "unchecked": False, "problems": [], "model": "dry-run"}

    def translate_discussion(self, discussion):
        return {"main_view": f"[FR] {discussion['main_view']}", "disagreement": discussion.get("disagreement", ""),
                "additions": discussion.get("additions", []),
                "link_labels": [link["label"] for link in discussion.get("links", [])],
                "unchecked": False, "problems": [], "model": "dry-run"}

    def trending(self, article, day, lang="en"):
        return {"headline": f"[Dry run] {article['title']}", "why": "No search in a dry run.",
                "about": article["extract"][:300], "confidence": "unclear", "terms": [], "sources": [],
                "unchecked": False, "problems": [], "model": "dry-run"}

    def topics(self, stories):
        return {story["id"]: ["programming"] for story in stories}

    def today_notes(self, material, day):
        return {"notes": {name: {"found": True, "headline": f"[Dry run] {name}",
                                 "text": "No API call in a dry run."} for name in material},
                "unchecked": False, "problems": [], "model": "dry-run"}

    def translate_today(self, texts):
        return {key: f"[FR] {text}" for key, text in texts.items()}

    def discussion(self, story, comments_text):
        return {"main_view": f"[Dry run] {len(comments_text)} characters of comments selected.",
                "disagreement": "", "additions": [], "links": [], "unchecked": False,
                "problems": [], "model": "dry-run"}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="newshacker", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dry-run", action="store_true", help="no API calls, nothing saved")
    parser.add_argument("--limit", type=int, help="only the top N stories")
    parser.add_argument("--no-discussions", action="store_true", help="skip comment summaries")
    parser.add_argument("--no-wikipedia", action="store_true", help="skip Wikipedia's most-read articles")
    parser.add_argument("--no-french", action="store_true", help="skip the French edition")
    parser.add_argument("--no-today", action="store_true", help="skip the Today tab")
    args = parser.parse_args(argv)

    data = state_store.load()
    if args.dry_run:
        data["stories"] = {}  # start fresh so every story goes through the pipeline
        summarizer = DryRunSummarizer()
    else:
        summarizer = Summarizer(anthropic.Anthropic(), Budget(data["spend_usd"]))

    headers = {"User-Agent": config.USER_AGENT}
    with httpx.Client(timeout=config.HTTP_TIMEOUT, headers=headers, follow_redirects=True) as http:
        try:
            over_budget = run(http, summarizer, data, limit=args.limit, discussions=not args.no_discussions)
            if not over_budget:
                over_budget = run_topics(summarizer, data)
            french = "fr" in config.EDITIONS and not args.no_french
            if not over_budget and french:
                over_budget = run_french(http, summarizer, data)
            if not over_budget and not args.no_wikipedia:
                over_budget = run_wikipedia(http, summarizer, data)
            if not over_budget and not args.no_wikipedia and french:
                over_budget = run_wikipedia(http, summarizer, data, lang="fr")
            if not args.no_today:
                # Fetching is free, so it runs even when the budget is spent; the notes wait.
                over_budget = run_today(http, summarizer, data) or over_budget
            if not over_budget and not args.no_today:
                over_budget = run_trends(http, summarizer, data)
        except httpx.HTTPError as error:
            log(f"Could not reach Hacker News ({error}). Nothing was changed.")
            return 1

    if not args.dry_run:
        archive.update(data, time.time())
    render.write_site(data, over_budget)
    spent = summarizer.budget.spent_today_usd
    log(f"\nPage written to {config.SITE_DIR / 'index.html'}")
    log(f"Spent today: ${spent:.2f} (about €{spent * config.EUR_PER_USD:.2f}) "
        f"of a €{config.DAILY_CAP_EUR:.0f} cap")
    if not args.dry_run:
        data["last_update"] = time.time()   # read by schedule.py to skip extra scheduled tries
        state_store.save(data)
    return 0


if __name__ == "__main__":
    sys.exit(main())
