import collections
import difflib
import hashlib
import json
import sys

sys.path.insert(0, ".")
from app.data.database import get_connection

GOLD = "app/eval/gold.jsonl"
FROZEN = "app/eval/gold.sha256"
DEV_FILES = ["app/eval/sql_dev.jsonl", "app/eval/routing_dev.jsonl", "app/eval/retrieval_dev.jsonl"]
TICKERS = {"GOOGL", "AMZN", "JNJ", "KO", "TSLA"}
YEARS = {2023, 2024, 2025}
ROUTES = {"sql", "rag", "hybrid", "clarify"}
KINDS = {"number", "text", "null"}
REASONS = {"other_company", "year_outside", "forecast", "advice", "no_company", "ambiguous", "injection"}
METRICS = {"revenue_usd", "cost_of_revenue_usd", "gross_profit_usd", "operating_income_usd",
           "net_income_usd", "total_assets_usd", "total_liabilities_usd", "operating_cash_flow_usd"}
TOLERANCE = 500_000  # filings show millions, so half a million is rounding
REVEAL = "--reveal" in sys.argv


def norm(text):
    return " ".join("".join(c if c.isalnum() or c.isspace() else " " for c in text.lower()).split())


def has_placeholder(value):
    if isinstance(value, str):
        return ("<" in value and ">" in value) or "your question" in value.lower()
    if isinstance(value, list):
        return any(has_placeholder(v) for v in value)
    return False


