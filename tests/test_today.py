"""The first seven daily finds: seven sources, each allowed to fail alone, the notes, French, and the page."""

import json
from datetime import datetime, timezone

import httpx
import pytest

from newshacker import __main__ as app
from newshacker import config, lint, render, today
from newshacker.budget import Budget
from newshacker.summarize import Summarizer

from conftest import FakeClaude

NEW_SOURCE_HOSTS = {"xkcd.com", "www.atlasobscura.com", "rss.marketingtools.apple.com", "openlibrary.org",
                    "data.assemblee-nationale.fr", "howtheyvote.eu", "gamma-api.polymarket.com", "trends.google.com",
                    "theconversation.com", "www.theguardian.com", "www.lemonde.fr", "www.factcheck.org",
                    "www.politifact.com"}
DAY = "2026-12-09"
NOW = datetime(2026, 12, 9, 8, 0, tzinfo=timezone.utc).timestamp()

OWID = """<?xml version="1.0" encoding="utf-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
<entry><title><![CDATA[Older insight]]></title><link href="https://ourworldindata.org/data-insights/old"/>
<published>2026-12-01T10:00:00Z</published><content type="html"><![CDATA[<p>Old.</p>]]></content></entry>
<entry><title><![CDATA[Child mortality has fallen in every region]]></title>
<link href="https://ourworldindata.org/data-insights/child-mortality"/>
<published>2026-12-08T10:00:00Z</published><author><name>Hannah Ritchie</name></author>
<content type="html"><![CDATA[<figure><img src="https://ourworldindata.org/images/child.png" alt="Line chart of child mortality"></figure>
<p>In 1950, about one in four children died before the age of five.</p>
<p>Today the figure is below one in twenty in every world region, according to UN estimates.</p>
<p>Short.</p>]]></content></entry>
</feed>"""

INAT = {"results": [
    {"id": 111, "uri": "https://www.inaturalist.org/observations/111", "observed_on": "2026-11-20",
     "place_guess": "Kruger National Park, South Africa", "user": {"login": "ana"},
     "taxon": {"name": "Pantera pardus", "preferred_common_name": "leopard", "iconic_taxon_name": "Mammalia",
               "wikipedia_url": "https://en.wikipedia.org/wiki/Leopard"},
     "photos": [{"url": "https://inaturalist-open-data.s3.amazonaws.com/photos/1/square.jpg",
                 "attribution": "(c) ana, some rights reserved (CC BY-NC)"}]},
    {"id": 112, "uri": "https://www.inaturalist.org/observations/112", "observed_on": "2026-11-19",
     "place_guess": "Oregon, US", "taxon": {"name": "Amanita muscaria", "preferred_common_name": "fly agaric",
                                            "iconic_taxon_name": "Fungi", "wikipedia_url": ""},
     "photos": [{"url": "https://inaturalist-open-data.s3.amazonaws.com/photos/2/square.jpg",
                 "attribution": "(c) bo, some rights reserved (CC BY)"}]},
]}

ARTWORK = {"id": 27992, "title": "A Sunday on La Grande Jatte", "artist_display": "Georges Seurat\nFrench, 1859-1891",
           "date_display": "1884-86", "image_id": "abc-123", "medium_display": "Oil on canvas",
           "place_of_origin": "France", "description": "<p>Seurat spent two years painting this park scene.</p>",
           "thumbnail": {"alt_text": "Painting of people relaxing in a park by a river."}}

CLEVELAND = {"id": 135382, "accession_number": "1958.31", "title": "The Large Plane Trees",
             "creation_date": "1889", "technique": "oil on canvas",
             "creators": [{"description": "Vincent van Gogh (Dutch, 1853\u20131890)"}],
             "wall_description": "Van Gogh painted road menders working under plane trees in Saint-R\u00e9my.",
             "url": "https://clevelandart.org/art/1958.31",
             "images": {"web": {"url": "https://openaccess-cdn.clevelandart.org/1958.31/1958.31_web.jpg"}}}

