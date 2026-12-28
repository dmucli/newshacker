"""More daily finds for the feed, each from a free public source.

    xkcd          xkcd, the newest comic (three a week)
    atlas         Atlas Obscura, the newest place added
    songs_*       Apple Music, most-played songs (France for the French edition, the US for the English one)
    podcasts_*    Apple Podcasts, top shows (same countries)
    books         Open Library, the book most looked up today
    vote_an       Assemblée nationale, the main vote of the latest sitting day (open data)
    vote_eu       European Parliament, a main vote of the past week: one with a press release, the most divided (HowTheyVote.eu)
    polymarket    Polymarket, the question on politics or the economy whose odds moved most today
    trends_*      Google Trends, the day's top searches (France / US)
    conversation_*  The Conversation, the newest article (French / global edition, Creative Commons)
    guardian      The Guardian's editorial ("The Guardian view on...")
    factcheck_*   the newest fact-check (Le Monde's Les Décodeurs / FactCheck.org or PolitiFact)
    grimper       Grimper, the French climbing magazine: its newest article (RSS feed)
    grimper_video Grimper: its newest video

Names ending in _* exist once per edition: songs_fr and songs_en, and so on. They are
shown as they come, in their own language, and are never translated.

Each fetcher takes (http, day, ctx) and returns a plain dict, or raises. ctx holds
"seen", the ids this section already showed in the days kept, "previous", the
section as stored on the latest earlier day, and "previous_day". NothingNew means
there is nothing to show today (no new comic, no vote since the last one); the run
tries again next time without calling it an error.
"""

from __future__ import annotations

import io
import json
import re
import xml.etree.ElementTree as ET
import zipfile
from datetime import date, datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import quote

import httpx

from . import config
from .extract import page_image
from .today import ATOM, _get, first_paragraphs, strip_html

PER_EDITION = ("songs", "podcasts", "trends", "conversation", "factcheck")
MEDIA = "{http://search.yahoo.com/mrss/}"


class NothingNew(Exception):
    """Nothing new to show today. Not an error."""


def _img_src(markup: str) -> str | None:
    match = re.search(r"<img\b[^>]*\bsrc=\"([^\"]+)\"", markup or "")
    return match.group(1).replace("&amp;", "&") if match else None


def feed_items(xml: bytes) -> list[dict]:
    """The entries of an RSS or Atom feed, as plain dicts with the fields we use."""
    root = ET.fromstring(xml)
    items = []
    for item in root.iter("item"):
        media = [m for m in item.iter() if m.tag in (f"{MEDIA}content", f"{MEDIA}thumbnail", "enclosure")
                 and m.get("url") and "image" in (m.get("type") or m.get("medium") or "image")]
        widest = max(media, key=lambda m: int(m.get("width") or 0), default=None)
        description = item.findtext("description") or ""
        items.append({"title": strip_html(item.findtext("title") or ""), "url": (item.findtext("link") or "").strip(),
                      "id": (item.findtext("guid") or item.findtext("link") or "").strip(),
                      "description": description, "published": item.findtext("pubDate") or "",
                      "image": widest.get("url") if widest is not None else _img_src(description),
                      "author": item.findtext("{http://purl.org/dc/elements/1.1/}creator") or "",
                      "category": (item.findtext("category") or "").strip()})
    for entry in root.iter(f"{ATOM}entry"):
        link = next((l.get("href") for l in entry.findall(f"{ATOM}link") if l.get("rel", "alternate") == "alternate"), "")
        content = entry.findtext(f"{ATOM}content") or ""
        items.append({"title": strip_html(entry.findtext(f"{ATOM}title") or ""), "url": link,
                      "id": entry.findtext(f"{ATOM}id") or link, "description": entry.findtext(f"{ATOM}summary") or "",
                      "content": content, "published": entry.findtext(f"{ATOM}published") or "",
                      "image": _img_src(content),
                      "author": ", ".join(a.findtext(f"{ATOM}name") or "" for a in entry.findall(f"{ATOM}author")).strip(", ")})
    return items


