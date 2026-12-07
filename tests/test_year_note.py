from app.agents.graph import _year_note


def _state(route, years, tools):
    return {"route": route, "years": years, "trace": [{"tool": t} for t in tools]}


def test_note_when_no_year_and_filings_searched():
    assert "fiscal 2025" in _year_note(_state("rag", [], ["router", "vector_search"]))


def test_no_note_when_a_year_is_given():
    assert _year_note(_state("rag", [2024], ["vector_search"])) == ""


def test_no_note_for_sql_questions():
    assert _year_note(_state("sql", [], ["router", "text_to_sql"])) == ""
