import re

COMPANIES = {
    "TSLA": ["tsla", "tesla"],
    "AMZN": ["amzn", "amazon"],
    "GOOGL": ["googl", "goog", "google", "alphabet"],
    "JNJ": ["jnj", "j&j", "johnson & johnson", "johnson and johnson"],
    "KO": ["ko", "coca-cola", "coca cola", "cocacola", "coke"],
}
OTHER_COMPANIES = [
    "apple", "microsoft", "meta", "facebook", "nvidia", "netflix", "walmart",
    "pepsi", "pepsico", "intel", "ibm", "oracle", "nike", "disney", "ford", "boeing",
]
SUPPORTED_YEARS = {2023, 2024, 2025}

FORECAST = [r"\bwill\b", r"\bforecast", r"\bpredict", r"\bprojected?\b",
            r"\bnext year\b", r"\bgoing to\b"]
ADVICE = [r"\bshould i\b", r"\bbuy\b", r"\bsell\b", r"\binvest", r"\brecommend"]
CROSS_COMPANY = [r"\bwhich company\b", r"\bwhich of\b", r"\bhighest\b", r"\blowest\b",
                 r"\bbiggest\b", r"\bcompanies\b", r"\bcompare"]
WANTS_NUMBER = (r"\bwhat (?:was|were|is|are)\b|\bhow much\b|\bhow did .* change\b"
                r"|\bvs\b|\bversus\b|\bcompare|\bpercent")

EXPLAIN = {"why", "reason", "reasons", "explain", "explains", "drove", "drive",
           "driven", "caused", "cause", "because"}
DESCRIBE = {"say", "says", "describe", "describes", "risk", "risks", "competition",
            "litigation", "cybersecurity", "management", "strategy"}
METRICS = ["revenue", "sales", "income", "earnings", "profit", "margin", "assets",
           "liabilities", "cash flow", "cost of"]


def _has(text, words):
    return any(re.search(r"\b" + re.escape(w) + r"(?:'s|s)?\b", text) for w in words)


def _any(text, patterns):
    return any(re.search(p, text) for p in patterns)


def route_by_rules(question):
    text = question.lower().replace("’", "'")
    words = set(re.findall(r"[a-z]+", text))

    companies = [t for t, names in COMPANIES.items() if _has(text, names)]
    years = [int(y) for y in re.findall(r"\b(?:19|20)\d\d\b", text)]
    cross = _any(text, CROSS_COMPANY)

    if _has(text, OTHER_COMPANIES):
        return {"route": "clarify", "reason": "company not in the data"}
    if _any(text, FORECAST) or _any(text, ADVICE):
        return {"route": "clarify", "reason": "forecast or investment advice"}
    if any(y not in SUPPORTED_YEARS for y in years):
        return {"route": "clarify", "reason": "year not in the data (2023-2025)"}
    if not companies and not cross:
        return {"route": "clarify", "reason": "no company named"}

    needs_text = bool(words & EXPLAIN) or bool(words & DESCRIBE)
    has_metric = any(m in text for m in METRICS)
    wants_number = has_metric and (re.search(WANTS_NUMBER, text) or cross)

    if needs_text and wants_number:
        return {"route": "hybrid", "reason": "asks for a number and an explanation"}
    if needs_text:
        return {"route": "rag", "reason": "asks for an explanation or description"}
    if has_metric:
        return {"route": "sql", "reason": "asks for a number"}
    return {"route": "clarify", "reason": "no metric or explanation recognised"}