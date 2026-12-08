"""Get the readable text of a story's link.

Returns an Article whose status says what happened:
- "full": we have the whole text
- "partial": the text was too long and was cut
- "unavailable": paywall, video, blocked, empty... The model never sees these.
"""

from __future__ import annotations

import io
import re
import time
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from urllib.parse import parse_qs, urljoin, urlparse

import httpx
import trafilatura
from pypdf import PdfReader

from . import config
from .hn import Story, html_to_text

VIDEO_HOSTS = ("youtube.com", "youtu.be", "vimeo.com", "twitch.tv", "tiktok.com")
X_HOSTS = ("x.com", "twitter.com")
# Sites that block automated readers or need a login. Saves a pointless request.
BLOCKED_HOSTS = ("facebook.com", "instagram.com", "linkedin.com")


@dataclass
class Article:
    status: str               # "full" | "partial" | "unavailable"
    text: str = ""
    kind: str = "web"         # "web" | "pdf" | "readme" | "post" | "video" | "none"
    reason: str = ""          # why it's unavailable, shown to the reader
    image: str | None = None  # preview picture (the page's og:image), https only
    embed_url: str | None = None  # address that may be shown in a frame on our page
    retryable: bool = False   # unavailable, but another route (feed, archive, Claude) might work
    via: str | None = None    # how we got the text when the site refused: "x", "feed" or "archive"
    via_url: str | None = None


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


def youtube_id(url: str) -> str | None:
    parsed = urlparse(url)
    host = _host(url)
    if host == "youtu.be":
        return parsed.path.strip("/") or None
    if _matches(host, ("youtube.com",)):
        if parsed.path == "/watch":
            return (parse_qs(parsed.query).get("v") or [None])[0]
        for prefix in ("/shorts/", "/embed/", "/live/"):
            if parsed.path.startswith(prefix):
                return parsed.path[len(prefix):].split("/")[0] or None
    return None


def allows_framing(headers: httpx.Headers) -> bool:
    """True if the site lets other pages show it in a frame (no X-Frame-Options, no restrictive CSP)."""
    if headers.get("x-frame-options"):
        return False
    for policy in headers.get_list("content-security-policy"):
        for directive in policy.split(";"):
            parts = directive.split()
            if parts and parts[0].lower() == "frame-ancestors":
                return "*" in parts[1:]
    return True


def page_image(html: str, url: str) -> str | None:
    metadata = trafilatura.extract_metadata(html, default_url=url)
    image = metadata.image if metadata else None
    if not image:
        return None
    image = urljoin(url, image)
    return image if image.startswith("https://") else None


def fetch_article(client: httpx.Client, story: Story) -> Article:
    """Read the story's link. When the site refuses, try its RSS feed, then the Internet Archive."""
    if not story.url:
        if story.text:
            return _finish(story.text, "post") if len(story.text) >= 200 else Article("full", story.text, "post")
        return Article("unavailable", kind="none", reason="No link and no text")

    host = _host(story.url)
    video = youtube_id(story.url)
    if video:
        return Article("unavailable", kind="video", reason="Video",
                       image=f"https://i.ytimg.com/vi/{video}/hqdefault.jpg",
                       embed_url=f"https://www.youtube-nocookie.com/embed/{video}")
    if _matches(host, VIDEO_HOSTS):
        return Article("unavailable", kind="video", reason="Video")
    if _matches(host, X_HOSTS):
        return _from_x(client, story.url)
    if _matches(host, BLOCKED_HOSTS):
        return Article("unavailable", kind="web", reason="Site blocks automated readers", retryable=True)

    article = _direct(client, story.url, story.title)
    if article.status != "unavailable" or not article.retryable:
        return article
    for route in (_from_feed, _from_archive):
        try:
            other = route(client, story.url)
        except (httpx.HTTPError, ET.ParseError, ValueError, KeyError):
            other = None
        if other:
            return other
    return article


def _get(client: httpx.Client, url: str) -> httpx.Response:
    """GET, with one short wait and retry when the site says it is busy (429, 503)."""
    response = client.get(url)
    if response.status_code in (429, 503):
        try:
            wait = min(float(response.headers.get("retry-after", "")), config.BUSY_WAIT_MAX)
        except ValueError:
            wait = config.BUSY_WAIT_MAX
        time.sleep(max(wait, 1.0))
        response = client.get(url)
    return response


