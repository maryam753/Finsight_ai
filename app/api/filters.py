from app.agents.pipeline import detect_entities

NAMES = {"GOOGL": "Alphabet", "AMZN": "Amazon", "JNJ": "Johnson & Johnson", "KO": "Coca-Cola", "TSLA": "Tesla"}


def apply_filters(question, company_filters=None, fiscal_years=None):
    """Return (question to run, note for the warnings). A filter is used only if the question does not already name that kind of entity."""
    if not company_filters and not fiscal_years:
        return question, ""
    found_tickers, found_years = detect_entities(question)
    extra, notes = [], []
    if company_filters:
        if found_tickers:
            notes.append("company filter ignored because the question already names a company")
        else:
            extra.append("Company: " + ", ".join(NAMES[t] for t in company_filters) + ".")
            notes.append("company " + ", ".join(company_filters))
    if fiscal_years:
        if found_years:
            notes.append("fiscal year filter ignored because the question already names a year")
        else:
            extra.append("Fiscal year: " + ", ".join(str(y) for y in fiscal_years) + ".")
            notes.append("fiscal year " + ", ".join(str(y) for y in fiscal_years))
    text = question + (" (" + " ".join(extra) + ")" if extra else "")
    return text, "Filters: " + "; ".join(notes) + "."
