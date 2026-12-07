import re
import sys
import time
import uuid

sys.path.insert(0, ".")
from app.agents import router_llm, router_rules
from app.common.schemas import AskResponse, Citation, ToolStep
from app.data.sec_client import COMPANIES as CIKS
from app.rag.citations import build_citation
from app.rag.retriever import vector_search
from app.sql.text_to_sql import question_to_sql_result

LATEST_YEAR = 2025
CLARIFY_MESSAGE = (
    "I can't answer this as asked. I cover Alphabet, Amazon, Johnson & Johnson, Coca-Cola and "
    "Tesla for fiscal 2023-2025, and I don't give forecasts or investment advice. "
    "Please name a company and a year in that range."
)


def _ms(since):
    return round((time.time() - since) * 1000, 1)


def detect_entities(question):
    text = question.lower().replace("’", "'")
    tickers = [t for t, names in router_rules.COMPANIES.items() if router_rules._has(text, names)]
    years = sorted({int(y) for y in re.findall(r"\b(?:19|20)\d\d\b", text)})
    return tickers, years


def ask(question):
    started = time.time()
    trace, warnings, citations = [], [], []
    sql_result = None

    # 1. choose a route (AI router, with the keyword rules as a fallback)
    t = time.time()
    route = router_llm.route_by_llm(question)
    if route["route"] in ("error", "invalid"):
        warnings.append(f"AI router failed ({route['reason']}); used keyword rules instead.")
        route = router_rules.route_by_rules(question)
    route = route["route"]
    trace.append(ToolStep(tool="router", input=question, summary=f"route={route}", elapsed_ms=_ms(t)))

    tickers, years = detect_entities(question)

    # 2. numbers
    if route in ("sql", "hybrid"):
        t = time.time()
        r = question_to_sql_result(question)
        trace.append(ToolStep(
            tool="text_to_sql", input=question,
            summary=f"status={r['status']}, rows={r.get('row_count', 0)}, repaired={r.get('repaired', False)}",
            elapsed_ms=_ms(t),
        ))
        if r["status"] == "ok":
            sql_result = r
            # hybrid: companies found in the numbers can narrow the document search
            for row in r["rows"]:
                for cell in row:
                    if isinstance(cell, str) and cell in CIKS and cell not in tickers:
                        tickers.append(cell)
        else:
            warnings.append(f"The SQL step did not produce numbers (status: {r['status']}).")

    # 3. explanations from the filings
    if route in ("rag", "hybrid"):
        if not tickers:
            warnings.append("Could not tell which company to search in the filings.")
        else:
            year = years[-1] if years else LATEST_YEAR
            if not years:
                warnings.append(f"No fiscal year given; searched fiscal {LATEST_YEAR}.")
            words = set(re.findall(r"[a-z]+", question.lower()))
            sections = ["7"] if words & router_rules.EXPLAIN else None
            for ticker in tickers[:2]:
                t = time.time()
                hits = vector_search(question, CIKS[ticker], year, sections=sections, n=3)
                trace.append(ToolStep(
                    tool="vector_search", input=f"{ticker} fiscal {year}",
                    summary=f"{len(hits)} passages, sections={sections or 'all'}",
                    elapsed_ms=_ms(t),
                ))
                for h in hits:
                    citations.append(Citation(**build_citation(h["chunk_id"], question)))

    # 4. a plain description of what was found (written answers come in Week 5)
    parts = []
    if sql_result:
        parts.append(f"The database query returned {sql_result['row_count']} row(s); see 'result' and 'sql'.")
    if citations:
        parts.append(
            f"Found {len(citations)} supporting passage(s) in the filings; see the quoted evidence "
            "in 'citations'. Written explanations arrive in Week 5."
        )
    if not parts:
        parts.append(CLARIFY_MESSAGE if route == "clarify"
                     else "I could not find supporting evidence for this question.")

    return AskResponse(
        request_id=str(uuid.uuid4()),
        route=route,
        answer=" ".join(parts),
        sql=sql_result["sql"] if sql_result else None,
        result={"columns": sql_result["columns"], "rows": [list(x) for x in sql_result["rows"]]}
        if sql_result else None,
        citations=citations,
        tool_trace=trace,
        warnings=warnings,
        latency_ms=_ms(started),
    )