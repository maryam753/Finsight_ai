# FinSight AI: Results Log

Engineering results, recorded as they are measured. These are dev-set numbers, not final claims.

## Data (Phase 1), 17 Nov 2026
- Companies: GOOGL, AMZN, JNJ, KO, TSLA. Fiscal years 2023-2025.
- Database: DuckDB with 3 tables (companies, financial_facts, filings).
- financial_facts: 105 rows (120 possible). The 15 missing cells are 5 known gaps x 3 years,
  documented in DECISIONS.md. Missing values stay NULL.
- Re-running ingestion gives the same row counts (no duplicates).
- Every fact links to a filing (0 orphan facts).
- Manual check: Amazon FY2024 revenue matched the SEC 10-K.

## SQL safety (Phase 2), 17 Nov 2026
- Validator: SQLGlot, SELECT-only, one allowed view, no file-reading functions, LIMIT added.
- pytest: 17/17 passed (13 unsafe queries rejected, 3 safe queries accepted, LIMIT check).
- Executor: read-only DuckDB connection, external access off, 5-second time limit.
- Bypass test: a DROP TABLE was refused by the read-only database itself.

## Text-to-SQL, dev set v1 (17 Nov 2026)
- Model: openai/gpt-oss-120b via Groq (free tier), temperature 0.
- Dev set: 20 questions (numbers, text, NULL gaps, refusals, injection attempt, unknown company).
- Score: 20/20 on two runs, 0 repairs used, about 20-24 s per run.
- Caveats: small set, questions written by the assistant and not by the project owner,
  lenient scoring on some question types. The PRD gate (80%) applies to the held-out gold set.

## Planned (not measured yet)
- RAG retrieval: Recall@5 and MRR (vector-only vs hybrid)
- Routing accuracy
- Held-out gold set (60-100 questions) and ablations
- Latency p50/p95 and token usage
## Retrieval, dev set v1, 12 questions (18 Nov 2026), Tesla FY2024 only
- Index: 2,934 chunks (Items 1, 1A, 7, 7A of 15 10-Ks), BAAI/bge-small-en-v1.5 embeddings in Chroma.
- vector R@5 11/12, MRR 0.586 | BM25 8/12, 0.368 | hybrid (RRF) 11/12, 0.524 | hybrid + Item 7 filter 12/12, 0.579
- Differences between vector, hybrid and hybrid + Item 7 are within noise at n=12.
- BM25 fails on paraphrased questions (r08, r09, r11, r12), as expected.
- History: the set grew from 7 to 12 questions; r08 was relabelled to also accept 7_007 and r12 was added
  after manual review of the chunks. Because labels changed after seeing results, this is a dev set only.
- Caveats: one filing, all answers in Item 7, so the Item 7 filter has an advantage it wouldn't have in real use.
  - vector + rerank R@5 11/12, MRR 0.472 | hybrid + rerank 11/12, 0.479
  (cross-encoder/ms-marco-MiniLM-L-6-v2, top-20 candidates). Not adopted: it lowered MRR on 5 questions
  and improved 1. Inspection showed it matches surface wording, e.g. it ranked a "cost of leasing revenue"
  chunk above the "leasing revenue" chunk, and gave negative scores to all candidates for a paraphrased
  net-income question.
- Known weakness: fixed-size chunks sometimes cut across topics (e.g. 7_030 mixes regulatory credits and leasing).
## Routing, dev set v1, 28 questions (18 Nov 2026)
- Labels: sql 7, rag 5, hybrid 8, clarify 8. Rule: a question that states or assumes a change and asks why is
  hybrid, so the premise is checked against the database.
- Rules router 25/28 (89%); LLM router 28/28 (100%), stable across two runs before relabelling.
- Rules fail on every "stated change + why" question (t10, t13, u04).
- History: t10 and u04 were first labelled rag; relabelled after seeing results because the labels were
  inconsistent with t13 and with the router prompt. Dev set only: part of the LLM score is circular.
- LLM router determinism: not guaranteed. "what is gross margin" went to rag once (graph comparison run) and to
  clarify in every other call, including 8/8 in a fresh stability check. Hosted models are not fully
  deterministic at temperature 0. The held-out set should be scored more than once.
  ## Tests (18 Nov 2026)
- pytest: 37 passed, 1 expected failure (documented rule-router limit). Covers the SQL guard (17), router (15)
  and API (5). No network calls: the AI router is replaced by a stub in tests.
