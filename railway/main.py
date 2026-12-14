"""Railway cron job: start the "Update page" workflow on GitHub at 7:00 and 19:00 Paris time.

GitHub's own scheduler runs late or not at all on quiet repositories, but a
workflow started through GitHub's API starts within seconds. So Railway keeps
the time and GitHub does the work, as before.

Railway's cron only knows UTC, and Paris is UTC+1 in winter and UTC+2 in
summer. The job runs at both possible hours (RAILWAY_CRON) and starts the
workflow only on the one that matches Paris time.

Settings (Railway → the service → Variables):
    GITHUB_TOKEN   required: a fine-grained token with "Actions: Read and write"
                   on this repository only
    GITHUB_REPO    optional, default dmucli/newshacker

Run `python main.py --now` to start the workflow whatever the time, as a test.
Only standard-library imports, plus the tzdata package for the time zone.
"""

from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request
from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

UPDATE_TIMES = ("07:00", "19:00")       # keep in step with UPDATE_TIMES in src/newshacker/config.py
ZONE = ZoneInfo("Europe/Paris")
RAILWAY_CRON = "0 5,6,17,18 * * *"      # paste this into Railway's Cron Schedule setting
EARLY = timedelta(minutes=10)           # Railway may start a little early or late
LATE = timedelta(minutes=50)
WORKFLOW = "update.yml"


def is_update_time(now: datetime) -> bool:
    local = now.astimezone(ZONE)
    for day_shift in (-1, 0, 1):
        day = (local + timedelta(days=day_shift)).date()
        for text in UPDATE_TIMES:
            hour, minute = (int(part) for part in text.split(":"))
            slot = datetime.combine(day, time(hour, minute), ZONE)
            if slot - EARLY <= local < slot + LATE:
                return True
    return False


def start_workflow(token: str, repo: str) -> None:
    request = urllib.request.Request(
        f"https://api.github.com/repos/{repo}/actions/workflows/{WORKFLOW}/dispatches",
        data=json.dumps({"ref": "main", "inputs": {"source": "clock"}}).encode(),
        method="POST",
        headers={
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {token}",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "newshacker-clock",
        },
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        if response.status != 204:
            raise RuntimeError(f"GitHub answered {response.status}")


def main(argv: list[str]) -> int:
    now = datetime.now(timezone.utc)
    local = now.astimezone(ZONE)
    if "--now" not in argv and not is_update_time(now):
        print(f"{local:%Y-%m-%d %H:%M %Z}: not an update time, nothing to do.")
        return 0
    token = os.environ.get("GITHUB_TOKEN", "").strip()
    if not token:
        print("GITHUB_TOKEN is not set. Add it under Variables in Railway.")
        return 1
    repo = os.environ.get("GITHUB_REPO", "dmucli/newshacker").strip()
    try:
        start_workflow(token, repo)
    except urllib.error.HTTPError as error:
        hint = {401: "the token is wrong or has expired",
                403: "the token lacks \"Actions: Read and write\" on this repository",
                404: "the repository name or the token's repository access is wrong"}
        print(f"GitHub refused ({error.code}): {hint.get(error.code, error.reason)}.")
        return 1
    except (urllib.error.URLError, RuntimeError) as error:
        print(f"Could not reach GitHub: {error}")
        return 1
    print(f"{local:%Y-%m-%d %H:%M %Z}: started the Update page workflow on {repo}.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