LOC_SEARCH = {"results": [
    {"id": "http://www.loc.gov/resource/sn99/1926-12-09/ed-1/?sp=3", "date": "1926-12-09",
     "title": "Image 3 of Evening star (Washington, D.C.), December 9, 1926"},
    {"id": "http://www.loc.gov/resource/sn11/1926-12-09/ed-1/?sp=1", "date": "1926-12-09",
     "title": "Image 1 of The Bismarck tribune, December 9, 1926"},
    {"id": "http://www.loc.gov/resource/sn83045462/1926-12-09/ed-1/?sp=1", "date": "1926-12-09",
     "title": "Image 1 of Evening star (Washington, D.C.), December 9, 1926"},
]}
LOC_PAGE = {"resource": {
    "image": "https://tile.loc.gov/image-services/iiif/service:ndnp:dlc:x/full/pct:3.125/0/default.jpg",
    "fulltext_file": "https://tile.loc.gov/text-services/word-coordinates-service?segment=x&format=alto_xml&full_text=1"}}

WOTD = """<?xml version="1.0" encoding="utf-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
<entry><title>Word of the day</title><updated>2026-12-08T00:00:00Z</updated>
<summary type="html">&lt;a href="/wiki/yesterday#English"&gt;yesterday&lt;/a&gt;</summary></entry>
<entry><title>Word of the day</title><updated>2026-12-09T00:00:00Z</updated>
<summary type="html">&lt;span&gt;&lt;a href="/wiki/petrichor#English"&gt;petrichor&lt;/a&gt; (noun)&lt;/span&gt;</summary></entry>
</feed>"""
DEFINITION = {"en": [{"partOfSpeech": "Noun", "definitions": [
    {"definition": "The distinctive scent of rain on <a href='/wiki/dry'>dry</a> earth."}, {"definition": ""}]}]}

PUZZLE = {"game": {"id": "g1"}, "puzzle": {
    "id": "Ab12C", "rating": 1850, "themes": ["mateIn1"], "solution": ["f3f7"], "lastMove": "a7a6",
    "fen": "r1bqkbnr/1ppp1ppp/p1n5/4p3/2B1P3/5Q2/PPPP1PPP/RNB1K1NR w KQkq - 0 4"}}

APOD = {"date": "2026-12-09", "media_type": "image", "title": "The Horsehead Nebula",
        "explanation": "A dark cloud of dust shaped like a horse's head sits in front of glowing gas. " * 20,
        "url": "https://apod.nasa.gov/apod/image/2612/horsehead.jpg", "copyright": "\nJane Astro\n"}

IOTD = """<?xml version="1.0"?><rss version="2.0"><channel><item>
<title>Earthrise Again</title><link>https://www.nasa.gov/image-detail/earthrise/</link>
<description>&lt;p&gt;Earth rises over the Moon.&lt;/p&gt;</description>
<enclosure url="https://www.nasa.gov/wp-content/uploads/earthrise.jpg" type="image/jpeg" length="1"/>
</item></channel></rss>"""


def internet(broken: set[str] = frozenset(), apod_down: bool = False, cleveland: bool = True):
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        calls.append(url)
        host = request.url.host
        if any(b in url for b in broken):
            return httpx.Response(503, request=request)
        if host == "ourworldindata.org":
            return httpx.Response(200, text=OWID, request=request)
        if host == "api.inaturalist.org":
            return httpx.Response(200, json=INAT, request=request)
        if "/page/summary/Leopard" in url:
            return httpx.Response(200, json={"extract": "The leopard is a large cat native to Africa and Asia."})
        if host == "openaccess-api.clevelandart.org" and cleveland:
            skip = int(request.url.params["skip"])
            return httpx.Response(200, json={"info": {"total": 812}, "data": [{**CLEVELAND, "skip": skip}]},
                                  request=request)
        if host == "openaccess-cdn.clevelandart.org" or (host == "www.artic.edu" and "/iiif/" in url):
            return httpx.Response(200, content=b"\xff\xd8\xff fake jpeg", headers={"content-type": "image/jpeg"},
                                  request=request)
        if host == "api.artic.edu":
            page = int(request.url.params["page"])
            return httpx.Response(200, json={"pagination": {"total": 229}, "data": [{**ARTWORK, "page": page}]})
        if host == "www.loc.gov" and "/collections/" in url:
            return httpx.Response(200, json=LOC_SEARCH, request=request)
        if host == "www.loc.gov":
            return httpx.Response(200, json=LOC_PAGE, request=request)
        if host == "tile.loc.gov":
            return httpx.Response(200, text="SENATE PASSES  TAX BILL\n  The Senate today passed the revenue bill.")
        if host == "en.wiktionary.org" and "api.php" in url:
            return httpx.Response(200, text=WOTD, request=request)
        if host == "en.wiktionary.org":
            return httpx.Response(200, json=DEFINITION, request=request)
        if host == "lichess.org":
            return httpx.Response(200, json=PUZZLE, request=request)
        if host == "api.nasa.gov":
            return httpx.Response(503 if apod_down else 200, json=APOD, request=request)
        if host == "www.nasa.gov":
            return httpx.Response(200, text=IOTD, request=request)
        return httpx.Response(404, request=request)

    client = httpx.Client(transport=httpx.MockTransport(handler))
    client.calls = calls
    return client


