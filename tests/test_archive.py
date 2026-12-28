from newshacker import archive, render

DAY = 1_765_195_200  # 2025-12-08 12:00 UTC


def story(i, last_seen, score=10, **extra):
    return {"id": i, "title": f"Story {i}", "url": f"https://example.com/{i}",
            "hn_url": f"https://news.ycombinator.com/item?id={i}", "score": score, "comments": 3,
            "time": DAY - 3600, "last_seen": last_seen, **extra}


def test_update_keeps_best_rank_and_stories_that_dropped_off(tmp_path):
    data = {"front_page": [2, 1], "stories": {"1": story(1, DAY), "2": story(2, DAY)}}
    archive.update(data, DAY, tmp_path)
    # Later the same day: story 1 moves to the top, story 2 drops off, story 3 arrives.
    data = {"front_page": [1, 3], "stories": {"1": story(1, DAY + 60), "2": story(2, DAY),
                                               "3": story(3, DAY + 60)}}
    archive.update(data, DAY + 60, tmp_path)
    record = archive.load_day("2025-12-08", tmp_path)
    assert {k: v["best_rank"] for k, v in record["stories"].items()} == {"1": 1, "2": 1, "3": 2}
    assert [s["id"] for s in archive.ordered(record)][:2] in ([1, 2], [2, 1])


def test_old_stories_stay_out_of_today(tmp_path):
    data = {"front_page": [], "stories": {"9": story(9, DAY - 2 * 86400)}}
    archive.update(data, DAY, tmp_path)
    assert archive.load_day("2025-12-08", tmp_path)["stories"] == {}


def test_site_has_day_pages_and_links(tmp_path):
    archive_dir, site = tmp_path / "archive", tmp_path / "site"
    for offset in (0, 1):
        data = {"front_page": [1], "stories": {"1": story(1, DAY + offset * 86400)}}
        archive.update(data, DAY + offset * 86400, archive_dir)
    state = {"front_page": [1], "stories": {"1": story(1, DAY + 86400)}}
    render.write_site(state, now=DAY + 86400, site_dir=site, archive_dir=archive_dir)

    # Only yesterday gets a page; today is the front page.
    assert not (site / "archive" / "2025-12-09.html").exists()
    yesterday = (site / "archive" / "2025-12-08.html").read_text()
    assert "Monday 8 December 2025" in yesterday and 'href="../index.html"' in yesterday   # back to the latest
    assert 'href="../../icon.svg"' not in yesterday and 'href="../icon.svg"' in yesterday
    assert "url=2025-12-08.html" in (site / "archive" / "index.html").read_text()   # old links land on yesterday
    front = (site / "index.html").read_text()
    assert 'href="archive/2025-12-08.html">Yesterday<' in front and 'href="saved.html"' in front


def test_only_yesterday_gets_a_page(tmp_path):
    archive_dir, site = tmp_path / "archive", tmp_path / "site"
    for offset in range(4):
        when = DAY + offset * 86400
        archive.update({"front_page": [1], "stories": {"1": story(1, when)}}, when, archive_dir)
    render.write_site({"front_page": [1], "stories": {"1": story(1, DAY + 3 * 86400)}}, now=DAY + 3 * 86400,
                      site_dir=site, archive_dir=archive_dir)
    assert sorted(p.name for p in (site / "archive").iterdir()) == ["2025-12-10.html", "index.html"]
    assert len(archive.days(archive_dir)) == 4   # the data stays a week, so nothing is shown twice


def test_only_last_seven_days_are_kept(tmp_path):
    for offset in range(10):
        when = DAY + offset * 86400
        archive.update({"front_page": [1], "stories": {"1": story(1, when)}}, when, tmp_path)
    kept = archive.days(tmp_path)
    assert len(kept) == 7
    assert kept[0] == "2025-12-17" and kept[-1] == "2025-12-11"
