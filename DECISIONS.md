# Project decisions
- Companies: GOOGL, AMZN, JNJ, KO, TSLA
- Years: FY2023 to FY2025
- LLM: Groq (free tier) through an adapter in app/common/llm.py (see deviations below)
- Reports: 10-K in HTML format
## Known data gaps (verified Nov 2026)
Missing values stay NULL. We never substitute a non-equivalent number.

- Alphabet gross profit: company does not report this line.
- Amazon gross profit (FY2023-25): not found in SEC tags.
- Amazon, Coca-Cola total liabilities: no single total-liabilities line reported.
- J&J operating income: not reported; pre-tax earnings is a different measure.
- Gross profit may later be calculated as revenue - cost of revenue,
  and must always be labelled "calculated".

## Verification log
- Amazon FY2024 revenue (637,959 million) matched the 10-K filed 2025-02-07.
## Deviations from the PRD (and why)
- LLM: Groq (openai/gpt-oss-120b) instead of Ollama. The Ollama app needs a newer macOS than the
  development machine (2015 MacBook Pro, macOS 12). The adapter keeps Ollama a one-block change.
- Python 3.12 environment (venv312) instead of 3.14. PyTorch 2.2.2 is the last release with Intel Mac
  builds, and it has no Python 3.14 wheel. Pinned: numpy<2, torch==2.2.2, sentence-transformers<4,
  transformers<4.50.
- Embeddings: BAAI/bge-small-en-v1.5 (384 dimensions) via Sentence Transformers, stored in Chroma, as in the PRD.
  (A hosted embedding API was tried first and rejected: its free tier was unavailable for the project.)
- Filing sections indexed: Items 1, 1A, 7 and 7A only. Item 8 (financial statements) is mostly tables and the
  numbers already live in DuckDB.
- Reranker (cross-encoder/ms-marco-MiniLM-L-6-v2) tested and NOT adopted: no benefit on the dev set
  (see results.md).
- metric_dictionary lives in code (app/data/metrics.py), not as a database table.
- financial_facts has no fact_id column. A fact is identified by (cik, metric_code, period_end), and
  accession_no links it to filings.
- Citations use the section (for example "Item 7: Management's Discussion and Analysis") because the HTML
  filings have no stable page numbers.
- Router: LLM router (Groq) with the keyword-rule router as fallback. Rules scored 25/28 on the routing dev set
  (they cannot detect "stated change + why"), LLM 28/28 (see caveats in results.md).
  - API: /ask accepts only "question" for now (company_filters and fiscal_years are not implemented), and
  /ingest and /evaluation/summary are not built yet.
- API serves one request at a time (a lock), because DuckDB does not allow a writable and a read-only
  connection with different settings to the same file in one process.
## Known failure modes
- Fixed-size chunks sometimes cut across topics (for example chunk TSLA_2024_7_030).
- Keyword search (BM25) fails on paraphrased questions; vector search ranks general overview chunks too high.
- Questions about reasons need the narrative filing text, and a reason for a gross margin change does not
  explain a net income change (see results.md).
  - The pipeline always returns the nearest passages, even when none of them answers the question
  (for example "What does Alphabet say about its cybersecurity processes?" returned a Google Cloud product
  sentence as support). To be handled by the Week 5 answer step.
- Quoted evidence can start mid-sentence, because chunks overlap by about 200 characters.
- Item 1C (Cybersecurity) was missing from the first index and was added after a test query exposed it.
## Evaluation protocol (20 Nov 2026)
- Dev sets (written with the assistant, used for tuning): SQL 20, routing 28, retrieval 12 questions.
- Gold set: written by the project owner without looking at the dev sets, and not run through the system
  before freezing. Verified against the filings (numbers in millions x 1,000,000; passages by keyword search).
  Frozen with `python scripts/check_gold.py --freeze` (the fingerprint is stored in app/eval/gold.sha256).
- Each gold question is run 3 times (the model is not fully deterministic); results are reported per run.
- After the first scoring, any fix made on seen questions is reported as "after fixes on seen questions".
- g001-g020 (SQL) and g061-g070 (can't-answer) were drafted by the assistant. SQL answer keys are reference
  values from the database view, so the SQL test measures query writing, not data correctness. Four values
  (g001, g004, g006, g007) were confirmed in the filings by the project owner. A separate data audit covers
  the rest. The report will say these questions were not written independently.
## Change after the Week 6 evaluation
- SQL guard (app/sql/validator.py): a LIMIT above 100, or one that is not a plain number, is now replaced by 100. Found by the attack suite (an explicit LIMIT 1000000 returned 50,625 rows). Version 1 results are in app/eval/runs/sql_attacks_v1.json. Tests: 90 passed, 1 expected failure. The gold-set runs were not repeated after this change.