# --- xkcd -------------------------------------------------------------------------

def xkcd(http: httpx.Client, day: str, ctx: dict) -> dict:
    comic = _get(http, "https://xkcd.com/info.0.json").json()
    if comic["num"] in ctx["seen"]:
        raise NothingNew(f"comic {comic['num']} already shown")
    return {"id": comic["num"], "title": comic.get("safe_title") or comic.get("title", ""), "alt": comic.get("alt", ""),
            "image": comic["img"], "url": f"https://xkcd.com/{comic['num']}/",
            "date": f"{comic['year']}-{int(comic['month']):02d}-{int(comic['day']):02d}"}


# --- Atlas Obscura ----------------------------------------------------------------

def atlas(http: httpx.Client, day: str, ctx: dict) -> dict:
    for item in feed_items(_get(http, "https://www.atlasobscura.com/feeds/latest").content):
        if "/places/" not in item["url"] or item["url"] in ctx["seen"]:
            continue
        text = strip_html(re.sub(r"<img\b[^>]*>", "", item["description"]))
        if len(text.split()) < 30:
            continue
        name, _, place = item["title"].rpartition(" in ")
        image = item["image"]
        try:
            image = page_image(_get(http, item["url"]).text, item["url"]) or image
        except httpx.HTTPError:
            pass
        return {"id": item["url"], "url": item["url"], "title": (name or item["title"]).strip(), "place": place.strip(),
                "image": image, "text": text[:4000]}
    raise NothingNew("no new place in the feed")


# --- Apple charts -------------------------------------------------------------------

def spotify_search(*words: str) -> str:
    return "https://open.spotify.com/search/" + quote(" ".join(w for w in words if w))


def apple_chart(http: httpx.Client, ctx: dict, lang: str, kind: str) -> dict:
    country = "fr" if lang == "fr" else "us"
    path = "music/most-played/10/songs" if kind == "songs" else "podcasts/top/10/podcasts"
    feed = _get(http, f"https://rss.marketingtools.apple.com/api/v2/{country}/{path}.json").json()["feed"]
    before = {e["id"]: e["rank"] for e in (ctx.get("previous") or {}).get("items", [])}
    items = []
    for rank, entry in enumerate(feed["results"], start=1):
        items.append({"rank": rank, "id": entry["id"], "name": entry["name"], "artist": entry.get("artistName", ""),
                      "url": entry["url"], "image": entry.get("artworkUrl100", "").replace("100x100bb", "300x300bb"),
                      "spotify": spotify_search(entry["name"], entry.get("artistName", "") if kind == "songs" else ""),
                      "move": "new" if before and entry["id"] not in before
                              else (before[entry["id"]] - rank if entry["id"] in before else None)})
    if not items:
        raise ValueError("empty chart")
    return {"country": country.upper(), "items": items, "url": items[0]["url"]}


def songs(http, day, ctx, lang):
    return apple_chart(http, ctx, lang, "songs")


def podcasts(http, day, ctx, lang):
    return apple_chart(http, ctx, lang, "podcasts")


# --- Open Library -------------------------------------------------------------------

def books(http: httpx.Client, day: str, ctx: dict) -> dict:
    works = _get(http, "https://openlibrary.org/trending/daily.json", limit=20).json().get("works", [])
    works = [w for w in works if w.get("cover_i") and w.get("title")]
    for i, work in enumerate(works):
        if work["key"] in ctx["seen"]:
            continue
        details = _get(http, f"https://openlibrary.org{work['key']}.json").json()
        description = details.get("description") or ""
        if isinstance(description, dict):
            description = description.get("value", "")
        description = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", description)   # markdown links
        description = re.split(r"\n-{3,}|\n\*\*\*|\nContains:|\n\(\[source\]", description)[0].strip()
        return {"id": work["key"], "title": work["title"], "author": ", ".join(work.get("author_name", [])[:2]),
                "year": work.get("first_publish_year"), "url": f"https://openlibrary.org{work['key']}",
                "image": f"https://covers.openlibrary.org/b/id/{work['cover_i']}-M.jpg",
                "description": description[:3000], "subjects": details.get("subjects", [])[:8],
                "also": [{"title": w["title"], "author": ", ".join(w.get("author_name", [])[:1]),
                          "url": f"https://openlibrary.org{w['key']}"} for w in works[i + 1:i + 5]]}
    raise NothingNew("every trending book was shown recently")


