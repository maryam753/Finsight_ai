from types import SimpleNamespace

from app.common import llm
from app.common.schemas import AskResponse


def test_usage_is_added_up_and_reset():
    llm.reset_usage()
    llm._record(SimpleNamespace(prompt_tokens=10, completion_tokens=5, total_tokens=15))
    llm._record(SimpleNamespace(prompt_tokens=20, completion_tokens=1, total_tokens=21))
    u = llm.get_usage()
    assert (u["calls"], u["prompt_tokens"], u["completion_tokens"], u["total_tokens"]) == (2, 30, 6, 36)
    llm.reset_usage()
    assert llm.get_usage()["calls"] == 0


def test_missing_usage_object_is_ignored():
    llm.reset_usage()
    llm._record(None)
    assert llm.get_usage()["calls"] == 0


def test_cost_uses_the_configured_prices(monkeypatch):
    monkeypatch.setattr(llm, "PRICE_PER_M_INPUT", 1.0)
    monkeypatch.setattr(llm, "PRICE_PER_M_OUTPUT", 2.0)
    llm.reset_usage()
    llm._record(SimpleNamespace(prompt_tokens=1_000_000, completion_tokens=500_000, total_tokens=1_500_000))
    assert llm.get_usage()["cost_usd"] == 2.0
    llm.reset_usage()


def test_cost_is_zero_without_prices():
    llm.reset_usage()
    llm._record(SimpleNamespace(prompt_tokens=100, completion_tokens=100, total_tokens=200))
    assert llm.get_usage()["cost_usd"] == 0.0
    llm.reset_usage()


def test_response_fields_are_optional():
    r = AskResponse(request_id="x", route="sql", answer="a", latency_ms=1.0)
    assert r.model is None and r.app_version is None and r.usage is None
