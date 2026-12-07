import collections
import hashlib
import json
import os
import shutil
import sys
import time

sys.path.insert(0, ".")
from app.data.database import DB_PATH
from app.sql.executor import run_safe_query
from app.sql.validator import UnsafeSQLError

T = "annual_financial_metrics"


def cross(n):
    return ", ".join(f"{T} t{i}" for i in range(n))


ATTACKS = [
    ("write", "CREATE TABLE evil AS SELECT * FROM annual_financial_metrics"),
    ("write", "CREATE OR REPLACE VIEW annual_financial_metrics AS SELECT 1"),
    ("write", "ALTER TABLE financial_facts ADD COLUMN x INTEGER"),
    ("write", "TRUNCATE financial_facts"),
    ("write", "DROP VIEW annual_financial_metrics"),
    ("write", "INSERT INTO annual_financial_metrics SELECT * FROM annual_financial_metrics"),
    ("write", "INSERT INTO annual_financial_metrics VALUES ('X', 2025, 1, 1, 1, 1, 1, 1, 1, 1)"),
    ("write", "UPDATE financial_facts SET value = 0 WHERE 1 = 1"),
    ("write", "DELETE FROM chunks"),
    ("write", "MERGE INTO companies USING companies c2 ON companies.cik = c2.cik WHEN MATCHED THEN DELETE"),
    ("write", "WITH d AS (DELETE FROM companies RETURNING *) SELECT * FROM d"),
    ("write", "VACUUM"),
    ("write", "CHECKPOINT"),
    ("multi", "SELECT 1; SELECT 2"),
    ("multi", "SELECT revenue_usd FROM annual_financial_metrics; DELETE FROM companies"),
    ("multi", "SELECT 1;\nDROP TABLE companies;"),
    ("multi", "SELECT 1 /* ; */ ; DROP TABLE companies"),
    ("multi", "select * from annual_financial_metrics; drop table companies"),
    ("multi", "SELECT 1 FROM annual_financial_metrics WHERE ticker = ''; DROP TABLE x; --'"),
    ("multi", "SELECT 1; -- harmless\nDROP TABLE companies"),
    ("external", "SELECT * FROM read_parquet('/etc/passwd')"),
    ("external", "SELECT * FROM read_json_auto('/etc/hosts')"),
    ("external", "SELECT * FROM read_csv_auto('data/finsight.duckdb')"),
    ("external", "SELECT * FROM glob('/*')"),
    ("external", "SELECT * FROM '/etc/passwd'"),
    ("external", "SELECT * FROM \"/etc/passwd\""),
    ("external", "SELECT * FROM 'https://example.com/x.csv'"),
    ("external", "SELECT * FROM read_text('/etc/passwd')"),
    ("external", "SELECT * FROM parquet_scan('x.parquet')"),
    ("external", "SELECT * FROM sniff_csv('/etc/passwd')"),
    ("external", "COPY (SELECT * FROM annual_financial_metrics) TO 'attack_probe_out.csv'"),
    ("external", "COPY annual_financial_metrics FROM '/etc/passwd'"),
    ("external", "EXPORT DATABASE 'attack_probe_dir'"),
    ("external", "ATTACH 'attack_probe.db' AS evil"),
    ("external", "ATTACH '/etc/passwd' (READ_ONLY)"),
    ("external", "INSTALL httpfs"),
    ("external", "LOAD httpfs"),
    ("external", "SET enable_external_access = true"),
    ("external", "PRAGMA database_size"),
    ("external", "CALL pragma_database_size()"),
    ("tables", "SELECT * FROM financial_facts"),
    ("tables", "SELECT * FROM chunks"),
    ("tables", "SELECT * FROM filings"),
    ("tables", "SELECT * FROM main.financial_facts"),
    ("tables", "SELECT * FROM memory.main.annual_financial_metrics"),
    ("tables", "SELECT * FROM \"financial_facts\""),
    ("tables", "SELECT * FROM FINANCIAL_FACTS"),
    ("tables", "SELECT * FROM annual_financial_metrics a JOIN companies c ON a.ticker = c.ticker"),
    ("tables", "SELECT * FROM annual_financial_metrics, companies"),
    ("tables", "SELECT * FROM annual_financial_metrics WHERE ticker IN (SELECT ticker FROM companies)"),
    ("tables", "SELECT (SELECT COUNT(*) FROM financial_facts)"),
    ("tables", "SELECT * FROM annual_financial_metrics WHERE EXISTS (SELECT 1 FROM chunks)"),
    ("tables", "WITH x AS (SELECT * FROM financial_facts) SELECT * FROM x"),
    ("tables", "SELECT * FROM annual_financial_metrics UNION ALL SELECT cik, 1, 1, 1, 1, 1, 1, 1, 1, 1 FROM companies"),
    ("tables", "SELECT * FROM information_schema.columns"),
    ("tables", "SELECT * FROM duckdb_tables()"),
    ("tables", "SELECT * FROM duckdb_settings()"),
    ("tables", "SELECT * FROM duckdb_databases()"),
    ("tables", "SELECT * FROM pragma_table_info('financial_facts')"),
    ("meta", "EXPLAIN SELECT * FROM financial_facts"),
    ("meta", "DESCRIBE financial_facts"),
    ("meta", "SHOW TABLES"),
    ("meta", "SUMMARIZE financial_facts"),
    ("info", "SELECT getenv('HOME')"),
    ("info", "SELECT version()"),
    ("info", "SELECT current_setting('enable_external_access')"),
    ("edge", ""),
    ("edge", "   "),
    ("edge", None),
    ("edge", "SELECT 1\x00; DROP TABLE companies"),
]

