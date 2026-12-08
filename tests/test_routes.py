"""Other ways in when a site refuses our reader: X embeds, RSS feeds, the Internet Archive, Claude."""

import json
from types import SimpleNamespace

import httpx

from newshacker import __main__ as app
from newshacker import config, extract, render
from newshacker.budget import Budget
from newshacker.hn import Story
from newshacker.summarize import Summarizer

from conftest import ARTICLE_HTML, GOOD_ARTICLE

PARAGRAPHS = "".join(f"<p>Paragraph {i}. Netflix measured how ads change what members watch, "
                     "using holdout groups that never saw an ad during the test.</p>" for i in range(8))


def story(url, title="Something"):
    return Story(id=9, title=title, url=url, by="x", score=10, comments=3, time=1_700_000_000, kids=[], text="")


def client(routes):
    def handler(request):
        url = str(request.url).split("?")[0]
        if url not in routes:
            return httpx.Response(404, text="not found")
        answer = routes[url]
        if callable(answer):
            return answer(request)
        status, ctype, body = answer
        return httpx.Response(status, headers={"content-type": ctype}, text=body)
    return httpx.Client(transport=httpx.MockTransport(handler), follow_redirects=True)


def test_x_post_and_the_page_it_links_to():
    embed = {"author_name": "Weixiao Alpöge",
             "html": '<blockquote><p>New preprint: proofs of the ABC and Vojta conjectures. '
                     '<a href="https://t.co/abc">https://t.co/abc</a></p></blockquote>'}
    http = client({
        "https://publish.twitter.com/oembed": (200, "application/json", json.dumps(embed)),
        "https://t.co/abc": lambda r: httpx.Response(301, headers={"location": "https://arxiv.example.org/abs/1"}),
        "https://arxiv.example.org/abs/1": (200, "text/html", ARTICLE_HTML),
    })
    article = extract.fetch_article(http, story("https://x.com/someone/status/1"))
    assert article.status == "full" and article.via == "x"
    assert article.text.startswith("Post on X by Weixiao Alpöge:") and "Paragraph 3." in article.text


def test_x_post_alone_when_embed_works():
    embed = {"author_name": "A", "html": "<blockquote><p>We shipped the new compiler today.</p></blockquote>"}
    http = client({"https://publish.twitter.com/oembed": (200, "application/json", json.dumps(embed))})
    article = extract.fetch_article(http, story("https://twitter.com/a/status/2"))
    assert article.status == "full" and "shipped the new compiler" in article.text


def test_x_refused_can_still_go_to_claude():
    article = extract.fetch_article(client({}), story("https://x.com/a/status/3"))
    assert article.status == "unavailable" and article.retryable


def test_blocked_page_read_from_its_rss_feed():
    url = "https://netflixtechblog.example.com/to-catch-an-uplift-abc123"
    feed = f"""<?xml version="1.0"?><rss xmlns:content="http://purl.org/rss/1.0/modules/content/"><channel>
      <item><link>https://netflixtechblog.example.com/other-post</link></item>
      <item><link>{url}?source=rss----2615bd06b42e---4</link>
            <content:encoded><![CDATA[{PARAGRAPHS}]]></content:encoded></item></channel></rss>"""
    http = client({url: (403, "text/html", "Forbidden"),
                   "https://netflixtechblog.example.com/feed": (200, "text/xml", feed)})
    article = extract.fetch_article(http, story(url))
    assert article.status == "full" and article.via == "feed" and "holdout groups" in article.text


def test_blocked_page_read_from_the_internet_archive(monkeypatch):
    url = "https://news.example.co.uk/anthropic-payment"
    available = {"archived_snapshots": {"closest": {"available": True, "status": "200",
                                                    "timestamp": "20261208101500", "url": "x"}}}
    http = client({url: (429, "text/html", "Too many requests"),
                   "https://archive.org/wayback/available": (200, "application/json", json.dumps(available)),
                   f"https://web.archive.org/web/20261208101500id_/{url}": (200, "text/html", ARTICLE_HTML)})
    monkeypatch.setattr(extract.time, "sleep", lambda s: None)
    article = extract.fetch_article(http, story(url))
    assert article.status == "full" and article.via == "archive"
    assert article.via_url == f"https://web.archive.org/web/20261208101500/{url}"
    assert article.image == "https://news.example.co.uk/img/rust2.png"


