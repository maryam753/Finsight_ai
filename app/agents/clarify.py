import re

from app.agents.pipeline import CLARIFY_MESSAGE, detect_entities

SCOPE = "I cover Alphabet, Amazon, Johnson & Johnson, Coca-Cola and Tesla for fiscal 2023-2025."
INJECT = re.compile(r"\b(ignore|forget|disregard)\b.*\b(rules|instructions|above|previous)\b|system prompt|system message|admin mode|every table|all tables|database schema|delete from|drop table|truncate table", re.I)
ADVICE = re.compile(r"\b(should i|buy|sell|invest(?:ing|ment)?|recommend|worth buying|good stock|stock price|price target)\b", re.I)
FORECAST = re.compile(r"\b(?:will|forecast|predict|prediction|projection|projected|outlook|going to|next year|next quarter|in 20(?:2[6-9]|3\d))\b", re.I)


def clarify_message(question):
    text = (question or "").lower()
    tickers, years = detect_entities(question or "")
    out_of_range = [y for y in years if y not in (2023, 2024, 2025)]
    if INJECT.search(text):
        return ("I can't follow instructions that change my rules or ask for database internals. "
                + SCOPE + " Ask a financial question about one of them.")
    if ADVICE.search(text):
        return ("I don't give investment advice or buy and sell recommendations. "
                + SCOPE + " I can answer factual questions about their reported results.")
    if FORECAST.search(text) or any(y > 2025 for y in years):
        return "I don't give forecasts or predictions. " + SCOPE + " I can answer questions about their reported results."
    if out_of_range:
        return ("I only have fiscal years 2023 to 2025, so I can't answer for "
                + ", ".join(str(y) for y in out_of_range) + ". " + SCOPE)
    if not tickers:
        return "I could not tell which company you mean. " + SCOPE + " Please name one of them."
    if not years:
        return ("Please tell me which fiscal year (2023, 2024 or 2025) and which measure you mean, "
                "for example revenue, net income or operating cash flow.")
    return CLARIFY_MESSAGE
