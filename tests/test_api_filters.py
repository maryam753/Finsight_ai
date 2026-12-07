from fastapi.testclient import TestClient

import app.api.main as api
from app.api.filters import apply_filters
from app.common.schemas import AskResponse

client = TestClient(api.app)


def _fake(captured):
    def fake(question):
        captured.append(question)
        return AskResponse(request_id="x", route="sql", answer="a", latency_ms=1.0)
    return fake


def test_no_filters_leave_the_question_alone():
    assert apply_filters("What was Tesla revenue in 2024?") == ("What was Tesla revenue in 2024?", "")


def test_company_filter_is_added_when_the_question_names_none():
    q, note = apply_filters("What was revenue in 2024?", ["TSLA"], None)
    assert "Tesla" in q and "company TSLA" in note


def test_year_filter_is_added_when_the_question_names_none():
    q, note = apply_filters("What was Tesla revenue?", None, [2024])
    assert "2024" in q and "fiscal year 2024" in note


def test_filter_is_ignored_when_the_question_already_names_the_entity():
    q, note = apply_filters("What does Tesla say about risks?", ["KO"], None)
    assert q == "What does Tesla say about risks?" and "ignored" in note


def test_api_passes_the_filtered_question_and_adds_a_warning(monkeypatch):
    seen = []
    monkeypatch.setattr(api, "ask", _fake(seen))
    r = client.post("/ask", json={"question": "What was revenue in 2024?", "company_filters": ["tsla"]})
    assert r.status_code == 200
    assert "Tesla" in seen[0]
    assert any(w.startswith("Filters:") for w in r.json()["warnings"])


def test_unknown_ticker_is_rejected():
    assert client.post("/ask", json={"question": "What was revenue?", "company_filters": ["AAPL"]}).status_code == 422


def test_year_outside_the_range_is_rejected():
    assert client.post("/ask", json={"question": "What was revenue?", "fiscal_years": [2027]}).status_code == 422


def test_evaluation_summary_endpoint():
    r = client.get("/evaluation/summary")
    assert r.status_code == 200 and r.json()["gold_set"]["questions"] == 60
