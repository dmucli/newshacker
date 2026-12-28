"""Wikipedia most-read: list filtering, the research call, the run step and the page."""

import json
from datetime import datetime, timezone
from types import SimpleNamespace

import httpx

from newshacker import __main__ as app
from newshacker import config, render, wikitop
from newshacker.budget import Budget, call_cost_usd
from newshacker.summarize import Summarizer

DAY = "2026-12-07"
NOW = datetime(2026, 12, 8, 10, 0, tzinfo=timezone.utc)

TOP = [
    ("Main_Page", 5_000_000), ("Special:Search", 900_000), ("Jane_Doe_(actress)", 800_000),
    ("Bot_Target", 700_000), ("Mercury", 650_000), ("Deaths_in_2026", 600_000), ("Comet_X", 500_000),
]
DESKTOP = {"Jane_Doe_(actress)": (100_000, 650_000, 50_000), "Bot_Target": (690_000, 5_000, 5_000),
           "Mercury": (100_000, 500_000, 50_000), "Comet_X": (150_000, 300_000, 50_000)}
SUMMARIES = {
    "Jane_Doe_(actress)": {"type": "standard", "title": "Jane Doe (actress)", "description": "American actress",
                           "extract": "Jane Doe is an American actress known for stage and film roles.",
                           "thumbnail": {"source": "https://upload.wikimedia.org/jane.jpg"},
                           "content_urls": {"desktop": {"page": "https://en.wikipedia.org/wiki/Jane_Doe_(actress)"}}},
    "Mercury": {"type": "disambiguation", "title": "Mercury", "extract": "Mercury may refer to:"},
    "Comet_X": {"type": "standard", "title": "Comet X", "description": "Comet",
                "extract": "Comet X is a long-period comet discovered in 2025."},
}


def wiki_http():
    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "/top/en.wikipedia/all-access/2026/12/07" in url:
            articles = [{"article": t, "views": v, "rank": i} for i, (t, v) in enumerate(TOP, 1)]
            return httpx.Response(200, json={"items": [{"articles": articles}]})
        if "/top/" in url:
            return httpx.Response(404, json={})
        if "/per-article/" in url and "/all-access/" in url:
            # Two weeks of views ending on the day: flat, then a spike.
            items = [{"timestamp": f"202611{d:02d}00", "views": 1_000} for d in range(24, 31)]
            items += [{"timestamp": f"202612{d:02d}00", "views": 1_000 * d * d} for d in range(1, 8)]
            return httpx.Response(200, json={"items": items})
        if "/per-article/" in url:
            title = request.url.path.split("/user/")[1].split("/")[0]
            title = httpx.URL("https://x/" + title).path[1:]
            access = request.url.path.split("/en.wikipedia/")[1].split("/")[0]
            views = DESKTOP.get(title, (1, 1, 1))[("desktop", "mobile-web", "mobile-app").index(access)]
            return httpx.Response(200, json={"items": [{"views": views}]})
        if "/page/summary/" in url:
            title = httpx.URL(url).path.split("/page/summary/")[1]
            data = SUMMARIES.get(httpx.URL("https://x/" + title).path[1:])
            return httpx.Response(200, json=data) if data else httpx.Response(404, json={})
        if "w/api.php" in url:
            titles = request.url.params["titles"].split("|")
            return httpx.Response(200, json={"query": {"pages": [{"title": t} for t in titles]}})
        return httpx.Response(404)
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_pick_filters_noise_bots_and_disambiguation():
    picked = wikitop.pick(wiki_http(), DAY, n=10)
    assert [a["title"] for a in picked] == ["Jane Doe (actress)", "Comet X"]
    jane = picked[0]
    assert jane["views"] == 800_000 and jane["image"].endswith("jane.jpg")
    assert jane["url"] == "https://en.wikipedia.org/wiki/Jane_Doe_(actress)"


def test_list_not_published_yet():
    assert wikitop.pick(wiki_http(), "2026-12-09") is None


def test_latest_day_is_yesterday():
    assert wikitop.latest_day(NOW) == DAY


