"""The daily finds from sources.py: xkcd, Atlas Obscura, charts, books, votes, Polymarket, trends, articles."""

import io
import json
import zipfile
from datetime import datetime, timezone

import httpx
import pytest

from newshacker import __main__ as app
from newshacker import lint, render, sources, today
from newshacker.budget import Budget
from newshacker.summarize import Summarizer

from conftest import ARTICLE_HTML, GOOD_ARTICLE, FakeClaude

DAY = "2026-12-23"
NOW = datetime(2026, 12, 23, 6, 0, tzinfo=timezone.utc).timestamp()
LONG = " ".join(["word"] * 40)

XKCD = {"num": 3340, "safe_title": "Landing Rockets", "title": "Landing Rockets", "alt": "It's not on the exam.",
        "img": "https://imgs.xkcd.com/comics/landing_rockets.png", "year": "2026", "month": "12", "day": "21"}

ATLAS = f"""<?xml version="1.0"?><rss version="2.0"><channel>
<item><title>On the Road With a Relic</title><link>https://www.atlasobscura.com/articles/relic</link>
<description>&lt;p&gt;{LONG}&lt;/p&gt;</description></item>
<item><title>Uiam Rock in Jinju-si, South Korea</title><link>https://www.atlasobscura.com/places/uiam-rock</link>
<guid>https://www.atlasobscura.com/places/uiam-rock</guid>
<description>&lt;p&gt;&lt;img src="https://img.atlasobscura.com/thumb.jpg" /&gt;&lt;/p&gt; &lt;p&gt;According to legend, a courtesan
threw herself off this rock with a general in 1593. {LONG}&lt;/p&gt;</description></item>
</channel></rss>"""
ATLAS_PAGE = '<html><head><meta property="og:image" content="https://img.atlasobscura.com/big.jpg"></head></html>'


def chart(country, kind):
    names = {"songs": ["Dedans", "Mood", "Encore"], "podcasts": ["Les Grosses Têtes", "Affaires sensibles", "Hondelatte"]}
    return {"feed": {"results": [
        {"id": str(i), "name": n, "artistName": f"Artist {i}", "url": f"https://music.apple.com/{country}/x/{i}",
         "artworkUrl100": f"https://is1-ssl.mzstatic.com/{i}/100x100bb.jpg"} for i, n in enumerate(names[kind])]}}


BOOKS = {"works": [{"key": "/works/OL1W", "title": "Atomic Habits", "author_name": ["James Clear"], "cover_i": 1,
                    "first_publish_year": 2016},
                   {"key": "/works/OL2W", "title": "Dune", "author_name": ["Frank Herbert"], "cover_i": 2},
                   {"key": "/works/OL3W", "title": "No cover"}]}
WORK = {"description": {"value": "A guide to [habits](https://x). Small changes add up.\n----------\nContains: stuff"},
        "subjects": ["Habit", "Self-help"]}


def scrutin(number, date, title, kind="scrutin public ordinaire", result="adopté", pour=100, contre=50):
    return {"scrutin": {
        "numero": str(number), "dateScrutin": date, "titre": title, "typeVote": {"libelleTypeVote": kind},
        "sort": {"code": result}, "objet": {"dossierLegislatif": {"libelle": "Projet de loi de finances pour 2027"}},
        "syntheseVote": {"nbrSuffragesRequis": "76", "decompte": {"pour": str(pour), "contre": str(contre),
                                                                  "abstentions": "3", "nonVotants": "0"}},
        "ventilationVotes": {"organe": {"groupes": {"groupe": [
            {"organeRef": "PO1", "nombreMembresGroupe": "120",
             "vote": {"positionMajoritaire": "pour", "decompteVoix": {"pour": "90", "contre": "0", "abstentions": "1"}}},
            {"organeRef": "PO2", "nombreMembresGroupe": "70",
             "vote": {"positionMajoritaire": "contre", "decompteVoix": {"pour": "0", "contre": "50", "abstentions": "2"}}},
        ]}}}}}


def zipped(files: dict) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as z:
        for name, content in files.items():
            z.writestr(name, json.dumps(content))
    return buffer.getvalue()


