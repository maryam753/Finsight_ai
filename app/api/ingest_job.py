import logging
import subprocess
import sys
import threading
import time
import uuid
from typing import Optional

from pydantic import BaseModel, Field, field_validator

from app.data.sec_client import COMPANIES

log = logging.getLogger("finsight")

STEPS = [
    ("tables and companies", ["app/data/database.py"]),
    ("SEC facts and submissions", ["app/data/sec_client.py"]),
    ("financial facts", ["app/data/ingest_facts.py"]),
    ("filings table", ["app/data/ingest_filings.py"]),
    ("download 10-K documents", ["app/rag/download_filings.py"]),
    ("split into chunks", ["app/rag/ingest_chunks.py"]),
    ("embed chunks into Chroma", ["app/rag/index_chunks.py"]),
    ("SQL view", ["app/sql/views.py"]),
]
NOTE = ("The pipeline always processes all five companies and fiscal years 2023 to 2025 (it is idempotent); "
        "the filters in the request are checked but do not narrow the run.")
STATE = {"running": False}
JOBS = {}
LAST_THREAD = None
_guard = threading.Lock()


class IngestRequest(BaseModel):
    company_ciks: Optional[list[int]] = Field(default=None, max_length=5)
    years: Optional[list[int]] = Field(default=None, max_length=3)

    @field_validator("company_ciks")
    @classmethod
    def _ciks(cls, v):
        if v is not None:
            bad = [c for c in v if c not in COMPANIES.values()]
            if bad:
                raise ValueError("unknown company number(s): " + ", ".join(str(c) for c in bad))
        return v

    @field_validator("years")
    @classmethod
    def _years(cls, v):
        if v is not None:
            bad = [y for y in v if y not in (2023, 2024, 2025)]
            if bad:
                raise ValueError("fiscal year(s) outside 2023 to 2025: " + ", ".join(str(y) for y in bad))
        return v


def run_step(args):
    result = subprocess.run([sys.executable] + args, capture_output=True, text=True, timeout=7200)
    if result.returncode != 0:
        log.error("ingest step failed: %s | %s", args, result.stderr[-2000:])
    return result.returncode


def count_rows():
    import duckdb
    from app.data.database import DB_PATH
    con = duckdb.connect(DB_PATH, read_only=True)
    try:
        return {"fact_count": con.execute("SELECT COUNT(*) FROM financial_facts").fetchone()[0],
                "document_count": con.execute("SELECT COUNT(*) FROM chunks").fetchone()[0]}
    finally:
        con.close()


def start_job():
    """Start the background job. Returns the job id, or None if a job is already running."""
    global LAST_THREAD
    with _guard:
        if STATE["running"]:
            return None
        STATE["running"] = True
    job_id = str(uuid.uuid4())
    JOBS[job_id] = {"job_id": job_id, "status": "running", "steps_done": [], "failed_step": None,
                    "fact_count": None, "document_count": None, "note": NOTE,
                    "started_at": time.strftime("%Y-%m-%d %H:%M:%S")}

    def work():
        job = JOBS[job_id]
        try:
            for name, args in STEPS:
                if run_step(args) != 0:
                    job["status"], job["failed_step"] = "failed", name
                    return
                job["steps_done"].append(name)
            job["status"] = "done"
        except Exception:
            log.exception("ingest job crashed")
            job["status"] = "failed"
            job["failed_step"] = job["failed_step"] or "unexpected error"
        finally:
            try:
                job.update(count_rows() or {})
            except Exception:
                pass
            job["finished_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
            STATE["running"] = False

    LAST_THREAD = threading.Thread(target=work, daemon=True)
    LAST_THREAD.start()
    return job_id