# --- Assemblée nationale ------------------------------------------------------------

AN_DATA = "https://data.assemblee-nationale.fr/static/openData/repository/{leg}"
AN_SCRUTINS = AN_DATA + "/loi/scrutins/Scrutins.json.zip"
AN_ORGANES = AN_DATA + "/amo/deputes_actifs_mandats_actifs_organes/AMO10_deputes_actifs_mandats_actifs_organes.json.zip"


def _zip(http: httpx.Client, url: str) -> zipfile.ZipFile:
    return zipfile.ZipFile(io.BytesIO(_get(http, url, timeout=120.0).content))


def vote_weight(scrutin: dict) -> tuple:
    """How much a vote matters, for picking one: censure motions, then solemn votes, then whole texts."""
    kind = scrutin["typeVote"]["libelleTypeVote"].lower()
    title = scrutin["titre"].lower()
    rank = 3 if "censure" in kind or "censure" in title else 2 if "solennel" in kind else \
        1 if title.startswith("l'ensemble") else 0
    count = scrutin["syntheseVote"]["decompte"]
    return rank, sum(int(count.get(k) or 0) for k in ("pour", "contre", "abstentions"))


def vote_an(http: httpx.Client, day: str, ctx: dict) -> dict:
    leg = config.AN_LEGISLATURE
    archive = _zip(http, AN_SCRUTINS.format(leg=leg))
    names = sorted((n for n in archive.namelist() if n.endswith(".json")),
                   key=lambda n: int(re.search(r"V(\d+)\.json$", n).group(1)))[-80:]
    votes = [json.loads(archive.read(n))["scrutin"] for n in names]
    latest = max(v["dateScrutin"] for v in votes)
    best = max((v for v in votes if v["dateScrutin"] == latest), key=vote_weight)
    number = int(best["numero"])
    if number in ctx["seen"] or (ctx.get("previous") and ctx["previous"].get("date", "") >= latest):
        raise NothingNew(f"no vote since {latest}")
    groups_raw = best["ventilationVotes"]["organe"]["groupes"]["groupe"]
    groups_raw = groups_raw if isinstance(groups_raw, list) else [groups_raw]
    organes = _zip(http, AN_ORGANES.format(leg=leg))
    labels = {}
    for name in organes.namelist():
        ref = name.rsplit("/", 1)[-1].removesuffix(".json")
        if "/organe/" in name and any(g["organeRef"] == ref for g in groups_raw):
            organe = json.loads(organes.read(name))["organe"]
            labels[ref] = (organe.get("libelleAbrev") or organe.get("libelleAbrege") or ref, organe.get("libelle", ""))
    count = best["syntheseVote"]["decompte"]
    groups = []
    for g in groups_raw:
        short, full = labels.get(g["organeRef"], (g["organeRef"], ""))
        tally = g["vote"]["decompteVoix"]
        groups.append({"short": short, "name": full, "members": int(g.get("nombreMembresGroupe") or 0),
                       "position": g["vote"].get("positionMajoritaire", ""),
                       "for": int(tally.get("pour") or 0), "against": int(tally.get("contre") or 0),
                       "abstain": int(tally.get("abstentions") or 0)})
    groups.sort(key=lambda g: -g["members"])
    title = best["titre"].strip()
    dossier = ((best.get("objet") or {}).get("dossierLegislatif") or {}).get("libelle") or ""
    return {"id": number, "date": latest, "title": title[:1].upper() + title[1:],
            "kind": best["typeVote"]["libelleTypeVote"], "dossier": dossier,
            "result": best["sort"]["code"],   # "adopté" or "rejeté"
            "for": int(count.get("pour") or 0), "against": int(count.get("contre") or 0),
            "abstain": int(count.get("abstentions") or 0),
            "needed": int(best["syntheseVote"].get("nbrSuffragesRequis") or 0),
            "groups": groups, "url": f"https://www.assemblee-nationale.fr/dyn/{leg}/scrutins/{number}"}


