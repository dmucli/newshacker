"""Get the readable text of a story's link.

Returns an Article whose status says what happened:
- "full": we have the whole text
- "partial": the text was too long and was cut
- "unavailable": paywall, video, blocked, empty... The model never sees these.
"""

from __future__ import annotations

import io
import re
from dataclasses import dataclass
from urllib.parse import urlparse

import httpx
import trafilatura
from pypdf import PdfReader

from . import config
from .hn import Story

VIDEO_HOSTS = ("youtube.com", "youtu.be", "vimeo.com", "twitch.tv", "tiktok.com")
# Sites that block automated readers or need a login. Saves a pointless request.
BLOCKED_HOSTS = ("x.com", "twitter.com", "facebook.com", "instagram.com", "linkedin.com")


@dataclass
class Article:
    status: str               # "full" | "partial" | "unavailable"
    text: str = ""
    kind: str = "web"         # "web" | "pdf" | "readme" | "post" | "video" | "none"
    reason: str = ""          # why it's unavailable, shown to the reader


def _host(url: str) -> str:
    host = urlparse(url).hostname or ""
    return host.removeprefix("www.").removeprefix("m.")


def _matches(host: str, domains: tuple[str, ...]) -> bool:
    return any(host == d or host.endswith("." + d) for d in domains)


def _finish(text: str, kind: str) -> Article:
    text = text.strip()
    if len(text) < config.ARTICLE_MIN_CHARS:
        return Article("unavailable", kind=kind, reason="Too little text on the page")
    if len(text) > config.ARTICLE_MAX_CHARS:
        cut = text[: config.ARTICLE_MAX_CHARS].rsplit(" ", 1)[0]
        return Article("partial", cut, kind)
    return Article("full", text, kind)


def github_readme_url(url: str) -> str | None:
    """https://github.com/owner/repo -> raw README address. None for other GitHub pages."""
    parts = [p for p in urlparse(url).path.split("/") if p]
    if _host(url) != "github.com" or len(parts) != 2:
        return None
    owner, repo = parts
    return f"https://raw.githubusercontent.com/{owner}/{repo}/HEAD/README.md"


def fetch_article(client: httpx.Client, story: Story) -> Article:
    if not story.url:
        if story.text:
            return _finish(story.text, "post") if len(story.text) >= 200 else Article("full", story.text, "post")
        return Article("unavailable", kind="none", reason="No link and no text")

    host = _host(story.url)
    if _matches(host, VIDEO_HOSTS):
        return Article("unavailable", kind="video", reason="Video")
    if _matches(host, BLOCKED_HOSTS):
        return Article("unavailable", kind="web", reason="Site blocks automated readers")

    readme = github_readme_url(story.url)
    try:
        if readme:
            response = client.get(readme)
            if response.status_code == 200:
                return _finish(response.text, "readme")
        response = client.get(story.url)
    except httpx.HTTPError as error:
        return Article("unavailable", reason=f"Could not load the page ({type(error).__name__})")

    if response.status_code in (401, 402, 403):
        return Article("unavailable", reason="Paywall or access blocked")
    if response.status_code >= 400:
        return Article("unavailable", reason=f"Page returned error {response.status_code}")

    content_type = response.headers.get("content-type", "").lower()
    if "pdf" in content_type or story.url.lower().endswith(".pdf"):
        return _from_pdf(response.content)
    if "html" not in content_type and "text" not in content_type:
        return Article("unavailable", reason=f"Unsupported content ({content_type or 'unknown'})")

    text = trafilatura.extract(response.text, url=story.url, include_comments=False,
                               include_tables=True, favor_precision=True) or ""
    if _looks_like_wall(text):
        return Article("unavailable", reason="Paywall or sign-in page")
    return _finish(text, "web")


def _from_pdf(data: bytes) -> Article:
    try:
        reader = PdfReader(io.BytesIO(data))
        pages: list[str] = []
        total = 0
        for page in reader.pages:
            page_text = page.extract_text() or ""
            pages.append(page_text)
            total += len(page_text)
            if total > config.ARTICLE_MAX_CHARS:
                break
        return _finish("\n\n".join(pages), "pdf")
    except Exception as error:  # pypdf raises many error types on broken files
        return Article("unavailable", kind="pdf", reason=f"Could not read the PDF ({type(error).__name__})")


_WALL = re.compile(r"\b(subscribe to (continue|read)|sign in to (continue|read)|"
                   r"create a free account|enable javascript|you have reached your (free )?article limit)\b", re.I)


def _looks_like_wall(text: str) -> bool:
    return len(text) < 2000 and bool(_WALL.search(text))