SCRUTINS = zipped({
    "json/VTANR5L17V9.json": scrutin(9, "2026-12-17", "l'amendement n° 3 de M. X"),
    "json/VTANR5L17V10.json": scrutin(10, "2026-12-18", "l'amendement n° 5 de Mme Y"),
    "json/VTANR5L17V11.json": scrutin(11, "2026-12-18", "la motion de censure déposée par M. Z", kind="motion de censure",
                                      result="rejeté", pour=149, contre=0),
})
ORGANES = zipped({"json/organe/PO1.json": {"organe": {"libelle": "Rassemblement National", "libelleAbrev": "RN"}},
                  "json/organe/PO2.json": {"organe": {"libelle": "La France insoumise", "libelleAbrev": "LFI-NFP"}},
                  "json/organe/PO3.json": {"organe": {"libelle": "Other", "libelleAbrev": "O"}}})

HTV_LIST = {"results": [
    {"id": "1", "is_main": True, "timestamp": "2026-12-17T12:00:00"},
    {"id": "2", "is_main": True, "timestamp": "2026-12-17T12:05:00"},
    {"id": "3", "is_main": False, "timestamp": "2026-12-17T12:06:00"},
    {"id": "4", "is_main": True, "timestamp": "2026-11-01T12:00:00"}]}


def htv_vote(vote_id, yes, no, snippet=""):
    return {"id": vote_id, "timestamp": "2026-12-17T12:00:00", "display_title": f"Vote {vote_id}",
            "description": "Resolution", "procedure": {"title": "A procedure"}, "result": "ADOPTED",
            "snippet": {"text": snippet} if snippet else None,
            "stats": {"total": {"FOR": yes, "AGAINST": no, "ABSTENTION": 10},
                      "by_group": [{"group": {"code": "EPP", "short_label": "EPP", "label": "European People's Party"},
                                    "stats": {"FOR": 100, "AGAINST": 2, "ABSTENTION": 1}}]}}


POLY = [
    {"id": "1", "title": "Arizona State vs. Washington", "slug": "cfb", "volume24hr": 9e6,
     "tags": [{"slug": "sports"}], "markets": [{"active": True, "closed": False, "outcomePrices": '["0.5", "0.5"]'}]},
    {"id": "2", "title": "Fed decision in January?", "slug": "fed", "volume24hr": 4e5, "endDate": "2027-01-28T00:00:00Z",
     "tags": [{"slug": "economy"}],
     "markets": [{"active": True, "closed": False, "groupItemTitle": "No change", "outcomePrices": '["0.8", "0.2"]',
                  "oneDayPriceChange": 0.02},
                 {"active": True, "closed": False, "groupItemTitle": "25 bps cut", "outcomePrices": '["0.18", "0.82"]',
                  "oneDayPriceChange": -0.01}]},
    {"id": "3", "title": "Trump out as President before 2027?", "slug": "trump-out", "volume24hr": 3e5,
     "tags": [{"slug": "politics"}],
     "markets": [{"active": True, "closed": False, "outcomes": '["Yes", "No"]', "outcomePrices": '["0.06", "0.94"]',
                  "oneDayPriceChange": -0.09}]},
]

TRENDS = """<?xml version="1.0"?><rss xmlns:ht="https://trends.google.com/trending/rss" version="2.0"><channel>
<item><title>small search</title><ht:approx_traffic>100+</ht:approx_traffic></item>
<item><title>big search</title><ht:approx_traffic>2,000+</ht:approx_traffic>
<ht:news_item><ht:news_item_title>Big news &amp; more</ht:news_item_title>
<ht:news_item_url>https://news.example/big</ht:news_item_url><ht:news_item_source>Example</ht:news_item_source></ht:news_item></item>
</channel></rss>"""


def conversation_feed(title, summary):
    return f"""<?xml version="1.0"?><feed xmlns="http://www.w3.org/2005/Atom">
<entry><id>tag:theconversation.com,2011:article/1</id><link rel="alternate" href="https://theconversation.com/a-1"/>
<title>{title}</title><summary>{summary}</summary><author><name>Dr. A</name></author>
<content type="html">&lt;hr&gt;&lt;p&gt;Key takeaways box text that is long enough to count here.&lt;/p&gt;&lt;hr&gt;
&lt;p&gt;&lt;img src="https://images.theconversation.com/1.jpg"&gt;&lt;/p&gt;
&lt;p&gt;The first real paragraph of the article, with enough words in it.&lt;/p&gt;</content></entry>
</feed>"""


