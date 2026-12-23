"""Daily finds for the feed: seven small features, each from a free public source.

sources.py has eleven more (xkcd, Atlas Obscura, charts, votes...). The notes and
the French texts for all of them are built here.

    chart    Our World in Data, latest "Data Insight" (CC BY)
    nature   iNaturalist, Observation of the Day project
    art      Art Institute of Chicago, a highlighted public-domain work, a different one each day
    history  Library of Congress, a US front page from this date 100 years ago
    word     Wiktionary, English word of the day
    chess    Lichess, daily puzzle
    space    NASA, Astronomy Picture of the Day, or NASA's Image of the Day when APOD is down

Each fetcher returns a plain dict, or raises. A section that fails is tried again
on the next run; the others are kept.
"""

from __future__ import annotations

import html
import os
import re
import xml.etree.ElementTree as ET
from datetime import date, datetime, timezone

import httpx

from . import config

SECTIONS = ("space", "chart", "nature", "art", "history", "word", "chess")
ATOM = "{http://www.w3.org/2005/Atom}"


def today(now: float | None = None) -> str:
    return datetime.fromtimestamp(now, timezone.utc).strftime("%Y-%m-%d") if now else \
        datetime.now(timezone.utc).strftime("%Y-%m-%d")


def strip_html(text: str) -> str:
    text = re.sub(r"<(script|style)\b.*?</\1>", " ", text or "", flags=re.S | re.I)
    text = re.sub(r"<br\s*/?>|</p>", "\n", text, flags=re.I)
    text = re.sub(r"<[^>]+>", "", text)
    return re.sub(r"[ \t]+", " ", html.unescape(text)).strip()


def first_paragraphs(markup: str, n: int) -> list[str]:
    """The first n real paragraphs of an HTML text (short lines such as captions are skipped)."""
    paragraphs = [strip_html(p) for p in re.findall(r"<p\b[^>]*>(.*?)</p>", markup or "", flags=re.S)]
    return [p for p in paragraphs if len(p.split()) > 8][:n]


SLOW_TIMEOUT = 60.0   # the Library of Congress can take a long time to answer


def _get(http: httpx.Client, url: str, timeout: float = config.HTTP_TIMEOUT, **params) -> httpx.Response:
    response = http.get(url, params=params or None, timeout=timeout)
    response.raise_for_status()
    return response


# --- Chart of the day ----------------------------------------------------------

def chart(http: httpx.Client, day: str) -> dict:
    root = ET.fromstring(_get(http, "https://ourworldindata.org/atom-data-insights.xml").content)
    entries = root.findall(f"{ATOM}entry")
    if not entries:
        raise ValueError("no entries in the Data Insights feed")
    entry = max(entries, key=lambda e: e.findtext(f"{ATOM}published") or "")
    content = entry.findtext(f"{ATOM}content") or ""
    tag = re.search(r"<img\b[^>]*>", content)
    attrs = dict(re.findall(r'(\w+)="([^"]*)"', tag.group(0))) if tag else {}
    paragraphs = [strip_html(p) for p in re.findall(r"<p\b[^>]*>(.*?)</p>", content, flags=re.S)]
    paragraphs = [p for p in paragraphs if len(p.split()) > 5][:2]
    link = entry.find(f"{ATOM}link")
    return {
        "title": strip_html(entry.findtext(f"{ATOM}title") or ""),
        "text": paragraphs,
        "image": html.unescape(attrs["src"]) if attrs.get("src") else None,
        "alt": html.unescape(attrs.get("alt", "")),
        "url": link.get("href") if link is not None else "https://ourworldindata.org/data-insights",
        "authors": [a.findtext(f"{ATOM}name") for a in entry.findall(f"{ATOM}author")],
        "published": (entry.findtext(f"{ATOM}published") or "")[:10],
    }


# --- Nature photo of the day ----------------------------------------------------

def nature(http: httpx.Client, day: str, seen: set) -> dict:
    data = _get(http, "https://api.inaturalist.org/v1/observations", project_id="inat-observation-of-the-day",
                per_page=30, order="desc", order_by="created_at", photos="true").json()
    for obs in data.get("results", []):
        if obs["id"] in seen or not obs.get("photos") or not obs.get("taxon"):
            continue
        photo, taxon = obs["photos"][0], obs["taxon"]
        return {
            "id": obs["id"],
            "url": obs.get("uri") or f"https://www.inaturalist.org/observations/{obs['id']}",
            "image": re.sub(r"/square\.", "/large.", photo["url"]),
            "credit": photo.get("attribution", ""),
            "name": taxon.get("name", ""),
            "common": taxon.get("preferred_common_name") or "",
            "group": taxon.get("iconic_taxon_name") or "",
            "wikipedia": taxon.get("wikipedia_url") or "",
            "place": obs.get("place_guess") or "",
            "observed": obs.get("observed_on") or "",
        }
    raise ValueError("no new observation in the project")


