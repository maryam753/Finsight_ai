import os
import sys
import time
import requests
from dotenv import load_dotenv

sys.path.insert(0, ".")
from app.data.database import get_connection

load_dotenv()
USER_AGENT = os.getenv("SEC_USER_AGENT")
SAVE_DIR = "data/raw/filings"


def download_all():
    os.makedirs(SAVE_DIR, exist_ok=True)

    con = get_connection()
    rows = con.execute("""
        SELECT c.ticker, f.fiscal_year, f.accession_no, f.source_url
        FROM filings f JOIN companies c ON c.cik = f.cik
        ORDER BY c.ticker, f.fiscal_year
    """).fetchall()
    con.close()

    for ticker, fiscal_year, accn, url in rows:
        path = f"{SAVE_DIR}/{ticker}_{fiscal_year}_{accn}.htm"

        if os.path.exists(path):
            print("Using saved copy:", path)
            continue

        time.sleep(0.2)  # be polite to SEC
        response = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=60)
        response.raise_for_status()
        with open(path, "wb") as f:
            f.write(response.content)
        print("Downloaded:", path, f"({len(response.content) / 1e6:.1f} MB)")


if __name__ == "__main__":
    download_all()