import os

from fastapi.testclient import TestClient

import app.api.main as api
from app.common.schemas import AskResponse

client = TestClient(api.app)


def test_question_too_short_is_rejected():
    assert client.post("/ask", json={"question": "hi"}).status_code == 422


def test_missing_question_is_rejected():
    assert client.post("/ask", json={}).status_code == 422


def test_internal_error_hides_details(monkeypatch):
    def boom(question):
        raise RuntimeError("secret detail /Users/someone/data.duckdb")

    monkeypatch.setattr(api, "ask", boom)
    r = client.post("/ask", json={"question": "What was Tesla revenue in 2024?"})
    assert r.status_code == 500
    assert "secret detail" not in r.text
    assert "/Users" not in r.text


def test_ask_returns_the_documented_fields(monkeypatch):
    stub = AskResponse(request_id="x", route="sql", answer="ok", latency_ms=1.0)
    monkeypatch.setattr(api, "ask", lambda q: stub)
    r = client.post("/ask", json={"question": "What was Tesla revenue in 2024?"})
    assert r.status_code == 200
    for field in ("request_id", "route", "answer", "sql", "calculations",
                  "citations", "tool_trace", "warnings", "latency_ms"):
        assert field in r.json()


def test_health_reports_counts_and_hides_secrets():
    r = client.get("/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert body["database"]["chunks"] > 0
    assert (os.getenv("GROQ_API_KEY") or "no-key-set") not in r.text
    assert "/Users" not in r.text
def test_api_uses_the_graph():
    from app.agents import graph

    assert api.ask is graph.ask_graph