- API: POST /ask and GET /health verified by hand with curl (route, SQL, result, trace, 422 on bad input).
## Hybrid planner, 8 hybrid dev questions (18 Nov 2026)
- Planner split all 8 questions into numbers and reasons questions; the SQL step returned numbers for all 8
  (before the planner, "why" questions were refused by the SQL step).
- Text and database agree where checked: t11 (7.91B decrease), u05 (13,762 vs 9,992 million), u07 (6.0%).
- Problems: t10 lost the reason passage (7_035) from the top 3 after the question was rewritten;
  t14 searched Alphabet and Amazon although J&J had the biggest net income drop (no calculation step);
  u04 has a false premise (revenue rose) and nothing flags it; weak passages are shown whenever fewer than
  3 relevant ones exist (no relevance check).
  - Diagnosis (t10, t11): the answer chunk ranked 1 with the user's original wording, but 4 and 2 with the planner's
  rewritten reasons question. The graph now searches the filings with the original question; the planner only
  feeds the SQL step. Two questions only: re-check on the Week 6 gold set.
  ## Calculation step (19 Nov 2026)
- Python computes year-over-year changes, ranks companies for "which company" questions, and checks the
  question's premise against the numbers. All 8 hybrid dev questions' figures were recomputed by hand and match.
- t14 now searches J&J's filing (largest net income drop: -21.087B, -59.99%) instead of the first two companies.
- u04 raises a false-premise warning (revenue rose 10.99%).
- Still open: retrieved passages are shown even when they do not explain the change (t14, u04, t12 to be read);
  database totals and segment figures in passages can be confused; causes may sit in Item 8 notes, which are not indexed.
  ## Answer writer, first read (19 Nov 2026)
- 7 questions read against their evidence: t10 and t11 faithful to the passages; premise error flagged in u04;
  t14 writer failed once (fell back to a plain description with a warning); some u04 and cybersecurity claims
  not yet verified against the full passage text.
- Known issues: evidence lines can lack the fiscal year when the SQL does not select it; an answer can mix
  periods (u04: 2024-to-2025 growth with a 2024 explanation).
  ## J&J net income drop: retrieval miss (19 Nov 2026)
- The answer-bearing chunk JNJ_2024_7_043 (a $21.0B one-time gain in 2023, recorded in net earnings from
  discontinued operations) is indexed, but the t14 search did not return it. J&J says "net earnings" where other
  companies say "net income". Chunk 037 ("$14.1 Net Earnings") matches the database's 2024 value (14.066B).
- Tightening the writer prompt did not stop the MedTech-segment misattribution in 3 of 3 runs.
- Diagnosis of the search miss: scripts/diagnose_company_query.py (results to be added).
## J&J retrieval diagnosis (19 Nov 2026)
- Answer chunk JNJ_2024_7_043 states a one-time $21.0B gain in Q3 2023 recorded in net earnings from
  discontinued operations (Kenvue exchange offer). The chunk does not itself compare 2024 with 2023 net
  earnings; the link to the $21.087B drop in net income is an inference.
- Rank of that chunk in Item 7 (vector / hybrid): original question 19 / 10; company named 1 / 3;
  "net earnings" wording 1 / 1; both terms 1 / 1; with size of change 1 / 1.
  Tesla control ranked 1 for every wording (it cannot discriminate between wordings).
- Cause: the "which company" question names no company. Fix: when the calculator picks the company, the filing
  search uses a question built from the company, metric, direction and year. No synonym list added
  (the evidence does not call for one).
  ## J&J t14 after the retrieval fix (19 Nov 2026)
- The search fix worked: the Kenvue gain chunk (JNJ_2024_7_043) is now retrieved (P1).
- The free-text writer still presented MedTech segment items as the cause of the company-wide drop in 7 of 7
  runs after the prompt was tightened, so the prompt approach was abandoned for hybrid questions.
- Replaced by quote-first extraction: the model copies the sentence that gives a reason and the sentence that says
  what the passage is about; Python verifies both verbatim, downgrades a "cause" with no causal wording to
  "context", and composes the answer. Labels (scope, kind, asked_about) are still model-assigned.
- Latency of the hybrid path was 10-24 s on t14 before this change; p50/p95 to be measured in Week 6.
## Quote-first hybrid answers, first run (20 Nov 2026)
- t14 (J&J): in 3 of 3 runs the answer says no retrieved passage states why net income fell, and shows the
  MedTech passage as a different measure, with its "about" sentence. The 7-of-7 misattribution of the free-text
  writer did not recur. All printed quotes are verbatim passage text (checked by Python).