# --- European Parliament ------------------------------------------------------------

def vote_eu(http: httpx.Client, day: str, ctx: dict) -> dict:
    if ctx.get("previous_day"):
        gap = datetime.strptime(day, "%Y-%m-%d") - datetime.strptime(ctx["previous_day"], "%Y-%m-%d")
        if gap < timedelta(days=6):
            raise NothingNew("the vote of the week was shown less than a week ago")
    listing = _get(http, "https://howtheyvote.eu/api/votes", page_size=60).json().get("results", [])
    since = (datetime.strptime(day, "%Y-%m-%d") - timedelta(days=7)).strftime("%Y-%m-%d")
    main = [v for v in listing if v.get("is_main") and v.get("timestamp", "") >= since and v["id"] not in ctx["seen"]]
    if not main:
        raise NothingNew("no main vote in the past week")
    best, best_score = None, -1.0
    for summary in main[:15]:
        vote = _get(http, f"https://howtheyvote.eu/api/votes/{summary['id']}").json()
        total = (vote.get("stats") or {}).get("total") or {}
        yes, no = total.get("FOR", 0), total.get("AGAINST", 0)
        if yes + no == 0:
            continue
        score = (1 - abs(yes - no) / (yes + no)) + (1 if (vote.get("snippet") or {}).get("text") else 0)
        if score > best_score:
            best, best_score = vote, score
    if best is None:
        raise NothingNew("no vote with results")
    total = best["stats"]["total"]
    groups = [{"short": g["group"].get("short_label") or g["group"]["code"], "name": g["group"].get("label", ""),
               "for": g["stats"].get("FOR", 0), "against": g["stats"].get("AGAINST", 0),
               "abstain": g["stats"].get("ABSTENTION", 0)} for g in best["stats"].get("by_group", [])]
    for g in groups:
        g["position"] = max(("pour", g["for"]), ("contre", g["against"]), ("abstention", g["abstain"]),
                            key=lambda p: p[1])[0]
    snippet = strip_html(re.sub(r"</li>", "\n", (best.get("snippet") or {}).get("text") or ""))
    return {"id": best["id"], "timestamp": best["timestamp"], "date": best["timestamp"][:10],
            "title": best["display_title"], "description": best.get("description") or "",
            "procedure": (best.get("procedure") or {}).get("title") or "",
            "points": [p.strip() for p in snippet.split("\n") if p.strip()][:5],
            "result": "adopté" if best.get("result") == "ADOPTED" else "rejeté",
            "for": total.get("FOR", 0), "against": total.get("AGAINST", 0), "abstain": total.get("ABSTENTION", 0),
            "groups": groups, "url": f"https://howtheyvote.eu/votes/{best['id']}"}


# --- Polymarket ---------------------------------------------------------------------

POLY_WANTED = {"politics", "geopolitics", "world", "elections", "economy", "global-elections", "world-elections",
               "business", "tech", "ai", "science", "france"}
POLY_SKIPPED = {"sports", "crypto", "crypto-prices", "recurring", "tweets-markets", "hide-from-new", "games", "esports"}


def _yes_price(market: dict) -> float:
    try:
        return float(json.loads(market.get("outcomePrices") or "[]")[0])
    except (ValueError, IndexError, TypeError):
        return 0.0


