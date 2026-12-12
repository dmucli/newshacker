"""Updates at 7:00 and 19:00 Paris time, whatever GitHub's UTC clock and its delays do."""

import re
from datetime import datetime, timezone
from pathlib import Path

from newshacker import config, schedule


def utc(text):
    return datetime.fromisoformat(text).replace(tzinfo=timezone.utc)


def stamp(text):
    return utc(text).timestamp()


def test_winter_and_summer_times():
    # Winter: Paris is UTC+1, so 7:00 in Paris is 6:00 UTC.
    assert schedule.latest_slot(utc("2026-12-11T05:52")).strftime("%H:%M %Z") == "07:00 CET"
    # Summer: Paris is UTC+2, so 7:00 in Paris is 5:00 UTC.
    assert schedule.latest_slot(utc("2026-07-11T04:52")).strftime("%H:%M %Z") == "07:00 CEST"
    # Just after midnight, the latest slot is the evening before.
    assert schedule.latest_slot(utc("2026-12-11T00:30")).strftime("%d %H:%M") == "10 19:00"


def test_only_the_first_try_after_each_time_runs():
    last_evening = stamp("2026-12-10T17:53")          # the 19:00 update (18:53 Paris)
    assert schedule.due(utc("2026-12-11T04:52"), last_evening) is False   # 5:52 Paris: too early
    assert schedule.due(utc("2026-12-11T05:52"), last_evening) is True    # 6:52 Paris: go
    this_morning = stamp("2026-12-11T05:55")
    assert schedule.due(utc("2026-12-11T06:22"), this_morning) is False   # the backup try stops
    assert schedule.due(utc("2026-12-11T16:52"), this_morning) is False   # 17:52 Paris
    assert schedule.due(utc("2026-12-11T17:52"), this_morning) is True    # 18:52 Paris


def test_a_skipped_try_is_caught_by_the_backup():
    last_evening = stamp("2026-12-10T17:53")
    assert schedule.due(utc("2026-12-11T06:22"), last_evening) is True    # 7:22 Paris


def test_first_run_ever():
    assert schedule.due(utc("2026-12-11T12:00"), None) is True


def test_cron_lines_cover_both_seasons():
    """Each update time gets at least two tries in winter and in summer, and none come too early."""
    workflow = (config.ROOT / ".github" / "workflows" / "update.yml").read_text()
    tries = []
    for minute, hours in re.findall(r'cron: "(\d+) ([\d,]+) \* \* \*"', workflow):
        tries += [(int(h), int(minute)) for h in hours.split(",")]
    for day in ("2026-01-15", "2026-07-15"):
        hits = {}
        for hour, minute in tries:
            now = utc(f"{day}T{hour:02d}:{minute:02d}")
            slot = schedule.latest_slot(now)
            minutes_after = (now - slot).total_seconds() / 60
            if -config.UPDATE_EARLY_MINUTES <= minutes_after <= 60:
                hits.setdefault(slot.strftime("%H:%M"), []).append(minutes_after)
        assert sorted(hits) == ["07:00", "19:00"], day
        assert all(len(v) >= 2 and min(v) < 0 for v in hits.values()), (day, hits)


def test_timer_tick_waits_for_the_next_time_when_it_comes_before_the_next_tick():
    last_evening = stamp("2026-12-10T17:53")
    # 5:30 Paris, next try at 6:50 Paris (5:50 UTC): 80 minutes away, within the 130-minute window.
    # The timer waits until a minute after the try opens, to be safely past it.
    assert schedule.seconds_to_wait(utc("2026-12-11T04:30"), last_evening, 130) == 81 * 60
    # 3:00 Paris: the next try is too far off; the next tick will handle it.
    assert schedule.seconds_to_wait(utc("2026-12-11T02:00"), last_evening, 130) is None


def test_timer_tick_starts_an_overdue_update_right_away():
    last_evening = stamp("2026-12-10T17:53")
    # 9:00 Paris and the 7:00 update never happened (GitHub skipped it, or it failed).
    assert schedule.seconds_to_wait(utc("2026-12-11T08:00"), last_evening, 130) == 0


def test_timer_tick_after_this_mornings_update_looks_at_the_evening():
    this_morning = stamp("2026-12-11T05:55")
    assert schedule.seconds_to_wait(utc("2026-12-11T08:00"), this_morning, 130) is None
    # 17:10 Paris: the 19:00 try opens at 18:50 Paris, 100 minutes away.
    assert schedule.seconds_to_wait(utc("2026-12-11T16:10"), this_morning, 130) == 101 * 60


def test_timer_tick_across_midnight_and_summer_time():
    last_evening = stamp("2026-07-10T16:53")
    # Summer, 5:30 Paris is 3:30 UTC; the try opens at 6:50 Paris (4:50 UTC).
    assert schedule.seconds_to_wait(utc("2026-07-11T03:30"), last_evening, 130) == 81 * 60