def wikipedia_extract(http: httpx.Client, url: str) -> str:
    """Lead paragraph of an English Wikipedia page, for grounding the nature note."""
    title = url.rstrip("/").rsplit("/wiki/", 1)[-1] if "/wiki/" in url else ""
    if not title:
        return ""
    try:
        response = http.get(f"https://en.wikipedia.org/api/rest_v1/page/summary/{title}", timeout=config.HTTP_TIMEOUT)
        return response.json().get("extract", "") if response.status_code == 200 else ""
    except (httpx.HTTPError, ValueError):
        return ""


# --- Artwork of the day ---------------------------------------------------------

# The Cleveland Museum of Art first: its open-access pictures (CC0) can be downloaded and
# shown anywhere. The Art Institute of Chicago is the fallback; its image server refuses
# requests from other sites and from GitHub's servers, so its pictures may not show.
CLEVELAND = "https://openaccess-api.clevelandart.org/api/artworks/"
ARTIC = "https://api.artic.edu/api/v1/artworks/search"


def art(http: httpx.Client, day: str) -> dict:
    try:
        return art_cleveland(http, day)
    except Exception as error:  # noqa: BLE001 (any failure: try the other museum)
        work = art_chicago(http, day)
        work["fallback_reason"] = f"{type(error).__name__}: {error}"[:200]
        return work


def art_cleveland(http: httpx.Client, day: str) -> dict:
    query = {"cc0": 1, "has_image": 1, "highlight": 1, "limit": 1}
    total = _get(http, CLEVELAND, timeout=SLOW_TIMEOUT, **query, skip=0).json()["info"]["total"]
    skip = date.fromisoformat(day).toordinal() % max(total, 1)
    work = _get(http, CLEVELAND, timeout=SLOW_TIMEOUT, **query, skip=skip).json()["data"][0]
    image = ((work.get("images") or {}).get("web") or {}).get("url")
    if not image:
        raise ValueError("artwork has no image")
    creators = work.get("creators") or []
    artist = (creators[0].get("description") or "") if creators else ""
    return {
        "museum": "cleveland",
        "id": work["id"],
        "title": work.get("title") or "",
        "artist": re.sub(r"\s*\(.*$", "", artist).strip() or (work.get("culture") or [""])[0],
        "date": work.get("creation_date") or "",
        "medium": (work.get("technique") or "")[:1].upper() + (work.get("technique") or "")[1:],
        "place": "",
        "about": strip_html(work.get("wall_description") or work.get("description") or work.get("fun_fact") or "")[:3000],
        "image": image,
        "alt": work.get("title") or "",
        "url": work.get("url") or f"https://clevelandart.org/art/{work.get('accession_number', '')}",
    }


def art_chicago(http: httpx.Client, day: str) -> dict:
    query = {"query[bool][must][0][term][is_public_domain]": "true",
             "query[bool][must][1][term][is_boosted]": "true",
             "fields": "id,title,artist_display,date_display,image_id,medium_display,place_of_origin,"
                       "description,short_description,thumbnail", "limit": 1}
    total = _get(http, ARTIC, **query, page=1).json()["pagination"]["total"]
    page = date.fromisoformat(day).toordinal() % max(total, 1) + 1
    work = _get(http, ARTIC, **query, page=page).json()["data"][0]
    if not work.get("image_id"):
        raise ValueError("artwork has no image")
    return {
        "museum": "chicago",
        "id": work["id"],
        "title": work.get("title", ""),
        "artist": (work.get("artist_display") or "").split("\n")[0],
        "date": work.get("date_display") or "",
        "medium": work.get("medium_display") or "",
        "place": work.get("place_of_origin") or "",
        "about": strip_html(work.get("description") or work.get("short_description") or "")[:3000],
        "image": f"https://www.artic.edu/iiif/2/{work['image_id']}/full/843,/0/default.jpg",
        "alt": (work.get("thumbnail") or {}).get("alt_text") or "",
        "url": f"https://www.artic.edu/artworks/{work['id']}",
    }


# The artwork is downloaded during the update and served from this site (it's public
# domain), so the page doesn't depend on the museum letting other sites show its pictures.
LOCAL_IMAGES = ("art",)
IMAGE_MAX_BYTES = 6_000_000


