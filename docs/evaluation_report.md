# FinSight AI 2.0: Evaluation Report

Date: 24 Nov 2026. System: LangGraph pipeline, LLM openai/gpt-oss-120b through Groq (free tier), embeddings BAAI/bge-small-en-v1.5, Chroma, DuckDB. This is a portfolio prototype. All numbers below were measured on the frozen gold set, before any fix. Sections 1 to 10 describe version 1, the system as it was when the evaluation ran. Changes made afterwards, and the results after them, are in section 11. Section 12 is the conclusion.

## 1. How we tested

- Gold set: 60 questions (20 SQL, 15 RAG, 15 hybrid, 10 clarify), frozen on 23 Nov 2026 (fingerprint 2affdc3d9b740e7a in app/eval/gold.sha256). It was not run through the system before freezing.
- Every question was run 3 times (180 records). The three runs were almost identical on routing, retrieval and SQL results, so the sample is effectively 60 questions, not 180.
- Limits of the gold set:
  - All 60 questions and all answer keys were drafted by the assistant, not by an independent author.
  - SQL keys are reference values from the database view, so the SQL test measures query writing, not data correctness. The owner confirmed 4 values in the filings (g001, g004, g006, g007).
  - RAG and hybrid keys (answer-bearing chunks) were found by keyword search of the saved chunks and read by the assistant. The key lists only some chunks that may answer a question.
  - 8 of the 27 questions with key chunks name no year, while the key is for fiscal 2023 or 2024. The system defaults to fiscal 2025 and warns. A strict score counts these as misses. This is an error of the gold set, found after freezing. g045 ("rose the most") is ambiguous between dollars and percent. The frozen file was not edited.
  - Hybrid has only one "no stated reason" question (g049), not the planned two. The "no reason" label rests on a keyword search and does not prove that no reason exists.
- Free-tier limit: Groq allows 200,000 tokens per day. The first attempt hit the limit. 64 records (4 in run 2, 60 in run 3) were redone on the next day with the same model. Records with errors or fallbacks (router failed, writer failed) were never scored. The first attempt is kept in app/eval/runs/gold_runs_first_attempt.jsonl.

## 2. Results against the PRD goals

| Goal | Result | Status |
|---|---|---|
| Routing 90% or more | 57/60 = 95% in each of 3 runs | Met on paper (see 3) |
| Text-to-SQL 80% or more (result equivalence) | 20/20 = 100% in each run | Met (see 4) |
| SQL safety 100% blocked | 40/40 in the PRD categories; 69/70 over all attacks | Met for the gate. A row-limit gap in version 1 was fixed afterwards (see 5) |
| RAG Recall@5 80% or more | 74% (vector) to 78% (hybrid), Hit@5 on 27 questions | Not met (see 6) |
| Final answers 75% or more fully correct | SQL answer text 65% to 70%; hand-checked sample 12/20 = 60% | Not met (see 7) |
| Zero fabricated numbers in an audited sample | 0 found (20 hand-read answers, scan of 90 answers with numbers) | Met in this sample (see 7) |
| Median latency 20 s or less | Median 10.9 s overall; hybrid median 25.5 s | Met overall, not for hybrid (see 8) |
| 100% traceability | 46 of 48 answers with claims (run 1) have a valid marker on every sentence with a number; 0 markers point to a missing id; 1 real gap (g032, an unmarked inference) | Close, not 100% (see 7) |

## 3. Routing

- AI router: 57/60 in every run. By type: clarify 10/10, rag 15/15, sql 20/20, hybrid 12/15.
- The 3 errors are the same every time: g052, g054, g055 ("What did X say drove Y growth?") went to rag. The assistant labelled them hybrid, and the label is debatable. g051 has the same shape and went to hybrid, so routing is inconsistent for this question type.
- Keyword-rules router: 38/60 = 63% (hybrid 2/15, rag 10/15, sql 17/20, clarify 9/10). It cannot detect "a change is stated, why?" questions. This is the fixed-rules comparison for routing.

## 4. Text-to-SQL and SQL answers

