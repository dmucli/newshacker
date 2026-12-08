from newshacker import hn


def test_html_to_text_keeps_paragraphs_and_full_links():
    html = 'First line.<p>See <a href="https://example.com/a/very/long/path">https://example.com/a/very/...</a> &amp; more'
    assert hn.html_to_text(html) == "First line.\n\nSee https://example.com/a/very/long/path & more"


def test_select_comments_follows_ranking_and_skips_deleted(http):
    tree = hn.fetch_comment_tree(http, 1)
    text, count = hn.select_comments(tree, ranked_top_ids=[102, 101])
    assert count == 3
    assert text.index("Benchmarks") < text.index("I tried the beta")
    assert "[1.1]" in text and "Those numbers look off" in text


def test_select_comments_respects_budget(http):
    tree = hn.fetch_comment_tree(http, 1)
    text, count = hn.select_comments(tree, ranked_top_ids=[102, 101], max_chars=60)
    assert count == 1 and len(text) <= 60


def test_fetch_story(http):
    story = hn.fetch_story(http, 1)
    assert story.title == "Rust 2.0 released" and story.comments == 45 and story.kids == [102, 101]
