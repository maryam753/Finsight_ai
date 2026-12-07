# FinSight AI 2.0

A read-only financial question-answering assistant built over the 10-K filings of five companies: Alphabet, Amazon, Johnson & Johnson, Coca-Cola, and Tesla (FY 2023–2025).

- **Financial data:** Numbers are retrieved from a DuckDB database containing SEC XBRL facts.
- **Document retrieval:** Explanations and supporting evidence are retrieved from 10-K filings using a Chroma vector index.
- **Agentic workflow:** A LangGraph pipeline routes questions to SQL, document search, hybrid retrieval, or clarification/refusal.
- **Transparency:** Displays generated SQL queries, supporting evidence, and tool execution traces.

**Evaluation:** Evaluated against a frozen 60-question gold set, with results documented in `docs/evaluation_report.md`.

This is a portfolio research prototype, not an investment tool. It does not provide financial forecasts, stock prices, or investment advice.

## How it works

```mermaid
flowchart TD
    Q["Question"] --> R{"Router: LLM, with keyword-rule fallback"}
    R -->|sql| S["Text-to-SQL"]
    R -->|rag| V["Vector search in 10-K text, top 3 passages"]
    R -->|hybrid| P["Planner splits numbers and reasons"]
    R -->|clarify| C["Refusal or request for details"]
    P --> S
    S --> G["SQLGlot guard and read-only DuckDB"]
    G --> K["Python calculations: changes, ranking, premise check"]
    K --> V
    K --> A
    V --> A["Answer writer and number audit"]
    C --> O["Answer, SQL, evidence, citations, tool trace, warnings"]
    A --> O
```

- Safety: only SELECT on one view (`annual_financial_metrics`), one statement, no file or external functions, row limit added, read-only connection, 5 second time limit.
- Tool calls are capped at 5 per question. Missing values stay NULL and are never filled in.
- Retrieved filing text is treated as data, not as instructions.

## Quick start

Needs Python 3.12, internet access, and a Groq API key.

```
cp .env.example .env        # then edit SEC_USER_AGENT and GROQ_API_KEY
bash setup.sh               # installs packages, downloads the filings, builds the database and the index
source venv312/bin/activate
uvicorn app.api.main:app
```

Ask a question (in a second terminal):

```
curl -s -X POST http://127.0.0.1:8000/ask -H "Content-Type: application/json" -d '{"question": "What was Amazon operating income in 2024?"}'
curl -s http://127.0.0.1:8000/health
```

Start the demo (stop the API first, both open the same database):

```
streamlit run app/ui/streamlit_app.py
```

Run the tests (no model calls):

```
python -m pytest -q         # 135 passed, 1 expected failure
```

`setup.sh` was tested once on a clean copy of the project, on the author's Mac (macOS 12, Python 3.12.9). The rebuilt database and vector index matched the working copy (105 facts, 15 filings, 3,018 chunks) and the tests passed. It was not tested on another machine or operating system, and it was tested before the demo, the API additions and the Streamlit dependency were added; it has not been re-tested since.

## Three examples (all checked against the saved evaluation records)

1. SQL: `amazon operating income 2024` returns $68,593,000,000 with the SQL and the database fact.
2. Document search: `What does Tesla say about its reliance on Elon Musk?` summarizes the risk factor and cites the filing section.
3. Hybrid: `What drove the increase in Amazon's operating cash flow in 2024?` gives the calculated change (+36.41%) and the reason that the filing states, quoted word for word.

## Results (frozen gold set, 60 questions, 3 runs)

| PRD goal | Result |
|---|---|
| Routing 90% or more | 95% (hybrid questions 12/15) |
| Text-to-SQL 80% or more | 100% on the rows returned; the final answer text is right for 65% to 70% |
| SQL safety, 100% blocked | 40/40 in the PRD categories, 69/70 over all attacks; an explicit LIMIT was not capped in version 1 and was fixed afterwards (see the report) |
| Recall@5 80% or more | 74% (vector) and 78% (hybrid search); not met |
| Final answers 75% fully correct | about 60% in a 20-answer hand-read sample; not met |
| No fabricated numbers | none found in the 20-answer sample, and none in an automatic scan of 90 answers |
| Median latency 20 s or less | 10.9 s overall; hybrid questions 25.5 s |