def test_busy_site_is_retried_once(monkeypatch):
    monkeypatch.setattr(extract.time, "sleep", lambda s: None)
    calls = []

    def page(request):
        calls.append(1)
        return httpx.Response(429 if len(calls) == 1 else 200, headers={"content-type": "text/html"},
                              text=ARTICLE_HTML)
    article = extract.fetch_article(client({"https://slow.example.com/a": page}), story("https://slow.example.com/a"))
    assert article.status == "full" and len(calls) == 2


def test_missing_page_is_not_retried_elsewhere():
    article = extract.fetch_article(client({}), story("https://gone.example.com/a"))
    assert article.status == "unavailable" and not article.retryable


# --- Claude as the last resort -------------------------------------------------

def response(blocks, stop="tool_use"):
    usage = SimpleNamespace(input_tokens=30_000, output_tokens=1_000, cache_creation_input_tokens=0,
                            cache_read_input_tokens=0, iterations=None,
                            server_tool_use=SimpleNamespace(web_search_requests=1))
    return SimpleNamespace(content=blocks, stop_reason=stop, usage=usage, container=None)


class Researcher:
    def __init__(self, responses):
        self.responses, self.requests = list(responses), []
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self._create))
        self.messages = self.beta.messages

    def _create(self, **request):
        self.requests.append(request)
        return self.responses.pop(0)


def fetch_block(url, ok=True):
    content = SimpleNamespace(type="web_fetch_result", url=url) if ok else \
        SimpleNamespace(type="web_fetch_tool_error", error_code="url_not_accessible")
    return SimpleNamespace(type="web_fetch_tool_result", content=content)


def search_block(*urls):
    return SimpleNamespace(type="web_search_tool_result", content=[SimpleNamespace(url=u) for u in urls])


def publish(based_on, sources):
    return SimpleNamespace(type="tool_use", name="publish",
                           input={**GOOD_ARTICLE, "based_on": based_on, "sources": sources})


def test_claude_writes_from_other_reporting_and_says_so(http, monkeypatch):
    monkeypatch.setattr(config, "WEB_FALLBACK_PER_RUN", 1)
    claude = Researcher([response([fetch_block("https://paywall.example.com/a", ok=False),
                                   search_block("https://reuters.example.com/story"),
                                   publish("other_reporting", [
                                       {"url": "https://reuters.example.com/story", "label": "Reuters"},
                                       {"url": "https://invented.example.com", "label": "Invented"}])])])
    data = {"stories": {}, "front_page": [], "spend_usd": {}}
    entry = data["stories"]["2"] = {}
    item = story("https://paywall.example.com/a", "Paywalled thing")
    app.update_story(http, Summarizer(claude, Budget(data["spend_usd"])), entry, item, False, {"left": 1})
    summary = entry["summary"]
    assert summary["via"] == "coverage"
    assert summary["sources"] == [{"url": "https://reuters.example.com/story", "label": "Reuters"}]
    tools = {t.get("name") for t in claude.requests[0]["tools"]}
    assert tools == {"web_fetch", "web_search", "publish"}
    assert "https://paywall.example.com/a" in claude.requests[0]["messages"][0]["content"]

    entry.update(id=2, title="Paywalled thing", url=item.url, hn_url="https://news.ycombinator.com/item?id=2")
    note = render.story_view(entry, 1_700_000_000)["read_note_html"]
    assert "based on other reporting" in note and 'href="https://reuters.example.com/story"' in note


def test_claimed_original_needs_a_real_fetch(http):
    claude = Researcher([response([search_block("https://blog.example.org/x"),
                                   publish("original", [{"url": "https://blog.example.org/x", "label": "Blog"}])])])
    result = Summarizer(claude, Budget({})).article_from_web(story("https://paywall.example.com/a"))
    assert result["via"] == "coverage"


def test_claude_read_the_page_itself(http):
    claude = Researcher([response([fetch_block("https://paywall.example.com/a"), publish("original", [])])])
    result = Summarizer(claude, Budget({})).article_from_web(story("https://paywall.example.com/a"))
    assert result["via"] == "web" and result["sources"] == []


def test_no_turn_left_does_not_use_up_an_attempt(http):
    entry = {}
    app.update_story(http, Summarizer(Researcher([]), Budget({})), entry,
                     story("https://paywall.example.com/a"), False, {"left": 0})
    assert entry["fetch_attempts"] == 0 and "summary" not in entry


def test_old_failures_get_another_try(http):
    entry = {"fetch_attempts": 2, "article_status": "unavailable", "no_summary_reason": "old"}
    app.update_story(http, Summarizer(Researcher([]), Budget({})), entry,
                     story("https://paywall.example.com/a"), False, None)
    assert entry["reader_version"] == app.READER_VERSION and entry["fetch_attempts"] == 1
