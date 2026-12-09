"""The front page (site/index.html): the top of each tab, linking to the full one."""

from newshacker import __main__ as app
from newshacker import render

import test_today as T


def story(id, title, rank_text):
    return {"id": id, "title": title, "url": f"https://example.com/{id}",
            "hn_url": f"https://news.ycombinator.com/item?id={id}", "score": 10, "comments": 4, "time": T.NOW - 3600,
            "summary": {"headline": f"Headline {id}", "paragraphs": [f"First paragraph {rank_text}.", "Second."],
                        "links": [], "article_type": "news"}}


def wiki_article(key, views, **extra):
    return {"key": key, "title": key.replace("_", " "), "views": views, "url": f"https://en.wikipedia.org/wiki/{key}",
            "extract": "", "description": "", **extra}


def full_state(tmp_path):
    stories = [story(i, f"Story {i}", f"of story {i}") for i in range(1, 9)]
    data = {"spend_usd": {}, "stories": {str(s["id"]): s for s in stories}, "front_page": [s["id"] for s in stories],
            "wikipedia": {"2026-12-08": {"day": "2026-12-08", "articles": [
                wiki_article("Film_X", 900_000, description="2026 Indian Hindi-language film"),
                wiki_article("Comet_X", 500_000, summary={"headline": "Comet passed close to Earth", "why": "",
                                                          "about": "", "confidence": "clear", "links": []}),
                wiki_article("Ada_Lovelace", 400_000), wiki_article("Chess", 300_000), wiki_article("Rain", 200_000),
            ]}}}
    app.run_today(T.internet(), app.DryRunSummarizer(), data, now=T.NOW, site_dir=tmp_path / "site")
    return data


def test_front_page_mixes_every_tab(tmp_path):
    data = full_state(tmp_path)
    site = tmp_path / "site"
    render.write_site(data, now=T.NOW, site_dir=site, archive_dir=tmp_path / "archive")
    page = (site / "index.html").read_text()

    # Hacker News: the top five, linking to the full summary on the Hacker News tab.
    assert 'href="hn/index.html#s1"' in page and 'href="hn/index.html#s5"' in page and "#s6" not in page
    assert "First paragraph of story 1." in page and "All 8 stories" in page
    assert (site / "hn" / "index.html").exists() and "Story 8" in (site / "hn" / "index.html").read_text()

    # Today: the artwork first and big, from this site's own copy, then the other pictures and the rest.
    assert page.index('class="tile art"') < page.index('class="tile space"') < page.index('class="tile nature"')
    assert f'src="today/media/{T.DAY}-art.jpg"' in page
    assert 'href="today/index.html#word"' in page and "The distinctive scent of rain" in page
    assert 'href="today/index.html#chess"' in page and "White to move" in page

    # Wikipedia: the top three explained articles, without the folded ones.
    assert "Film X" not in page
    assert 'href="wikipedia/index.html#w1">Comet X' in page and "Comet passed close to Earth." in page
    assert "Chess</a>" in page and "Rain</a>" not in page

    # Tabs: the front page is current, and Hacker News has its own tab.
    assert 'href="index.html" class="current" aria-current="page">Front page' in page
    assert 'href="hn/index.html">Hacker News' in page

    fr = (site / "fr" / "index.html").read_text()
    assert "À la une" in fr and "Le mot anglais du jour" in fr
    assert "Les plus lus sur Wikipédia" not in fr   # French Wikipedia has its own list, empty in this test
    assert f'src="../today/media/{T.DAY}-art.jpg"' in fr


def test_front_page_with_nothing_yet(tmp_path):
    site = tmp_path / "site"
    render.write_site({"stories": {}, "front_page": []}, now=T.NOW, site_dir=site, archive_dir=tmp_path / "archive")
    page = (site / "index.html").read_text()
    assert "Nothing here yet" in page and 'class="block"' not in page
