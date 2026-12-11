"""Is an update due? The page updates at fixed times in Paris (config.UPDATE_TIMES).

GitHub's schedule only knows UTC, can start late, and sometimes skips a run. So
the workflow tries several times around each update time, and this check makes
sure only the first try after each time does the work:

    python -m newshacker.schedule      prints due=true or due=false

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


def main() -> int:
    last = None
    if config.STATE_FILE.exists():
        last = json.loads(config.STATE_FILE.read_text()).get("last_update")
    now = datetime.now(timezone.utc)
    answer = due(now, last)
    slot = latest_slot(now)
    print(f"Latest update time: {slot:%Y-%m-%d %H:%M %Z}. Last update: "
          + (time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime(last)) if last else "never")
          + f". Due: {'yes' if answer else 'no'}.")
    output = os.environ.get("GITHUB_OUTPUT")
    if output:
        with open(output, "a") as handle:
            handle.write(f"due={'true' if answer else 'false'}\n")
    else:
        print(f"due={'true' if answer else 'false'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