# --- Fetchers --------------------------------------------------------------------

def test_chart_takes_the_newest_insight():
    chart = today.chart(internet(), DAY)
    assert chart["title"] == "Child mortality has fallen in every region"
    assert chart["image"] == "https://ourworldindata.org/images/child.png"
    assert chart["alt"] == "Line chart of child mortality"
    assert len(chart["text"]) == 2 and chart["text"][0].startswith("In 1950")  # "Short." is dropped
    assert chart["authors"] == ["Hannah Ritchie"]


def test_nature_skips_observations_already_shown():
    first = today.nature(internet(), DAY, seen=set())
    assert first["id"] == 111 and first["common"] == "leopard"
    assert first["image"].endswith("/photos/1/large.jpg")
    second = today.nature(internet(), DAY, seen={111})
    assert second["id"] == 112
    with pytest.raises(ValueError):
        today.nature(internet(), DAY, seen={111, 112})


def test_art_comes_from_cleveland_and_changes_with_the_day():
    work = today.art(internet(), DAY)
    assert work["museum"] == "cleveland" and work["artist"] == "Vincent van Gogh"
    assert work["medium"] == "Oil on canvas" and work["about"].startswith("Van Gogh painted")
    assert work["image"] == "https://openaccess-cdn.clevelandart.org/1958.31/1958.31_web.jpg"
    skips = []
    for day in ("2026-12-10", "2026-12-11"):
        http = internet()
        today.art(http, day)
        skips.append(httpx.URL(http.calls[1]).params["skip"])
    assert skips[0] != skips[1] and all(0 <= int(n) < 812 for n in skips)


def test_art_falls_back_to_chicago():
    work = today.art(internet(cleveland=False), DAY)
    assert work["museum"] == "chicago" and work["artist"] == "Georges Seurat"
    assert work["image"] == "https://www.artic.edu/iiif/2/abc-123/full/843,/0/default.jpg"
    assert work["about"] == "Seurat spent two years painting this park scene."
    assert "404" in work["fallback_reason"] or "HTTPStatusError" in work["fallback_reason"]


def test_history_prefers_a_known_paper_front_page():
    page = today.history(internet(), DAY)
    assert page["date"] == "1926-12-09"
    assert page["paper"] == "Evening star (Washington, D.C.)"
    assert page["url"] == "https://www.loc.gov/resource/sn83045462/1926-12-09/ed-1/?sp=1"
    assert "/full/pct:25/" in page["image"]
    assert "SENATE PASSES TAX BILL" in page["text"]


def test_word_of_the_day():
    word = today.word(internet(), DAY)
    assert word["word"] == "petrichor"
    assert word["senses"] == [{"pos": "noun", "definitions": ["The distinctive scent of rain on dry earth."]}]


def test_space_falls_back_to_image_of_the_day():
    apod = today.space(internet(), DAY)
    assert apod["source"] == "apod" and apod["credit"] == "Jane Astro"
    assert apod["url"] == "https://apod.nasa.gov/apod/ap261209.html"
    iotd = today.space(internet(apod_down=True), DAY)
    assert iotd["source"] == "iotd" and iotd["title"] == "Earthrise Again"
    assert iotd["image"].endswith("earthrise.jpg") and iotd["text"] == "Earth rises over the Moon."


