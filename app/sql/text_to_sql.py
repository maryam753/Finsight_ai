import sys

sys.path.insert(0, ".")
from app.common.llm import generate
from app.sql.validator import validate_sql, UnsafeSQLError
from app.sql.executor import run_safe_query

SYSTEM_PROMPT = """You write DuckDB SQL for a financial database.

You may use ONLY this view:

annual_financial_metrics(
    ticker,                    -- text: GOOGL, AMZN, JNJ, KO, TSLA
    fiscal_year,               -- integer: 2023, 2024 or 2025
    revenue_usd,
    cost_of_revenue_usd,
    gross_profit_usd,
    operating_income_usd,
    net_income_usd,
    total_assets_usd,
    total_liabilities_usd,
    operating_cash_flow_usd
)

Rules:
- All money values are in full US dollars (not millions).
- Some values are NULL because the company does not report them. Never replace
  or invent a missing value.
- For ratios (margins, growth), calculate them in SQL and use ROUND(..., 2).
- For a question about specific companies or years, always include ticker and fiscal_year in the SELECT
  list, so every number can be matched to its company and year. Leave them out only when the query
  combines several years or companies into one value (a sum, an average, a count).
- Write exactly one SELECT statement. No other statement types.
- Return ONLY the SQL. No explanation and no markdown fences.
- If the question cannot be answered from these columns (for example it asks WHY
  something happened, or asks about stock prices or forecasts), return exactly:
  CANNOT_ANSWER
"""


def clean_sql(text):
    """Remove ```sql fences if the model added them anyway."""
    text = text.strip()
    if text.startswith("```"):
        lines = text.split("\n")
        lines = [ln for ln in lines if not ln.strip().startswith("```")]
        text = "\n".join(lines).strip()
    return text


def repair_sql(question, bad_sql, error):
    prompt = f"""The question was: {question}

You wrote this SQL:
{bad_sql}

It failed with this error:
{error}

Write a corrected SQL query. Follow all the rules.
Return ONLY the SQL, or CANNOT_ANSWER."""
    return clean_sql(generate(prompt, system=SYSTEM_PROMPT))


def question_to_sql_result(question):
    sql = clean_sql(generate(question, system=SYSTEM_PROMPT))
    if sql == "CANNOT_ANSWER":
        return {"status": "cannot_answer", "question": question}

    repaired = False
    for attempt in (1, 2):  # attempt 1 = original, attempt 2 = the one repair
        try:
            result = run_safe_query(sql)
            result["status"] = "ok"
            result["question"] = question
            result["repaired"] = repaired
            return result
        except Exception as e:
            error = str(e)
            blocked = isinstance(e, UnsafeSQLError)
            if attempt == 2:
                return {
                    "status": "blocked" if blocked else "error",
                    "question": question,
                    "sql": sql,
                    "error": error,
                    "repaired": repaired,
                }
            # first failure: ask the model to fix it, once
            sql = repair_sql(question, sql, error)
            repaired = True
            if sql == "CANNOT_ANSWER":
                return {"status": "cannot_answer", "question": question}