def local_image_name(day: str, section: str) -> str:
    return f"{day}-{section}.jpg"


def download_image(http: httpx.Client, url: str, path) -> int:
    """Save the picture at `url` to `path`. Returns its size in bytes; raises if it isn't a picture."""
    response = http.get(url, timeout=SLOW_TIMEOUT, headers={"Accept": "image/avif,image/webp,image/*,*/*;q=0.8"})
    response.raise_for_status()
    kind = response.headers.get("content-type", "")
    if not kind.startswith("image/"):
        raise ValueError(f"not a picture ({kind or 'no type'})")
    if len(response.content) > IMAGE_MAX_BYTES:
        raise ValueError(f"picture too big ({len(response.content):,} bytes)")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(response.content)
    return len(response.content)


# --- 100 years ago today --------------------------------------------------------

PREFERRED_PAPERS = ("Evening star (Washington", "The Washington times", "New-York tribune", "The Washington daily news")


def history(http: httpx.Client, day: str) -> dict:
    then = date.fromisoformat(day)
    then = then.replace(year=then.year - 100)
    stamp = then.isoformat()
    results = _get(http, "https://www.loc.gov/collections/chronicling-america/", timeout=SLOW_TIMEOUT,
                   dates=f"{stamp}/{stamp}", dl="page", fo="json", c=40, at="results").json()["results"]
    fronts = [r for r in results if r.get("date") == stamp and str(r.get("title", "")).startswith("Image 1 of")]
    if not fronts:
        raise ValueError(f"no front page for {stamp}")
    fronts.sort(key=lambda r: next((i for i, p in enumerate(PREFERRED_PAPERS) if p.lower() in r["title"].lower()),
                                   len(PREFERRED_PAPERS)))
    page_url = fronts[0]["id"]
    resource = _get(http, page_url.replace("http://", "https://"), timeout=SLOW_TIMEOUT, fo="json").json()
    image = (resource.get("resource") or {}).get("image") or ""
    image = re.sub(r"/full/pct:[\d.]+/", "/full/pct:25/", image)
    text = ""
    fulltext = (resource.get("resource") or {}).get("fulltext_file")
    if fulltext:
        try:
            response = http.get(fulltext, timeout=SLOW_TIMEOUT)
            body = response.text
            if body.lstrip().startswith("{"):
                body = " ".join(v for v in _strings(response.json()) if len(v) > 20)
            text = re.sub(r"\s+", " ", body)[:8000]
        except (httpx.HTTPError, ValueError):
            text = ""
    paper = re.sub(r"^Image 1 of ", "", fronts[0]["title"])
    return {"paper": re.sub(r",\s*\w+ \d+, \d{4}.*$", "", paper), "date": stamp, "image": image,
            "url": page_url.replace("http://", "https://"), "text": text}


def _strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for item in value.values():
            yield from _strings(item)
    elif isinstance(value, list):
        for item in value:
            yield from _strings(item)


# --- Word of the day ------------------------------------------------------------

def word(http: httpx.Client, day: str) -> dict:
    root = ET.fromstring(_get(http, "https://en.wiktionary.org/w/api.php", action="featuredfeed",
                              feed="wotd", feedformat="atom").content)
    entries = root.findall(f"{ATOM}entry")
    if not entries:
        raise ValueError("empty word-of-the-day feed")
    entry = max(entries, key=lambda e: e.findtext(f"{ATOM}updated") or "")
    summary = html.unescape(entry.findtext(f"{ATOM}summary") or "")
    match = re.search(r'href="/wiki/([^"#]+)#English"', summary)
    if not match:
        raise ValueError("no word found in the feed entry")
    title = match.group(1)
    term = html.unescape(re.sub(r"%([0-9A-Fa-f]{2})", lambda m: chr(int(m.group(1), 16)), title)).replace("_", " ")
    senses = []
    response = http.get(f"https://en.wiktionary.org/api/rest_v1/page/definition/{title}", timeout=config.HTTP_TIMEOUT)
    if response.status_code == 200:
        for block in response.json().get("en", [])[:2]:
            definitions = [strip_html(d["definition"]) for d in block.get("definitions", [])
                           if strip_html(d.get("definition", ""))][:2]
            if definitions:
                senses.append({"pos": block.get("partOfSpeech", "").lower(), "definitions": definitions})
    if not senses:
        raise ValueError(f"no definition for {term}")
    return {"word": term, "senses": senses, "url": f"https://en.wiktionary.org/wiki/{title}#English"}


# --- Chess puzzle of the day ----------------------------------------------------