- Prediction that failed: the $21.0B Kenvue gain chunk (JNJ_2024_7_043) was retrieved but never shown in the answer.
- Problems: a table-row dump passed as a quote (JNJ_2024_7_027); the false-premise note on u04 appeared only in the
  warnings, not in the answer text. Fixed with a table-row filter and a "Note:" line at the top.
- Latency: hybrid questions took 25-33 s (goal: median <= 20 s); the same t14 question took 5-26 s across runs.
  Provider speed varies; measure p50/p95 in Week 6.
  ## Extractor diagnosis (20 Nov 2026)
- The model returned only the MedTech passage (P3) in 2 of 2 inspected runs and never the Kenvue gain passage (P1),
  although it was retrieved. Added a general rule (large one-time items are included as context) after seeing
  this case; t14 is therefore a "seen" question.
- Remaining work to finish the project: about 16 steps (4 to finish week 5, 7 in week 6, 5 in week 7).
- The API still calls the old pipeline and not the graph (to be switched).
## Extractor after the one-time-items rule (20 Nov 2026)
- The Kenvue gain passage (JNJ_2024_7_043) was extracted in 2 of 3 runs (0 of 3 before the rule). The extractor is
  not reliable on this point. No further prompt rules were added; Week 6 will count how often the passages a human
  marks as required for a hybrid question are present in the answer. If low, add a Python scan for one-time-item wording.
- u04: the false-premise note is now the first line of the answer. Quotes can begin with a page number or a section
  heading ("30 Other (income) expense...", "Overview Macroeconomic factors..."). For false-premise questions the answer
  does not yet offer what the filing says drove the actual change.
  ## API connected to the graph (20 Nov 2026)
- POST /ask now runs the LangGraph pipeline (verified by hand: tools router, planner, text_to_sql, calculator,
  vector_search, evidence_extractor). 75 tests pass, 1 expected failure.
- SQL step: added a rule to always select ticker and fiscal_year (result of the 20-question SQL regression run: to be added).
- SQL regression after the "always select ticker and fiscal_year" rule (20 Nov 2026): 20/20 on two runs, 0 repairs.
  The scorer accepts any matching number in the first row, so this shows no regression but not that the rule works.
  The evidence line for a single-company, single-year question still had a blank year after the change (diagnosis pending).
- SQL regression after the prompt rule (20 Nov 2026): not valid. The rule was never in the prompt file, so the
  20/20 on two runs tested an unchanged prompt. Fixed in code instead: the SQL guard adds ticker and fiscal_year
  to simple single-table queries (no join, aggregate, group or subquery). Result of the real regression run: to be added.
  ## SQL identity columns + graph tests (20 Nov 2026)
- The SQL guard now adds ticker and fiscal_year to simple single-table queries (5 tests). Real regression run:
  20/20 on two runs, 0 repairs. Evidence lines now show the fiscal year.
- Graph tests without model calls (7): tool-call cap, refusal when no evidence, clarify, step order,
  router fallback, SQL failure. Expected total: 87 passed, 1 expected failure.
- Week 5 done. Open: extractor reliability on one-time items (2 of 3 runs on t14), latency (provider speed varies
  2-33 s for the same question).
## Week 6: frozen gold set, 60 questions, 3 runs (23 to 24 Nov 2026)
- Routing 57/60 = 95% in every run (hybrid 12/15). Keyword rules 38/60 = 63%.
- SQL: rows returned correct 20/20 in every run; final answer text 65% to 70% (false "no data" answers, see docs/evaluation_report.md section 4).
- SQL safety: 40/40 in the PRD categories, 69/70 over all attacks; an explicit LIMIT was not capped in version 1 (fixed afterwards, re-tested on the same suite).
- Retrieval: Hit@5 74% (vector) and 78% (hybrid search) with the correct company and year; 41% end-to-end.
- Hand-read sample of 20 answers: no invented number; about 60% fully correct (first pass, owner checked 4 of 20 in the filings).
- Latency: median 10.9 s overall, hybrid 25.5 s. Full details, limits and the answer-level comparison: docs/evaluation_report.md.
## Version 2: after the fixes, same 60 questions, one run (labelled: after fixes on seen questions)
- Routing 56/60 = 93%. SQL rows 20/20, answer text 19/20 = 95% (version 1: 65%). Key chunk among the passages used 15/27 = 56% (version 1: 41%). Median latency 12.5 s, hybrid 26.4 s. Details and limits: docs/evaluation_report.md section 11.
## Wrap-up
- No held-out test set was written. All results come from the 60 questions on which the system was tuned. See docs/evaluation_report.md section 12.