GOOD = {
    "headline": "Actress dies at 84 in Los Angeles",
    "why": "Jane Doe died on Sunday at her home in Los Angeles, her family told the Associated Press. "
           "She was 84. Tributes from other actors spread on social media the same day.",
    "about": "Jane Doe was an American actress. She worked on stage in New York before moving to film, "
             "where she appeared in more than 40 productions over five decades.",
    "confidence": "clear",
    "terms": [],
    "sources": [{"url": "https://apnews.com/jane-doe", "label": "Associated Press"},
                {"url": "https://made-up.example.com", "label": "Not searched"}],
}


def response(blocks, stop="tool_use", searches=1):
    usage = SimpleNamespace(input_tokens=20_000, output_tokens=1_000, cache_creation_input_tokens=0,
                            cache_read_input_tokens=0, iterations=None,
                            server_tool_use=SimpleNamespace(web_search_requests=searches))
    return SimpleNamespace(content=blocks, stop_reason=stop, usage=usage, container=None)


def search_block(*urls):
    return SimpleNamespace(type="web_search_tool_result", content=[SimpleNamespace(url=u) for u in urls])


def publish_block(data):
    return SimpleNamespace(type="tool_use", name="publish", input=data)


class FakeResearcher:
    def __init__(self, responses):
        self.responses = list(responses)
        self.requests = []
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self._create))
        self.messages = SimpleNamespace(create=self._create)

    def _create(self, **request):
        self.requests.append(json.loads(json.dumps(request, default=lambda o: "<block>")))
        item = self.responses.pop(0)
        if isinstance(item, dict):  # a plain structured-output answer (the rewrite call)
            return SimpleNamespace(content=[SimpleNamespace(type="text", text=json.dumps(item))],
                                   stop_reason="end_turn", usage=response([]).usage)
        return item


ARTICLE = {"title": "Jane Doe (actress)", "description": "American actress", "views": 800_000,
           "extract": "Jane Doe is an American actress known for stage and film roles."}


def test_research_keeps_only_searched_sources_and_counts_search_cost():
    claude = FakeResearcher([response([search_block("https://apnews.com/jane-doe"), publish_block(dict(GOOD))])])
    spend = {}
    result = Summarizer(claude, Budget(spend)).trending(dict(ARTICLE), DAY)
    assert [s["url"] for s in result["sources"]] == ["https://apnews.com/jane-doe"]
    assert result["unchecked"] is False
    request = claude.requests[0]
    assert request["model"] == config.ARTICLE_MODEL and request["fallbacks"] == "default"
    assert {t.get("name") for t in request["tools"]} == {"web_search", "publish"}
    assert list(spend.values())[0] > 0.01  # tokens plus one search


def test_research_resumes_after_pause_and_nudges_once():
    claude = FakeResearcher([
        response([search_block("https://apnews.com/jane-doe")], stop="pause_turn"),
        response([SimpleNamespace(type="text", text="I found it.")], stop="end_turn", searches=0),
        response([publish_block(dict(GOOD))], searches=0),
    ])
    result = Summarizer(claude, Budget({})).trending(dict(ARTICLE), DAY)
    assert result["headline"] == GOOD["headline"]
    assert len(claude.requests) == 3
    last_messages = claude.requests[2]["messages"]
    assert last_messages[-1]["content"].startswith("Call the publish tool")


def test_sloppy_result_is_rewritten_without_searching_again():
    sloppy = dict(GOOD, why=GOOD["why"] + " Her iconic career was a testament to hard work!")
    claude = FakeResearcher([response([search_block("https://apnews.com/jane-doe"), publish_block(sloppy)]),
                             dict(GOOD)])
    result = Summarizer(claude, Budget({})).trending(dict(ARTICLE), DAY)
    assert result["unchecked"] is False and "testament" not in result["why"]
    assert "tools" not in claude.requests[1]


def test_web_search_cost():
    usage = response([], searches=3).usage
    expected = 20_000 * 2 / 1e6 + 1_000 * 10 / 1e6 + 0.03   # Sonnet: $2 in, $10 out, $10 per 1,000 searches
    assert abs(call_cost_usd("claude-sonnet-5-6", usage) - expected) < 1e-9


