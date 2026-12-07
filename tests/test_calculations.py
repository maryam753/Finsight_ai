import pytest

from app.agents.calculations import check_premise, compute_changes, focus_question, pick_focus

T14_COLUMNS = ["ticker", "fiscal_year", "net_income_usd"]
T14_ROWS = [
    ["KO", 2024, 10631000000.0], ["TSLA", 2023, 14997000000.0], ["GOOGL", 2024, 100118000000.0],
    ["AMZN", 2024, 59248000000.0], ["JNJ", 2023, 35153000000.0], ["GOOGL", 2023, 73795000000.0],
    ["AMZN", 2023, 30425000000.0], ["JNJ", 2024, 14066000000.0], ["KO", 2023, 10714000000.0],
    ["TSLA", 2024, 7091000000.0],
]
T14_QUESTION = "Which company had the biggest drop in net income in 2024, and what reason did it give?"


def test_changes_per_company():
    changes = compute_changes(T14_COLUMNS, T14_ROWS)
    assert len(changes) == 5
    jnj = next(c for c in changes if c["ticker"] == "JNJ")
    assert jnj["absolute_change"] == -21087000000.0
    assert jnj["percent_change"] == pytest.approx(-59.99, abs=0.01)


def test_focus_is_the_company_with_the_biggest_drop():
    changes = compute_changes(T14_COLUMNS, T14_ROWS)
    focus, records, warnings = pick_focus(T14_QUESTION, changes)
    assert focus == "JNJ"
    assert [o["ticker"] for o in records[0]["order"]] == ["JNJ", "TSLA", "KO", "GOOGL", "AMZN"]
    assert warnings == []


def test_no_focus_without_a_which_question():
    changes = compute_changes(T14_COLUMNS, T14_ROWS)
    assert pick_focus("What was net income in 2024 and 2023?", changes)[0] is None


def test_false_premise_is_flagged():
    columns = ["ticker", "fiscal_year", "revenue_usd"]
    rows = [["AMZN", 2023, 574785000000.0], ["AMZN", 2024, 637959000000.0]]
    warnings = check_premise("why amazons revenue fall", compute_changes(columns, rows))
    assert len(warnings) == 1
    assert "increased" in warnings[0]


def test_true_premise_is_not_flagged():
    columns = ["ticker", "fiscal_year", "net_income_usd"]
    rows = [["TSLA", 2024, 7091000000.0], ["TSLA", 2023, 14997000000.0]]
    question = "What was Tesla's net income in 2024 and why did it fall?"
    assert check_premise(question, compute_changes(columns, rows)) == []


def test_no_direction_word_means_no_premise_check():
    changes = compute_changes(["fiscal_year", "operating_income_usd"],
                              [[2023, 36852000000.0], [2025, 79975000000.0]], default_ticker="AMZN")
    question = "How did Amazon's operating income change from 2023 to 2025, and what did management say drove it?"
    assert check_premise(question, changes) == []
    assert changes[0]["absolute_change"] == 43123000000.0
    assert changes[0]["percent_change"] == pytest.approx(117.02, abs=0.01)
def test_focus_question_names_the_company_metric_and_direction():
    changes = compute_changes(T14_COLUMNS, T14_ROWS)
    focus, records, _ = pick_focus(T14_QUESTION, changes)
    assert focus_question(focus, records[0]) == "Why did Johnson & Johnson's net income decrease in 2024?"