"""Wikipedia links: keep only titles that exist and aren't disambiguation pages.

The model suggests titles. We never trust them blindly: one free API request
checks all of them at once.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from html import escape
from urllib.parse import quote

import httpx

from . import config

API = "https://en.wikipedia.org/w/api.php"


@dataclass
class Link:
    text: str     # the words in the summary that become the link
    title: str    # the Wikipedia page title, after redirects
    url: str


def page_url(title: str) -> str:
    return "https://en.wikipedia.org/wiki/" + quote(title.replace(" ", "_"), safe="()_,'-:")


def verify(client: httpx.Client, terms: list[dict]) -> list[Link]:
    """terms: [{"text": ..., "wikipedia_title": ...}] -> verified links, at most MAX_WIKI_LINKS."""
    wanted = [t for t in terms if t.get("text") and t.get("wikipedia_title")]
    if not wanted:
        return []
    titles = list(dict.fromkeys(t["wikipedia_title"].strip() for t in wanted))[:50]
    response = client.get(API, params={
        "action": "query", "format": "json", "formatversion": "2",
        "titles": "|".join(titles), "redirects": "1",
        "prop": "pageprops", "ppprop": "disambiguation",
    })
    response.raise_for_status()
    return links_from_response(response.json(), wanted)


def links_from_response(data: dict, terms: list[dict]) -> list[Link]:
    query = data.get("query", {})
    # Follow normalization ("python" -> "Python") and redirects ("RSA" -> "RSA cryptosystem").
    renamed = {n["from"]: n["to"] for n in query.get("normalized", [])}
    redirects = {r["from"]: r["to"] for r in query.get("redirects", [])}
    good = {
        page["title"] for page in query.get("pages", [])
        if not page.get("missing") and not page.get("invalid")
        and "disambiguation" not in page.get("pageprops", {})
    }
    links: list[Link] = []
    for term in terms:
        title = term["wikipedia_title"].strip()
        title = renamed.get(title, title)
        title = redirects.get(title, title)
        if title in good and all(link.title != title for link in links):
            links.append(Link(term["text"], title, page_url(title)))
        if len(links) >= config.MAX_WIKI_LINKS:
            break
    return links


def linkify(paragraphs: list[str], links: list[Link]) -> list[str]:
    """Escape paragraphs to HTML and turn the first mention of each term into a link."""
    remaining = list(links)
    result = []
    for paragraph in paragraphs:
        spans: list[tuple[int, int, Link]] = []
        for link in list(remaining):
            pattern = re.compile(r"(?<!\w)" + re.escape(link.text) + r"(?!\w)")
            for match in pattern.finditer(paragraph):
                start, end = match.span()
                if all(end <= s or start >= e for s, e, _ in spans):
                    spans.append((start, end, link))
                    remaining.remove(link)
                    break
        spans.sort(key=lambda span: span[0])
        html, position = [], 0
        for start, end, link in spans:
            html.append(escape(paragraph[position:start]))
            html.append(f'<a href="{escape(link.url)}" class="wiki" title="Wikipedia: {escape(link.title)}">'
                        f"{escape(paragraph[start:end])}</a>")
            position = end
        html.append(escape(paragraph[position:]))
        result.append("".join(html))
    return result