def test_chess_board_and_solution():
    puzzle = today.chess(internet(), DAY)
    assert puzzle["url"] == "https://lichess.org/training/Ab12C"
    board = today.board(puzzle["fen"], puzzle["last_move"])
    assert board["to_move"] == "white" and board["files"] == "abcdefgh"
    assert board["squares"][0]["piece"].startswith("\u265c") and not board["squares"][0]["white"]
    assert sum(sq["mark"] for sq in board["squares"]) == 2
    assert today.solution_text(puzzle["fen"], puzzle["solution"]) == ["Qf3xf7"]
    black = today.board(puzzle["fen"].replace(" w ", " b "))
    assert black["files"] == "hgfedcba" and black["ranks"] == "12345678"
    # Castling moves the rook too; pawn moves have no letter; promotion is shown.
    assert today.solution_text("4k3/P7/8/8/8/8/8/R3K2R w KQ - 0 1", ["e1g1", "e8d7", "a7a8q", "d7c7", "a8b8"]) == \
        ["O-O", "Ke8\u2013d7", "a7\u2013a8=Q", "Kd7\u2013c7", "Qa8\u2013b8"]


# --- Run step --------------------------------------------------------------------

NOTES = {"notes": [
    {"section": "space", "found": True, "headline": "A dust cloud shaped like a horse's head",
     "text": "The Horsehead Nebula is a cloud of cold dust and gas about 1,300 light-years away in the "
             "constellation Orion. It looks dark because it blocks the light of glowing hydrogen behind it. "
             "Jane Astro took the picture from a backyard observatory over several nights."},
    {"section": "nature", "found": True, "headline": "Leopard",
     "text": "The leopard is a large cat that lives in Africa and parts of Asia. It hunts alone, mostly at night, "
             "and often drags its prey into trees to keep it from lions and hyenas. Its spots, called rosettes, "
             "help it hide in long grass."},
    {"section": "art", "found": True, "headline": "A Paris park scene built from small dots",
     "text": "Georges Seurat painted people resting by the Seine on the island of La Grande Jatte. He built the "
             "picture from small dots of pure colour that mix in the eye, a method later called pointillism. "
             "He spent two years on it, the museum says."},
    {"section": "history", "found": True, "headline": "Senate passed the tax bill",
     "text": "The Senate passed the revenue bill on December 9, 1926, the Evening Star reported on its front "
             "page. The paper said the vote followed weeks of debate over rates. It gave no final count in the "
             "lines that could be read from the scan."},
]}


@pytest.mark.usefixtures("both_editions")
def test_run_today_fetches_writes_and_translates():
    data = {"spend_usd": {}}
    french = {"items": [{"key": "space.headline", "text": "Un nuage de poussière en forme de tête de cheval"},
                        {"key": "word.0.0", "text": "L'odeur de la pluie sur une terre sèche."},
                        {"key": "invented", "text": "ignored"}]}
    claude = FakeClaude([NOTES, french])
    http = internet()
    assert app.run_today(http, Summarizer(claude, Budget(data["spend_usd"])), data, now=NOW) is False
    record = data["today"][DAY]
    assert set(record["sections"]) == set(today.SECTIONS)
    assert record["sections"]["nature"]["wiki_extract"].startswith("The leopard")
    assert record["sections"]["art"]["note"]["headline"] == "A Paris park scene built from small dots"
    assert len(claude.requests) == 2
    material = claude.requests[0]["messages"][0]["content"]
    assert "Kruger" in material and "SENATE PASSES" in material and "petrichor" not in material
    assert "<source>" in claude.requests[1]["messages"][0]["content"]
    assert record["fr"]["space.headline"]["fr"].startswith("Un nuage")
    assert "invented" not in record["fr"]

    # The next run fetches none of these seven again (the newer sources aren't served here, so they retry)
    # and only asks for the missing French.
    again = FakeClaude([{"items": []}])
    calls_before = len(http.calls)
    app.run_today(http, Summarizer(again, Budget(data["spend_usd"])), data, now=NOW)
    old_hosts = {httpx.URL(c).host for c in http.calls[:calls_before]} - NEW_SOURCE_HOSTS
    assert not {httpx.URL(c).host for c in http.calls[calls_before:]} & old_hosts
    assert len(again.requests) == 1 and "space.headline" not in again.requests[0]["messages"][0]["content"]


