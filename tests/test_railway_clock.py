"""The Railway job starts the GitHub workflow at 7:00 and 19:00 Paris time, and only then."""

import importlib.util
import io
import json
import urllib.error
from datetime import datetime, timezone

import pytest

from newshacker import config

spec = importlib.util.spec_from_file_location("railway_clock", config.ROOT / "railway" / "main.py")
clock = importlib.util.module_from_spec(spec)
spec.loader.exec_module(clock)


def utc(text):
    return datetime.fromisoformat(text).replace(tzinfo=timezone.utc)


def test_same_times_as_the_site():
    assert clock.UPDATE_TIMES == config.UPDATE_TIMES


@pytest.mark.parametrize("day", ["2026-01-15", "2026-07-15", "2026-03-29", "2026-10-25"])
def test_one_start_per_update_time_in_every_season(day):
    """Of the cron hours, exactly two match Paris time, one morning and one evening."""
    minute, hours = clock.RAILWAY_CRON.split()[:2]
    starts = [h for h in map(int, hours.split(",")) if clock.is_update_time(utc(f"{day}T{h:02d}:{int(minute):02d}"))]
    assert len(starts) == 2, (day, starts)
    assert starts[0] < 12 < starts[1]


def test_a_little_early_or_late_is_fine():
    assert clock.is_update_time(utc("2026-12-14T05:55"))      # 6:55 Paris
    assert clock.is_update_time(utc("2026-12-14T06:40"))      # 7:40 Paris
    assert not clock.is_update_time(utc("2026-12-14T05:00"))  # 6:00 Paris
    assert not clock.is_update_time(utc("2026-12-14T17:00"))  # 18:00 Paris


class FakeResponse(io.BytesIO):
    status = 204

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def test_starts_the_workflow(monkeypatch, capsys):
    sent = []
    monkeypatch.setenv("GITHUB_TOKEN", "test-token")
    monkeypatch.delenv("GITHUB_REPO", raising=False)
    monkeypatch.setattr(clock.urllib.request, "urlopen",
                        lambda request, timeout: sent.append(request) or FakeResponse())
    assert clock.main(["--now"]) == 0
    request = sent[0]
    assert request.full_url == "https://api.github.com/repos/dmucli/newshacker/actions/workflows/update.yml/dispatches"
    assert request.get_header("Authorization") == "Bearer test-token"
    assert json.loads(request.data) == {"ref": "main", "inputs": {"source": "clock"}}
    assert "started" in capsys.readouterr().out


def test_explains_a_refusal(monkeypatch, capsys):
    def refuse(request, timeout):
        raise urllib.error.HTTPError(request.full_url, 403, "Forbidden", {}, None)
    monkeypatch.setenv("GITHUB_TOKEN", "test-token")
    monkeypatch.setattr(clock.urllib.request, "urlopen", refuse)
    assert clock.main(["--now"]) == 1
    assert "Actions: Read and write" in capsys.readouterr().out


def test_needs_a_token(monkeypatch, capsys):
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    assert clock.main(["--now"]) == 1
    assert "GITHUB_TOKEN" in capsys.readouterr().out
