"""Track API spend per day and refuse calls past the daily cap."""

from __future__ import annotations

from datetime import datetime, timezone

from . import config


def today() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def call_cost_usd(model: str, usage) -> float:
    """Cost of one API response, from its usage numbers.

    When a refusal fallback ran, usage.iterations lists each model's share.
    """
    iterations = getattr(usage, "iterations", None) or []
    parts = [(getattr(it, "model", None) or model, it) for it in iterations] or [(model, usage)]
    total = 0.0
    for part_model, part in parts:
        price_in, price_out = config.PRICES_USD_PER_MTOK.get(part_model, config.PRICES_USD_PER_MTOK[model])
        fresh = getattr(part, "input_tokens", 0) or 0
        written = getattr(part, "cache_creation_input_tokens", 0) or 0
        read = getattr(part, "cache_read_input_tokens", 0) or 0
        out = getattr(part, "output_tokens", 0) or 0
        total += (fresh + 1.25 * written + 0.1 * read) * price_in / 1e6 + out * price_out / 1e6
    server_tools = getattr(usage, "server_tool_use", None)
    searches = getattr(server_tools, "web_search_requests", 0) or 0
    return total + searches * config.WEB_SEARCH_USD_PER_SEARCH


class Budget:
    def __init__(self, spend_by_day: dict[str, float], cap_eur: float = config.DAILY_CAP_EUR):
        self.spend_by_day = spend_by_day
        self.cap_usd = cap_eur / config.EUR_PER_USD

    @property
    def spent_today_usd(self) -> float:
        return self.spend_by_day.get(today(), 0.0)

    def can_afford_call(self) -> bool:
        return self.spent_today_usd + config.WORST_CASE_CALL_USD <= self.cap_usd

    def record(self, model: str, usage) -> float:
        cost = call_cost_usd(model, usage)
        day = today()
        self.spend_by_day[day] = round(self.spend_by_day.get(day, 0.0) + cost, 6)
        return cost
