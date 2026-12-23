"""Topic tags: one cheap call per run, shown on each story card."""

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


def test_topics_show_on_cards_without_a_filter_row():
    data = front(story(1, "A", topics=["ai", "security"]), story(2, "B", topics=["ai"]), story(3, "C"))
    page = render.render(data, now=1_796_800_000)
    assert '<span class="topic">AI</span>' in page and '<span class="topic">Security</span>' in page
    assert 'class="chips"' not in page and "data-topic" not in page
    french = render.render(data, now=1_796_800_000, lang="fr")
    assert '<span class="topic">IA</span>' in french and '<span class="topic">Sécurité</span>' in french
