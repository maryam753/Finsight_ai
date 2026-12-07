from typing import Any, Optional

from pydantic import BaseModel, Field, field_validator


class Citation(BaseModel):
    source_type: str
    filing_id: Optional[str] = None
    source_url: Optional[str] = None
    page_or_section: Optional[str] = None
    fact_id: Optional[str] = None
    chunk_id: Optional[str] = None
    quoted_evidence: Optional[str] = None


class ToolStep(BaseModel):
    tool: str
    input: str
    summary: str
    elapsed_ms: float


VALID_TICKERS = {"GOOGL", "AMZN", "JNJ", "KO", "TSLA"}
VALID_YEARS = {2023, 2024, 2025}


class AskRequest(BaseModel):
    question: str = Field(min_length=3, max_length=500)
    company_filters: Optional[list[str]] = Field(default=None, max_length=5)
    fiscal_years: Optional[list[int]] = Field(default=None, max_length=3)

    @field_validator("company_filters")
    @classmethod
    def _check_tickers(cls, v):
        if v is None:
            return v
        out = [t.upper() for t in v]
        bad = [t for t in out if t not in VALID_TICKERS]
        if bad:
            raise ValueError("unknown ticker(s): " + ", ".join(bad) + ". Allowed: " + ", ".join(sorted(VALID_TICKERS)))
        return out

    @field_validator("fiscal_years")
    @classmethod
    def _check_years(cls, v):
        if v is None:
            return v
        bad = [y for y in v if y not in VALID_YEARS]
        if bad:
            raise ValueError("fiscal year(s) outside 2023 to 2025: " + ", ".join(str(y) for y in bad))
        return v


class AskResponse(BaseModel):
    request_id: str
    route: str
    answer: str
    sql: Optional[str] = None
    result: Optional[dict[str, Any]] = None
    calculations: list[dict[str, Any]] = []
    evidence: dict[str, str] = {}
    citations: list[Citation] = []
    tool_trace: list[ToolStep] = []
    warnings: list[str] = []
    latency_ms: float
    model: Optional[str] = None
    app_version: Optional[str] = None
    usage: Optional[dict[str, Any]] = None