GUARDIAN = """<?xml version="1.0"?><rss version="2.0" xmlns:media="http://search.yahoo.com/mrss/"><channel>
<item><title>The Guardian view on rivers: clean them up | Editorial</title>
<link>https://www.theguardian.com/commentisfree/2026/dec/22/rivers</link>
<guid>https://www.theguardian.com/commentisfree/2026/dec/22/rivers</guid>
<description>&lt;p&gt;Editorial: water firms must pay.&lt;/p&gt;</description>
<media:content width="140" url="https://i.guim.co.uk/small.jpg"/><media:content width="460" url="https://i.guim.co.uk/big.jpg"/>
</item></channel></rss>"""
GUARDIAN_PAGE = "<html><div id=\"maincontent\">" + "".join(
    f"<p>Paragraph {i} of the editorial says that rivers need cleaning and that the firms should pay.</p>"
    for i in range(12)) + "</div></html>"

DECODEURS = """<?xml version="1.0"?><rss version="2.0"><channel>
<item><title>Non, cette photo ne montre pas la tour Eiffel en feu</title><link>https://www.lemonde.fr/x</link>
<guid>https://www.lemonde.fr/x</guid><description>Une image générée circule sur les réseaux sociaux.</description></item>
</channel></rss>"""


GRIMPER = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:media="http://search.yahoo.com/mrss/"><channel><title>Grimper</title>
<item><title>Grimper #258</title><link>https://www.grimper.com/mag-grimper-258</link>
<guid isPermaLink="true">https://www.grimper.com/mag-grimper-258</guid>
<description><![CDATA[In vivo // Ce qu’il fallait retenir...]]></description><category>Magazine</category></item>
<item><title>Seb Bouin libère Kairos, le premier 9b+ d'Asie</title>
<link>https://www.grimper.com/news-seb-bouin-libere-kairos-premier-9b-asie</link>
<guid isPermaLink="true">https://www.grimper.com/news-seb-bouin-libere-kairos-premier-9b-asie</guid>
<description><![CDATA[Seb Bouin s’est offert un cadeau de Noël. Après trois séjours, le grimpeur français a libéré Kairos, son grand projet en Chine. Il...]]></description>
<pubDate>Sat, 26 Dec 2026 19:23:23 +0100</pubDate><category>Actualités</category>
<enclosure url="https://www.grimper.com/media/2026/12/bouin-kairo-2.jpg?v=1" length="34341699" type="image/jpeg"/>
<media:thumbnail url="https://www.grimper.com/media/2026/12/bouin-kairo-2.jpg?v=1"/></item>
<item><title>Cochamó, éden granitique de Patagonie</title>
<link>https://www.grimper.com/news-cochamo-eden-granitique-patagonie</link>
<guid isPermaLink="true">https://www.grimper.com/news-cochamo-eden-granitique-patagonie</guid>
<description><![CDATA[On présente souvent Cochamó comme le Yosemite d’Amérique du Sud...]]></description>
<category>Actualités</category></item>
<item><title>Bibliographie (9b+) : le premier projet de Janja Garnbret en vidéo</title>
<link>https://www.grimper.com/video-bibliographie-9b-premier-projet-janja-garnbret-video</link>
<guid isPermaLink="true">https://www.grimper.com/video-bibliographie-9b-premier-projet-janja-garnbret-video</guid>
<description><![CDATA[Le 6 juin dernier, Janja Garnbret réalisait la première ascension féminine de Bibliographie...]]></description>
<pubDate>Fri, 18 Dec 2026 12:00:00 +0100</pubDate><category>Vidéos</category>
<enclosure url="https://www.grimper.com/media/2026/12/janja-biblio.jpg?v=1" length="401079" type="image/jpeg"/></item>
<item><title>Charlatan (9A) en vidéo</title><link>https://www.grimper.com/video-charlatan</link>
<guid isPermaLink="true">https://www.grimper.com/video-charlatan</guid><description>Old video.</description>
<pubDate>Sun, 29 Nov 2026 10:10:14 +0100</pubDate><category>Vidéos</category></item>
</channel></rss>"""


def web(broken: set[str] = frozenset()):
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        url, host = str(request.url), request.url.host
        calls.append(url)
        if any(b in url for b in broken):
            return httpx.Response(503, request=request)
        routes = {
            "xkcd.com": lambda: httpx.Response(200, json=XKCD),
            "openlibrary.org": lambda: httpx.Response(200, json=BOOKS if "trending" in url else WORK),
            "data.assemblee-nationale.fr": lambda: httpx.Response(200, content=SCRUTINS if "scrutins" in url else ORGANES),
            "gamma-api.polymarket.com": lambda: httpx.Response(200, json=POLY),
            "trends.google.com": lambda: httpx.Response(200, text=TRENDS),
            "www.lemonde.fr": lambda: httpx.Response(200, text=DECODEURS),
            "www.grimper.com": lambda: httpx.Response(200, text=GRIMPER),
        }
        if host in routes:
            return routes[host]()
        if host == "www.atlasobscura.com":
            return httpx.Response(200, text=ATLAS if "/feeds/" in url else ATLAS_PAGE)
        if host == "rss.marketingtools.apple.com":
            country = request.url.path.split("/")[3]
            return httpx.Response(200, json=chart(country, "songs" if "/songs" in url else "podcasts"))
        if host == "howtheyvote.eu":
            if url.endswith("/api/votes/1"):
                return httpx.Response(200, json=htv_vote("1", 400, 100))
            if url.endswith("/api/votes/2"):
                return httpx.Response(200, json=htv_vote("2", 300, 280, "<ul><li>Point one</li><li>Point two</li></ul>"))
            return httpx.Response(200, json=HTV_LIST)
        if host == "theconversation.com":
            if "/fr/" in url:
                return httpx.Response(200, text=conversation_feed("Pourquoi le foie gras divise", "Les Français et le foie gras, une histoire de la tradition."))
            return httpx.Response(200, text=conversation_feed("Why foie gras divides", "The French and their foie gras, a story of the tradition."))
        if host == "www.theguardian.com":
            return httpx.Response(200, text=GUARDIAN if url.endswith("/rss") else GUARDIAN_PAGE)
        return httpx.Response(404, request=request)

    client = httpx.Client(transport=httpx.MockTransport(handler))
    client.calls = calls
    return client


def ctx(**extra):
    return {"seen": set(), "previous": None, "previous_day": None, **extra}


# --- Fetchers ----------------------------------------------------------------------

def test_xkcd_only_shows_a_new_comic():
    comic = sources.xkcd(web(), DAY, ctx())
    assert comic["id"] == 3340 and comic["url"] == "https://xkcd.com/3340/" and comic["date"] == "2026-12-21"
    with pytest.raises(sources.NothingNew):
        sources.xkcd(web(), DAY, ctx(seen={3340}))


def test_atlas_takes_the_newest_place_with_its_big_picture():
    place = sources.atlas(web(), DAY, ctx())
    assert place["title"] == "Uiam Rock" and place["place"] == "Jinju-si, South Korea"
    assert place["image"] == "https://img.atlasobscura.com/big.jpg"
    assert "courtesan" in place["text"] and "<img" not in place["text"]
    with pytest.raises(sources.NothingNew):
        sources.atlas(web(), DAY, ctx(seen={place["id"]}))


def test_charts_use_the_edition_country_and_mark_movers():
    previous = {"items": [{"id": "0", "rank": 2}, {"id": "1", "rank": 1}]}
    songs = sources.songs(web(), DAY, ctx(previous=previous), "fr")
    assert songs["country"] == "FR" and songs["items"][0]["url"].startswith("https://music.apple.com/fr/")
    assert [e["move"] for e in songs["items"]] == [1, -1, "new"]
    assert songs["items"][0]["spotify"] == "https://open.spotify.com/search/Dedans%20Artist%200"
    assert songs["items"][0]["image"].endswith("300x300bb.jpg")
    podcasts = sources.podcasts(web(), DAY, ctx(), "en")
    assert podcasts["country"] == "US" and podcasts["items"][0]["move"] is None
    assert podcasts["items"][0]["spotify"].endswith("Les%20Grosses%20T%C3%AAtes")   # no artist in a show search


def test_books_skips_recent_ones_and_cleans_the_description():
    book = sources.books(web(), DAY, ctx())
    assert book["title"] == "Atomic Habits" and book["author"] == "James Clear"
    assert book["description"] == "A guide to habits. Small changes add up."
    assert [b["title"] for b in book["also"]] == ["Dune"]
    assert sources.books(web(), DAY, ctx(seen={"/works/OL1W"}))["title"] == "Dune"


def test_assemblee_vote_picks_the_main_vote_of_the_latest_day():
    vote = sources.vote_an(web(), DAY, ctx())
    assert vote["id"] == 11 and vote["date"] == "2026-12-18" and vote["result"] == "rejeté"
    assert vote["title"].startswith("La motion de censure")
    assert [g["short"] for g in vote["groups"]] == ["RN", "LFI-NFP"]
    assert vote["groups"][1]["position"] == "contre" and vote["url"].endswith("/scrutins/11")
    with pytest.raises(sources.NothingNew):
        sources.vote_an(web(), DAY, ctx(previous={"date": "2026-12-18"}))


def test_european_vote_once_a_week_preferring_a_press_release():
    vote = sources.vote_eu(web(), DAY, ctx())
    assert vote["id"] == "2" and vote["points"] == ["Point one", "Point two"]
    assert vote["groups"][0]["position"] == "pour" and vote["url"] == "https://howtheyvote.eu/votes/2"
    with pytest.raises(sources.NothingNew):
        sources.vote_eu(web(), DAY, ctx(previous_day="2026-12-20"))
    assert sources.vote_eu(web(), DAY, ctx(previous_day="2026-12-16", seen={"2"}))["id"] == "1"


def test_polymarket_skips_sport_and_takes_the_biggest_move():
    question = sources.polymarket(web(), DAY, ctx())
    assert question["title"] == "Trump out as President before 2027?"
    assert question["outcomes"][0] == {"label": "Yes", "chance": 0.06, "change": -0.09}
    other = sources.polymarket(web(), DAY, ctx(seen={"3"}))
    assert [o["label"] for o in other["outcomes"]] == ["No change", "25 bps cut"]


def test_trends_sorted_by_traffic_per_edition():
    searches = sources.trends(web(), DAY, ctx(), "fr")
    assert searches["geo"] == "FR" and [s["query"] for s in searches["items"]] == ["big search", "small search"]
    assert searches["items"][0]["headline"] == "Big news & more"
    assert searches["items"][0]["news"] == [{"title": "Big news & more", "url": "https://news.example/big",
                                              "source": "Example"}]
    assert searches["items"][1]["news"] == []


def test_conversation_keeps_to_the_edition_language():
    fr = sources.conversation(web(), DAY, ctx(), "fr")
    assert fr["title"] == "Pourquoi le foie gras divise" and fr["image"] == "https://images.theconversation.com/1.jpg"
    assert fr["excerpt"] == ["The first real paragraph of the article, with enough words in it."]
    assert sources.conversation(web(), DAY, ctx(), "en")["title"] == "Why foie gras divides"


def test_guardian_reads_the_editorial_page():
    editorial = sources.guardian(web(), DAY, ctx())
    assert editorial["image"] == "https://i.guim.co.uk/big.jpg"
    assert editorial["topic"] == "Rivers: clean them up" and "Paragraph 11" in editorial["text"]
    assert editorial["title"] == "The Guardian view on rivers: clean them up"   # without the feed's " | Editorial"
    stored = {"day": "x", "sections": {"guardian": {**editorial, "title": editorial["title"] + " | Editorial",
                                                    "note": {"headline": "The Guardian says rivers need cleaning"}}}}
    assert render.today_view(stored, "en")[0]["meta"] == ["The Guardian view on rivers: clean them up"]


def test_factcheck_tries_the_next_feed_and_says_why_none_worked():
    check = sources.factcheck(web(), DAY, ctx(), "fr")
    assert check["source"] == "Les Décodeurs (Le Monde)" and check["title"].startswith("Non, cette photo")
    with pytest.raises(ValueError, match="FactCheck.org: 404"):
        sources.factcheck(web(), DAY, ctx(), "en")
    with pytest.raises(sources.NothingNew):
        sources.factcheck(web(), DAY, ctx(seen={"https://www.lemonde.fr/x"}), "fr")


def test_context_reads_earlier_days_only():
    days = {"2026-12-21": {"sections": {"xkcd": {"id": 1}}}, "2026-12-22": {"sections": {"xkcd": {"id": 2}}},
            DAY: {"sections": {"xkcd": {"id": 3}}}}
    c = sources.context(days, DAY, "xkcd")
    assert c == {"seen": {1, 2}, "previous": {"id": 2}, "previous_day": "2026-12-22"}


# --- The run, the notes and the cards ----------------------------------------------

NOTE_TEXT = ("The rock stands in a river in the south of South Korea. Legend says a courtesan threw herself from it "
             "in 1593 while holding a Japanese general, so that both drowned. A shrine nearby honours her, and the "
             "place is now a stop for visitors.")


def notes_for(names):
    return {"notes": [{"section": n, "found": True, "headline": f"A plain headline for {n}", "text": NOTE_TEXT}
                      for n in names]}


@pytest.mark.usefixtures("both_editions")
def test_run_fetches_new_sections_writes_notes_and_renders_cards():
    data = {"spend_usd": {}}
    sections = {"space": {"title": "s"}, "chart": {"title": "c", "text": []}, "nature": {"id": 0},   # the old
                "art": {"title": "a"}, "word": {"senses": []}}                          # six, done
    data["today"] = {DAY: {"day": DAY, "sections": {**sections}, "note_tries": {n: 9 for n in ("space", "nature", "art")}}}
    claude = FakeClaude([notes_for(["atlas", "books", "vote_an", "vote_eu", "guardian", "grimper", "grimper_video"]),
                         {"items": []}])
    http = web(broken={"factcheck.org", "politifact"})
    assert app.run_today(http, Summarizer(claude, Budget(data["spend_usd"])), data, now=NOW) is False
    record = data["today"][DAY]["sections"]
    for name in ("xkcd", "atlas", "books", "vote_an", "vote_eu", "polymarket", "guardian", "songs_fr", "songs_en",
                 "podcasts_fr", "trends_en", "conversation_fr", "factcheck_fr"):
        assert name in record, name
    assert "factcheck_en" not in record
    assert record["atlas"]["note"]["headline"] == "A plain headline for atlas"
    material = claude.requests[0]["messages"][0]["content"]
    assert "Rassemblement National" in material and "courtesan" in material and "Paragraph 3" in material
    texts = today.english_texts(data["today"][DAY])
    assert "xkcd.alt" in texts and "polymarket.title" in texts and "polymarket.outcome.0" not in texts

    # The next run asks again only for the source that failed.
    calls_before = len(http.calls)
    app.run_today(http, Summarizer(FakeClaude([{"items": []}]), Budget(data["spend_usd"])), data, now=NOW)
    assert all("factcheck.org" in c or "politifact" in c for c in http.calls[calls_before:])

    # Each edition shows its own charts, searches and articles.
    record_only_new = {"day": DAY, "sections": {k: v for k, v in record.items() if k not in today.SECTIONS}}
    en = {i["kind"]: i for i in render.today_view(record_only_new, "en")}
    fr = {i["kind"]: i for i in render.today_view(record_only_new, "fr")}
    assert en["songs"]["kicker"] == "Most played songs in the US"
    assert en["songs"]["chart"][0]["url"].startswith("https://music.apple.com/us/")
    assert fr["songs"]["chart"][0]["url"].startswith("https://music.apple.com/fr/")
    assert fr["conversation"]["title"].startswith("Pourquoi") and en["conversation"]["title"].startswith("Why")
    assert "factcheck" in fr and "factcheck" not in en
    assert en["vote_an"]["vote"]["result"] == "Rejected" and fr["vote_an"]["vote"]["result"] == "Rejeté"
    assert fr["polymarket"]["odds"][0]["label"] == "Oui" and fr["xkcd"]["untranslated"]
    assert list(fr)[:3] == ["xkcd", "vote_an", "songs"]


@pytest.mark.usefixtures("both_editions")
def test_cards_render_in_the_feed(tmp_path):
    http = web()
    record = {"day": DAY, "sections": {}}
    for name, lang in sources.fetch_list():
        try:
            record["sections"][name] = sources.fetch(http, name, lang, DAY, ctx())
        except (sources.NothingNew, ValueError, httpx.HTTPError):
            pass
    record["sections"]["vote_an"]["note"] = {"found": True, "headline": "French MPs rejected a censure motion",
                                             "text": NOTE_TEXT, "unchecked": False}
    items = render.today_view(record, "en")
    assert {i["kind"] for i in items} >= {"xkcd", "atlas", "songs", "podcasts", "books", "vote_an", "vote_eu",
                                          "polymarket", "conversation", "guardian"}
    assert "trends" not in {i["kind"] for i in items}   # each search is a card of its own (render.trend_views)
    assert [g["query"] for g in render.trend_views(record, "en")][:1] == ["big search"]
    site = tmp_path / "site"
    render.write_site({"stories": {}, "front_page": [], "today": {DAY: record}}, now=NOW, site_dir=site,
                      archive_dir=tmp_path / "archive")
    page = (site / "index.html").read_text()
    for text in ("Landing Rockets", "open.spotify.com/search/", "French MPs rejected a censure motion",
                 "class=\"tally\"", "Trump out as President", "big search", "Why foie gras divides",
                 "The Guardian", "Odds come from money bet on Polymarket"):
        assert text in page, text
    french = (site / "fr" / "index.html").read_text()
    assert "Les Décodeurs" in french and "music.apple.com/fr/" in french and "Pourquoi le foie gras" in french


def test_note_lint_covers_the_new_sections():
    result = notes_for(["guardian"])
    assert lint.check_today_notes(result, ["guardian"]) == []
    assert lint.check_today_notes({"notes": []}, ["vote_eu"]) == ["No note for the vote_eu section."]


def test_only_english_sources_when_the_french_edition_is_off():
    names = [name for name, _ in sources.fetch_list()]
    assert "factcheck_en" in names and "xkcd" in names
    assert not [name for name, lang in sources.fetch_list() if lang == "fr"]


def test_songs_card_lists_the_top_three():
    songs = sources.songs(web(), DAY, ctx(), "en")
    songs["items"] = [dict(e, rank=i + 1) for i, e in enumerate(songs["items"] * 4)]   # ten or so, as on Apple
    card = render.today_view({"day": DAY, "sections": {"songs_en": songs}}, "en")[0]
    assert len(card["chart"]) == 3 and len(songs["items"]) > 3


def search_record():
    trends = {"geo": "US", "url": "https://trends.google.com/trending?geo=US", "items": [
        {"query": "big search", "traffic": 2000, "traffic_label": "2,000+", "headline": "Big news",
         "news_url": "https://refused.example/a", "news_source": "Refused",
         "news": [{"title": "Big news", "url": "https://refused.example/a", "source": "Refused"},
                  {"title": "Rust 2.0 released", "url": "https://blog.example.com/rust", "source": "Example Blog"}]},
        {"query": "no news", "traffic": 100, "traffic_label": "100+", "headline": "", "news_url": "",
         "news_source": "", "news": []}]}
    return {"spend_usd": {}, "stories": {}, "front_page": [],
            "today": {DAY: {"day": DAY, "sections": {"trends_en": trends}}}}


def test_each_google_search_becomes_a_summarized_card(tmp_path):
    def handler(request):
        if request.url.host == "blog.example.com":
            return httpx.Response(200, text=ARTICLE_HTML, headers={"content-type": "text/html"})
        return httpx.Response(404, request=request)

    http = httpx.Client(transport=httpx.MockTransport(handler))
    data = search_record()
    claude = FakeClaude([GOOD_ARTICLE])
    assert app.run_trends(http, Summarizer(claude, Budget(data["spend_usd"])), data, now=NOW) is False
    big, none = data["today"][DAY]["sections"]["trends_en"]["items"]
    assert big["summary"]["headline"] == GOOD_ARTICLE["headline"] and big["read"]["source"] == "Example Blog"
    assert "no_summary_reason" in none and "summary" not in none
    prompt = claude.requests[0]["messages"][0]["content"]
    assert '"big search"' in prompt and "the US" in prompt and "Paragraph 3" in prompt
    # Nothing is paid for twice.
    again = FakeClaude([])
    app.run_trends(http, Summarizer(again, Budget(data["spend_usd"])), data, now=NOW)
    assert again.requests == []

    site = tmp_path / "site"
    render.write_site(data, now=NOW, site_dir=site, archive_dir=tmp_path / "archive")
    page = (site / "index.html").read_text()
    assert "Google searches in the US · No. 1" in page and GOOD_ARTICLE["headline"] in page
    assert 'href="https://blog.example.com/rust"' in page and "2,000+ searches" in page
    assert "Google searches in the US · No. 2" in page and "No news article about this search could be read" in page


def test_daily_finds_order_changes_from_day_to_day():
    sections = {
        "xkcd": {"title": "x", "image": "https://imgs.xkcd.com/x.png", "url": "https://xkcd.com/1/"},
        "atlas": {"title": "a", "text": "Some words here.", "place": "Ohio", "url": "https://www.atlasobscura.com/a"},
        "books": {"title": "b", "url": "https://openlibrary.org/b", "author": "A"},
        "conversation_en": {"title": "c", "summary": "Words.", "url": "https://theconversation.com/c"},
        "factcheck_en": {"title": "f", "text": "Words.", "source": "FactCheck.org", "url": "https://factcheck.org/f"},
    }
    kinds = ("xkcd", "atlas", "books", "conversation", "factcheck")
    site = render.Site(NOW)

    def order(day):
        page = site.feed("index.html", [], None, {"day": day, "sections": sections})
        assert all(f'id="{k}"' in page for k in kinds)
        return sorted(kinds, key=lambda k: page.index(f'id="{k}"'))

    assert order("2026-12-23") == order("2026-12-23")
    assert len({tuple(order(f"2026-12-{d:02d}")) for d in range(1, 11)}) > 1


def test_grimper_gives_the_newest_article_and_video():
    article = sources.grimper(web(), DAY, ctx())
    assert article["title"].startswith("Seb Bouin") and article["category"] == "Actualités"   # the issue is skipped
    assert article["lead"].startswith("Seb Bouin s’est offert") and article["image"].endswith("kairo-2.jpg?v=1")
    nxt = sources.grimper(web(), DAY, ctx(seen={article["id"]}))
    assert nxt["title"].startswith("Cochamó")
    video = sources.grimper_video(web(), DAY, ctx())
    assert video["url"].endswith("janja-garnbret-video") and video["image"].endswith("janja-biblio.jpg?v=1")
    with pytest.raises(sources.NothingNew):   # the next video is from November: too old to show
        sources.grimper_video(web(), DAY, ctx(seen={video["id"]}))


@pytest.mark.usefixtures("both_editions")
def test_grimper_cards_in_english_and_french():
    article = sources.grimper(web(), DAY, ctx())
    article["note"] = {"found": True, "headline": "Seb Bouin frees Kairos, the first 9b+ in Asia",
                       "text": "French climber Seb Bouin freed Kairos, his big project in China, after three trips.",
                       "unchecked": False}
    video = sources.grimper_video(web(), DAY, ctx())
    record = {"day": DAY, "sections": {"grimper": article, "grimper_video": video}}
    en = {i["kind"]: i for i in render.today_view(record, "en")}
    assert en["grimper"]["title"] == "Seb Bouin frees Kairos, the first 9b+ in Asia"
    assert "libère Kairos" in str(en["grimper"]["meta"][0]) and en["grimper"]["paragraphs"][0].startswith("French climber")
    assert en["grimper"]["kicker"] == "Climbing news from Grimper" and en["grimper"]["source"] == "Grimper (in French)"
    assert en["grimper_video"]["title"] == video["title"]   # no note yet: Grimper's words
    fr = {i["kind"]: i for i in render.today_view(record, "fr")}
    assert fr["grimper"]["title"] == article["title"] and fr["grimper"]["paragraphs"] == [article["lead"]]
    assert not fr["grimper"].get("untranslated")
    assert not any(k.startswith("grimper") for k in today.english_texts(record))
    # The notes are short: the lead is all there is.
    assert today.note_source("grimper", article)["french_lead"] == article["lead"]
    assert lint.check_today_notes({"notes": [{"section": "grimper", "found": True,
                                              **{k: article["note"][k] for k in ("headline", "text")}}]},
                                  ["grimper"]) == []