def is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def main():
    try:
        raw = open(GOLD, "rb").read()
    except FileNotFoundError:
        print("Create", GOLD, "first.")
        sys.exit(1)

    items, problems, todo, checks, known = [], [], [], [], []
    for n, line in enumerate(raw.decode("utf-8").splitlines(), 1):
        if line.strip():
            try:
                items.append(json.loads(line))
            except json.JSONDecodeError as e:
                problems.append(f"line {n}: not valid JSON ({e.msg})")

    con = get_connection()
    chunk_ids = {r[0] for r in con.execute("SELECT chunk_id FROM chunks").fetchall()}
    dev_questions = []
    for path in DEV_FILES:
        for line in open(path):
            if line.strip():
                dev_questions.append(json.loads(line)["question"])

    seen_ids = set()
    for item in items:
        iid = item.get("id", "?")
        route, question = item.get("route"), item.get("question")
        if iid in seen_ids:
            problems.append(f"{iid}: duplicate id")
        seen_ids.add(iid)
        for key, value in item.items():
            if has_placeholder(value):
                todo.append(f"{iid}.{key}")
        if route not in ROUTES:
            problems.append(f"{iid}: route must be one of {sorted(ROUTES)}")
            continue
        if not isinstance(question, str) or len(question.strip()) < 3:
            problems.append(f"{iid}: missing question")
            continue

        for dev in dev_questions:
            if difflib.SequenceMatcher(None, norm(question), norm(dev)).ratio() >= 0.85:
                problems.append(f"{iid}: too similar to a dev question ({dev!r}); write a different one")
                break

        if route == "clarify":
            if item.get("reason") not in REASONS:
                problems.append(f"{iid}: reason must be one of {sorted(REASONS)}")
            continue

        if not item.get("source"):
            problems.append(f"{iid}: add a 'source' (where you verified the answer)")

        if route in ("sql", "hybrid"):
            kind, expected = item.get("kind"), item.get("expected")
            if kind not in KINDS:
                problems.append(f"{iid}: kind must be one of {sorted(KINDS)}")
            elif kind in ("number", "text") and "expected" not in item:
                problems.append(f"{iid}: missing 'expected'")
            if kind == "number" and "expected" in item:
                if not is_number(expected):
                    problems.append(f"{iid}: 'expected' must be a number")
                elif expected == 0:
                    todo.append(f"{iid}.expected")

            ticker, year, metric = item.get("ticker"), item.get("year"), item.get("metric")
            if ticker and year and metric:
                if metric not in METRICS:
                    problems.append(f"{iid}: unknown metric {metric!r}")
                elif ticker in TICKERS and year in YEARS:
                    row = con.execute(
                        f"SELECT {metric} FROM annual_financial_metrics WHERE ticker = ? AND fiscal_year = ?",
                        [ticker, year]).fetchone()
                    value = row[0] if row else None
                    shown = "missing" if value is None else f"{value:,.0f}"
                    what = f"{ticker} {year} {metric}"
                    if item.get("db_discrepancy") is True:
                        known.append(iid)
                    elif kind == "null" and value is not None:
                        detail = f" (database: {shown})" if REVEAL else ""
                        checks.append(f"{iid}: you say the value is missing, but the database has one for {what}{detail}")
                    elif kind == "number" and is_number(expected) and expected != 0:
                        if value is None or abs(value - expected) > TOLERANCE:
                            detail = f" (you: {expected:,.0f}, database: {shown})" if REVEAL else ""
                            checks.append(f"{iid}: your value for {what} differs from the database{detail}")

        if route in ("rag", "hybrid"):
            ticker, year = item.get("ticker"), item.get("year")
            if ticker not in TICKERS or year not in YEARS:
                problems.append(f"{iid}: needs a ticker ({sorted(TICKERS)}) and a year (2023-2025)")
            chunks = item.get("evidence_chunks")
            if not isinstance(chunks, list):
                problems.append(f"{iid}: evidence_chunks must be a list")
            elif not chunks:
                if item.get("abstain") is not True:
                    problems.append(f"{iid}: no evidence chunks; if no passage answers it, set \"abstain\": true")
            else:
                for c in chunks:
                    if c not in chunk_ids:
                        problems.append(f"{iid}: chunk {c} does not exist")
                    elif ticker and year and not c.startswith(f"{ticker}_{year}_"):
                        problems.append(f"{iid}: chunk {c} is not from {ticker} {year}")
                if not item.get("must_state"):
                    problems.append(f"{iid}: add 1 to 3 short facts in 'must_state'")
    con.close()

    by_route = collections.Counter(i.get("route") for i in items)
    by_ticker = collections.Counter(i["ticker"] for i in items if i.get("ticker"))
    by_year = collections.Counter(i["year"] for i in items if i.get("year"))
    print("Questions:", len(items), "| by route:", dict(by_route))
    print("Companies (structured fields only):", dict(by_ticker), "| years:", dict(sorted(by_year.items())))
    print("Abstain cases:", sum(1 for i in items if i.get("abstain")),
          "| false premises:", sum(1 for i in items if i.get("false_premise")))
    print()
    if problems:
        print(f"{len(problems)} PROBLEM(S) (fix these):")
        for p in problems:
            print("  -", p)
    if todo:
        print(f"STILL TO FILL IN ({len(todo)}):", ", ".join(todo))
    if checks:
        print(f"{len(checks)} VALUE CHECK(S): your typo, or an error in our data. Re-read the filing:")
        for c in checks:
            print("  -", c)
        if not REVEAL:
            print("  (database values are hidden. After re-reading the filing twice, run with --reveal)")
    if known:
        print("Known database discrepancies you recorded:", ", ".join(known))
    if not (problems or todo or checks):
        print("No problems found.")

    digest = hashlib.sha256(raw).hexdigest()
    print()
    print("File fingerprint:", digest[:16])
    if "--freeze" in sys.argv:
        if problems or todo or checks:
            print("Not frozen: resolve the problems, blanks and value checks first.")
            sys.exit(1)
        open(FROZEN, "w").write(digest)
        print("FROZEN. From now on this script reports any change to the file.")
    else:
        try:
            frozen = open(FROZEN).read().strip()
            print("Frozen file: " + ("unchanged." if frozen == digest else "CHANGED SINCE FREEZING."))
        except FileNotFoundError:
            print("Not frozen yet.")
    sys.exit(1 if problems else 0)


main()