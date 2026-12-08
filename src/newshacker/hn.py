"""Hacker News data: front page stories and comment threads.

Two free public APIs:
- Firebase (official): story list and story details, comments in HN's ranking order.
- Algolia: the whole comment tree in one request.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from html import unescape
from html.parser import HTMLParser

import httpx

from . import config

FIREBASE = "https://hacker-news.firebaseio.com/v0"
ALGOLIA = "https://hn.algolia.com/api/v1"


@dataclass
class Story:
    id: int
    title: str
    url: str | None          # None for Ask HN / text posts
    text: str | None         # post body for text posts, as plain text
    by: str
    score: int
    comments: int
    time: int                # unix timestamp
    kids: list[int] = field(default_factory=list)  # top-level comment ids, in HN rank order

    @property
    def hn_url(self) -> str:
        return f"https://news.ycombinator.com/item?id={self.id}"


def _get_json(client: httpx.Client, url: str):
    response = client.get(url)
    response.raise_for_status()
    return response.json()


def top_story_ids(client: httpx.Client, n: int = config.TOP_N) -> list[int]:
    return _get_json(client, f"{FIREBASE}/topstories.json")[:n]


def fetch_story(client: httpx.Client, story_id: int) -> Story | None:
    item = _get_json(client, f"{FIREBASE}/item/{story_id}.json")
    if not item or item.get("deleted") or item.get("dead") or item.get("type") != "story":
        return None
    text = item.get("text")
    return Story(
        id=item["id"],
        title=unescape(item.get("title", "")),
        url=item.get("url"),
        text=html_to_text(text) if text else None,
        by=item.get("by", ""),
        score=item.get("score", 0),
        comments=item.get("descendants", 0),
        time=item.get("time", 0),
        kids=item.get("kids", []),
    )


def fetch_comment_tree(client: httpx.Client, story_id: int) -> dict:
    return _get_json(client, f"{ALGOLIA}/items/{story_id}")


def select_comments(tree: dict, ranked_top_ids: list[int],
                    max_chars: int = config.COMMENTS_MAX_CHARS) -> tuple[str, int]:
    """Turn a comment tree into an indented text block for the model.

    Top-level comments follow HN's ranking (from Firebase). Under each, keep a few
    replies, a couple of levels deep. Stops when the character budget is used up.
    Returns the text and the number of comments included.
    """
    children = {c["id"]: c for c in tree.get("children", []) if c.get("id") is not None}
    # Ranked ones first, then any the ranking doesn't know about (new since the fetch).
    ordered = [children[i] for i in ranked_top_ids if i in children]
    seen = {c["id"] for c in ordered}
    ordered += [c for c in tree.get("children", []) if c.get("id") not in seen]

    lines: list[str] = []
    used = 0
    count = 0

    def add(comment: dict, label: str, depth: int) -> bool:
        nonlocal used, count
        text = html_to_text(comment.get("text") or "")
        if not text or not comment.get("author"):
            return True  # deleted or empty: skip it, keep going
        if len(text) > config.COMMENT_MAX_CHARS:
            text = text[: config.COMMENT_MAX_CHARS].rsplit(" ", 1)[0] + " [...]"
        indent = "  " * depth
        block = f"{indent}[{label}] " + text.replace("\n", "\n" + indent + "    ")
        if used + len(block) > max_chars:
            return False
        lines.append(block)
        used += len(block) + 1
        count += 1
        if depth < config.REPLY_DEPTH:
            replies = [r for r in comment.get("children", []) if r.get("text")]
            for j, reply in enumerate(replies[: config.REPLIES_PER_COMMENT], start=1):
                if not add(reply, f"{label}.{j}", depth + 1):
                    return False
        return True

    for i, comment in enumerate(ordered, start=1):
        if not add(comment, str(i), 0):
            break
    return "\n".join(lines), count


class _TextExtractor(HTMLParser):
    """Minimal HTML-to-text for HN comment markup: <p>, <a>, <i>, <pre><code>."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._href: str | None = None
        self._link_text: list[str] = []

    def handle_starttag(self, tag, attrs):
        if tag == "p":
            self.parts.append("\n\n")
        elif tag == "br":
            self.parts.append("\n")
        elif tag == "a":
            self._href = dict(attrs).get("href")
            self._link_text = []

    def handle_endtag(self, tag):
        if tag == "a" and self._href is not None:
            shown = "".join(self._link_text).strip()
            # HN shortens long link text with "...": show the full address instead.
            self.parts.append(self._href if (not shown or shown.endswith("...")) else
                              (shown if shown == self._href else f"{shown} ({self._href})"))
            self._href = None

    def handle_data(self, data):
        if self._href is not None:
            self._link_text.append(data)
        else:
            self.parts.append(data)


def html_to_text(html: str) -> str:
    parser = _TextExtractor()
    parser.feed(html)
    parser.close()
    text = "".join(parser.parts)
    paragraphs = [" ".join(p.split()) for p in text.split("\n\n")]
    return "\n\n".join(p for p in paragraphs if p)
