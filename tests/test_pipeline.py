"""End-to-end: fake HN + fake article sites + fake Claude -> state + HTML page."""

import copy

from newshacker import __main__ as app
from newshacker import config, render
from newshacker.budget import Budget
from newshacker.summarize import Summarizer
from conftest import GOOD_ARTICLE, GOOD_DISCUSSION, FakeClaude


def fresh_state():
    return {"stories": {}, "spend_usd": {}, "front_page": []}


def test_full_run(http):
    claude = FakeClaude([GOOD_ARTICLE, GOOD_DISCUSSION])
    data = fresh_state()
    over = app.run(http, Summarizer(claude, Budget(data["spend_usd"])), data)
    assert not over

    rust = data["stories"]["1"]
    assert rust["summary"]["headline"] == "Rust 2.0 compiler is out"
    assert rust["summary"]["unchecked"] is False
    # The made-up Wikipedia title was dropped, the real one kept.
    assert [l["title"] for l in rust["summary"]["links"]] == ["Rust (programming language)"]
    # Only links that appear in the comments survive.
    assert [l["url"] for l in rust["discussion"]["links"]] == ["https://bench.example.org/r"]
    assert rust["discussion"]["comment_count"] == 45

    assert "paywall" in data["stories"]["2"]["no_summary_reason"]
    assert "video" in data["stories"]["3"]["no_summary_reason"]

    # Article went to Opus with a refusal fallback, discussion to Haiku.
    assert claude.requests[0]["model"] == config.ARTICLE_MODEL and claude.requests[0]["fallbacks"] == "default"
    assert claude.requests[1]["model"] == "claude-haiku-5-5" and "fallbacks" not in claude.requests[1]
    assert data["spend_usd"]  # spend was recorded

    html = render.render(data, now=1_700_003_600)
    assert 'href="https://en.wikipedia.org/wiki/Rust_(programming_language)"' in html
    assert "Most commenters who tried the beta" in html
    assert "Article not accessible" in html


def test_second_run_makes_no_new_calls(http):
    data = fresh_state()
    app.run(http, Summarizer(FakeClaude([GOOD_ARTICLE, GOOD_DISCUSSION]), Budget(data["spend_usd"])), data)
    again = FakeClaude([])
    app.run(http, Summarizer(again, Budget(data["spend_usd"])), data)
    assert again.requests == []


def test_lint_failure_triggers_one_rewrite(http):
    sloppy = copy.deepcopy(GOOD_ARTICLE)
    sloppy["paragraphs"][0] += " This groundbreaking release is a testament to the team—truly!"
    claude = FakeClaude([sloppy, GOOD_ARTICLE, GOOD_DISCUSSION])
    data = fresh_state()
    app.run(http, Summarizer(claude, Budget(data["spend_usd"])), data)
    assert len(claude.requests) == 3
    retry_prompt = claude.requests[1]["messages"][0]["content"]
    assert "groundbreaking" in retry_prompt and "Em dash" in retry_prompt
    # The rewrite sends the draft and the problems, not the whole article again.
    assert "<article>" not in retry_prompt and "Paragraph 7" not in retry_prompt
    assert data["stories"]["1"]["summary"]["unchecked"] is False


def test_refusal_leaves_story_without_summary(http):
    data = fresh_state()
    app.run(http, Summarizer(FakeClaude(["REFUSE", GOOD_DISCUSSION]), Budget(data["spend_usd"])), data)
    assert "declined" in data["stories"]["1"]["no_summary_reason"]
    assert "discussion" in data["stories"]["1"]


def test_budget_stops_calls(http):
    data = fresh_state()
    claude = FakeClaude([])
    over = app.run(http, Summarizer(claude, Budget(data["spend_usd"], cap_eur=0.0)), data)
    assert over and claude.requests == []
    assert "budget" in render.render(data, over_budget=True)


def test_discussion_refresh_rule():
    assert not app.needs_discussion({}, 20)
    assert app.needs_discussion({}, 21)
    done = {"discussion": {"comment_count": 30, "passes": 1}}
    assert not app.needs_discussion(done, 80)
    assert app.needs_discussion(done, 90)
    assert not app.needs_discussion({"discussion": {"comment_count": 30, "passes": 2}}, 500)


def test_images_and_backfill(http):
    data = fresh_state()
    app.run(http, Summarizer(FakeClaude([GOOD_ARTICLE, GOOD_DISCUSSION]), Budget(data["spend_usd"])), data)
    assert data["stories"]["1"]["image"] == "https://blog.example.com/img/rust2.png"
    # A story summarized before images existed gets its picture on the next run, at no API cost.
    del data["stories"]["1"]["image"], data["stories"]["1"]["media_checked"]
    again = FakeClaude([])
    app.run(http, Summarizer(again, Budget(data["spend_usd"])), data)
    assert again.requests == [] and data["stories"]["1"]["image"].endswith("rust2.png")
    assert 'class="thumb" src="https://blog.example.com/img/rust2.png"' in render.render(data)


def test_best_rank_tracked(http):
    data = fresh_state()
    app.run(http, Summarizer(FakeClaude([GOOD_ARTICLE, GOOD_DISCUSSION]), Budget(data["spend_usd"])), data)
    assert [data["stories"][k]["best_rank"] for k in ("1", "2", "3")] == [1, 2, 3]
