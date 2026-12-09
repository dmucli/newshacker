"""Site files: icons and fonts, the installable-app manifest, the RSS feed, shortcuts and language offer."""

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


def test_manifest_per_language(tmp_path, monkeypatch):
    site = build(tmp_path, monkeypatch)
    en = json.loads((site / "manifest.webmanifest").read_text())
    fr = json.loads((site / "fr" / "manifest.webmanifest").read_text())
    assert en["lang"] == "en" and en["start_url"] == "./index.html" and en["display"] == "standalone"
    assert {"192x192", "512x512"} <= {i["sizes"] for i in en["icons"]}
    assert fr["lang"] == "fr" and fr["scope"] == "../" and fr["icons"][0]["src"] == "../icon-192.png"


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


def test_feed_without_site_address_has_no_self_link(tmp_path, monkeypatch):
    site = build(tmp_path, monkeypatch, site_url="")
    text = (site / "fr" / "feed.xml").read_text()
    ET.fromstring(text)
    assert "atom:link" not in text


def test_head_links_and_paths(tmp_path, monkeypatch):
    site = build(tmp_path, monkeypatch)
    en = (site / "index.html").read_text()
    assert 'href="icon.svg"' in en and 'href="manifest.webmanifest"' in en and 'href="feed.xml"' in en
    assert 'url("fonts/source-serif-4-latin-opsz-normal.woff2")' in en
    day = (site / "fr" / "wikipedia" / "index.html").read_text()
    assert 'href="../../icon.svg"' in day and 'href="../manifest.webmanifest"' in day
    assert 'data-static="../../"' in day and 'href="../feed.xml"' in day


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
    wiki = (site / "wikipedia" / "index.html").read_text()
    assert "Nobody reviews them" not in front and "Personne ne les relit" not in (site / "fr" / "index.html").read_text()
    assert '<a href="about.html">How this works</a>' in front
    assert "and why people looked them up" not in wiki and "Monday 7 December 2026" in wiki
    assert "Front page" not in front.split("<main>")[1].split("</nav>")[0]   # no separate front page tab
    assert not (site / "hn").exists()