def test_a_broken_source_does_not_stop_the_others():
    data = {"spend_usd": {}}
    claude = FakeClaude([NOTES, {"items": []}])
    app.run_today(internet(broken={"lichess.org", "ourworldindata.org"}), Summarizer(claude, Budget({})), data, now=NOW)
    sections = data["today"][DAY]["sections"]
    assert "chess" not in sections and "chart" not in sections and "word" in sections
    # Fixed on the next run, without paying for notes again.
    later = FakeClaude([{"items": []}])
    app.run_today(internet(), Summarizer(later, Budget({})), data, now=NOW)
    assert "chess" in sections and "chart" in sections
    assert all(r["model"] == config.TRANSLATE_MODEL for r in later.requests)


def test_unreadable_front_page_and_failed_notes():
    data = {"spend_usd": {}}
    notes = {"notes": [dict(n, found=False, headline="", text="") if n["section"] == "history" else n
                       for n in NOTES["notes"]]}
    app.run_today(internet(), Summarizer(FakeClaude([notes, {"items": []}]), Budget({})), data, now=NOW)
    history = data["today"][DAY]["sections"]["history"]
    assert history["note"]["found"] is False
    page = render.Site(NOW).feed("index.html", [], None, data["today"][DAY])
    assert "be read automatically from the scan" in page

    # A refused call is tried once more on a later run, then left alone.
    data = {"spend_usd": {}}
    for _ in range(3):
        app.run_today(internet(), Summarizer(FakeClaude(["REFUSE", {"items": []}]), Budget({})), data, now=NOW)
    record = data["today"][DAY]
    assert record["note_tries"]["space"] == config.TODAY_NOTE_TRIES
    assert "note" not in record["sections"]["space"]


@pytest.mark.usefixtures("both_editions")
def test_artwork_picture_is_saved_on_the_site(tmp_path):
    data = {"spend_usd": {}, "stories": {}, "front_page": []}
    site = tmp_path / "site"
    app.run_today(internet(), app.DryRunSummarizer(), data, now=NOW, site_dir=site)
    saved = site / "today" / "media" / f"{DAY}-art.jpg"
    assert saved.read_bytes().startswith(b"\xff\xd8")
    render.write_site(data, now=NOW, site_dir=site, archive_dir=tmp_path / "archive")
    assert f'src="today/media/{DAY}-art.jpg"' in (site / "index.html").read_text()
    assert f'src="../today/media/{DAY}-art.jpg"' in (site / "fr" / "index.html").read_text()
    assert f'src="../today/media/{DAY}-art.jpg"' in (site / "archive" / f"{DAY}.html").read_text()


def test_artwork_falls_back_to_the_museum_address(tmp_path):
    data = {"spend_usd": {}, "stories": {}, "front_page": []}
    site = tmp_path / "site"
    app.run_today(internet(broken={"openaccess-cdn"}), app.DryRunSummarizer(), data, now=NOW, site_dir=site)
    assert not (site / "today" / "media").exists()
    render.write_site(data, now=NOW, site_dir=site, archive_dir=tmp_path / "archive")
    assert 'src="https://openaccess-cdn.clevelandart.org/1958.31/1958.31_web.jpg"' in (site / "index.html").read_text()


@pytest.mark.usefixtures("both_editions")
def test_todays_old_chicago_artwork_is_replaced_when_its_picture_is_refused(tmp_path):
    data = {"spend_usd": {}, "stories": {}, "front_page": []}
    site = tmp_path / "site"
    app.run_today(internet(broken={"/iiif/", "clevelandart"}), app.DryRunSummarizer(), data, now=NOW, site_dir=site)
    record = data["today"][DAY]
    record["sections"]["art"].pop("museum")   # as stored before this change
    record["fr"]["art.title"] = {"en": "x", "fr": "y"}
    app.run_today(internet(broken={"/iiif/"}), app.DryRunSummarizer(), data, now=NOW, site_dir=site)
    art = record["sections"]["art"]
    assert art["museum"] == "cleveland" and art["title"] == "The Large Plane Trees"
    assert art["note"]["headline"] == "[Dry run] art"            # written again for the new work
    assert record["fr"]["art.title"]["en"] == "The Large Plane Trees"
    assert (site / "today" / "media" / f"{DAY}-art.jpg").exists()