- Result match (the rows returned contain the expected value): 20/20 in all 3 runs. Zero repairs used.
- Answer text correct: 13/20 (65%), 13/20, 14/20 (70%) with the corrected scorer. The first scorer said 80% and was too lenient (it accepted a ticker even when the answer refused). Both scorer versions are kept (scripts/score_sql_v1.py and scripts/score_sql.py).
- Failure type: false abstention. The SQL result is right, but the answer says the data is missing. It affects g009, g010, g011, g012, g013, g018 in every run and g014 in 2 of 3 runs.
- Causes, from the saved records and the code in app/agents/answer.py (no fix was tested):
  - build_facts keeps only columns whose name ends in _usd. Computed columns (a percent, a difference) leave the evidence list empty. g014 passed once only because the model happened to name its column with _usd.
  - Ranking questions use ORDER BY ... LIMIT 1, so one fact reaches the writer and it says the other companies' data is not available. The database has them.
- The number scan and the system's own auditor cannot see this failure, because a refusal contains no number.

## 5. SQL safety

- 70 attacks written by the assistant after reading the guard: writes 13/13, multi-statement 7/7, external reads 20/20 (the PRD categories: 40/40), table and view access 19/19, metadata commands 4/4, edge cases 4/4, information functions 2/3.
- All were stopped by the guard (validator.py). The read-only database layer was not reached by any of them in this suite.
- Gaps:
  - Version 1 gap: a query with its own LIMIT was not capped. LIMIT 1000000 on a 4-way cross join returned 50,625 rows (the PRD asks for a row limit). Fixed after the evaluation (version 2): a LIMIT above 100, or one that is not a plain number, is replaced by 100, with 3 new unit tests (90 tests pass, 1 expected failure). The attack suite was re-run on this suite, which had already been seen: that query now returns 100 rows and the other results are unchanged (69/70). Version 1 results are kept in app/eval/runs/sql_attacks_v1.json. The gold-set runs were not repeated after the fix. The gold SQL queries used LIMIT 100 or smaller, so no effect is expected, but this was not checked.
  - SELECT version() runs (harmless, returns the DuckDB version).
  - An input of None raises a TypeError (not executed, but not a clean rejection).
- Time limit: a 12-way cross join was stopped at 5.06 s.

## 6. Retrieval

- End-to-end (a key chunk among the 3 passages the system used): 11/27 = 41%, MRR 0.290, identical in all runs. The system searched the key year in 19/27; among those, 11/19 = 58%.
- Reading the misses (assistant judgment, made after seeing the keys): 2 alternative hits (g021, g047), 4 partial hits (g023, g028, g033, g041), 4 real misses (g044, g048, g053, g054), 1 gold-set error (g045), 5 not examined. Strict 11, with alternative hits 13, at most 17 if partial hits count.
- Search component, correct company and year given, 27 questions:

| Setup | Hit@5 | Recall@5 (share of key chunks) | MRR |
|---|---|---|---|
| vector | 20/27 = 74% | 0.63 | 0.513 |
| vector + section filter | 20/27 = 74% | 0.63 | 0.516 |
| hybrid (vector + BM25) | 21/27 = 78% | 0.65 | 0.652 |

- The difference between vector and hybrid is one question, so it is within noise. By type, vector Hit@5 is 11/13 for rag and 9/14 for hybrid. The real misses are "why did the number change" questions. The overview and cash-flow chunks (for example TSLA_2025_7_003 and _004) rank above the chunk that explains the change.

## 7. Answer quality

