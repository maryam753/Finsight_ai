import os

import pytest

from app.agents.fact_citations import fact_citations

pytestmark = pytest.mark.skipif(not os.path.exists("data/finsight.duckdb"), reason="database not built")


def _res(cols, rows):
    return {"columns": cols, "rows": rows}


def test_matching_value_is_cited():
    c = fact_citations(_res(["ticker", "fiscal_year", "operating_income_usd"], [["AMZN", 2024, 68593000000.0]]), [])
    assert len(c) == 1 and c[0]["source_type"] == "sql_fact"
    assert c[0]["fact_id"].startswith("AMZN:operating_income:2024-") and c[0]["source_url"].startswith("https://www.sec.gov")


def test_wrong_value_is_not_cited():
    assert fact_citations(_res(["ticker", "fiscal_year", "operating_income_usd"], [["AMZN", 2024, 1.0]]), []) == []


def test_percent_column_is_not_cited():
    assert fact_citations(_res(["ticker", "fiscal_year", "net_margin_percent"], [["GOOGL", 2024, 28.6]]), []) == []


def test_change_calculation_cites_both_years():
    calc = [{"name": "change_in_operating_income_usd", "ticker": "TSLA", "metric": "operating_income_usd",
             "from_year": 2023, "to_year": 2024, "from_value": 8891000000.0, "to_value": 7076000000.0}]
    c = fact_citations(None, calc)
    assert len(c) == 2 and all(x["source_type"] == "sql_fact" for x in c)


def test_empty_inputs():
    assert fact_citations(None, []) == []