def chess(http: httpx.Client, day: str) -> dict:
    data = _get(http, "https://lichess.org/api/puzzle/daily").json()
    puzzle = data["puzzle"]
    fen = puzzle.get("fen")
    if not fen:
        raise ValueError("puzzle without a position")
    return {"id": puzzle["id"], "fen": fen, "rating": puzzle.get("rating"), "themes": puzzle.get("themes", []),
            "solution": puzzle.get("solution", []), "last_move": puzzle.get("lastMove", ""),
            "url": f"https://lichess.org/training/{puzzle['id']}"}


# The solid glyphs for both sides: white pieces get a white fill and a dark outline.
# U+FE0E asks for the text form, so phones don't swap in a pawn emoji.
GLYPHS = {"k": "\u265a", "q": "\u265b", "r": "\u265c", "b": "\u265d", "n": "\u265e", "p": "\u265f"}


def _rows(fen: str) -> list[list[str]]:
    rows = []
    for rank in fen.split()[0].split("/"):
        row = []
        for ch in rank:
            row.extend([""] * int(ch) if ch.isdigit() else [ch])
        rows.append(row)
    if len(rows) != 8 or any(len(r) != 8 for r in rows):
        raise ValueError(f"bad position {fen!r}")
    return rows


def board(fen: str, last_move: str = "") -> dict:
    """Squares for an SVG board, seen from the side to move."""
    rows = _rows(fen)
    flip = fen.split()[1] == "b"
    marked = {last_move[:2], last_move[2:4]} if len(last_move) >= 4 else set()
    squares = []
    for r in range(8):
        for f in range(8):
            rank_i, file_i = (7 - r, 7 - f) if flip else (r, f)
            piece = rows[rank_i][file_i]
            squares.append({"x": f * 40, "y": r * 40, "dark": (rank_i + file_i) % 2 == 1,
                            "mark": "abcdefgh"[file_i] + str(8 - rank_i) in marked,
                            "piece": GLYPHS[piece.lower()] + "\ufe0e" if piece else "",
                            "white": piece.isupper()})
    return {"squares": squares, "files": "hgfedcba" if flip else "abcdefgh",
            "ranks": "12345678" if flip else "87654321", "to_move": "black" if flip else "white"}


def solution_text(fen: str, moves: list[str]) -> list[str]:
    """UCI moves ("d1h5") in long algebraic notation ("Qd1–h5", "e4xd5"), played out on the board."""
    rows = _rows(fen)

    def at(square):
        return "abcdefgh".index(square[0]), 8 - int(square[1])

    out = []
    for move in moves:
        (f1, r1), (f2, r2) = at(move[:2]), at(move[2:4])
        piece, target = rows[r1][f1], rows[r2][f2]
        if not piece:
            raise ValueError(f"no piece on {move[:2]}")
        if piece.lower() == "k" and abs(f2 - f1) == 2:
            rook_from, rook_to = (7, 5) if f2 > f1 else (0, 3)
            rows[r1][rook_to], rows[r1][rook_from] = rows[r1][rook_from], ""
            text = "O-O" if f2 > f1 else "O-O-O"
        else:
            if piece.lower() == "p" and f1 != f2 and not target:
                rows[r1][f2] = ""   # en passant
                target = "p"
            letter = "" if piece.lower() == "p" else piece.upper()
            sep = "x" if target else "\u2013"
            text = f"{letter}{move[:2]}{sep}{move[2:4]}"
            if len(move) > 4:
                text += "=" + move[4].upper()
                piece = move[4].upper() if piece.isupper() else move[4].lower()
        rows[r2][f2], rows[r1][f1] = piece, ""
        out.append(text)
    return out


# --- Space picture of the day ---------------------------------------------------

def space(http: httpx.Client, day: str) -> dict:
    key = os.environ.get("NASA_API_KEY") or "DEMO_KEY"
    try:
        apod = _get(http, "https://api.nasa.gov/planetary/apod", api_key=key).json()
        if apod.get("media_type") == "image" and apod.get("url"):
            return {"source": "apod", "title": apod.get("title", ""), "text": apod.get("explanation", ""),
                    "image": apod["url"], "credit": (apod.get("copyright") or "NASA").strip(),
                    "url": f"https://apod.nasa.gov/apod/ap{apod.get('date', day).replace('-', '')[2:]}.html"}
    except (httpx.HTTPError, ValueError, KeyError):
        pass  # APOD is often down; NASA's Image of the Day is the fallback
    channel = ET.fromstring(_get(http, "https://www.nasa.gov/feeds/iotd-feed/").content).find("channel")
    item = channel.find("item")
    enclosure = item.find("enclosure")
    if enclosure is None:
        raise ValueError("Image of the Day without an image")
    return {"source": "iotd", "title": strip_html(item.findtext("title") or ""),
            "text": strip_html(item.findtext("description") or ""), "image": enclosure.get("url"),
            "credit": "NASA", "url": item.findtext("link") or "https://www.nasa.gov/image-of-the-day/"}


