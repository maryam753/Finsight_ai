#!/usr/bin/env bash
# FinSight AI 2.0 one-command setup. Run from the project folder: bash setup.sh
# Needs Python 3.12, internet access (SEC EDGAR, Hugging Face), and a Groq API key in .env.
set -euo pipefail
cd "$(dirname "$0")"

if ! command -v python3.12 >/dev/null 2>&1; then
  echo "Python 3.12 is required (python3.12 not found)."; exit 1
fi
[ -d venv312 ] || python3.12 -m venv venv312
source venv312/bin/activate
pip install --upgrade pip
pip install -r requirements.txt

if [ ! -f .env ]; then
  cp .env.example .env
  echo "Created .env. Edit it (SEC_USER_AGENT and GROQ_API_KEY), then run this script again."
  exit 1
fi
if grep -q "your.email@example.com\|your_groq_api_key_here" .env; then
  echo ".env still has the example values. Edit SEC_USER_AGENT and GROQ_API_KEY first."; exit 1
fi

mkdir -p data/raw/filings
echo "1/8 tables and companies";        python app/data/database.py
echo "2/8 SEC facts and submissions";   python app/data/sec_client.py
echo "3/8 financial facts";             python app/data/ingest_facts.py
echo "4/8 filings table";               python app/data/ingest_filings.py
echo "5/8 download 10-K documents";     python app/rag/download_filings.py
echo "6/8 split into chunks";           python app/rag/ingest_chunks.py
echo "7/8 embed chunks into Chroma";    python app/rag/index_chunks.py
echo "8/8 SQL view";                    python app/sql/views.py
echo "Running tests (no model calls)";  python -m pytest -q
echo "Setup finished. Start the API with: uvicorn app.api.main:app"
