import pytest

from app.agents import pipeline, router_llm
from app.agents.router_rules import route_by_rules

RULE_CASES = [
    ("What was Amazon's revenue in 2024?", "sql"),
    ("Compare Coca-Cola's and J&J's operating cash flow in 2024.", "sql"),
    ("What does Tesla say about the risks of its Cybertruck ramp?", "rag"),
    ("What was Apple's revenue in 2024?", "clarify"),
    ("Will Tesla's revenue grow in 2027?", "clarify"),
    ("Should I buy Amazon stock?", "clarify"),
    ("What was Tesla's revenue in 2022?", "clarify"),
    ("What was the revenue?", "clarify"),
]


@pytest.mark.parametrize("question,expected", RULE_CASES)
def test_rules_router(question, expected):
    assert route_by_rules(question)["route"] == expected


@pytest.mark.xfail(strict=True, reason="keyword rules cannot tell that a stated change plus 'why' needs a number check")
def test_rules_miss_stated_change_plus_why():
    assert route_by_rules("Why did Tesla's automotive gross margin decrease in 2024?")["route"] == "hybrid"


@pytest.mark.parametrize("reply,expected", [
    ("hybrid", "hybrid"),
    ("Route: SQL.", "sql"),
    (" clarify\n", "clarify"),
    ("RAG", "rag"),
])
def test_llm_reply_is_parsed(monkeypatch, reply, expected):
    monkeypatch.setattr(router_llm, "generate", lambda q, system=None: reply)
    assert router_llm.route_by_llm("any question")["route"] == expected


def test_unparseable_llm_reply_is_marked_invalid(monkeypatch):
    monkeypatch.setattr(router_llm, "generate", lambda q, system=None: "I am not sure")
    assert router_llm.route_by_llm("any question")["route"] == "invalid"


def test_llm_failure_is_reported(monkeypatch):
    def fail(q, system=None):
        raise RuntimeError("rate limit")

    monkeypatch.setattr(router_llm, "generate", fail)
    assert router_llm.route_by_llm("any question")["route"] == "error"


def test_pipeline_falls_back_to_rules_when_the_ai_router_fails(monkeypatch):
    monkeypatch.setattr(
        pipeline.router_llm, "route_by_llm", lambda q: {"route": "error", "reason": "rate limit"}
    )
    result = pipeline.ask("What was Apple's revenue in 2024?")
    assert result.route == "clarify"
    assert any("AI router failed" in w for w in result.warnings)
    assert result.sql is None
    assert result.citations == []