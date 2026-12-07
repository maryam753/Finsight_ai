import json
import logging
import os
import sys
import threading

sys.path.insert(0, ".")
from fastapi import FastAPI, HTTPException

from app.agents.graph import ask_graph as ask
from app.common import llm
from app.api import ingest_job
from app.api.filters import apply_filters
from app.common.schemas import AskRequest, AskResponse
from app.data.database import get_connection
from app.rag.retriever import _get_collection

log = logging.getLogger("finsight")
app = FastAPI(title="FinSight AI", version="0.1")

_lock = threading.Lock()


@app.post("/ask", response_model=AskResponse)
def ask_endpoint(request: AskRequest):
    if ingest_job.STATE["running"]:
        raise HTTPException(status_code=503, detail="Ingestion is running. Try again when it has finished.")
    with _lock:
        try:
            question, note = apply_filters(request.question, request.company_filters, request.fiscal_years)
            response = ask(question)
            if note:
                response.warnings.append(note)
            return response
        except Exception:
            log.exception("ask failed")  # details stay in the server log, not in the response
            raise HTTPException(status_code=500, detail="Internal error while answering this question.")


@app.get("/health")
def health():
    status = {}
    with _lock:
        try:
            con = get_connection()
            status["database"] = {
                "ok": True,
                "facts": con.execute("SELECT COUNT(*) FROM financial_facts").fetchone()[0],
                "filings": con.execute("SELECT COUNT(*) FROM filings").fetchone()[0],
                "chunks": con.execute("SELECT COUNT(*) FROM chunks").fetchone()[0],
            }
            con.close()
        except Exception:
            status["database"] = {"ok": False}
        try:
            status["vector_index"] = {"ok": True, "vectors": _get_collection().count()}
        except Exception:
            status["vector_index"] = {"ok": False}
    status["llm"] = {"provider": llm.PROVIDER, "model": llm.MODEL}
    status["status"] = "ok" if all(
        status[k].get("ok") for k in ("database", "vector_index")
    ) else "degraded"
    return status


SUMMARY_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "eval", "summary.json")


@app.get("/evaluation/summary")
def evaluation_summary():
    try:
        with open(SUMMARY_PATH, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="No evaluation summary file found.")


import secrets

from fastapi import Header


def _authorize_ingest(token):
    if os.getenv("INGEST_ENABLED") != "1" or not os.getenv("INGEST_TOKEN"):
        raise HTTPException(status_code=403, detail="Ingestion is disabled on this server.")
    if not secrets.compare_digest((token or "").encode(), os.getenv("INGEST_TOKEN").encode()):
        raise HTTPException(status_code=401, detail="Wrong or missing ingest token.")


@app.post("/ingest", status_code=202)
def ingest_endpoint(request: ingest_job.IngestRequest, x_ingest_token: str = Header(default="")):
    _authorize_ingest(x_ingest_token)
    job_id = ingest_job.start_job()
    if job_id is None:
        raise HTTPException(status_code=409, detail="An ingestion job is already running.")
    return ingest_job.JOBS[job_id]


@app.get("/ingest/{job_id}")
def ingest_status(job_id: str, x_ingest_token: str = Header(default="")):
    _authorize_ingest(x_ingest_token)
    if job_id not in ingest_job.JOBS:
        raise HTTPException(status_code=404, detail="Unknown job id.")
    return ingest_job.JOBS[job_id]