def polymarket(http: httpx.Client, day: str, ctx: dict) -> dict:
    """Among the 20 most-traded open questions on politics or the economy, the one whose odds moved most today."""
    events = _get(http, "https://gamma-api.polymarket.com/events", order="volume24hr", ascending="false",
                  closed="false", limit=80).json()
    candidates = []
    for event in events:
        tags = {t.get("slug") for t in event.get("tags", [])}
        if event["id"] in ctx["seen"] or not tags & POLY_WANTED or tags & POLY_SKIPPED:
            continue
        markets = [m for m in event.get("markets", []) if m.get("active") and not m.get("closed")]
        if markets:
            move = max(abs(m.get("oneDayPriceChange") or 0) for m in markets if _yes_price(m) >= 0.03) \
                if any(_yes_price(m) >= 0.03 for m in markets) else 0
            candidates.append((move, event, markets))
        if len(candidates) == 20:
            break
    for move, event, markets in sorted(candidates, key=lambda c: -c[0])[:1]:
        if len(markets) == 1:
            m = markets[0]
            names = json.loads(m.get("outcomes") or '["Yes", "No"]')
            prices = [float(p) for p in json.loads(m.get("outcomePrices") or "[]")]
            change = m.get("oneDayPriceChange") or 0
            outcomes = [{"label": n, "chance": p, "change": change if i == 0 else -change}
                        for i, (n, p) in enumerate(zip(names, prices))]
        else:
            ranked = sorted(markets, key=_yes_price, reverse=True)[:4]
            outcomes = [{"label": m.get("groupItemTitle") or m.get("question", ""), "chance": _yes_price(m),
                         "change": m.get("oneDayPriceChange") or 0} for m in ranked]
        return {"id": event["id"], "title": event["title"], "url": f"https://polymarket.com/event/{event['slug']}",
                "image": event.get("image"), "volume24h": round(event.get("volume24hr") or 0),
                "ends": (event.get("endDate") or "")[:10], "outcomes": outcomes, "move": round(move, 3)}
    raise NothingNew("no new question on politics or the economy")


# --- Google Trends ------------------------------------------------------------------

HT = "{https://trends.google.com/trending/rss}"


def _traffic(text: str) -> int:
    digits = re.sub(r"[^\d]", "", text or "")
    return int(digits) if digits else 0


def trends(http: httpx.Client, day: str, ctx: dict, lang: str) -> dict:
    geo = "FR" if lang == "fr" else "US"
    root = ET.fromstring(_get(http, "https://trends.google.com/trending/rss", geo=geo).content)
    searches = []
    for item in root.iter("item"):
        news = [{"title": strip_html(n.findtext(f"{HT}news_item_title") or ""),
                 "url": (n.findtext(f"{HT}news_item_url") or "").strip(),
                 "source": (n.findtext(f"{HT}news_item_source") or "").strip()}
                for n in item.findall(f"{HT}news_item")]
        news = [n for n in news if n["url"].startswith("https://")][:3]
        first = news[0] if news else {}
        searches.append({"query": item.findtext("title") or "", "traffic": _traffic(item.findtext(f"{HT}approx_traffic")),
                         "traffic_label": (item.findtext(f"{HT}approx_traffic") or "").strip(),
                         "headline": first.get("title", ""), "news_url": first.get("url", ""),
                         "news_source": first.get("source", ""), "news": news})
    # Each search becomes its own card with a summary of a news article about it (see run_trends).
    searches = sorted((s for s in searches if s["query"]), key=lambda s: -s["traffic"])[:config.TRENDS_TOP_N]
    if not searches:
        raise ValueError("no searches in the feed")
    return {"geo": geo, "items": searches,
            "url": f"https://trends.google.com/trending?geo={geo}"}


# --- The Conversation ---------------------------------------------------------------

