"""Topic tags: one cheap call per run, and the filter chips on the page."""

from newshacker import __main__ as app
from newshacker import config, render
from newshacker.budget import Budget
from newshacker.summarize import Summarizer

from conftest import FakeClaude


def front(*stories):
    return {"stories": {str(s["id"]): s for s in stories}, "front_page": [s["id"] for s in stories],
            "spend_usd": {}}


def story(id, title, **extra):
    return {"id": id, "title": title, "url": f"https://example.com/{id}",
            "hn_url": f"https://news.ycombinator.com/item?id={id}", "score": 10, "comments": 2,
            "time": 1_796_800_000, **extra}


def test_one_call_tags_untagged_front_page_stories():
    data = front(story(1, "New LLM beats benchmarks"), story(2, "Rust 2.0 released"),
                 story(3, "Already tagged", topics=["science"]))
    claude = FakeClaude([{"stories": [{"id": 1, "topics": ["ai", "ai", "science"]},
                                      {"id": 2, "topics": ["programming"]},
                                      {"id": 99, "topics": ["policy"]}]}])
    assert app.run_topics(Summarizer(claude, Budget(data["spend_usd"])), data) is False
    assert len(claude.requests) == 1 and claude.requests[0]["model"] == config.TOPIC_MODEL
    sent = claude.requests[0]["messages"][0]["content"]
    assert "id 1: New LLM beats benchmarks (example.com)" in sent and "Already tagged" not in sent
    assert data["stories"]["1"]["topics"] == ["ai", "science"]  # duplicates dropped
    assert data["stories"]["2"]["topics"] == ["programming"]
    assert data["stories"]["3"]["topics"] == ["science"]

    again = FakeClaude([])
    app.run_topics(Summarizer(again, Budget(data["spend_usd"])), data)
    assert again.requests == []  # nothing left to tag


def test_refused_call_leaves_stories_untagged():
    data = front(story(1, "Something"))
    assert app.run_topics(Summarizer(FakeClaude(["REFUSE"]), Budget({})), data) is False
    assert "topics" not in data["stories"]["1"]


def test_chips_and_card_topics_on_the_page():
    data = front(story(1, "A", topics=["ai", "security"]), story(2, "B", topics=["ai"]), story(3, "C"))
    page = render.render(data, now=1_796_800_000)
    assert 'data-topic="ai" aria-pressed="false">AI <span class="n">2</span>' in page
    assert 'data-topic="security"' in page and 'data-topic="science"' not in page
    assert 'data-topics="ai security"' in page and 'data-topics=""' in page
    french = render.render(data, now=1_796_800_000, lang="fr")
    assert ">IA <span" in french and ">Sécurité <span" in french and ">Tout</button>" in french


def test_no_chips_without_topics():
    page = render.render(front(story(1, "A")), now=1_796_800_000)
    assert 'class="chips"' not in page
