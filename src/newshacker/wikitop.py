"""Wikipedia's most-read articles of the previous day (UTC), cleaned up.

Free Wikimedia APIs:
- pageviews "top": the 1,000 most-read articles of a day, available a few hours after midnight UTC
- pageviews "per-article": views split by desktop and mobile, used to spot automated traffic
- REST "page/summary": the article's lead paragraph, short description and picture
"""

from __future__ import annotations

import re
import time
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from urllib.parse import quote

import httpx

from . import config

PAGEVIEWS = "https://wikimedia.org/api/rest_v1/metrics/pageviews"


def rest(lang: str) -> str:
    return f"https://{lang}.wikipedia.org/api/rest_v1"


def exclusions(lang: str) -> tuple[str, ...]:
    return config.WIKI_FR_EXCLUDE if lang == "fr" else config.WIKI_EXCLUDE


@dataclass
class Candidate:
    title: str      # with underscores, as the API gives it
    views: int
    rank: int       # rank in Wikipedia's raw list, before our filtering


def _path_title(title: str) -> str:
    return quote(title, safe="")


def _get(http: httpx.Client, url: str, retries: int = 2) -> httpx.Response:
    """GET, waiting and retrying when Wikimedia says it is busy."""
    for attempt in range(retries + 1):
        response = http.get(url)
        if response.status_code not in (429, 503) or attempt == retries:
            return response
        time.sleep(float(response.headers.get("retry-after", 0) or 0) or 2 * (attempt + 1))
    return response


def latest_day(now: datetime | None = None) -> str:
    """The most recent complete day: yesterday, UTC."""
    now = now or datetime.now(timezone.utc)
    return (now - timedelta(days=1)).strftime("%Y-%m-%d")


def excluded(title: str, lang: str = "en") -> bool:
    return title == "-" or any(title.startswith(prefix) for prefix in exclusions(lang) if prefix != "-")


def top_candidates(http: httpx.Client, day: str, lang: str = "en") -> list[Candidate] | None:
    """The day's raw top list minus pages that are never news. None if not published yet."""
    y, m, d = day.split("-")
    response = _get(http, f"{PAGEVIEWS}/top/{lang}.wikipedia/all-access/{y}/{m}/{d}")
    if response.status_code == 404:
        return None
    response.raise_for_status()
    articles = response.json()["items"][0]["articles"]
    return [Candidate(a["article"], a["views"], a["rank"]) for a in articles
            if not excluded(a["article"], lang)][: config.WIKI_CANDIDATES]


def desktop_share(http: httpx.Client, title: str, day: str, lang: str = "en") -> float | None:
    """Share of a day's human views that came from desktop computers.

    Real news spikes come mostly from phones. A spike that is almost all desktop
    is usually a bot that the filters missed.
    """
    stamp = day.replace("-", "")
    views = {}
    for access in ("desktop", "mobile-web", "mobile-app"):
        response = _get(http, f"{PAGEVIEWS}/per-article/{lang}.wikipedia/{access}/user/"
                            f"{_path_title(title)}/daily/{stamp}/{stamp}")
        if response.status_code == 404:
            views[access] = 0
            continue
        response.raise_for_status()
        items = response.json().get("items", [])
        views[access] = items[0]["views"] if items else 0
    total = sum(views.values())
    return views["desktop"] / total if total else None


def trend(http: httpx.Client, title: str, day: str, lang: str = "en",
          days: int = config.WIKI_TREND_DAYS) -> list[int]:
    """Human views per day for the `days` days ending on `day`, oldest first. One request."""
    end = date.fromisoformat(day)
    start = end - timedelta(days=days - 1)
    response = _get(http, f"{PAGEVIEWS}/per-article/{lang}.wikipedia/all-access/user/"
                          f"{_path_title(title)}/daily/{start:%Y%m%d}/{end:%Y%m%d}")
    if response.status_code == 404:
        return []
    response.raise_for_status()
    by_day = {str(item.get("timestamp", ""))[:8]: item.get("views", 0)
              for item in response.json().get("items", [])}
    return [by_day.get(f"{start + timedelta(days=i):%Y%m%d}", 0) for i in range(days)]


def page_summary(http: httpx.Client, title: str, lang: str = "en") -> dict | None:
    """Lead paragraph, description and picture. None for disambiguation or missing pages."""
    response = _get(http, f"{rest(lang)}/page/summary/{_path_title(title)}")
    if response.status_code == 404:
        return None
    response.raise_for_status()
    data = response.json()
    if data.get("type") != "standard" or not data.get("extract"):
        return None
    return {
        "title": data.get("title", title.replace("_", " ")),
        "description": data.get("description", ""),
        "extract": data["extract"],
        "image": (data.get("thumbnail") or {}).get("source"),
        "url": data.get("content_urls", {}).get("desktop", {}).get("page")
               or f"https://{lang}.wikipedia.org/wiki/{_path_title(title)}",
    }


def folded(article: dict, lang: str = "en") -> bool:
    """True for pages hidden by default under the list (see config.WIKI_FOLD)."""
    patterns = config.WIKI_FOLD.get(lang, ())
    first_sentence = (article.get("extract") or "").strip().split(". ")[0]
    text = " ".join((article.get("title") or "", article.get("description") or "", first_sentence))
    return any(re.search(pattern, text) for pattern in patterns)


def pick(http: httpx.Client, day: str, n: int = config.WIKI_TOP_N, lang: str = "en",
         skip: set | frozenset = frozenset()) -> list[dict] | None:
    """The day's n most-read articles that look like real human interest. None if not published yet.

    skip: page keys explained recently. Some pages stay near the top for weeks (a film
    trailer, a long-running case, pages that draw automated traffic), so they give way
    to the next ones instead of being explained again.
    """
    candidates = top_candidates(http, day, lang)
    if candidates is None:
        return None
    chosen, errors = [], []
    for candidate in candidates:
        if candidate.title in skip:
            continue
        try:
            share = desktop_share(http, candidate.title, day, lang)
            if share is not None and share > config.WIKI_DESKTOP_MAX_SHARE:
                continue
            summary = page_summary(http, candidate.title, lang)
        except httpx.HTTPStatusError as error:
            errors.append(error)  # one odd page shouldn't sink the whole list
            continue
        if summary is None:
            continue
        item = {**summary, "key": candidate.title, "views": candidate.views,
                "raw_rank": candidate.rank, "desktop_share": share}
        if folded(item, lang):
            # Kept for the folded list, but doesn't take one of the n places.
            if sum(1 for c in chosen if c.get("folded")) < config.WIKI_FOLD_MAX:
                chosen.append({**item, "folded": True})
            continue
        chosen.append(item)
        if sum(1 for c in chosen if not c.get("folded")) >= n:
            break
    if not chosen and errors:
        raise errors[0]
    return chosen
