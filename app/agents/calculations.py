import re

FALL_WORDS = r"\b(fell|fall|falls|fallen|drop|dropped|decrease|decreased|decline|declined)\b"
RISE_WORDS = r"\b(rose|rise|rises|grew|grow|growth|increase|increased)\b"


def _label(metric):
    return metric.replace("_usd", "").replace("_", " ")


def compute_changes(columns, rows, default_ticker=None):
    """Change between consecutive years for every company and *_usd column in the SQL result."""
    cols = [str(c).lower() for c in columns]
    if "fiscal_year" not in cols:
        return []
    year_i = cols.index("fiscal_year")
    ticker_i = cols.index("ticker") if "ticker" in cols else None
    metric_is = [i for i, c in enumerate(cols) if c.endswith("_usd")]

    series = {}
    for row in rows:
        year = row[year_i]
        if not isinstance(year, int):
            continue
        ticker = row[ticker_i] if ticker_i is not None else default_ticker
        for i in metric_is:
            value = row[i]
            if isinstance(value, (int, float)):
                series.setdefault((ticker, cols[i]), {})[year] = float(value)

    changes = []
    for (ticker, metric), by_year in series.items():
        years = sorted(by_year)
        for start, end in zip(years, years[1:]):
            before, after = by_year[start], by_year[end]
            percent = None if before == 0 else round((after - before) / abs(before) * 100, 2)
            changes.append({
                "name": f"change_in_{metric}",
                "ticker": ticker,
                "metric": metric,
                "from_year": start,
                "to_year": end,
                "from_value": before,
                "to_value": after,
                "absolute_change": round(after - before, 2),
                "percent_change": percent,
                "formula": "absolute = to - from; percent = (to - from) / |from| * 100",
                "source": "annual_financial_metrics (SQL result)",
            })
    return changes


def check_premise(question, changes):
    """Warn when the question assumes a direction that the numbers contradict."""
    text = question.lower()
    fall = bool(re.search(FALL_WORDS, text))
    rise = bool(re.search(RISE_WORDS, text))
    if fall == rise or not changes:
        return []
    if len({c["ticker"] for c in changes}) != 1 or len({c["metric"] for c in changes}) != 1:
        return []

    last = max(changes, key=lambda c: c["to_year"])
    change = last["absolute_change"]
    if (fall and change > 0) or (rise and change < 0):
        assumed = "a decrease" if fall else "an increase"
        actual = "increased" if change > 0 else "decreased"
        pct = f" ({last['percent_change']:+.2f}%)" if last["percent_change"] is not None else ""
        return [
            f"The question assumes {assumed}, but {_label(last['metric'])} for "
            f"{last['ticker'] or 'the company'} {actual} from {last['from_year']} to {last['to_year']}{pct}."
        ]
    return []


def pick_focus(question, changes):
    """For 'which company ...' questions with a direction, rank the companies.

    Returns (ticker or None, extra calculation records, warnings).
    """
    text = question.lower()
    wants_drop = bool(re.search(FALL_WORDS, text))
    wants_rise = bool(re.search(RISE_WORDS, text))
    tickers = {c["ticker"] for c in changes if c["ticker"]}
    metrics = {c["metric"] for c in changes}
    if (not re.search(r"\bwhich\b", text) or len(tickers) < 2
            or len(metrics) != 1 or wants_drop == wants_rise):
        return None, [], []

    latest = {}
    for c in changes:
        if c["ticker"] and (c["ticker"] not in latest or c["to_year"] > latest[c["ticker"]]["to_year"]):
            latest[c["ticker"]] = c
    if len({(c["from_year"], c["to_year"]) for c in latest.values()}) != 1:
        return None, [], ["The companies' comparison periods differ, so no company was singled out."]

    reverse = wants_rise  # a rise is ranked largest first; a drop is ranked most negative first
    by_abs = sorted(latest.values(), key=lambda c: c["absolute_change"], reverse=reverse)
    by_pct = sorted(latest.values(),
                    key=lambda c: c["percent_change"] if c["percent_change"] is not None else 0,
                    reverse=reverse)

    warnings = []
    if by_abs[0]["ticker"] != by_pct[0]["ticker"]:
        warnings.append("The company with the largest dollar change differs from the one with the "
                        "largest percentage change; ranked by dollar change.")
    record = {
        "name": "ranking_by_absolute_change",
        "metric": by_abs[0]["metric"],
        "direction": "largest increase" if reverse else "largest decrease",
        "order": [
            {"ticker": c["ticker"], "from_year": c["from_year"], "to_year": c["to_year"],
             "absolute_change": c["absolute_change"], "percent_change": c["percent_change"]}
            for c in by_abs
        ],
    }
    return by_abs[0]["ticker"], [record], warnings
COMPANY_NAMES = {
    "TSLA": "Tesla", "AMZN": "Amazon", "GOOGL": "Alphabet",
    "JNJ": "Johnson & Johnson", "KO": "Coca-Cola",
}


def focus_question(ticker, ranking):
    """A search question built from the company the calculator chose."""
    first = ranking["order"][0]
    verb = "increase" if "increase" in ranking["direction"] else "decrease"
    metric = ranking["metric"].replace("_usd", "").replace("_", " ")
    return f"Why did {COMPANY_NAMES[ticker]}'s {metric} {verb} in {first['to_year']}?"