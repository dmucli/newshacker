from types import SimpleNamespace

from newshacker import config
from newshacker.budget import Budget, call_cost_usd, today


def usage(i=6000, o=1500, written=0, read=0, iterations=None):
    return SimpleNamespace(input_tokens=i, output_tokens=o, cache_creation_input_tokens=written,
                           cache_read_input_tokens=read, iterations=iterations)


def test_cost_matches_spec_estimate():
    # SPEC.md: an Opus article call (6.5k in, 1.5k out) costs about $0.056.
    assert abs(call_cost_usd("claude-opus-5-5", usage(6500, 1500)) - 0.056) < 0.001


def test_cache_pricing():
    assert call_cost_usd("claude-opus-5-5", usage(0, 0, read=1_000_000)) == 0.4


def test_fallback_iterations_priced_per_model():
    its = [SimpleNamespace(model="claude-opus-5-5", input_tokens=1000, output_tokens=0),
           SimpleNamespace(model="claude-opus-4-8", input_tokens=1000, output_tokens=1000)]
    assert abs(call_cost_usd("claude-opus-5-5", usage(iterations=its)) - (0.004 + 0.005 + 0.025)) < 1e-9


def test_cap():
    spend = {}
    budget = Budget(spend, cap_eur=1.0)
    assert budget.can_afford_call()
    spend[today()] = 1.0 / config.EUR_PER_USD - config.WORST_CASE_CALL_USD + 0.01
    assert not budget.can_afford_call()
