"""French edition: translated Hacker News summaries, French Wikipedia's own list, French pages."""

import copy
from datetime import datetime, timezone

import httpx
import pytest

from newshacker import __main__ as app
from newshacker import i18n, lint, render, wikitop
from newshacker.budget import Budget
from newshacker.summarize import Summarizer

pytestmark = pytest.mark.usefixtures("both_editions")

from conftest import GOOD_ARTICLE, GOOD_DISCUSSION, FakeClaude

FR_ARTICLE = {
    "headline": "Le compilateur Rust 2.0 est disponible",
    "paragraphs": [
        "Le projet Rust a publié mardi la version 2.0 de son compilateur, a indiqué l'équipe dans un billet de blog. "
        "Rust est un langage de programmation conçu pour éviter les erreurs de mémoire.",
        "La nouvelle version change la façon dont les programmes sont construits et vérifiés. Selon l'équipe, "
        "la compilation est plus rapide et les messages d'erreur plus courts. Le code ancien continue de "
        "fonctionner sans modification, car le langage garantit la compatibilité avec les versions précédentes. "
        "Le billet détaille chaque changement avec un exemple.",
    ],
    "terms": [{"en_text": "Rust", "fr_text": "Rust"}],
}
FR_DISCUSSION = {
    "main_view": "La plupart des commentateurs qui ont essayé la bêta disent que la compilation était plus rapide.",
    "disagreement": "Un commentateur doute des chiffres publiés.",
    "additions": ["Un commentateur a partagé ses propres mesures."],
    "link_labels": ["Résultats des mesures"],
}


def summarized(http):
    data = {"stories": {}, "front_page": [], "spend_usd": {}}
    app.run(http, Summarizer(FakeClaude([GOOD_ARTICLE, GOOD_DISCUSSION]), Budget(data["spend_usd"])), data)
    return data


def test_translations_with_french_wikipedia_links(http):
    data = summarized(http)
    claude = FakeClaude([FR_ARTICLE, FR_DISCUSSION])
    assert app.run_french(http, Summarizer(claude, Budget(data["spend_usd"])), data) is False
    fr = data["stories"]["1"]["fr"]
    assert fr["summary"]["headline"] == FR_ARTICLE["headline"] and fr["summary"]["unchecked"] is False
    assert fr["summary"]["links"] == [{"text": "Rust", "title": "Rust (langage)",
                                       "url": "https://fr.wikipedia.org/wiki/Rust_(langage)"}]
    assert fr["discussion"]["links"] == [{"url": "https://bench.example.org/r", "label": "Résultats des mesures"}]
    assert "<source>" in claude.requests[0]["messages"][0]["content"]
    assert "français" in claude.requests[0]["system"][0]["text"]

    again = FakeClaude([])
    app.run_french(http, Summarizer(again, Budget(data["spend_usd"])), data)
    assert again.requests == []  # nothing changed, nothing translated

    data["stories"]["1"]["discussion"]["main_view"] = "A newer view."
    third = FakeClaude([FR_DISCUSSION])
    app.run_french(http, Summarizer(third, Budget(data["spend_usd"])), data)
    assert len(third.requests) == 1  # only the discussion that changed


def test_failed_translation_is_not_paid_for_twice(http):
    data = summarized(http)
    claude = FakeClaude(["REFUSE", "REFUSE"])
    app.run_french(http, Summarizer(claude, Budget({})), data)
    assert "summary_failed" in data["stories"]["1"]["fr"]
    again = FakeClaude([])
    app.run_french(http, Summarizer(again, Budget({})), data)
    assert again.requests == []


def test_french_style_check():
    assert lint.check_article(FR_ARTICLE, min_words=0, lang="fr") == []
    sloppy = copy.deepcopy(FR_ARTICLE)
    sloppy["paragraphs"][0] += " Une avancée véritablement révolutionnaire, il convient de noter."
    problems = " ".join(lint.check_article(sloppy, min_words=0, lang="fr"))
    assert "véritablement" in problems and "révolutionnaire" in problems and "il convient de noter" in problems
    # A sentence starting with an accented capital is still a new sentence.
    assert len(lint.sentences("Le projet avance. État des lieux en mars.")) == 2


