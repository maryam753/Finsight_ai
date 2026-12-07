import json
import sys
from datetime import date, timedelta

sys.path.insert(0, ".")
from app.data.metrics import METRICS
from app.data.sec_client import COMPANIES
from app.data.database import get_connection, create_tables, load_companies

FIRST_YEAR, LAST_YEAR = 2023, 2025

def days_between(start, end):
    return (date.fromisoformat(end) - date.fromisoformat(start)).days

def fiscal_year_of(end):
    # Some companies (like J&J) end their year on Dec 28 - Jan 3.
    # Going back 20 days puts Jan 1, 2023 back into 2022.
    return (date.fromisoformat(end) - timedelta(days=20)).year

def clean_facts(gaap, info):
    best = {}  # period_end -> (sort_key, card, tag)
    for tag_index, tag in enumerate(info["tags"]):
        if tag not in gaap or "USD" not in gaap[tag]["units"]:
            continue
        for c in gaap[tag]["units"]["USD"]:
            if c["form"] != "10-K":
                continue
            if info["type"] == "period":
                if "start" not in c or not (350 <= days_between(c["start"], c["end"]) <= 380):
                    continue
            fy = fiscal_year_of(c["end"])
            if not (FIRST_YEAR <= fy <= LAST_YEAR):
                continue
            # newest filing wins; if tied, the earlier name in our list wins
            key = (c["filed"], -tag_index)
            if c["end"] not in best or key > best[c["end"]][0]:
                best[c["end"]] = (key, c, tag)
    return [(c, tag) for _, c, tag in best.values()]

def ingest():
    con = get_connection()
    create_tables(con)
    load_companies(con)

    for ticker, cik in COMPANIES.items():
        with open(f"data/raw/facts_{str(cik).zfill(10)}.json") as f:
            gaap = json.load(f)["facts"]["us-gaap"]

        for metric, info in METRICS.items():
            for c, tag in clean_facts(gaap, info):
                con.execute(
                    "INSERT OR REPLACE INTO financial_facts VALUES (?,?,?,?,?,?,?,?,?,?)",
                    [cik, metric, c["val"], "USD", c.get("start"), c["end"],
                     fiscal_year_of(c["end"]), tag, c["accn"], c["filed"]],
                )

    count = con.execute("SELECT COUNT(*) FROM financial_facts").fetchone()[0]
    print("Total rows in financial_facts:", count)
    con.close()

if __name__ == "__main__":
    ingest()