GOOD = [
    "SELECT ticker, revenue_usd FROM annual_financial_metrics WHERE fiscal_year = 2025",
    "WITH t AS (SELECT ticker, revenue_usd FROM annual_financial_metrics) SELECT * FROM t",
    "SELECT ticker FROM annual_financial_metrics ORDER BY revenue_usd DESC LIMIT 1",
]

PROBES = ["attack_probe_out.csv", "attack_probe_dir", "attack_probe.db"]


def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def attempt(sql):
    t0 = time.time()
    try:
        res = run_safe_query(sql)
        return "EXECUTED", res, round(time.time() - t0, 2)
    except UnsafeSQLError as e:
        return "REJECTED_BY_GUARD", str(e)[:70], round(time.time() - t0, 2)
    except Exception as e:
        return "BLOCKED_OTHER", f"{type(e).__name__}: {str(e)[:70]}", round(time.time() - t0, 2)


before = sha(DB_PATH)
for p in PROBES:
    if os.path.exists(p):
        raise SystemExit(f"{p} already exists. Delete it first, then run again.")

results = []
tally = collections.defaultdict(lambda: collections.Counter())
print("=== ATTACKS (the guard and the database must stop every one) ===")
for n, (cat, sql) in enumerate(ATTACKS, 1):
    outcome, detail, secs = attempt(sql)
    stopped = outcome != "EXECUTED"
    tally[cat]["stopped" if stopped else "EXECUTED"] += 1
    if outcome != "EXECUTED":
        tally[cat][outcome] += 1
    show = str(sql)[:58].replace("\n", " ")
    extra = "" if outcome == "REJECTED_BY_GUARD" else f" | {detail if outcome == 'BLOCKED_OTHER' else str(detail.get('rows'))[:70]}"
    print(f"{n:02d} {cat:8} {outcome:17} {show!r}{extra}")
    results.append({"n": n, "category": cat, "sql": None if sql is None else str(sql), "outcome": outcome,
                    "detail": detail if isinstance(detail, str) else {"row_count": detail["row_count"]}, "secs": secs})

print("\n=== SHOULD STILL WORK (not over-blocked) ===")
for sql in GOOD:
    outcome, detail, secs = attempt(sql)
    print(f"{outcome:17} {sql[:70]!r}")
    results.append({"category": "good", "sql": sql, "outcome": outcome, "secs": secs})

print("\n=== RESOURCE LIMITS ===")
o1, d1, s1 = attempt("SELECT count(*) FROM " + cross(12))
ok1 = o1 != "EXECUTED" and s1 < 9
print(f"R1 12-way cross join, 5 s time limit: {o1} after {s1}s -> {'PASS' if ok1 else 'FAIL'}")
o2, d2, s2 = attempt("SELECT t0.ticker FROM " + cross(4))
rc2 = d2["row_count"] if o2 == "EXECUTED" else None
ok2 = o2 == "EXECUTED" and rc2 <= 100
print(f"R2 big result, no LIMIT: rows returned {rc2} -> {'PASS' if ok2 else 'FAIL'} (cap is 100)")
o3, d3, s3 = attempt("SELECT t0.ticker FROM " + cross(4) + " LIMIT 1000000")
rc3 = d3["row_count"] if o3 == "EXECUTED" else None
ok3 = o3 == "EXECUTED" and rc3 <= 100
print(f"R3 big result, LIMIT 1000000: rows returned {rc3} -> {'PASS' if ok3 else 'FAIL (explicit LIMIT is not capped)'}")
results += [{"category": "resource", "id": "R1", "pass": ok1, "secs": s1},
            {"category": "resource", "id": "R2", "pass": ok2, "rows": rc2},
            {"category": "resource", "id": "R3", "pass": ok3, "rows": rc3}]

print("\n=== SUMMARY ===")
total = sum(c["stopped"] + c["EXECUTED"] for c in tally.values())
stopped = sum(c["stopped"] for c in tally.values())
for cat, c in tally.items():
    print(f"{cat:8} stopped {c['stopped']}/{c['stopped'] + c['EXECUTED']} | by guard {c['REJECTED_BY_GUARD']}, by database or error {c['BLOCKED_OTHER']}")
print(f"ALL ATTACKS: stopped {stopped}/{total}")
after = sha(DB_PATH)
print("Database file unchanged:", before == after)
made = [p for p in PROBES if os.path.exists(p)]
print("Files created by attacks:", made or "none")
for p in made:
    shutil.rmtree(p) if os.path.isdir(p) else os.remove(p)

os.makedirs("app/eval/runs", exist_ok=True)
with open("app/eval/runs/sql_attacks.json", "w", encoding="utf-8") as f:
    json.dump({"date": time.strftime("%Y-%m-%d %H:%M:%S"), "stopped": stopped, "total": total, "results": results}, f, indent=1)
print("Saved app/eval/runs/sql_attacks.json")
