import re
import sys

sys.path.insert(0, ".")
from app.common.llm import generate

ROUTES = {"sql", "rag", "hybrid", "clarify"}

SYSTEM_PROMPT = """You route questions for a financial question-answering system.

The system has ONLY this data:
- Companies: Alphabet/Google (GOOGL), Amazon (AMZN), Johnson & Johnson (JNJ),
  Coca-Cola (KO), Tesla (TSLA).
- Fiscal years 2023, 2024 and 2025 only.
- A database of annual numbers: revenue, cost of revenue, gross profit, operating income,
  net income, total assets, total liabilities, operating cash flow.
- The text of each company's 10-K filing: business description, risk factors, and
  management's discussion of results.

Choose exactly one route:
- sql: the answer is a number or a calculation from the database (including comparisons
  across companies or years).
- rag: the answer is an explanation or description found in the filing text, and no
  number needs to be looked up.
- hybrid: the question needs a number from the database AND an explanation from the
  filing text. This includes questions that state a change (for example "X fell")
  and ask why, because the stated change should be checked against the numbers.
- clarify: the question cannot be answered as asked. Use it when the question names
  no company and is not a comparison across companies, names a company or a year
  outside the data, asks for a forecast, or asks for investment advice.

Examples:
- "Which company had the largest total assets in 2024?" -> sql
- "What does Johnson & Johnson say about supply chain risks?" -> rag
- "What was Alphabet's net income in 2025 and what drove the change from 2024?" -> hybrid
- "What were Microsoft's liabilities in 2024?" -> clarify

Reply with exactly one word: sql, rag, hybrid or clarify."""


def route_by_llm(question):
    try:
        raw = generate(question, system=SYSTEM_PROMPT)
    except Exception as e:
        return {"route": "error", "reason": str(e)[:100]}
    match = re.search(r"\b(sql|rag|hybrid|clarify)\b", raw.lower())
    if match is None:
        return {"route": "invalid", "reason": raw[:100]}
    return {"route": match.group(1), "reason": "model choice"}