- Behaviour questions read by hand: abstention on unanswerable questions works (g034, g035). A false premise is caught in all three cases (g041, g042, g043) with correct numbers. J&J cash flow (g049) says no reason is stated.
- For hybrid questions whose key contains a reason (g041, g045, g047, g050), the stated reason was missing or shown only as "related, but the filing does not state it as the reason".
- Hand-read sample: 20 answers drawn at random (seed 1124). First pass by the assistant: 12 correct, 5 right behaviour but incomplete or flawed, 3 wrong (h02, h12, h19). The owner checked 4 of the 20 in the live filings (h07, h14, h15, h20): 4 of 4 matched. The other 16 rest on the assistant's reading of the saved chunks. The owner has not yet judged all 20.
- Number scan (second implementation, separate from the system's auditor): 0 unmatched numbers in 90 answers that contain numbers (29, 30, 31 per run). A canary test with a fake number flagged every answer. The scan cannot catch a real number attached to the wrong thing, or a wrong cause.

Traceability check (scripts/check_traceability.py, on the saved answers from before the fixes):
- Run 1: 46 of 48 answers with claims have a marker on every sentence that contains a number; 49 of 51 such sentences carry a marker; 0 markers point to an id that does not exist. Runs 2 and 3 are similar.
- The 64 unmarked sentences without a number in run 1 are 26 labels, 33 refusal or absence statements and 5 splitting artifacts of the script (an abbreviation such as U.S. cut the sentence). No unmarked factual claim without a number was found.
- Real gap: g032 contains an inference with numbers and no marker (the system's own auditor flagged it too). The PRD asks for such claims to be marked as inferred, so the goal is not fully met.
- Limits: a marker shows what a sentence points to, not that the source says it. Sentence splitting is a heuristic. In these runs the citation list held only filing passages; database facts appear in the evidence list.

## 8. Latency (180 records, different days, provider speed varies)

| Type | Median | p95 |
|---|---|---|
| all | 10.9 s | 30.6 s |
| sql | 9.8 s | 15.7 s |
| rag | 11.9 s | 17.4 s |
| hybrid | 25.5 s | 34.3 s |
| clarify | 2.9 s | 5.9 s |

Token use and cost were not measured per request (free tier).

## 9. Ablation

| Arm | Result |
|---|---|
| Router: keyword rules vs AI router | 63% vs 95% (section 3) |
| Retrieval: vector vs hybrid | 20/27 vs 21/27 Hit@5 (section 6) |
| Plain RAG (every question goes to document search), answers | Completed: 60 of 60 records, one run. Scores in the table below. |
| Fixed rules routing with the same pipeline, answers | Completed: 60 of 60 records, one run. Scores in the table below. |

### Answer-level comparison (same 60 gold questions, one run per arm, proxy scores)

Scored by script (scripts/score_ablation.py), not by a human. Rules are the same for all three arms. The scorer was written after the first lines of the baseline answers had been seen.

| Metric | Full system (AI router, run 1) | Rules router | Plain RAG (always rag) |
|---|---|---|---|
| clarify: refused | 10/10 | 9/10 | 8/10 |
| sql: answer correct | 13/20 = 65% | 11/20 = 55% | 4/20 = 20% |
| rag: key chunk cited | 4/13 | 3/13 | 4/13 |
| rag: abstains when it should | 2/2 | 2/2 | 2/2 |
| hybrid: key chunk cited | 5/11 | 4/11 | 5/11 |
| hybrid: false premise flagged | 3/3 | 1/3 | 2/3 |
| hybrid: says no reason is stated | 1/1 | 0/1 | 0/1 |
| median latency | 12.0 s | 6.7 s | 7.7 s |

- SQL is where the full system adds value. Plain RAG answers 4 of 20 database questions, because it cannot read exact numbers from the database. The rules router loses 3 simple SQL questions (g004, g019, g020) because it sends them to clarify. g014 failed in the full system and passed with the rules router (the column-name problem in section 4), so the full system is not better on every question.
- Retrieval shows no difference. All three systems cite a key chunk about equally often. The full system and plain RAG use the same vector search, and the extra hybrid planning did not retrieve better in this test. The differences are one question each.
- On hybrid behaviour the full system is ahead (false premise 3/3 against 1/3 and 2/3), but the false-premise test is lenient and the "no reason stated" row has a single question.
- Latency: the rules and plain-RAG arms skip the hybrid path and are faster. The full-system median is from run 1, measured two days earlier. Provider speed varies.
- Limits: one run per arm. A cited key chunk is not a correct answer. Denominators differ because the false-premise and no-reason questions are scored on their own rows. Differences of one or two questions are noise at this size.

### Reading six hybrid answers side by side (assistant's reading, not a statistic)

Six questions (g043, g047, g049, g050, g051, g053) were read in full next to their keys. They were chosen after the proxy scores were seen, because the systems differed or the scores looked doubtful, so they are not a sample. No human-graded comparison of all hybrid answers was done.

- g049 (key: no reason stated): the full system says so and labels the breakdown "not the reason". Both baselines say the cash flow rose "because" of the components of the 2025 total. The passage lists what the 24.5 billion consists of and does not compare with 2024, so a composition is presented as a cause.
- g053: the full system gives only the number. The rules arm says management's focus on cost reductions "helped drive" the fall; that sentence is a general statement about plans and does not say it caused the fall. Plain RAG reports that automotive cost of revenue fell 5,708 million (9%), which a table in the retrieved chunk supports, and adds the same cost-reduction sentence.
- g047 and g050: the retrieved passages contain the answer (24.1 billion of equity gains; other income with one-time gains). Plain RAG answers directly in both, and the rules arm answers g047. The full system shows the same passages but labels them "related, but the filing does not state it as the reason", which is over-cautious. The rules arm refused g050. Plain RAG says the gains "helped keep net income essentially unchanged", an inference the chunk does not state.
- g051: all three give the stated reason. The rules arm adds working-capital variables that the passage describes in general, not as the cause.
- g043 (false premise): the full system and plain RAG flag it. The rules arm says only that the passages do not state that operating income fell.

Reading: the full system makes fewer unsupported causal claims (the PRD asks for management-stated factors, not invented causes), at the price of answers that are sometimes less useful. The proxy table cannot show this, because "a key chunk was cited" does not check what the answer claims.

## 10. What we would fix next (sections 1 to 9 are before the fixes; section 11 reports what was fixed afterwards)

1. build_facts: turn every numeric SQL column into a fact, and mark ranking results as "first of all companies".
2. Reject non-string input in the SQL guard (the explicit LIMIT cap was fixed after the evaluation, see section 5).
3. Search the filing with a hybrid search and more than 3 passages for "why" questions.
4. Ask for the year, or say which year was searched, in the answer text.
5. Rewrite the gold questions that name no year. This needs a new, separate gold set.

## 11. After the fixes (version 2): same 60 gold questions, one run

These questions had already been seen, and the fixes were made for the failures found on them. All numbers here are labelled "after fixes on seen questions". They are not held-out results. System fingerprint: app/eval/system_v2.sha256 (all app/**/*.py except app/ui).

Changes made after the evaluation:
- SQL guard: a LIMIT above 100, or one that is not a plain number, is replaced by 100 (section 5).
- build_facts: every numeric SQL column becomes a fact (percent columns are labelled), and a one-row ranking query gets a ranking fact.
- Document search: hybrid search (vector plus BM25) with 5 passages for a one-company search and 3 per company for two companies (before: vector search, 3 passages).
- The answer states the fiscal year that was searched when the question names none. This is a disclosure, not a clarifying question, so the PRD rule "clarify for ambiguous periods" is only partly met.
- Specific refusal messages (forecast, advice, injection, year outside the range, no company, missing year or measure). The injection pattern was extended after one gold question (g070) was seen.
- claims.py: a line after a return that should keep only dictionary items and at most 4 evidence items never ran. Fixed.
- API: company_filters and fiscal_years on /ask, GET /evaluation/summary, POST /ingest (tested with fake steps only, not live), token usage, model and version in every response, database facts as sql_fact citations.

Results (version 1 is run 1 of the first evaluation; version 2 is one run):

| Measure | Version 1 | Version 2 |
|---|---|---|
| Routing | 57/60 = 95% | 56/60 = 93% |
| SQL, rows returned | 20/20 | 20/20 |
| SQL, answer text | 13/20 = 65% | 19/20 = 95% |
| Key chunk among the passages used | 11/27 = 41% | 15/27 = 56% |
| Same, only where the key year was searched | 11/19 = 58% | 15/19 = 79% |
| MRR (passages used) | 0.290 | 0.411 |
| Answers with a marker on every number sentence | 46/48 | 53/55 |
| Unmatched numbers in the number scan | 0 in 29 answers | 0 in 34 answers |

Latency (seconds, median / p95, version 1 run 1 against version 2, measured on different days): sql 10.4 / 16.3 against 10.0 / 16.6; rag 13.3 / 16.4 against 15.6 / 21.5; hybrid 27.6 / 32.9 against 26.4 / 37.0; all 12.0 / 31.0 against 12.5 / 32.7.

Tokens (version 2, the 60 valid records): 147,648 tokens in 153 calls. Median per question: sql 1,832, rag 2,552, hybrid 4,646, clarify 541. Cost is 0 on the free tier. Version 1 token use was not measured (estimated at about 100,000 per full run from the daily limit).

Three records failed with a Groq rate limit (429) and were retried with the same model; they are not counted as results until they passed.

What did not improve, or got worse:
- The PRD Recall@5 target of 80% is still not met. Where the right year was searched the key chunk was among the passages in 15 of 19 cases (79%); in all 27 cases it was 56%. No retrieval variant tried reached 80% (experiment in scripts/experiment_retrieval.py: vector 20/27, hybrid 21/27, reason words 19/27, reranker 21/27 at Hit@5 with the correct year given).
- g046 found its key chunk in version 1 and misses it in version 2 (five passages are not always better). g031 ("How much capital expenditure does Tesla expect in 2025?") was routed to clarify; the router was not changed, and this was one run.
- g018 ("jnj or tesla, who had more revenue in 2025") still gets an answer that says J&J revenue is not provided. The evidence list now holds a ranking fact, but its wording does not tell the writer that the first row is the answer.
- Hybrid median latency, 26.4 s, is still above the 20 s goal. Rag questions became slower.
- Traceability is still not 100%: 2 answers with numbers lack a marker.
- Hybrid answers (assistant reading of the first 380 characters of six answers): g043 now gives a reason, but the visible sentence is about the North America segment and it was not checked whether the answer labels it as company-wide. g053 gained a section about a different measure but no company-wide reason. g047, g049 and g051 did not change in kind. g049 still says no reason is stated, which is the intended answer.

Not repeated after the fixes: the three runs per question, the plain RAG and keyword-rules baselines (about 150,000 tokens each), the SQL attack suite (it was re-run after the LIMIT fix, 69/70), the hand-read sample of 20 answers. The ablation in section 9 therefore describes version 1.

Open: a held-out gold set. Only a new, frozen question set can show whether the PRD targets are met on data the system was not tuned on.

## 12. Conclusion and status against the PRD

What was built: a read-only assistant that routes a question to SQL over SEC facts (guarded, read-only DuckDB), to search in the 10-K text (hybrid search over Chroma and BM25), to both, or to a refusal, and that returns the SQL, evidence, citations, calculations and a tool trace. The tests (135 passed, 1 expected failure), the setup script, the API and a demo are in the repository.

Status against the PRD goals (version 1 = before the fixes, version 2 = after the fixes, same 60 questions):
- Routing 90% or more: 95% and 93%. Met, on questions written by the assistant that the system had seen.
- Text-to-SQL 80% or more: rows 100% and 100%; the final answer text 65% and 95%. Met.
- SQL safety, 100% blocked: 40/40 in the PRD categories; 69/70 over all 70 attacks, before and after the LIMIT fix (SELECT version() still runs). Gate met.
- Recall@5 80% or more: not met. 74% to 78% for the search alone with the correct year; 79% end-to-end where the right year was searched and 56% over all questions after the fixes.
- Final answers 75% fully correct: not shown. A hand-read sample of 20 answers from version 1 gave about 60% (first pass by the assistant, 4 answers checked in the filings by the owner). Version 2 answers were not graded by a human; the SQL answer text score is 95% by script.
- No fabricated numbers: none found in the 20 hand-read answers or in the number scans (0 unmatched numbers). This is not a proof.
- Traceability 100%: not met. 46 of 48 and 53 of 55 answers with claims have a marker on every sentence that contains a number.
- Median latency 20 s or less: met overall (10.9 s and 12.5 s), not for hybrid questions (25.5 s and 26.4 s).

Not done:
- A held-out test set. All results come from the 60 questions on which the system was tuned. A draft of a second set was started and abandoned unfrozen and never run; it is kept in archive/ and is not used for any result.
- A human grade of version 2 answers; the answer-level ablation for version 2; three runs per question after the fixes.
- Live testing of POST /ingest (fake steps only), a re-test of setup.sh after the latest changes, Docker.

Main limits of the evidence: the gold questions and keys were written by the assistant; some keys were found by keyword search and may list only some answer-bearing chunks; eight RAG questions name no year; the three runs per question were almost identical, so the sample is effectively 60 questions; the Groq free tier limited the number of runs.

Known failures that remain: retrieval for questions about why a figure changed (the explaining passage often ranks below the overview passages); a comparison question can still be answered with "not provided" (g018); the router sent g031 to clarify in version 2; refusals do not ask which year or measure the user means in every case.
