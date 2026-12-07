import os
import json
import time
import requests
from dotenv import load_dotenv

load_dotenv()
USER_AGENT = os.getenv("SEC_USER_AGENT")

def _download(url, save_path):
    # If we already saved it, use the saved copy
    if os.path.exists(save_path):
        print("Using saved copy:", save_path)
        with open(save_path) as f:
            return json.load(f)

    time.sleep(0.2)  # be polite to SEC
    response = requests.get(url, headers={"User-Agent": USER_AGENT})
    response.raise_for_status()
    data = response.json()

    os.makedirs("data/raw", exist_ok=True)
    with open(save_path, "w") as f:
        json.dump(data, f)
    print("Downloaded:", save_path)
    return data

def get_company_facts(cik):
    cik = str(cik).zfill(10)
    url = f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json"
    return _download(url, f"data/raw/facts_{cik}.json")

def get_submissions(cik):
    cik = str(cik).zfill(10)
    url = f"https://data.sec.gov/submissions/CIK{cik}.json"
    return _download(url, f"data/raw/submissions_{cik}.json")

COMPANIES = {
    "GOOGL": 1652044,
    "AMZN": 1018724,
    "JNJ": 200406,
    "KO": 21344,
    "TSLA": 1318605,
}

if __name__ == "__main__":
    for ticker, cik in COMPANIES.items():
        facts = get_company_facts(cik)
        get_submissions(cik)
        print(ticker, "->", facts["entityName"])