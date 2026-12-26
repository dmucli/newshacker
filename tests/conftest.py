"""Shared fakes: a pretend internet (httpx.MockTransport) and a pretend Claude."""

from __future__ import annotations

import json
from types import SimpleNamespace

import httpx
import pytest

ARTICLE_HTML = """<html><head><title>Rust 2.0 released</title>
<meta property="og:image" content="/img/rust2.png"></head><body>
<nav>Home | About</nav>
<article><h1>Rust 2.0 released</h1>
""" + "".join(
    f"<p>Paragraph {i}. The Rust project released version 2.0 of its compiler on Tuesday, "
    "the team said in a blog post that lists the changes in detail for developers.</p>"
    for i in range(8)
) + "</article><footer>Copyright</footer></body></html>"


def hn_routes():
    """URL -> (status, content-type, body)."""
    stories = {
        1: {"id": 1, "type": "story", "title": "Rust 2.0 released", "url": "https://blog.example.com/rust",
            "by": "alice", "score": 500, "descendants": 45, "time": 1_700_000_000, "kids": [102, 101]},
        2: {"id": 2, "type": "story", "title": "Paywalled thing", "url": "https://paywall.example.com/a",
            "by": "bob", "score": 100, "descendants": 5, "time": 1_700_000_000},
        3: {"id": 3, "type": "story", "title": "A video", "url": "https://www.youtube.com/watch?v=x",
            "by": "carol", "score": 50, "descendants": 0, "time": 1_700_000_000},
    }
    routes = {
        "https://hacker-news.firebaseio.com/v0/topstories.json": (200, "application/json", json.dumps([1, 2, 3])),
        "https://blog.example.com/rust": (200, "text/html; charset=utf-8", ARTICLE_HTML),
        "https://paywall.example.com/a": (403, "text/html", "Forbidden"),
        "https://hn.algolia.com/api/v1/items/1": (200, "application/json", json.dumps({
            "id": 1, "children": [
                {"id": 101, "author": "x", "text": "<p>I tried the beta and builds were faster.", "children": []},
                {"id": 102, "author": "y", "text": "Benchmarks here: <a href=\"https://bench.example.org/r\">https://bench.example.org/r</a>",
                 "children": [{"id": 103, "author": "z", "text": "Those numbers look off to me.", "children": []}]},
                {"id": 104, "author": None, "text": None, "children": []},
            ]})),
    }
    for sid, item in stories.items():
        routes[f"https://hacker-news.firebaseio.com/v0/item/{sid}.json"] = (200, "application/json", json.dumps(item))
    return routes


def wikipedia_response(request: httpx.Request) -> httpx.Response:
    titles = request.url.params["titles"].split("|")
    if request.url.params.get("prop") == "langlinks":
        french = {"Rust (programming language)": "Rust (langage)"}
        return httpx.Response(200, json={"query": {"pages": [
            {"title": t, "langlinks": [{"lang": "fr", "title": french[t]}] if t in french else []}
            for t in titles]}})
    pages = []
    for title in titles:
        if title == "Nonexistent page":
            pages.append({"title": title, "missing": True})
        else:
            pages.append({"title": title, "pageid": 1})
    return httpx.Response(200, json={"query": {"pages": pages}})


@pytest.fixture
def http():
    routes = hn_routes()
    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url).split("?")[0]
        seen.append(url)
        if url in ("https://en.wikipedia.org/w/api.php", "https://fr.wikipedia.org/w/api.php"):
            return wikipedia_response(request)
        if url not in routes:
            return httpx.Response(404, text="not found")
        status, ctype, body, *extra = routes[url]
        headers = {"content-type": ctype, **(extra[0] if extra else {})}
        return httpx.Response(status, headers=headers, text=body, request=request)

    client = httpx.Client(transport=httpx.MockTransport(handler))
    client.seen = seen
    return client


GOOD_ARTICLE = {
    "headline": "Rust 2.0 compiler is out",
    "paragraphs": [
        "The Rust project released version 2.0 of its compiler on Tuesday, the team said in a blog post. "
        "Rust is a programming language designed to prevent memory bugs.",
        "The release changes how programs are built and checked. The team says builds are faster "
        "and error messages are shorter. Developers can upgrade with one command, according to the post. "
        "Older code keeps working without changes, the team says, because the language keeps a promise "
        "of backward compatibility. Libraries written for earlier versions will also still work. "
        "The blog post lists each change with an example.",
    ],
    "article_type": "release",
    "insufficient_source": False,
    "terms": [{"text": "Rust", "wikipedia_title": "Rust (programming language)"},
              {"text": "compiler", "wikipedia_title": "Nonexistent page"}],
}

GOOD_DISCUSSION = {
    "main_view": "Most commenters who tried the beta say builds were faster.",
    "disagreement": "One commenter doubts the published benchmark numbers.",
    "additions": ["A commenter shared benchmark results from their own tests."],
    "links": [{"url": "https://bench.example.org/r", "label": "Benchmark results"},
              {"url": "https://made-up.example.com", "label": "Not in the comments"}],
}


class FakeClaude:
    """Returns queued JSON answers and records each request."""

    def __init__(self, answers: list):
        self.answers = list(answers)
        self.requests: list[dict] = []
        self.messages = SimpleNamespace(create=self._create)
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self._create))

    def _create(self, **request):
        self.requests.append(request)
        answer = self.answers.pop(0)
        stop = "end_turn"
        if answer == "REFUSE":
            stop, content = "refusal", []
        else:
            content = [SimpleNamespace(type="text", text=json.dumps(answer))]
        usage = SimpleNamespace(input_tokens=6000, output_tokens=1500,
                                cache_creation_input_tokens=0, cache_read_input_tokens=0, iterations=None)
        return SimpleNamespace(content=content, stop_reason=stop, usage=usage)


@pytest.fixture(autouse=True)
def no_web_fallback(monkeypatch):
    """Tests opt in to the Claude web fallback explicitly (tests/test_routes.py)."""
    from newshacker import config
    monkeypatch.setattr(config, "WEB_FALLBACK_PER_RUN", 0)


@pytest.fixture(autouse=True)
def site_in_tmp(tmp_path, monkeypatch):
    """Nothing a test runs writes into the real site/ folder."""
    from newshacker import config
    monkeypatch.setattr(config, "SITE_DIR", tmp_path / "site")


@pytest.fixture
def both_editions(monkeypatch):
    """The French edition is off on the live site; tests that cover it switch it back on."""
    from newshacker import config
    monkeypatch.setattr(config, "EDITIONS", ("en", "fr"))
