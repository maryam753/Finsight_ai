import pytest
from fastapi.testclient import TestClient

import app.api.main as api
from app.api import ingest_job

client = TestClient(api.app)
H = {"X-Ingest-Token": "secret"}


@pytest.fixture(autouse=True)
def _reset(monkeypatch):
    ingest_job.STATE["running"] = False
    ingest_job.JOBS.clear()
    monkeypatch.setenv("INGEST_ENABLED", "1")
    monkeypatch.setenv("INGEST_TOKEN", "secret")
    monkeypatch.setattr(ingest_job, "count_rows", lambda: {"fact_count": 105, "document_count": 3018})
    yield
    ingest_job.STATE["running"] = False


def test_disabled_by_default(monkeypatch):
    monkeypatch.delenv("INGEST_ENABLED")
    assert client.post("/ingest", json={}, headers=H).status_code == 403


def test_wrong_token_is_rejected():
    assert client.post("/ingest", json={}, headers={"X-Ingest-Token": "nope"}).status_code == 401
    assert client.post("/ingest", json={}).status_code == 401


def test_unknown_company_is_rejected():
    assert client.post("/ingest", json={"company_ciks": [123]}, headers=H).status_code == 422


def test_job_runs_all_steps_in_order(monkeypatch):
    ran = []
    monkeypatch.setattr(ingest_job, "run_step", lambda args: ran.append(args[0]) or 0)
    r = client.post("/ingest", json={"years": [2024]}, headers=H)
    assert r.status_code == 202
    job_id = r.json()["job_id"]
    ingest_job.LAST_THREAD.join(5)
    body = client.get(f"/ingest/{job_id}", headers=H).json()
    assert body["status"] == "done" and len(body["steps_done"]) == len(ingest_job.STEPS)
    assert (body["fact_count"], body["document_count"]) == (105, 3018)
    assert ran == [args[0] for _, args in ingest_job.STEPS]
    assert not ingest_job.STATE["running"]


def test_failed_step_stops_the_job_and_hides_details(monkeypatch):
    ran = []

    def fake(args):
        ran.append(args[0])
        return 1 if args[0].endswith("ingest_facts.py") else 0

    monkeypatch.setattr(ingest_job, "run_step", fake)
    job_id = client.post("/ingest", json={}, headers=H).json()["job_id"]
    ingest_job.LAST_THREAD.join(5)
    body = client.get(f"/ingest/{job_id}", headers=H).json()
    assert body["status"] == "failed" and body["failed_step"] == "financial facts"
    assert len(ran) == 3 and "/Users" not in str(body)


def test_second_job_is_refused_while_one_runs():
    ingest_job.STATE["running"] = True
    assert client.post("/ingest", json={}, headers=H).status_code == 409


def test_ask_is_paused_while_ingestion_runs():
    ingest_job.STATE["running"] = True
    r = client.post("/ask", json={"question": "What was Tesla revenue in 2024?"})
    assert r.status_code == 503


def test_unknown_job_id_is_404():
    assert client.get("/ingest/nothing", headers=H).status_code == 404
