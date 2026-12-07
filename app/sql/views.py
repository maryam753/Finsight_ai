import sys

sys.path.insert(0, ".")
from app.data.database import get_connection

def create_views(con):
    con.execute("""
        CREATE OR REPLACE VIEW annual_financial_metrics AS
        SELECT
            c.ticker,
            f.fiscal_year,
            MAX(CASE WHEN f.metric_code = 'revenue' THEN f.value END) AS revenue_usd,
            MAX(CASE WHEN f.metric_code = 'cost_of_revenue' THEN f.value END) AS cost_of_revenue_usd,
            MAX(CASE WHEN f.metric_code = 'gross_profit' THEN f.value END) AS gross_profit_usd,
            MAX(CASE WHEN f.metric_code = 'operating_income' THEN f.value END) AS operating_income_usd,
            MAX(CASE WHEN f.metric_code = 'net_income' THEN f.value END) AS net_income_usd,
            MAX(CASE WHEN f.metric_code = 'total_assets' THEN f.value END) AS total_assets_usd,
            MAX(CASE WHEN f.metric_code = 'total_liabilities' THEN f.value END) AS total_liabilities_usd,
            MAX(CASE WHEN f.metric_code = 'operating_cash_flow' THEN f.value END) AS operating_cash_flow_usd
        FROM financial_facts f
        JOIN companies c ON c.cik = f.cik
        GROUP BY c.ticker, f.fiscal_year
    """)

if __name__ == "__main__":
    con = get_connection()
    create_views(con)
    rows = con.execute(
        "SELECT * FROM annual_financial_metrics ORDER BY ticker, fiscal_year"
    ).fetchall()
    print("Rows in view:", len(rows))
    for r in rows:
        print(r)
    con.close()