import re
import sys
import time
import uuid
from typing import Optional, TypedDict

sys.path.insert(0, ".")
from langgraph.graph import END, START, StateGraph

from app.agents import router_llm, router_rules
from app.agents.calculations import check_premise, compute_changes, focus_question, pick_focus
from app.agents.clarify import clarify_message
from app.agents.pipeline import CLARIFY_MESSAGE, LATEST_YEAR, detect_entities
from app.agents.planner import make_plan
from app.common import llm as llm_mod
from app.common.schemas import AskResponse, Citation, ToolStep
from app.common.version import APP_VERSION
from app.data.sec_client import COMPANIES as CIKS
from app.rag.citations import build_citation
from app.rag.retriever import hybrid_search, vector_search
from app.sql.text_to_sql import question_to_sql_result
from app.agents.answer import build_facts, build_passages, write_answer
from app.agents import answer as answer_mod
from app.agents.audit import audit_answer
from app.agents.fact_citations import fact_citations
from app.agents import claims as claims_mod
from app.agents.claims import compose_answer, extract_items, verify_items

MAX_TOOL_CALLS = 5  # PRD limit per request (the SQL repair retry is counted inside text_to_sql)


class State(TypedDict):
    question: str
    started: float
    route: str
    tickers: list[str]
    focus_tickers: list[str]
    years: list[int]
    numbers_question: str
    reasons_question: str
    search_question: str
    sql_result: Optional[dict]
    calculations: list[dict]
    evidence: dict[str, str]
    citations: list[dict]
    trace: list[dict]
    warnings: list[str]
    tool_calls: int
    answer: str


def _ms(since):
    return round((time.time() - since) * 1000, 1)


def route_node(state):
    t = time.time()
    warnings = list(state["warnings"])
    choice = router_llm.route_by_llm(state["question"])
    if choice["route"] in ("error", "invalid"):
        warnings.append(f"AI router failed ({choice['reason']}); used keyword rules instead.")
        choice = router_rules.route_by_rules(state["question"])
    tickers, years = detect_entities(state["question"])
    trace = state["trace"] + [{
        "tool": "router", "input": state["question"],
        "summary": f"route={choice['route']}", "elapsed_ms": _ms(t),
    }]
    return {"route": choice["route"], "tickers": tickers, "years": years,
            "trace": trace, "warnings": warnings}


def plan_node(state):
    t = time.time()
    warnings, trace = list(state["warnings"]), list(state["trace"])
    plan = make_plan(state["question"])
    if plan is None:
        warnings.append("Planner failed; the full question was sent to both tools.")
        trace.append({"tool": "planner", "input": state["question"],
                      "summary": "plan failed", "elapsed_ms": _ms(t)})
        return {"numbers_question": state["question"], "reasons_question": state["question"],
                "trace": trace, "warnings": warnings}

    tickers = list(state["tickers"])
    for tk in plan["tickers"]:
        if tk not in tickers:
            tickers.append(tk)
    years = state["years"] or ([plan["fiscal_year"]] if plan["fiscal_year"] else [])
    trace.append({
        "tool": "planner", "input": state["question"],
        "summary": f"numbers: {plan['numbers_question']} | reasons: {plan['reasons_question']}",
        "elapsed_ms": _ms(t),
    })
    return {"numbers_question": plan["numbers_question"],
            "reasons_question": plan["reasons_question"],
            "tickers": tickers, "years": years, "trace": trace}


def sql_node(state):
    warnings = list(state["warnings"])
    if state["tool_calls"] >= MAX_TOOL_CALLS:
        warnings.append("Tool-call limit reached; the SQL step was skipped.")
        return {"warnings": warnings}

    question = state["numbers_question"] or state["question"]
    t = time.time()
    r = question_to_sql_result(question)
    trace = state["trace"] + [{
        "tool": "text_to_sql", "input": question,
        "summary": f"status={r['status']}, rows={r.get('row_count', 0)}, repaired={r.get('repaired', False)}",
        "elapsed_ms": _ms(t),
    }]
    tickers = list(state["tickers"])
    sql_result = None
    if r["status"] == "ok":
        sql_result = r
        for row in r["rows"]:
            for cell in row:
                if isinstance(cell, str) and cell in CIKS and cell not in tickers:
                    tickers.append(cell)
    else:
        warnings.append(f"The SQL step did not produce numbers (status: {r['status']}).")
    return {"sql_result": sql_result, "tickers": tickers, "trace": trace,
            "warnings": warnings, "tool_calls": state["tool_calls"] + 1}


