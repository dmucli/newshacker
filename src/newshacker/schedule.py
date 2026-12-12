"""Is an update due? The page updates at fixed times in Paris (config.UPDATE_TIMES).

GitHub's schedule only knows UTC, can start late, and sometimes skips a run. So
the workflow tries several times around each update time, and this check makes
sure only the first try after each time does the work:

    python -m newshacker.schedule          prints due=true or due=false
    python -m newshacker.schedule tick     for the Timer workflow: prints wait=<seconds>
                                           (0 means now), or wait=none if the next
                                           update time is for a later tick

An update is due when the latest update time has come (a few minutes early is
fine, so the page is ready on the hour) and the last update finished before it.
Only standard-library imports, so it runs without installing anything.
"""

from __future__ import annotations

import json
import os
import sys
import time
from datetime import datetime, time as clock, timedelta, timezone
from zoneinfo import ZoneInfo

from . import config


def latest_slot(now: datetime) -> datetime:
    """The most recent update time that has come, counting the few minutes' head start."""
    zone = ZoneInfo(config.UPDATE_TIMEZONE)
    local = now.astimezone(zone)
    early = timedelta(minutes=config.UPDATE_EARLY_MINUTES)
    slots = []
    for days_back in (0, 1):
        day = (local - timedelta(days=days_back)).date()
        for text in config.UPDATE_TIMES:
            hour, minute = (int(part) for part in text.split(":"))
            slot = datetime.combine(day, clock(hour, minute), zone)
            if slot - early <= local:
                slots.append(slot)
    return max(slots)


def due(now: datetime, last_update: float | None) -> bool:
    if last_update is None:
        return True
    start = latest_slot(now) - timedelta(minutes=config.UPDATE_EARLY_MINUTES)
    return datetime.fromtimestamp(last_update, timezone.utc) < start


def next_try(now: datetime) -> datetime:
    """When the next update time opens (the few minutes' head start included), after now."""
    zone = ZoneInfo(config.UPDATE_TIMEZONE)
    local = now.astimezone(zone)
    early = timedelta(minutes=config.UPDATE_EARLY_MINUTES)
    opens = []
    for days_ahead in (0, 1):
        day = (local + timedelta(days=days_ahead)).date()
        for text in config.UPDATE_TIMES:
            hour, minute = (int(part) for part in text.split(":"))
            start = datetime.combine(day, clock(hour, minute), zone) - early
            if start > local:
                opens.append(start)
    return min(opens)


def seconds_to_wait(now: datetime, last_update: float | None, within_minutes: int) -> int | None:
    """For the Timer workflow, which wakes up every 2 hours: when to start an update.

    0 if one is due now (a missed or failed update is retried at once). Otherwise the
    seconds until the next update time opens, plus a minute to be safely past it, if
    that comes within the next within_minutes. None if a later tick will be closer.
    """
    if due(now, last_update):
        return 0
    wait = next_try(now) - now + timedelta(minutes=1)
    if wait <= timedelta(minutes=within_minutes):
        return int(wait.total_seconds())
    return None


def _write_output(line: str) -> None:
    output = os.environ.get("GITHUB_OUTPUT")
    if output:
        with open(output, "a") as handle:
            handle.write(line + "\n")
    else:
        print(line)


def tick(now: datetime, last: float | None) -> None:
    within = int(os.environ.get("TICK_WINDOW_MINUTES", "130"))
    wait = seconds_to_wait(now, last, within)
    if wait is None:
        print(f"Next update time opens at {next_try(now):%Y-%m-%d %H:%M %Z}: a later tick will start it.")
        _write_output("wait=none")
    else:
        start = now + timedelta(seconds=wait)
        print(f"Starting an update at {start.astimezone(ZoneInfo(config.UPDATE_TIMEZONE)):%Y-%m-%d %H:%M %Z}"
              f" (in {wait // 60} minutes).")
        _write_output(f"wait={wait}")


def main() -> int:
    last = None
    if config.STATE_FILE.exists():
        last = json.loads(config.STATE_FILE.read_text()).get("last_update")
    now = datetime.now(timezone.utc)
    if sys.argv[1:] == ["tick"]:
        tick(now, last)
        return 0
    answer = due(now, last)
    slot = latest_slot(now)
    print(f"Latest update time: {slot:%Y-%m-%d %H:%M %Z}. Last update: "
          + (time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime(last)) if last else "never")
          + f". Due: {'yes' if answer else 'no'}.")
    _write_output(f"due={'true' if answer else 'false'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
