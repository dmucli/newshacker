"""One feed: Hacker News, Wikipedia and the daily features woven together."""

from newshacker import render


def kinds(entries):
    return "".join({"hn": "H", "wiki": "W", "today": "T"}[e["kind"]] for e in entries)


def test_mix_spreads_every_source_and_keeps_each_order():
    entries = render.mix(("hn", list(range(30)), 0), ("wiki", list(range(10)), 0.5), ("today", list(range(7)), 0.8))
    assert len(entries) == 47
    for kind in ("hn", "wiki", "today"):
        assert [e["rank"] for e in entries if e["kind"] == kind] == sorted(e["rank"] for e in entries if e["kind"] == kind)
    order = kinds(entries)
    assert order.startswith("HH") and "W" in order[:4] and "T" in order[:7]
    assert "WW" not in order and "TT" not in order and "HHH" not in order
    # Wikipedia and the features reach the end of the feed, not only the top.
    assert "W" in order[-8:] and "T" in order[-8:]


def test_mix_with_missing_sources():
    assert kinds(render.mix(("hn", [1, 2], 0), ("wiki", [], 0.5), ("today", [], 0.8))) == "HH"
    assert kinds(render.mix(("hn", [], 0), ("wiki", [1, 2], 0.5), ("today", [1], 0.8))) in ("WTW", "WWT", "TWW")
    assert render.mix() == []


def test_day_pages_show_the_wikipedia_list_published_that_day(tmp_path):
    data = {"stories": {}, "front_page": [], "today": {"2026-12-08": {"day": "2026-12-08", "sections": {}},
                                                       "2026-12-09": {"day": "2026-12-09", "sections": {}}},
            "wikipedia": {"2026-12-07": {"day": "2026-12-07", "articles": [
                {"title": "Jane Doe", "key": "Jane_Doe", "views": 5, "url": "https://en.wikipedia.org/wiki/Jane_Doe"}]}}}
    site = tmp_path / "site"
    render.write_site(data, now=1_796_800_000, site_dir=site, archive_dir=tmp_path / "archive")
    day = (site / "archive" / "2026-12-08.html").read_text()
    assert "Jane Doe" in day and "Tuesday 8 December 2026" in day
    assert "url=2026-12-08.html" in (site / "archive" / "index.html").read_text()   # yesterday
    assert not (site / "archive" / "2026-12-09.html").exists()
    assert "url=../index.html" in (site / "wikipedia" / "index.html").read_text()


def test_mix_spreads_four_sources_without_two_of_a_kind_in_a_row():
    entries = render.mix(("hn", list(range(20)), 0), ("today", list(range(15)), 0.15),
                         ("trend", list(range(5)), 0.35), ("wiki", list(range(5)), 0.6))
    assert len(entries) == 45
    order = "".join({"hn": "H", "wiki": "W", "today": "T", "trend": "G"}[e["kind"]] for e in entries)
    assert "HHH" not in order and "TT" not in order and "WW" not in order and "GG" not in order
    for kind in ("hn", "wiki", "today", "trend"):
        assert [e["rank"] for e in entries if e["kind"] == kind] == sorted(e["rank"] for e in entries if e["kind"] == kind)
    # Every source reaches the bottom third, and the daily finds aren't piled up at the end.
    tail = order[-15:]
    assert all(k in tail for k in "HTW") and tail.count("T") <= 8


def test_mix_varies_from_day_to_day_but_keeps_each_order():
    streams = (("hn", list(range(20)), 0), ("today", list(range(15)), 0.15),
               ("trend", list(range(5)), 0.35), ("wiki", list(range(5)), 0.6))
    orders = set()
    for day in ("2026-12-27", "2026-12-28", "2026-12-29"):
        entries = render.mix(*streams, seed=day)
        assert entries == render.mix(*streams, seed=day)
        for kind in ("hn", "today", "trend", "wiki"):
            assert [e["view"] for e in entries if e["kind"] == kind] == list(range(len(dict((k, v) for k, v, _ in streams)[kind])))
        order = "".join({"hn": "H", "wiki": "W", "today": "T", "trend": "G"}[e["kind"]] for e in entries)
        assert "HHH" not in order and "TT" not in order and "WW" not in order and "GG" not in order
        orders.add(order)
    assert len(orders) == 3