def calc_node(state):
    """Deterministic Python: changes, company ranking and a premise check. No model call."""
    result = state["sql_result"]
    if not result:
        return {"calculations": state["calculations"]}

    t = time.time()
    default_ticker = state["tickers"][0] if len(state["tickers"]) == 1 else None
    changes = compute_changes(result["columns"], result["rows"], default_ticker)
    warnings = list(state["warnings"]) + check_premise(state["question"], changes)
    focus, records, focus_warnings = pick_focus(state["question"], changes)
    warnings += focus_warnings

    # when the calculator chose the company, the user's question names none,
    # so the filing search gets a question built from the company, metric, direction and year
    search_question = focus_question(focus, records[0]) if focus else ""

    summary = f"{len(changes)} change(s)" + (f", focus={focus}" if focus else "")
    trace = state["trace"] + [{"tool": "calculator", "input": "sql result",
                               "summary": summary, "elapsed_ms": _ms(t)}]
    return {"calculations": changes + records,
            "focus_tickers": [focus] if focus else [],
            "search_question": search_question,
            "warnings": warnings, "trace": trace}


def rag_node(state):
    trace, warnings = list(state["trace"]), list(state["warnings"])
    citations, tool_calls = list(state["citations"]), state["tool_calls"]
    # the user's own wording ranked best when it names the company; the built question covers the "which company" case
    question = state["search_question"] or state["question"]
    search_tickers = state["focus_tickers"] or state["tickers"]

    if not search_tickers:
        warnings.append("Could not tell which company to search in the filings.")
    else:
        year = state["years"][-1] if state["years"] else LATEST_YEAR
        if not state["years"]:
            warnings.append(f"No fiscal year given; searched fiscal {LATEST_YEAR}.")
        words = set(re.findall(r"[a-z]+", question.lower()))
        sections = ["7"] if (state["route"] == "hybrid" or words & router_rules.EXPLAIN) else None
        for ticker in search_tickers[:2]:
            if tool_calls >= MAX_TOOL_CALLS:
                warnings.append("Tool-call limit reached; some searches were skipped.")
                break
            t = time.time()
            k = 5 if len(search_tickers[:2]) == 1 else 3
            hits = hybrid_search(question, CIKS[ticker], year, sections=sections, k=k)
            tool_calls += 1
            trace.append({
                "tool": "vector_search", "input": f"{ticker} fiscal {year}: {question}",
                "summary": f"{len(hits)} passages, sections={sections or 'all'}, hybrid search",
                "elapsed_ms": _ms(t),
            })
            for h in hits:
                citations.append(build_citation(h["chunk_id"], question))
    return {"trace": trace, "warnings": warnings, "citations": citations, "tool_calls": tool_calls}


def _describe(state):
    parts = []
    if state["sql_result"]:
        parts.append(f"The database query returned {state['sql_result']['row_count']} row(s); "
                     "see 'result' and 'sql'.")
    if state["calculations"]:
        parts.append(f"{len(state['calculations'])} calculation(s) done in Python; see 'calculations'.")
    if state["citations"]:
        parts.append(f"Found {len(state['citations'])} passage(s) in the filings; see 'citations'.")
    if not parts:
        parts.append(clarify_message(state["question"]) if state["route"] == "clarify"
                     else "I could not find supporting evidence for this question.")
    return " ".join(parts)
def _finalize_hybrid(state, facts, passages, evidence, fallback):
    t = time.time()
    warnings, trace = list(state["warnings"]), list(state["trace"])
    extracted = extract_items(state["question"], facts, passages)
    if extracted is None:
        warnings.append(f"The evidence extractor failed ({claims_mod.LAST_FAILURE['reason']}); "
                        "showing a description of the evidence instead.")
        trace.append({"tool": "evidence_extractor", "input": state["question"],
                      "summary": "failed", "elapsed_ms": _ms(t)})
        return {"answer": fallback, "warnings": warnings, "trace": trace}

    kept, problems = verify_items(extracted["items"], passages)
    warnings += problems
    asked = extracted["asked_about"]
    direct = sum(1 for i in kept if i["kind"] == "cause" and i["scope"] == asked)
    focus = state["focus_tickers"][0] if state["focus_tickers"] else None
    trace.append({"tool": "evidence_extractor", "input": state["question"],
                  "summary": (f"asked_about={asked}, kept={len(kept)}, "
                              f"dropped={len(extracted['items']) - len(kept)}, direct_causes={direct}"),
                  "elapsed_ms": _ms(t)})
    notes = [w for w in state["warnings"] if w.startswith("The question assumes")]
    return {"answer": compose_answer(facts, kept, asked, focus, notes=notes), "evidence": evidence,
            "warnings": warnings, "trace": trace}