def test_french_wikipedia_list(monkeypatch):
    seen = []

    def handler(request):
        url = str(request.url)
        seen.append(url)
        if "/top/fr.wikipedia/" in url:
            items = [{"article": t, "views": v, "rank": i} for i, (t, v) in enumerate(
                [("Wikipédia:Accueil_principal", 900_000), ("Spécial:Recherche", 500_000),
                 ("Décès_en_décembre_2026", 300_000), ("Johnny_Hallyday", 245_000)], 1)]
            return httpx.Response(200, json={"items": [{"articles": items}]})
        if "/per-article/fr.wikipedia/" in url:
            return httpx.Response(200, json={"items": [{"views": 100}]})
        if url.startswith("https://fr.wikipedia.org/api/rest_v1/page/summary/"):
            return httpx.Response(200, json={"type": "standard", "title": "Johnny Hallyday",
                                             "description": "chanteur français",
                                             "extract": "Johnny Hallyday est un chanteur français."})
        return httpx.Response(404)
    picked = wikitop.pick(httpx.Client(transport=httpx.MockTransport(handler)), "2026-12-07", lang="fr")
    assert [a["title"] for a in picked] == ["Johnny Hallyday"]
    assert picked[0]["url"] == "https://fr.wikipedia.org/wiki/Johnny_Hallyday"
    assert not any("en.wikipedia" in url for url in seen)


def test_french_pages(http, tmp_path):
    data = summarized(http)
    app.run_french(http, Summarizer(FakeClaude([FR_ARTICLE, FR_DISCUSSION]), Budget({})), data)
    data["wikipedia_fr"] = {"2026-12-07": {"day": "2026-12-07", "articles": [
        {"title": "Johnny Hallyday", "key": "Johnny_Hallyday", "views": 90_000,
         "url": "https://fr.wikipedia.org/wiki/Johnny_Hallyday"}]}}
    data["wikipedia"] = {"2026-12-07": {"day": "2026-12-07", "articles": [
        {"title": "Jane Doe", "key": "Jane_Doe", "views": 800_000, "url": "https://en.wikipedia.org/wiki/Jane_Doe"}]}}
    now = datetime(2026, 12, 8, 10, tzinfo=timezone.utc).timestamp()
    render.write_site(data, now=now, site_dir=tmp_path / "site", archive_dir=tmp_path / "archive")

    fr = (tmp_path / "site" / "fr" / "index.html").read_text()
    assert '<html lang="fr">' in fr and FR_ARTICLE["headline"] in fr
    assert 'href="https://fr.wikipedia.org/wiki/Rust_(langage)"' in fr
    assert "Article non accessible (paywall ou accès bloqué)" in fr
    assert 'class="lang-switch" href="../index.html"' in fr
    en = (tmp_path / "site" / "index.html").read_text()
    assert 'class="lang-switch" href="fr/index.html"' in en and FR_ARTICLE["headline"] not in en

    # Each edition mixes in its own Wikipedia's list.
    assert "Johnny Hallyday" in fr and "Les plus lus de Wikipédia · n° 1" in fr and "90 k vues" in fr
    assert "Jane Doe" in en and "Johnny Hallyday" not in en and "Jane Doe" not in fr
    assert "Comment les textes sont vérifiés" in (tmp_path / "site" / "fr" / "about.html").read_text()


def test_untranslated_story_shows_english_with_a_note(http):
    data = summarized(http)
    html = render.render(data, now=1_700_003_600, lang="fr")
    assert "Rust 2.0 compiler is out" in html and i18n.STRINGS["fr"]["untranslated"] in html


def test_french_labels():
    assert i18n.day_label("2026-12-07", "fr") == "lundi 7 décembre 2026"
    assert render.short_number(1_240_000, "fr") == "1,2 M" and render.short_number(245_000, "fr") == "245 k"
    assert i18n.reason("Article not accessible (page returned error 429)", "fr") == "Article non accessible (erreur 429)"
    assert i18n.reason("Article not accessible (something new)", "fr") == "Article non accessible"
