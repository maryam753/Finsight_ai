from app.agents import graph, router_llm

PASSAGE_TEXT = ("Gross margin for total automotive decreased from 19.4% to 18.4% in the year ended "
                "December 31, 2024 as compared to the year ended December 31, 2023 due to lower average "
                "selling price on our vehicles and Cybertruck ramp.")
FAKE_PASSAGES = [{"id": "P1", "chunk_id": "TSLA_2024_7_035", "section": "Item 7: MD&A", "text": PASSAGE_TEXT}]
FAKE_SQL = {
    "status": "ok", "sql": "SELECT ticker, fiscal_year, gross_profit_usd FROM annual_financial_metrics",
    "columns": ["ticker", "fiscal_year", "gross_profit_usd"],
    "rows": [["TSLA", 2023, 17660000000.0], ["TSLA", 2024, 17450000000.0]],
    "row_count": 2, "repaired": False,
}
QUESTION = "Why did Tesla's automotive gross margin decrease in 2024?"


def fake_citation(chunk_id, question):
    return {"source_type": "filing_chunk", "filing_id": "0001628280-25-003063",
            "source_url": "https://example.com", "page_or_section": "Item 7",
            "chunk_id": chunk_id, "quoted_evidence": "quote"}


def base_state(**changes):
    state = {
        "question": QUESTION, "started": 0.0, "route": "hybrid", "tickers": ["TSLA"],
        "focus_tickers": [], "years": [2024], "numbers_question": "", "reasons_question": "",
        "search_question": "", "sql_result": None, "calculations": [], "citations": [],
        "trace": [], "warnings": [], "tool_calls": 0, "answer": "", "evidence": {},
    }
    state.update(changes)
    return state


def stub_everything(monkeypatch, route="hybrid"):
    monkeypatch.setattr(router_llm, "route_by_llm", lambda q: {"route": route, "reason": "stub"})
    monkeypatch.setattr(graph, "make_plan", lambda q: {
        "numbers_question": "What were Tesla's revenue and gross profit in 2023 and 2024?",
        "reasons_question": "What does Tesla's management say drove the change in automotive gross margin?",
        "tickers": ["TSLA"], "fiscal_year": 2024})
    monkeypatch.setattr(graph, "question_to_sql_result", lambda q: dict(FAKE_SQL))
    monkeypatch.setattr(graph, "vector_search",
                        lambda q, cik, year, sections=None, n=3: [{"chunk_id": "TSLA_2024_7_035"}])
    monkeypatch.setattr(graph, "build_citation", fake_citation)
    monkeypatch.setattr(graph, "build_passages", lambda citations: FAKE_PASSAGES)


def test_sql_step_is_skipped_at_the_tool_call_limit(monkeypatch):
    def must_not_run(question):
        raise AssertionError("the SQL tool must not be called")

    monkeypatch.setattr(graph, "question_to_sql_result", must_not_run)
    out = graph.sql_node(base_state(tool_calls=graph.MAX_TOOL_CALLS))
    assert any("Tool-call limit" in w for w in out["warnings"])
    assert "sql_result" not in out


def test_document_search_stops_at_the_tool_call_limit(monkeypatch):
    searches = []

    def fake_search(question, cik, year, sections=None, k=3, n=3):
        searches.append(cik)
        return [{"chunk_id": "TSLA_2024_7_035"}]

    monkeypatch.setattr(graph, "hybrid_search", fake_search)
    monkeypatch.setattr(graph, "build_citation", fake_citation)
    out = graph.rag_node(base_state(tickers=["TSLA", "KO"], tool_calls=graph.MAX_TOOL_CALLS - 1))
    assert len(searches) == 1
    assert out["tool_calls"] == graph.MAX_TOOL_CALLS
    assert any("Tool-call limit" in w for w in out["warnings"])


def test_no_evidence_means_no_answer():
    out = graph.finalize_node(base_state(route="rag"))
    assert "could not find supporting evidence" in out["answer"]


def test_clarify_route_returns_the_clarify_message():
    out = graph.finalize_node(base_state(route="clarify"))
    assert out["answer"].startswith("I can't answer this as asked")


def test_hybrid_question_runs_every_step_in_order(monkeypatch):
    stub_everything(monkeypatch)
    monkeypatch.setattr(graph, "extract_items", lambda q, facts, passages: {
        "asked_about": "ratio",
        "items": [{
            "passage": "P1", "kind": "cause", "scope": "ratio",
            "measures": "Gross margin for total automotive decreased from 19.4% to 18.4% in the year ended "
                        "December 31, 2024 as compared to the year ended December 31, 2023",
            "quote": "due to lower average selling price on our vehicles and Cybertruck ramp"}]})
    response = graph.ask_graph(QUESTION)
    assert [step.tool for step in response.tool_trace] == [
        "router", "planner", "text_to_sql", "calculator", "vector_search", "evidence_extractor"]
    assert response.route == "hybrid"
    assert "What the filing states as the reason" in response.answer
    assert "change -210,000,000" in response.answer
    assert response.warnings == []


def test_ai_router_failure_falls_back_to_the_rules(monkeypatch):
    monkeypatch.setattr(router_llm, "route_by_llm", lambda q: {"route": "error", "reason": "rate limit"})
    response = graph.ask_graph("What was Apple's revenue in 2024?")
    assert response.route == "clarify"
    assert any("AI router failed" in w for w in response.warnings)
    assert [step.tool for step in response.tool_trace] == ["router"]


def test_failed_sql_step_does_not_stop_the_request(monkeypatch):
    stub_everything(monkeypatch)
    monkeypatch.setattr(graph, "question_to_sql_result", lambda q: {"status": "cannot_answer", "question": q})
    monkeypatch.setattr(graph, "write_answer", lambda question, facts, passages, warnings: {
        "answer": "Stub answer [P1].", "can_answer": True, "cited": ["P1"], "unknown_ids": []})
    response = graph.ask_graph(QUESTION)
    assert response.sql is None
    assert any("SQL step did not produce numbers" in w for w in response.warnings)
    assert [step.tool for step in response.tool_trace][-1] == "answer_writer"


def test_one_company_search_uses_five_passages(monkeypatch):
    ks = []

    def fake_search(question, cik, year, sections=None, k=3, n=3):
        ks.append(k)
        return [{"chunk_id": "TSLA_2024_7_035"}]

    monkeypatch.setattr(graph, "hybrid_search", fake_search)
    monkeypatch.setattr(graph, "build_citation", fake_citation)
    graph.rag_node(base_state(tickers=["TSLA"]))
    assert ks == [5]
