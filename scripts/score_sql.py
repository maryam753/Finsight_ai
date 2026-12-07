import os
import json
import re
import sys

sys.path.insert(0, ".")
MARKERS = ("ratelimit", "rate limit", "error code: 429", "router failed",
           "writer failed", "model call failed", "used keyword rules")
IDENT = {"ticker", "fiscal_year"}


def is_bad(rec):
    if rec.get("error"):
        return True
    resp = rec.get("response") or {}
    parts = list(resp.get("warnings", []))
    parts += [str(t.get("summary", "")) for t in resp.get("tool_trace", [])]
    low = " | ".join(parts).lower()
    return any(m in low for m in MARKERS)


def first_row(resp):
    res = resp.get("result") or {}
    rows = res.get("rows") or []
    cols = res.get("columns") or []
    return cols, (rows[0] if rows else None)


def nums_in_row(cols, row):
    out = []
    for c, v in zip(cols, row):
        if c in IDENT or isinstance(v, bool) or not isinstance(v, (int, float)):
            continue
        out.append(float(v))
    return out


def result_ok(g, resp):
    cols, row = first_row(resp)
    kind, exp = g["kind"], g.get("expected")
    if kind == "null":
        if row is None:
            return True
        return all(v is None for c, v in zip(cols, row) if c not in IDENT)
    if row is None:
        return False
    if kind == "text":
        return any(isinstance(v, str) and v.upper() == str(exp).upper() for v in row)
    tol = 500_000 if abs(exp) >= 1000 else 0.06
    for v in nums_in_row(cols, row):
        if abs(v - exp) <= tol or (abs(exp) < 1000 and abs(v * 100 - exp) <= tol):
            return True
    return False


SCALE = {"trillion": 1e12, "billion": 1e9, "million": 1e6, "thousand": 1e3}


def answer_ok(g, resp):
    text = resp.get("answer") or ""
    kind, exp = g["kind"], g.get("expected")
    found = []
    for m in re.finditer(r"(-?\d[\d,]*(?:\.\d+)?)\s*(trillion|billion|million|thousand|%)?", text, re.I):
        try:
            v = float(m.group(1).replace(",", ""))
        except ValueError:
            continue
        unit = (m.group(2) or "").lower()
        found.append(v * SCALE.get(unit, 1))
    if kind == "null":
        return not any(abs(v) >= 100000 for v in found)
    low = text.lower()
    refuses = any(p in low for p in ("cannot", "can't", "not provide", "does not include", "do not provide", "not available", "no information"))
    if kind == "text":
        if refuses:
            return False
        return str(exp).upper() in text.upper() or {"AMZN": "AMAZON", "KO": "COCA", "TSLA": "TESLA"}.get(str(exp), "?") in text.upper()
    tol = 500_000 if abs(exp) >= 1000 else 0.06
    if refuses:
        return False
    if any(abs(v - exp) <= tol for v in found):
        return True
    return exp < 0 and any(w in low for w in ("decreas", "fell", "declin", "drop", "lower")) and any(abs(v - abs(exp)) <= tol for v in found)


gold = {}
for line in open("app/eval/gold.jsonl", encoding="utf-8"):
    if line.strip():
        g = json.loads(line)
        if g["route"] == "sql":
            gold[g["id"]] = g
recs = [json.loads(l) for l in open(os.environ.get("RUNS_FILE", "app/eval/runs/gold_runs.jsonl"), encoding="utf-8") if l.strip()]

for run in sorted({r["run"] for r in recs}):
    mine = [r for r in recs if r["run"] == run and r["id"] in gold]
    valid = [r for r in mine if not is_bad(r)]
    print("=" * 60)
    print(f"RUN {run}: SQL questions {len(mine)}, valid {len(valid)}, not scored {len(mine) - len(valid)}")
    if not valid:
        continue
    a = b = rep = notsql = 0
    for r in valid:
        g, resp = gold[r["id"]], r["response"]
        ra, rb = result_ok(g, resp), answer_ok(g, resp)
        a += ra
        b += rb
        summ = " ".join(str(t.get("summary", "")) for t in resp.get("tool_trace", []) if t.get("tool") == "text_to_sql")
        rep += "repaired=True" in summ
        notsql += resp.get("route") != "sql"
        if not (ra and rb):
            cols, row = first_row(resp)
            print(f"  {r['id']} result_ok={ra} answer_ok={rb} route={resp.get('route')} | {g['question'][:50]}")
            print(f"      expected {g.get('expected')} | first row {row} | answer: {(resp.get('answer') or '')[:110]}")
    n = len(valid)
    print(f"Result match (main score): {a}/{n} = {100 * a / n:.0f}%")
    print(f"Answer-text match:         {b}/{n} = {100 * b / n:.0f}%")
    print(f"Repairs used: {rep} | not routed to sql: {notsql}")
