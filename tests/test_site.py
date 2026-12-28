"""Site files: icons and fonts, the installable-app manifest, the RSS feed, shortcuts and language offer."""

import pytest

import json
import xml.etree.ElementTree as ET

from newshacker import config, render

NOW = 1_796_800_000


def state():
    story = {"id": 7, "title": "Rust 2.0", "url": "https://example.com/rust", "score": 50, "comments": 12,
             "hn_url": "https://news.ycombinator.com/item?id=7", "time": NOW - 3600, "topics": ["programming"],
             "summary": {"headline": "Rust 2.0 is out & faster", "paragraphs": ["Rust is a language.", "More."],
                         "links": [{"text": "Rust", "title": "Rust (programming language)",
                                    "url": "https://en.wikipedia.org/wiki/Rust_(programming_language)"}]}}
    bare = {"id": 8, "title": "No summary", "url": "https://example.com/x", "score": 3, "comments": 0,
            "hn_url": "https://news.ycombinator.com/item?id=8", "time": NOW}
    return {"stories": {"7": story, "8": bare}, "front_page": [7, 8], "spend_usd": {}}


def build(tmp_path, monkeypatch, site_url="https://someone.github.io/newshacker/"):
    monkeypatch.setattr(config, "SITE_URL", site_url)
    render.write_site(state(), now=NOW, site_dir=tmp_path / "site", archive_dir=tmp_path / "archive")
    return tmp_path / "site"


def test_static_files_are_copied(tmp_path, monkeypatch):
    site = build(tmp_path, monkeypatch)
    for name in ("icon.svg", "favicon-32.png", "apple-touch-icon.png", "icon-192.png", "icon-512.png",
                 "icon-maskable-512.png", "sw.js", "fonts/source-serif-4-latin-opsz-normal.woff2", "fonts/OFL.txt"):
        assert (site / name).exists(), name


@pytest.mark.usefixtures("both_editions")
def test_manifest_per_language(tmp_path, monkeypatch):
    site = build(tmp_path, monkeypatch)
    en = json.loads((site / "manifest.webmanifest").read_text())
    fr = json.loads((site / "fr" / "manifest.webmanifest").read_text())
    assert en["lang"] == "en" and en["start_url"] == "./index.html" and en["display"] == "standalone"
    assert {"192x192", "512x512"} <= {i["sizes"] for i in en["icons"]}
    assert fr["lang"] == "fr" and fr["scope"] == "../" and fr["icons"][0]["src"] == "../icon-192.png"


@pytest.mark.usefixtures("both_editions")
def test_rss_feed(tmp_path, monkeypatch):
    site = build(tmp_path, monkeypatch)
    channel = ET.parse(site / "feed.xml").getroot().find("channel")
    items = channel.findall("item")
    assert len(items) == 1  # the story without a summary is left out
    item = items[0]
    assert item.findtext("title") == "Rust 2.0 is out & faster"
    assert item.findtext("link") == "https://example.com/rust"
    assert item.findtext("category") == "Programming"
    assert '<a href="https://en.wikipedia.org/wiki/Rust_(programming_language)"' in item.findtext("description")
    assert "12 comments" in item.findtext("description")
    assert channel.findtext("link") == "https://someone.github.io/newshacker/"
    fr = ET.parse(site / "fr" / "feed.xml").getroot().find("channel")
    assert fr.findtext("language") == "fr" and fr.findtext("link") == "https://someone.github.io/newshacker/fr/"


@pytest.mark.usefixtures("both_editions")
def test_feed_without_site_address_has_no_self_link(tmp_path, monkeypatch):
    site = build(tmp_path, monkeypatch, site_url="")
    text = (site / "fr" / "feed.xml").read_text()
    ET.fromstring(text)
    assert "atom:link" not in text


@pytest.mark.usefixtures("both_editions")
def test_head_links_and_paths(tmp_path, monkeypatch):
    site = build(tmp_path, monkeypatch)
    en = (site / "index.html").read_text()
    assert 'href="icon.svg"' in en and 'href="manifest.webmanifest"' in en and 'href="feed.xml"' in en
    assert 'url("fonts/source-serif-4-latin-opsz-normal.woff2")' in en
    saved = (site / "fr" / "saved.html").read_text()
    assert 'href="../icon.svg"' in saved and 'href="manifest.webmanifest"' in saved
    assert 'data-static="../"' in saved and 'href="feed.xml"' in saved


@pytest.mark.usefixtures("both_editions")
def test_shortcuts_and_language_offer(tmp_path, monkeypatch):
    site = build(tmp_path, monkeypatch)
    en, fr = (site / "index.html").read_text(), (site / "fr" / "index.html").read_text()
    assert '<dialog class="keys"' in en and "<kbd>j / k</kbd>" in en and "Raccourcis clavier" in fr
    assert 'class="lang-offer" hidden lang="fr"' in en and 'class="lang-offer"' not in fr


def test_site_url_from_github(monkeypatch):
    monkeypatch.delenv("NEWSHACKER_SITE_URL", raising=False)
    monkeypatch.setenv("GITHUB_REPOSITORY", "DMucli/newshacker")
    assert config._site_url() == "https://dmucli.github.io/newshacker/"
    monkeypatch.setenv("NEWSHACKER_SITE_URL", "https://news.example.org")
    assert config._site_url() == "https://news.example.org/"


def test_no_description_lines_and_short_footer(tmp_path):
    site = tmp_path / "site"
    data = {"stories": {}, "front_page": [], "wikipedia": {"2026-12-07": {"day": "2026-12-07", "articles": []}}}
    render.write_site(data, now=1_796_800_000, site_dir=site, archive_dir=tmp_path / "archive")
    front = (site / "index.html").read_text()
    assert "Nobody reviews them" not in front and "Personne ne les relit" not in (site / "fr" / "index.html").read_text()
    assert '<a href="about.html">How this works</a>' in front
    assert 'class="tabs"' not in front   # one feed, no tabs
    assert not (site / "hn").exists()


def test_english_only_site(tmp_path, monkeypatch):
    """With the French edition off: no FR button, no French offer, and /fr/ forwards to the feed."""
    site = build(tmp_path, monkeypatch)
    en = (site / "index.html").read_text()
    assert "lang-switch" not in en.split("<script>")[0] and 'class="lang-offer"' not in en
    assert 'hreflang="fr"' not in en and "<kbd>l</kbd>" not in en and "<kbd>j / k</kbd>" in en
    assert 'url=../index.html' in (site / "fr" / "index.html").read_text()
    assert not (site / "fr" / "archive").exists()


def test_story_card_puts_the_hacker_news_title_first_without_points(tmp_path, monkeypatch):
    page = (build(tmp_path, monkeypatch) / "index.html").read_text()
    card = page[page.index('id="s7"'):page.index('id="s8"')]
    assert card.index('class="hn-title"') < card.index("Rust 2.0 is out &amp; faster")
    assert ">Rust 2.0</a></p>" in card and "points" not in card and "Original title" not in card
    bare = page[page.index('id="s8"'):]
    assert 'class="hn-title"' not in bare[:bare.index("</article>")]   # no rewrite: one title only


def test_saved_page_and_save_script(tmp_path, monkeypatch):
    site = build(tmp_path, monkeypatch)
    saved = (site / "saved.html").read_text()
    assert 'class="saved-list"' in saved and 'class="sync-connect"' in saved and "Read and write" in saved
    front = (site / "index.html").read_text()
    assert 'href="saved.html">Saved<span class="saved-count">' in front
    assert '"newshacker-saved"' in front and "<kbd>s</kbd>" in front