FETCHERS = {"chart": chart, "art": art, "history": history, "word": word, "chess": chess, "space": space}


# --- What Claude writes, and what the French edition translates -----------------

NOTED = ("space", "nature", "art", "history",   # sections that get a short plain-English note
         "atlas", "books", "vote_an", "vote_eu", "guardian")


def note_source(name: str, section: dict) -> dict:
    """The facts Claude may use for a section's note. Nothing else goes in."""
    if name == "space":
        return {"title": section["title"], "nasa_text": section["text"][:4000]}
    if name == "nature":
        return {"scientific_name": section["name"], "common_name": section["common"], "group": section["group"],
                "photographed_in": section["place"], "wikipedia_lead": section.get("wiki_extract", "")[:3000]}
    if name == "art":
        return {"title": section["title"], "artist": section["artist"], "date": section["date"],
                "medium": section["medium"], "place": section["place"], "museum_text": section["about"]}
    if name == "history":
        return {"newspaper": section["paper"], "date": section["date"],
                "front_page_ocr": section["text"] or "(no text could be read from this page)"}
    if name == "atlas":
        return {"place": section["title"], "location": section["place"], "atlas_obscura_text": section["text"]}
    if name == "books":
        return {"title": section["title"], "author": section["author"], "first_published": section.get("year"),
                "open_library_description": section.get("description") or "(no description)",
                "subjects": section.get("subjects", [])}
    if name == "vote_an":
        return {"chamber": "Assemblée nationale (France)", "date": section["date"], "vote_type": section["kind"],
                "what_was_voted": section["title"], "bill": section.get("dossier", ""), "result": section["result"],
                "for": section["for"], "against": section["against"], "abstentions": section["abstain"],
                "groups": [{"group": g["name"] or g["short"], "majority_position": g["position"],
                            "for": g["for"], "against": g["against"], "abstentions": g["abstain"]}
                           for g in section["groups"]]}
    if name == "vote_eu":
        return {"chamber": "European Parliament", "date": section["date"], "title": section["title"],
                "procedure": section.get("procedure", ""), "document_type": section.get("description", ""),
                "press_release_points": section.get("points", []), "result": section["result"],
                "for": section["for"], "against": section["against"], "abstentions": section["abstain"],
                "groups": [{"group": g["name"] or g["short"], "for": g["for"], "against": g["against"],
                            "abstentions": g["abstain"]} for g in section["groups"]]}
    if name == "guardian":
        return {"editorial_title": section["title"], "standfirst": section.get("standfirst", ""),
                "editorial_text": section["text"]}
    raise KeyError(name)


def english_texts(record: dict) -> dict[str, str]:
    """Every piece of English text on the day's page that the French edition needs, by key."""
    s = record.get("sections", {})
    texts = {}
    if "chart" in s:
        texts["chart.title"] = s["chart"]["title"]
        texts.update({f"chart.text.{i}": p for i, p in enumerate(s["chart"]["text"])})
    for name in NOTED:
        note = (s.get(name) or {}).get("note")
        if note:
            if note.get("headline"):
                texts[f"{name}.headline"] = note["headline"]
            if note.get("text"):
                texts[f"{name}.text"] = note["text"]
    if "art" in s:
        texts["art.title"] = s["art"]["title"]
    if "space" in s:
        texts["space.title"] = s["space"]["title"]
    if "word" in s:
        for i, sense in enumerate(s["word"]["senses"]):
            for j, definition in enumerate(sense["definitions"]):
                texts[f"word.{i}.{j}"] = definition
    if "xkcd" in s:
        texts["xkcd.title"] = s["xkcd"]["title"]
        if s["xkcd"].get("alt"):
            texts["xkcd.alt"] = s["xkcd"]["alt"]
    if "atlas" in s and s["atlas"].get("place"):
        texts["atlas.place"] = s["atlas"]["place"]
    if "polymarket" in s:
        texts["polymarket.title"] = s["polymarket"]["title"]
        for i, outcome in enumerate(s["polymarket"]["outcomes"]):
            if outcome["label"] not in ("Yes", "No"):
                texts[f"polymarket.outcome.{i}"] = outcome["label"]
    return texts