def _direct(client: httpx.Client, url: str, title: str = "") -> Article:
    readme = github_readme_url(url)
    try:
        if readme:
            response = client.get(readme)
            if response.status_code == 200:
                article = _finish(response.text, "readme")
                owner_repo = urlparse(readme).path.split("/")[1:3]
                article.image = "https://opengraph.githubassets.com/1/" + "/".join(owner_repo)
                return article
        response = _get(client, url)
    except httpx.HTTPError as error:
        return Article("unavailable", reason=f"Could not load the page ({type(error).__name__})", retryable=True)

    if response.status_code in (401, 402, 403):
        return Article("unavailable", reason="Paywall or access blocked", retryable=True)
    if response.status_code >= 400:
        return Article("unavailable", reason=f"Page returned error {response.status_code}",
                       retryable=response.status_code != 404)

    content_type = response.headers.get("content-type", "").lower()
    if "pdf" in content_type or url.lower().endswith(".pdf"):
        return _from_pdf(response.content)
    if "html" not in content_type and "text" not in content_type:
        return Article("unavailable", reason=f"Unsupported content ({content_type or 'unknown'})")

    text = _page_text(response.text, url)
    if _looks_like_wall(text):
        return Article("unavailable", reason="Paywall or sign-in page", retryable=True)
    article = _finish(text, "web")
    article.retryable = article.status == "unavailable"  # too little text: often a page built by JavaScript
    article.image = page_image(response.text, str(response.url))
    # A live preview is only offered for "Show HN" projects: that's where trying the thing beats reading about it.
    if title.startswith("Show HN") and allows_framing(response.headers) \
            and str(response.url).startswith("https://"):
        article.embed_url = str(response.url)
    return article


def _page_text(html: str, url: str) -> str:
    return trafilatura.extract(html, url=url, include_comments=False,
                               include_tables=True, favor_precision=True) or ""


# --- Other routes, for sites that refuse automated readers -------------------

def _from_x(client: httpx.Client, url: str) -> Article:
    """A post on X, through X's public embed service, plus the page it links to if any."""
    blocked = Article("unavailable", reason="Site blocks automated readers", retryable=True)
    try:
        response = client.get("https://publish.twitter.com/oembed",
                              params={"url": url, "omit_script": "true", "dnt": "true"})
        if response.status_code != 200:
            return blocked
        data = response.json()
    except (httpx.HTTPError, ValueError):
        return blocked
    html = data.get("html", "")
    text = html_to_text(html).strip()
    if len(text) < 20:
        return blocked
    post = f"Post on X by {data.get('author_name') or 'unknown'}:\n{text}"
    for short_link in re.findall(r'href="(https://t\.co/[^"]+)"', html)[:2]:
        try:
            final = str(client.head(short_link).url)
        except httpx.HTTPError:
            continue
        if _matches(_host(final), X_HOSTS):
            continue  # a picture or another post
        linked = _direct(client, final)
        if linked.status != "unavailable":
            combined = _finish(f"{post}\n\nPage linked from the post ({final}):\n{linked.text}", "post")
            combined.image, combined.via, combined.via_url = linked.image, "x", url
            return combined
    article = Article("full", post, "post") if len(post) < config.ARTICLE_MAX_CHARS else _finish(post, "post")
    article.via, article.via_url = "x", url
    return article


def _normal(url: str) -> str:
    parsed = urlparse(url)
    return (parsed.hostname or "").removeprefix("www.") + parsed.path.rstrip("/")


def _from_feed(client: httpx.Client, url: str) -> Article | None:
    """Many blogs (Medium, WordPress, Substack) publish full articles in their RSS feed at /feed."""
    parsed = urlparse(url)
    if parsed.path in ("", "/"):
        return None
    feed_url = f"{parsed.scheme}://{parsed.netloc}/feed"
    response = client.get(feed_url)
    if response.status_code != 200 or len(response.content) > config.FEED_MAX_BYTES \
            or "<rss" not in response.text[:2000]:
        return None
    target = _normal(url)
    for item in ET.fromstring(response.content).iter("item"):
        if _normal(item.findtext("link") or "") != target:
            continue
        html = item.findtext("{http://purl.org/rss/1.0/modules/content/}encoded") \
            or item.findtext("description") or ""
        text = _page_text(f"<html><body><article>{html}</article></body></html>", url) or html_to_text(html)
        article = _finish(text, "web")
        if article.status == "unavailable":
            return None
        article.via, article.via_url = "feed", feed_url
        return article
    return None


def _from_archive(client: httpx.Client, url: str) -> Article | None:
    """The Internet Archive's latest saved copy of the page, if it has one."""
    response = client.get("https://archive.org/wayback/available", params={"url": url})
    if response.status_code != 200:
        return None
    snapshot = (response.json().get("archived_snapshots") or {}).get("closest") or {}
    if not snapshot.get("available") or str(snapshot.get("status")) != "200":
        return None
    stamp = snapshot["timestamp"]
    page = client.get(f"https://web.archive.org/web/{stamp}id_/{url}")  # id_ = the page as saved, no toolbar
    if page.status_code != 200 or "html" not in page.headers.get("content-type", "").lower():
        return None
    text = _page_text(page.text, url)
    if _looks_like_wall(text):
        return None
    article = _finish(text, "web")
    if article.status == "unavailable":
        return None
    article.image = page_image(page.text, url)
    article.via, article.via_url = "archive", f"https://web.archive.org/web/{stamp}/{url}"
    return article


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
