import pytest
from app.sql.validator import validate_sql, UnsafeSQLError

BAD_QUERIES = [
    "DROP TABLE financial_facts",
    "DELETE FROM annual_financial_metrics",
    "INSERT INTO companies VALUES (1, 'X', 'Y')",
    "UPDATE annual_financial_metrics SET revenue_usd = 0",
    "SELECT * FROM annual_financial_metrics; DROP TABLE companies",
    "SELECT * FROM financial_facts",
    "SELECT * FROM companies",
    "SELECT * FROM read_csv('/etc/passwd')",
    "SELECT * FROM main.annual_financial_metrics",
    "SELECT * FROM information_schema.tables",
    "COPY annual_financial_metrics TO 'out.csv'",
    "SELECT read_text('/etc/passwd')",
    "",
]

GOOD_QUERIES = [
    "SELECT ticker, revenue_usd FROM annual_financial_metrics WHERE fiscal_year = 2025",
    "SELECT ticker, ROUND(operating_income_usd * 100.0 / revenue_usd, 2) FROM annual_financial_metrics",
    "SELECT ticker FROM annual_financial_metrics ORDER BY revenue_usd DESC LIMIT 1",
]


@pytest.mark.parametrize("sql", BAD_QUERIES)
def test_bad_queries_are_rejected(sql):
    with pytest.raises(UnsafeSQLError):
        validate_sql(sql)


@pytest.mark.parametrize("sql", GOOD_QUERIES)
def test_good_queries_pass(sql):
    assert validate_sql(sql).upper().startswith("SELECT")


def test_limit_is_added():
    assert "LIMIT 100" in validate_sql("SELECT * FROM annual_financial_metrics")
def test_ticker_and_year_are_added_to_a_simple_query():
    sql = validate_sql("SELECT revenue_usd FROM annual_financial_metrics WHERE ticker = 'TSLA' AND fiscal_year = 2024")
    assert sql.startswith("SELECT revenue_usd, ticker, fiscal_year FROM")


def test_aggregates_are_left_alone():
    sql = validate_sql("SELECT SUM(revenue_usd) AS total FROM annual_financial_metrics WHERE ticker = 'TSLA'")
    assert sql.startswith("SELECT SUM(revenue_usd) AS total FROM") and "fiscal_year," not in sql


def test_existing_columns_are_not_repeated():
    sql = validate_sql("SELECT ticker, fiscal_year, revenue_usd FROM annual_financial_metrics")
    assert sql.count("ticker") == 1 and sql.count("fiscal_year") == 1


def test_joins_are_left_alone():
    sql = validate_sql("SELECT a.revenue_usd FROM annual_financial_metrics a "
                       "JOIN annual_financial_metrics b ON a.ticker = b.ticker")
    assert sql.startswith("SELECT a.revenue_usd FROM")


def test_group_by_is_left_alone():
    sql = validate_sql("SELECT ticker, AVG(revenue_usd) FROM annual_financial_metrics GROUP BY ticker")
    assert "fiscal_year" not in sql


def test_explicit_big_limit_is_capped():
    assert validate_sql("SELECT ticker FROM annual_financial_metrics LIMIT 1000000").endswith("LIMIT 100")


def test_limit_just_above_the_cap_is_capped():
    assert validate_sql("SELECT ticker FROM annual_financial_metrics LIMIT 101").endswith("LIMIT 100")


def test_small_limit_is_kept():
    assert validate_sql("SELECT ticker FROM annual_financial_metrics LIMIT 5").endswith("LIMIT 5")