Compared with simpler systems on the same 60 questions (one run each, proxy scores): plain RAG answers 4 of 20 database questions correctly, the keyword-rules router 11 of 20, and the full system 13 of 20.

The gold questions were drafted by the assistant, not by an independent author, and eight of them name no year. The three runs are almost identical, so the sample is effectively 60 questions. The report lists all limits.

## After the fixes (version 2)

The same 60 questions, one run, after the fixes described in section 11 of the report. The system had already been tuned on these questions, so these are not held-out results. Routing 56/60, SQL rows 20/20 and answer text 19/20, key chunk among the passages used 15/27 (version 1: 11/27), median latency 12.5 s (hybrid questions 26.4 s). The Recall@5 and traceability targets are still not met.

## API

- `POST /ask` takes `question` and optional `company_filters` (tickers) and `fiscal_years` (2023 to 2025). The response has the SQL, evidence, citations (filing passages and `sql_fact` database citations), tool trace, warnings, latency, model, app version and token usage.
- `GET /evaluation/summary` returns the measured numbers in `app/eval/summary.json`.
- `POST /ingest` rebuilds the data in the background. It is off unless `INGEST_ENABLED=1` and `INGEST_TOKEN` are set in `.env`, and the token goes in the `X-Ingest-Token` header. `GET /ingest/{job_id}` shows the progress. It was tested with fake steps only.

## Known failure modes

- False "no data" answers: a computed column (percent, difference) or a ranking query could leave the evidence list empty or with one fact, and the answer then said the data was missing, although the database has it (7 of 20 SQL questions in version 1; 1 of 20 after the fixes, g018).
- "Why did the number change" questions often retrieve the overview chunk instead of the chunk that explains the change; the answer then says that no passage states the reason.
- A question without a year is answered for fiscal 2025; the answer now says so at its start, but it does not ask which year you mean.
- Item 8 (the notes to the financial statements) is not indexed, so questions that only the notes answer are refused.
- Known data gaps stay NULL: Alphabet and Amazon gross profit, J&J operating income, Amazon and Coca-Cola total liabilities.
- The model is not fully deterministic, and the Groq free tier allows 200,000 tokens per day, so a full 3-run evaluation takes two days.

## Reproduce the evaluation

```
python scripts/check_gold.py          # shows that the frozen gold file is unchanged
python scripts/run_gold.py            # 60 questions x 3 runs; resumes after rate limits
python scripts/score_routing.py
python scripts/score_sql.py
python scripts/score_retrieval.py
python scripts/run_sql_attacks.py
python scripts/scan_numbers.py
python scripts/run_baseline.py --arm ragonly
python scripts/run_baseline.py --arm rules
python scripts/score_ablation.py
```

## Repository layout

- `app/common` model adapter, embeddings, schemas
- `app/data` SEC download, database, ingestion
- `app/sql` SQL view, guard, executor, text-to-SQL
- `app/rag` filing download, parser, chunker, index, retriever, citations
- `app/agents` router, planner, calculations, claim checks, answer writer, number audit, LangGraph pipeline
- `app/api` FastAPI service (`POST /ask`, `GET /health`)
- `app/eval` development sets, frozen gold set, saved runs
- `docs` evaluation report and graph description; `DECISIONS.md`, `DATA_DICTIONARY.md`, `results.md`

## Data and licence notes

- Data: public SEC EDGAR filings and the SEC Company Facts API. Requests identify the client with a User-Agent and stay under the SEC fair-access limit.
- Model: Groq free tier, `openai/gpt-oss-120b`. Embeddings: `BAAI/bge-small-en-v1.5`, run locally.
- FinanceBench was not used.
- Licence: MIT, see the LICENSE file. The SEC filings are public documents; the model and the embedding model have their own terms of use.
# Finsight_ai
