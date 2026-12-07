import json
import sys
from datetime import date, timedelta

sys.path.insert(0, ".")
from app.data.sec_client import COMPANIES
from app.data.database import get_connection, create_tables, load_companies

FIRST_YEAR, LAST_YEAR = 2023, 2025

def fiscal_year_of(end):
    return (date.fromisoformat(end) - timedelta(days=20)).year

def ingest():
    con = get_connection()
    create_tables(con)
    load_companies(con)

    for ticker, cik in COMPANIES.items():
        with open(f"data/raw/submissions_{str(cik).zfill(10)}.json") as f:
            recent = json.load(f)["filings"]["recent"]

        # SEC stores each field as a separate list, so we walk them together
        for i in range(len(recent["form"])):
            if recent["form"][i] != "10-K":
                continue
            report_date = recent["reportDate"][i]
            fy = fiscal_year_of(report_date)
            if not (FIRST_YEAR <= fy <= LAST_YEAR):
                continue

            accn = recent["accessionNumber"][i]
            url = (
                f"https://www.sec.gov/Archives/edgar/data/{cik}/"
                f"{accn.replace('-', '')}/{recent['primaryDocument'][i]}"
            )
            con.execute(
                "INSERT OR REPLACE INTO filings VALUES (?,?,?,?,?,?,?)",
                [accn, cik, "10-K", fy, report_date, recent["filingDate"][i], url],
            )

    print("Total rows in filings:", con.execute("SELECT COUNT(*) FROM filings").fetchone()[0])
    print()
    for r in con.execute("""
        SELECT c.ticker, f.fiscal_year, f.filed_at, f.source_url
        FROM filings f JOIN companies c ON c.cik = f.cik
        ORDER BY c.ticker, f.fiscal_year
    """).fetchall():
        print(r)

    print()
    orphans = con.execute("""
        SELECT COUNT(*) FROM financial_facts ff
        LEFT JOIN filings fl ON fl.accession_no = ff.accession_no
        WHERE fl.accession_no IS NULL
    """).fetchone()[0]
    print("Facts that do NOT link to a filing (should be 0):", orphans)
    con.close()

if __name__ == "__main__":
    ingest()