FRENCH_WORDS = {"le", "la", "les", "des", "est", "une", "du", "et", "dans", "pour", "qui", "sur", "au", "pas"}
ENGLISH_WORDS = {"the", "and", "of", "is", "to", "in", "that", "for", "with", "are", "on", "its", "it"}


def looks_french(text: str) -> bool:
    words = re.findall(r"[a-zà-ÿ]+", text.lower())
    return sum(w in FRENCH_WORDS for w in words) > sum(w in ENGLISH_WORDS for w in words)


def conversation(http: httpx.Client, day: str, ctx: dict, lang: str) -> dict:
    edition = "fr" if lang == "fr" else "global"
    for item in feed_items(_get(http, f"https://theconversation.com/{edition}/articles.atom").content):
        if item["id"] in ctx["seen"] or not item["description"]:
            continue
        if looks_french(item["title"] + " " + item["description"]) != (lang == "fr"):
            continue
        content = re.sub(r"<hr>.*?<hr>", "", item.get("content", ""), count=1, flags=re.S)   # "Key takeaways" box
        return {"id": item["id"], "title": item["title"], "url": item["url"], "author": item["author"],
                "summary": strip_html(item["description"]), "excerpt": first_paragraphs(content, 2),
                "image": item["image"], "edition": edition}
    raise NothingNew("no new article")


# --- The Guardian -------------------------------------------------------------------

def guardian_title(title: str) -> str:
    """The feed adds " | Editorial" to every title."""
    return re.sub(r"\s*\|\s*Editorial\s*$", "", title)


def guardian(http: httpx.Client, day: str, ctx: dict) -> dict:
    items = feed_items(_get(http, "https://www.theguardian.com/profile/editorial/rss").content)
    for item in items:
        if item["id"] in ctx["seen"] or not item["url"]:
            continue
        page = _get(http, item["url"]).text
        body = re.search(r'<div[^>]+id="maincontent"[^>]*>(.*)', page, flags=re.S)
        paragraphs = [strip_html(p) for p in re.findall(r"<p\b[^>]*>(.*?)</p>", body.group(1) if body else page, flags=re.S)]
        text = "\n\n".join(p for p in paragraphs if len(p.split()) > 8)
        if len(text.split()) < 150:
            continue
        full = guardian_title(item["title"])
        title = re.sub(r"^The Guardian view on ", "", full)
        title = title[:1].upper() + title[1:]
        return {"id": item["id"], "url": item["url"], "title": full, "topic": title,
                "standfirst": strip_html(item["description"])[:600], "text": text[:6000], "image": item["image"]}
    raise NothingNew("no new editorial")


# --- Fact-checks --------------------------------------------------------------------

FACTCHECK_FEEDS = {
    "fr": [("Les Décodeurs (Le Monde)", "https://www.lemonde.fr/les-decodeurs/rss_full.xml")],
    "en": [("FactCheck.org", "https://www.factcheck.org/feed/"),   # AFP Fact Check refuses automated requests
           ("PolitiFact", "https://www.politifact.com/rss/factchecks/")],
}


def factcheck(http: httpx.Client, day: str, ctx: dict, lang: str) -> dict:
    problems = []
    for source, url in FACTCHECK_FEEDS["fr" if lang == "fr" else "en"]:
        try:
            items = feed_items(_get(http, url).content)
        except httpx.HTTPStatusError as error:
            problems.append(f"{source}: {error.response.status_code}")
            continue
        except (httpx.HTTPError, ET.ParseError) as error:
            problems.append(f"{source}: {type(error).__name__}")
            continue
        for item in items:
            if item["id"] in ctx["seen"] or not item["title"]:
                continue
            text = strip_html(item["description"])
            return {"id": item["id"], "title": item["title"], "url": item["url"], "source": source,
                    "text": " ".join(text.split()[:70]) + ("..." if len(text.split()) > 70 else ""),
                    "image": item["image"]}
        problems.append(f"{source}: nothing new")
    if all(p.endswith("nothing new") for p in problems):
        raise NothingNew("; ".join(problems))
    raise ValueError("; ".join(problems))