def test_run_step_once_per_day_and_page(tmp_path, monkeypatch):
    monkeypatch.setattr(wikitop, "latest_day", lambda now=None: DAY)
    http = wiki_http()
    data = {"stories": {}, "front_page": [], "spend_usd": {}}
    claude = FakeResearcher([response([search_block("https://apnews.com/jane-doe"), publish_block(dict(GOOD))]),
                             response([publish_block(dict(GOOD, headline="Comet passes closest to Earth",
                                                          confidence="likely", sources=[]))], searches=0)])
    assert app.run_wikipedia(http, Summarizer(claude, Budget(data["spend_usd"])), data) is False
    record = data["wikipedia"][DAY]
    assert [a["summary"]["confidence"] for a in record["articles"]] == ["clear", "likely"]

    again = FakeResearcher([])
    app.run_wikipedia(http, Summarizer(again, Budget(data["spend_usd"])), data)
    assert again.requests == []

    render.write_site(data, now=NOW.timestamp(), site_dir=tmp_path / "site", archive_dir=tmp_path / "archive")
    page = (tmp_path / "site" / "index.html").read_text()
    assert "Actress dies at 84 in Los Angeles" in page and "800k views" in page
    assert 'href="https://apnews.com/jane-doe"' in page and "Likely reason" in page
    assert "Most read on Wikipedia · No. 1" in page and "Most read on Wikipedia · No. 2" in page
    assert "How the writing is checked" in (tmp_path / "site" / "about.html").read_text()


def test_falls_back_to_the_day_before_when_yesterday_is_not_out(monkeypatch):
    # Run at 01:00 UTC on the 9th: the list for the 8th is not out yet, the 7th is.
    monkeypatch.setattr(wikitop, "latest_day", lambda now=None: "2026-12-08")
    data = {"stories": {}, "front_page": [], "spend_usd": {}}
    claude = FakeResearcher([response([publish_block(dict(GOOD))], searches=0),
                             response([publish_block(dict(GOOD, headline="Comet passes closest to Earth",
                                                          confidence="likely", sources=[]))], searches=0)])
    app.run_wikipedia(wiki_http(), Summarizer(claude, Budget(data["spend_usd"])), data)
    assert list(data["wikipedia"]) == [DAY]
    assert all("summary" in a for a in data["wikipedia"][DAY]["articles"])

    # Next run, still before the 8th is out: the 7th is already done, nothing to pay for.
    again = FakeResearcher([])
    app.run_wikipedia(wiki_http(), Summarizer(again, Budget(data["spend_usd"])), data)
    assert again.requests == [] and list(data["wikipedia"]) == [DAY]


def test_wikipedia_history_keeps_seven_days(monkeypatch):
    data = {"stories": {}, "front_page": [], "spend_usd": {},
            "wikipedia": {f"2026-11-{d:02d}": {"day": f"2026-11-{d:02d}", "articles": []} for d in range(1, 11)}}
    monkeypatch.setattr(wikitop, "latest_day", lambda now=None: "2026-11-10")
    app.run_wikipedia(wiki_http(), Summarizer(FakeResearcher([]), Budget({})), data)
    assert sorted(data["wikipedia"]) == [f"2026-11-{d:02d}" for d in range(4, 11)]


def test_short_number():
    assert render.short_number(1_234_567) == "1.2M" and render.short_number(800_000) == "800k"
    assert render.short_number(2_000_000) == "2M" and render.short_number(950) == "950"


def test_api_error_stops_wikipedia_without_crashing(monkeypatch):
    import anthropic
    monkeypatch.setattr(wikitop, "latest_day", lambda now=None: DAY)
    request = httpx.Request("POST", "https://api.anthropic.com/v1/messages")
    error = anthropic.BadRequestError("tool not allowed", response=httpx.Response(400, request=request), body=None)

    class Broken(FakeResearcher):
        def _create(self, **request):
            self.requests.append(request)
            raise error

    claude = Broken([])
    data = {"stories": {}, "front_page": [], "spend_usd": {}}
    assert app.run_wikipedia(wiki_http(), Summarizer(claude, Budget({})), data) is False
    assert len(claude.requests) == 1  # stopped after the first error
    assert all("summary" not in a and "failed" not in a for a in data["wikipedia"][DAY]["articles"])