def test_old_days_are_dropped():
    data = {"today": {f"2026-11-{d:02d}": {"day": f"2026-11-{d:02d}", "sections": {}} for d in range(20, 30)}}
    app.run_today(internet(broken={"."}), app.DryRunSummarizer(), data, now=NOW)
    assert len(data["today"]) == config.HISTORY_DAYS and DAY in data["today"]


def test_notes_lint():
    sections = ["space", "nature", "art", "history"]
    assert lint.check_today_notes(NOTES, sections) == []
    bad = json.loads(json.dumps(NOTES))
    bad["notes"][0]["text"] = "Too short."
    bad["notes"][1]["headline"] = "Leopard: a cat"
    bad["notes"].pop()
    problems = lint.check_today_notes(bad, sections)
    assert any("space: text has 2 words" in p for p in problems)
    assert any("nature: headline uses a colon" in p for p in problems)
    assert "No note for the history section." in problems


# --- Page ------------------------------------------------------------------------

def built(tmp_path, monkeypatch):
    data = {"spend_usd": {}, "stories": {}, "front_page": []}
    french = {"items": [{"key": "art.title", "text": "Un dimanche à la Grande Jatte"},
                        {"key": "nature.headline", "text": "Léopard"}]}
    app.run_today(internet(), Summarizer(FakeClaude([NOTES, french]), Budget({})), data, now=NOW)
    site = tmp_path / "site"
    render.write_site(data, now=NOW, site_dir=site, archive_dir=tmp_path / "archive")
    return site


@pytest.mark.usefixtures("both_editions")
def test_today_pages_in_both_languages(tmp_path, monkeypatch):
    site = built(tmp_path, monkeypatch)
    page = (site / "index.html").read_text()
    assert (site / "archive" / f"{DAY}.html").exists()
    for kicker in ("Space picture of the day", "Chart of the day", "Nature photo of the day", "Artwork of the day",
                   "100 years ago today", "Word of the day", "Chess puzzle of the day"):
        assert kicker in page
    assert page.index("Space picture") < page.index("Chart of the day") < page.index("Chess puzzle")
    assert "<i>Pantera pardus</i>" in page and "Photographed in Kruger" in page
    assert "Senate passed the tax bill" in page and "Front page of Evening star" in page
    assert 'class="board"' in page and "Qf3xf7" in page and "White to move" in page
    assert "petrichor" in page and "The distinctive scent of rain" in page
    assert 'referrerpolicy="no-referrer"' in page

    fr = (site / "fr" / "index.html").read_text()
    assert "Un dimanche à la Grande Jatte" in fr and ">Léopard<" in fr
    assert "Le mot anglais du jour" in fr and "Les Blancs jouent" in fr and ">nom<" in fr
    assert "Pas encore traduit" in fr   # most texts had no French in this test
    assert 'data-track="td-' + DAY + '-art"' in page

    # The old tab's address sends readers to the feed.
    assert 'url=../index.html' in (site / "today" / "index.html").read_text()


def test_empty_today_page(tmp_path):
    site = tmp_path / "site"
    render.write_site({"stories": {}, "front_page": []}, now=NOW, site_dir=site, archive_dir=tmp_path / "archive")
    assert "Nothing here yet" in (site / "index.html").read_text()


@pytest.mark.usefixtures("both_editions")
def test_dry_run_today():
    data = {}
    app.run_today(internet(), app.DryRunSummarizer(), data, now=NOW)
    record = data["today"][DAY]
    assert record["sections"]["space"]["note"]["headline"] == "[Dry run] space"
    assert record["fr"]["art.title"]["fr"].startswith("[FR]")


def test_no_translation_when_the_french_edition_is_off():
    data = {"spend_usd": {}}
    claude = FakeClaude([NOTES])
    app.run_today(internet(), Summarizer(claude, Budget(data["spend_usd"])), data, now=NOW)
    assert len(claude.requests) == 1 and not data["today"][DAY].get("fr")
