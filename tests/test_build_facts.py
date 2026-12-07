from app.agents.answer import build_facts


def _res(cols, rows, sql=""):
    return {"columns": cols, "rows": rows, "sql": sql}


def test_usd_column_is_unchanged():
    facts = build_facts(_res(["ticker", "fiscal_year", "revenue_usd"], [["AMZN", 2024, 637959000000.0]]), [])
    assert facts[0]["text"] == "AMZN revenue, fiscal 2024: 637,959,000,000 USD (database)"


def test_percent_column_becomes_a_fact():
    facts = build_facts(_res(["ticker", "fiscal_year", "net_margin_percent"], [["GOOGL", 2024, 28.6]]), [])
    assert len(facts) == 1 and "28.6%" in facts[0]["text"]


def test_computed_difference_column_becomes_a_fact():
    facts = build_facts(_res(["operating_income_change"], [[-4536000000.0]]), [], default_ticker="TSLA")
    assert len(facts) == 1 and "-4,536,000,000 USD" in facts[0]["text"]


def test_one_row_ranking_gets_a_ranking_fact():
    sql = "SELECT ticker, fiscal_year, total_assets_usd FROM annual_financial_metrics WHERE fiscal_year = 2024 ORDER BY total_assets_usd DESC LIMIT 1"
    facts = build_facts(_res(["ticker", "fiscal_year", "total_assets_usd"], [["AMZN", 2024, 624894000000.0]], sql), [])
    assert len(facts) == 2 and "total_assets_usd DESC" in facts[1]["text"]


def test_text_and_null_cells_are_ignored():
    facts = build_facts(_res(["ticker", "fiscal_year", "gross_profit_usd", "note"], [["AMZN", 2025, None, "x"]]), [])
    assert facts == []