def test_busy_server_is_retried(monkeypatch):
    monkeypatch.setattr(wikitop.time, "sleep", lambda s: None)
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(429 if len(calls) < 3 else 200, json={"ok": True})
    http = httpx.Client(transport=httpx.MockTransport(handler))
    assert wikitop._get(http, "https://wikimedia.org/x").status_code == 200 and len(calls) == 3


def test_one_failing_article_is_skipped():
    inner = wiki_http()

    def handler(request):
        if "Comet_X" in str(request.url) and "/per-article/" in str(request.url):
            return httpx.Response(500)
        return inner.send(request)
    picked = wikitop.pick(httpx.Client(transport=httpx.MockTransport(handler)), DAY)
    assert [a["title"] for a in picked] == ["Jane Doe (actress)"]


def test_refused_list_is_logged_with_code(monkeypatch, capsys):
    monkeypatch.setattr(wikitop, "latest_day", lambda now=None: DAY)
    http = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(403)))
    data = {"stories": {}, "front_page": [], "spend_usd": {}}
    assert app.run_wikipedia(http, Summarizer(FakeResearcher([]), Budget({})), data) is False
    out = capsys.readouterr()
    assert "403 from https://wikimedia.org/" in out.out + out.err and data["wikipedia"] == {}


def test_pages_have_the_theme_switch(tmp_path):
    data = {"stories": {}, "front_page": [], "spend_usd": {}}
    render.write_site(data, now=NOW.timestamp(), site_dir=tmp_path / "site", archive_dir=tmp_path / "archive")
    for page in ("index.html", "about.html"):
        html = (tmp_path / "site" / page).read_text()
        assert 'class="theme-toggle"' in html and "newshacker-theme" in html


EETHA = {"type": "standard", "title": "Eetha", "description": "2026 Indian film by Laxman Utekar",
         "extract": "Eetha is a 2026 Indian Hindi-language musical film. It stars a large cast.",
         "content_urls": {"desktop": {"page": "https://en.wikipedia.org/wiki/Eetha"}}}


def wiki_http_with_indian_film():
    inner = wiki_http()

    def handler(request):
        url = str(request.url)
        if "/top/en.wikipedia/all-access/2026/12/07" in url:
            top = [("Eetha", 900_000)] + TOP
            articles = [{"article": t, "views": v, "rank": i} for i, (t, v) in enumerate(top, 1)]
            return httpx.Response(200, json={"items": [{"articles": articles}]})
        if "/page/summary/Eetha" in url:
            return httpx.Response(200, json=EETHA)
        return inner.send(request)
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_indian_film_pages_are_folded_and_dont_take_a_place():
    picked = wikitop.pick(wiki_http_with_indian_film(), DAY, n=2)
    assert [(a["title"], bool(a.get("folded"))) for a in picked] == [
        ("Eetha", True), ("Jane Doe (actress)", False), ("Comet X", False)]
    # Only English Wikipedia folds them.
    assert wikitop.folded(EETHA, "en") and not wikitop.folded(EETHA, "fr")
    assert not wikitop.folded({"title": "Virat Kohli", "description": "Indian cricketer (born 1988)"})
    assert not wikitop.folded({"title": "Avengers: Doomsday", "description": "Upcoming Marvel Studios film"})


def test_folded_pages_cost_nothing_and_sit_under_the_list(tmp_path, monkeypatch):
    monkeypatch.setattr(wikitop, "latest_day", lambda now=None: DAY)
    data = {"stories": {}, "front_page": [], "spend_usd": {}}
    claude = FakeResearcher([response([publish_block(dict(GOOD))], searches=0),
                             response([publish_block(dict(GOOD, headline="Comet passes closest to Earth",
                                                          confidence="likely", sources=[]))], searches=0)])
    app.run_wikipedia(wiki_http_with_indian_film(), Summarizer(claude, Budget(data["spend_usd"])), data)
    assert len(claude.requests) == 2  # Eetha was not sent to Claude
    # A day stored before the rule existed: no "folded" flag, but the page still folds it.
    data["wikipedia"]["2026-12-06"] = {"day": "2026-12-06", "articles": [dict(EETHA, views=5, url="u")]}
    render.write_site(data, now=NOW.timestamp(), site_dir=tmp_path / "site", archive_dir=tmp_path / "archive")
    page = (tmp_path / "site" / "index.html").read_text()
    cards, folded = page.split('<details class="folded">')
    assert "Jane Doe" in cards and "Eetha" not in cards
    assert "Indian film and TV: 1 hidden" in folded and "Eetha" in folded and "900k views" in folded
    shown, hidden = render.Site(NOW.timestamp()).wiki_views(data["wikipedia"]["2026-12-06"])
    assert shown == [] and [a["title"] for a in hidden] == ["Eetha"]