# --- Grimper -----------------------------------------------------------------------

GRIMPER_FEED = "https://www.grimper.com/feed/all"
GRIMPER_ARTICLES = ("Actualités", "Pédagogie")   # "Magazine" items only announce the print issue
GRIMPER_VIDEOS = ("Vidéos", "Vidéo")


def _grimper(http: httpx.Client, day: str, ctx: dict, categories: tuple[str, ...], what: str) -> dict:
    """The newest item of these categories not shown yet, from the past week.

    The article pages sit behind a bot check, but the feed is open. It gives the title,
    the first 190 characters or so of the text, a picture and the category. "seen" only
    covers the days kept, so an older item could come back: Grimper posts about two
    videos a month.
    """
    oldest = date.fromisoformat(day) - timedelta(days=config.HISTORY_DAYS)
    for item in feed_items(_get(http, GRIMPER_FEED).content):
        if item["category"] not in categories or item["id"] in ctx["seen"] or not item["title"]:
            continue
        try:
            if parsedate_to_datetime(item["published"]).date() < oldest:
                continue
        except (TypeError, ValueError):
            pass   # no date: trust the order of the feed
        lead = " ".join(strip_html(item["description"]).split())
        return {"id": item["id"], "title": item["title"], "url": item["url"], "lead": lead,
                "category": item["category"], "image": item["image"], "published": item["published"]}
    raise NothingNew(f"no new {what}")


def grimper(http: httpx.Client, day: str, ctx: dict) -> dict:
    return _grimper(http, day, ctx, GRIMPER_ARTICLES, "article")


def grimper_video(http: httpx.Client, day: str, ctx: dict) -> dict:
    return _grimper(http, day, ctx, GRIMPER_VIDEOS, "video")


# The order daily finds take in the feed, old and new mixed so that pictures, lists and votes alternate.
ORDER = ("space", "xkcd", "vote_an", "chart", "songs", "atlas", "polymarket", "nature", "books",
         "guardian", "art", "conversation", "vote_eu", "podcasts", "factcheck", "grimper_video", "word", "grimper")


def stored_name(name: str, lang: str) -> str:
    """The key a section is stored under: songs_fr, songs_en... for per-edition sections, else the name."""
    return f"{name}_{lang}" if name in PER_EDITION else name


def fetch_list() -> list[tuple[str, str | None]]:
    """(stored name, lang) for every new section the run fetches. lang is None for a shared section."""
    return [(name, None) for name in SHARED] + [(f"{name}_{lang}", lang) for name in EDITION for lang in config.EDITIONS]


def fetch(http: httpx.Client, stored: str, lang: str | None, day: str, ctx: dict) -> dict:
    if lang:
        return EDITION[stored.rsplit("_", 1)[0]](http, day, ctx, lang)
    return SHARED[stored](http, day, ctx)


def context(days: dict, day: str, stored: str) -> dict:
    """What a fetcher knows about the earlier days: ids already shown, and the latest earlier entry."""
    earlier = sorted((d, rec["sections"][stored]) for d, rec in days.items()
                     if d < day and stored in rec.get("sections", {}))
    return {"seen": {s.get("id") for _, s in earlier if s.get("id") is not None},
            "previous": earlier[-1][1] if earlier else None,
            "previous_day": earlier[-1][0] if earlier else None}


SHARED = {"xkcd": xkcd, "atlas": atlas, "books": books, "vote_an": vote_an, "vote_eu": vote_eu,
          "polymarket": polymarket, "guardian": guardian, "grimper": grimper, "grimper_video": grimper_video}
EDITION = {"songs": songs, "podcasts": podcasts, "trends": trends, "conversation": conversation,
           "factcheck": factcheck}