def finalize_node(state):
    fallback = _describe(state)
    if state["route"] == "clarify" or not (state["sql_result"] or state["citations"]):
        return {"answer": fallback}

    default_ticker = state["tickers"][0] if len(state["tickers"]) == 1 else None
    facts = build_facts(state["sql_result"], state["calculations"], default_ticker)
    passages = build_passages(state["citations"])
    evidence = {f["id"]: f["text"] for f in facts}
    evidence.update({p["id"]: f"{p['chunk_id']} ({p['section']})" for p in passages})

    # numbers plus reasons: copied-and-checked evidence instead of free-text writing
    if state["route"] == "hybrid" and facts and passages:
        return _finalize_hybrid(state, facts, passages, evidence, fallback)

    t = time.time()
    written = write_answer(state["question"], facts, passages, state["warnings"])
    warnings, trace = list(state["warnings"]), list(state["trace"])
    if written is None:
        warnings.append(f"The answer writer failed ({answer_mod.LAST_FAILURE['reason']}); "
                        "showing a description of the evidence instead.")
        trace.append({"tool": "answer_writer", "input": state["question"],
                      "summary": "failed", "elapsed_ms": _ms(t)})
        return {"answer": fallback, "warnings": warnings, "trace": trace}

    full = {f["id"]: f["text"] for f in facts}
    full.update({p["id"]: p["text"] for p in passages})
    audit = audit_answer(written["answer"], full)

    if written["unknown_ids"]:
        warnings.append("The answer cites evidence ids that do not exist: "
                        + ", ".join(written["unknown_ids"]) + ".")
    if audit["unsupported"]:
        warnings.append("Numbers not found in the evidence cited for their sentence: "
                        + "; ".join(audit["unsupported"]) + ".")
    if audit["uncited"]:
        warnings.append("Sentences with numbers but no citation: " + " | ".join(audit["uncited"]))
    if not written["can_answer"]:
        warnings.append("The evidence found does not answer the question.")
    trace.append({"tool": "answer_writer", "input": state["question"],
                  "summary": (f"can_answer={written['can_answer']}, cites={len(written['cited'])}, "
                              f"numbers_checked={audit['checked']}, unsupported={len(audit['unsupported'])}"),
                  "elapsed_ms": _ms(t)})
    return {"answer": written["answer"], "evidence": evidence, "warnings": warnings, "trace": trace}

def after_route(state):
    if state["route"] == "hybrid":
        return "plan_node"
    if state["route"] == "sql":
        return "sql_node"
    if state["route"] == "rag":
        return "rag_node"
    return "finalize_node"


def after_calc(state):
    return "rag_node" if state["route"] == "hybrid" else "finalize_node"


def build_graph():
    g = StateGraph(State)
    g.add_node("route_node", route_node)
    g.add_node("plan_node", plan_node)
    g.add_node("sql_node", sql_node)
    g.add_node("calc_node", calc_node)
    g.add_node("rag_node", rag_node)
    g.add_node("finalize_node", finalize_node)

    g.add_edge(START, "route_node")
    g.add_conditional_edges("route_node", after_route, {
        "plan_node": "plan_node", "sql_node": "sql_node",
        "rag_node": "rag_node", "finalize_node": "finalize_node"})
    g.add_edge("plan_node", "sql_node")
    g.add_edge("sql_node", "calc_node")
    g.add_conditional_edges("calc_node", after_calc, {
        "rag_node": "rag_node", "finalize_node": "finalize_node"})
    g.add_edge("rag_node", "finalize_node")
    g.add_edge("finalize_node", END)
    return g.compile()


workflow = build_graph()


def _year_note(s):
    searched = any(t.get("tool") == "vector_search" for t in s["trace"])
    if searched and not s["years"] and s["route"] in ("rag", "hybrid"):
        return f"Note: no fiscal year was given, so the filings for fiscal {LATEST_YEAR} were searched.\n\n"
    return ""


def ask_graph(question):
    llm_mod.reset_usage()
    s = workflow.invoke({
        "question": question, "started": time.time(), "route": "", "tickers": [],
        "focus_tickers": [], "years": [], "numbers_question": "", "search_question": "", "reasons_question": "",
        "sql_result": None, "calculations": [], "evidence": {}, "citations": [], "trace": [], "warnings": [],
        "tool_calls": 0, "answer": "",
    })
    sql = s["sql_result"]
    return AskResponse(
        request_id=str(uuid.uuid4()),
        route=s["route"],
        answer=_year_note(s) + s["answer"],
        sql=sql["sql"] if sql else None,
        result={"columns": sql["columns"], "rows": [list(r) for r in sql["rows"]]} if sql else None,
        calculations=s["calculations"],
        evidence=s["evidence"],
        citations=[Citation(**c) for c in s["citations"] + fact_citations(sql, s["calculations"])],
        tool_trace=[ToolStep(**t) for t in s["trace"]],
        warnings=s["warnings"],
        latency_ms=_ms(s["started"]),
        model=f"{llm_mod.PROVIDER}/{llm_mod.MODEL}",
        app_version=APP_VERSION,
        usage=llm_mod.get_usage(),
    )