def test_trend_and_sparkline(tmp_path, monkeypatch):
    values = wikitop.trend(wiki_http(), "Jane_Doe_(actress)", DAY)
    assert len(values) == 14 and values[0] == 1_000 and values[-1] == 49_000

    monkeypatch.setattr(wikitop, "latest_day", lambda now=None: DAY)
    data = {"stories": {}, "front_page": [], "spend_usd": {},
            "wikipedia": {"2026-12-06": {"day": "2026-12-06", "articles": [
                {"title": "Old", "key": "Old_page", "views": 5, "url": "u", "summary": None}]}}}
    claude = FakeResearcher([response([publish_block(dict(GOOD))], searches=0),
                             response([publish_block(dict(GOOD, headline="Comet passes closest to Earth",
                                                          confidence="likely", sources=[]))], searches=0)])
    app.run_wikipedia(wiki_http(), Summarizer(claude, Budget(data["spend_usd"])), data)
    assert all(len(a["trend"]) == 14 for r in data["wikipedia"].values() for a in r["articles"])

    render.write_site(data, now=NOW.timestamp(), site_dir=tmp_path / "site", archive_dir=tmp_path / "archive")
    page = (tmp_path / "site" / "index.html").read_text()
    assert '<svg class="spark"' in page and "Views per day over 14 days: 1k on the first day, 49k on the last" in page
    assert render.sparkline([0, 0, 0]) is None and render.sparkline([5]) is None


def test_pick_skips_pages_explained_recently():
    picked = wikitop.pick(wiki_http(), DAY, n=10, skip={"Jane_Doe_(actress)"})
    assert [a["title"] for a in picked] == ["Comet X"]


def test_pages_explained_in_the_past_30_days_give_way():
    data = {"wikipedia": {"2026-12-01": {"day": "2026-12-01", "articles": [
                {"key": "Jane_Doe_(actress)"}, {"key": "Folded_Film", "folded": True}]}},
            "wikipedia_shown": {"Comet_X": "2026-11-20", "Old_Page": "2026-10-01", "Same_Day": DAY}}
    assert app.recently_explained(data, "en", DAY) == {"Jane_Doe_(actress)", "Comet_X"}
    app.remember_explained(data, "en", {"day": DAY, "articles": [{"key": "Mercury"}, {"key": "Eetha", "folded": True}]})
    shown = data["wikipedia_shown"]
    assert shown["Mercury"] == DAY and "Eetha" not in shown and "Old_Page" not in shown and "Comet_X" in shown


def test_run_step_skips_yesterdays_pages(monkeypatch):
    monkeypatch.setattr(wikitop, "latest_day", lambda now=None: DAY)
    data = {"stories": {}, "front_page": [], "spend_usd": {},
            "wikipedia": {"2026-12-06": {"day": "2026-12-06", "articles": [
                {"key": "Jane_Doe_(actress)", "title": "Jane Doe (actress)", "summary": {}}]}}}
    claude = FakeResearcher([response([publish_block(dict(GOOD, headline="Comet passes closest to Earth",
                                                          confidence="likely", sources=[]))], searches=0)])
    app.run_wikipedia(wiki_http(), Summarizer(claude, Budget(data["spend_usd"])), data)
    assert [a["key"] for a in data["wikipedia"][DAY]["articles"]] == ["Comet_X"]
    assert data["wikipedia_shown"] == {"Comet_X": DAY}
