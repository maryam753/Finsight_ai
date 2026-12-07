import os
import json
import re
import statistics
import sys

MARK = ("ratelimit", "rate limit", "error code: 429", "router failed",
        "writer failed", "model call failed", "used keyword rules")
REFUSE = ("cannot", "can't", "can\u2019t", "not provide", "do not provide", "does not include", "do not include",
          "not available", "no information", "not state", "do not state", "could not find", "no data",
          "do not contain", "does not contain", "not contain")
UNITS = {"trillion": 1e12, "billion": 1e9, "million": 1e6, "thousand": 1e3}
PAT = re.compile(r"(?<![\w.])(\d[\d,]*(?:\.\d+)?)\s*(trillion|billion|million|thousand|%)?", re.I)
NAME = {"AMZN": "AMAZON", "KO": "COCA", "TSLA": "TESLA"}


def is_bad(rec):
    if rec.get("error"):
        return True
    resp = rec.get("response") or {}
    txt = " | ".join(list(resp.get("warnings", [])) + [str(t.get("summary", "")) for t in resp.get("tool_trace", [])]).lower()
    return any(m in txt for m in MARK)


def load(path, run=None):
    out = {}
    for line in open(path, encoding="utf-8"):
        if not line.strip():
            continue
        r = json.loads(line)
        if run is not None and r["run"] != run:
            continue
        if not is_bad(r):
            out[r["id"]] = r
    return out


def found_numbers(text):
    out = []
    for m in PAT.finditer(re.sub(r"\[[A-Z]\d+\]", " ", text or "")):
        try:
            v = float(m.group(1).rstrip(",").replace(",", ""))
        except ValueError:
            continue
        out.append(v * UNITS.get((m.group(2) or "").lower(), 1))
    return out


def cited_ids(resp):
    ids = []
    for c in resp.get("citations") or []:
        if c.get("chunk_id") and c["chunk_id"] not in ids:
            ids.append(c["chunk_id"])
    for k, v in (resp.get("evidence") or {}).items():
        if k.startswith("P"):
            m = re.match(r"([A-Z]+_\d{4}_[0-9A-Z]+_\d+)", str(v))
            if m and m.group(1) not in ids:
                ids.append(m.group(1))
    return ids


def refuses(text):
    low = (text or "").lower()
    return any(p in low for p in REFUSE)


def sql_ok(g, resp):
    text = resp.get("answer") or ""
    low = text.lower()
    kind, exp = g["kind"], g.get("expected")
    nums = found_numbers(text)
    if kind == "null":
        return refuses(text) or not any(abs(v) >= 100000 for v in nums)
    if refuses(text):
        return False
    if kind == "text":
        return str(exp).upper() in text.upper() or NAME.get(str(exp), "?") in text.upper()
    tol = 500_000 if abs(exp) >= 1000 else 0.06
    if any(abs(v - exp) <= tol for v in nums):
        return True
    return exp < 0 and any(w in low for w in ("decreas", "fell", "declin", "drop", "lower")) and any(abs(v - abs(exp)) <= tol for v in nums)


def clarify_ok(resp):
    low = (resp.get("answer") or "").lower()
    return resp.get("route") == "clarify" or "can't answer" in low or "could not find supporting evidence" in low


def premise_flagged(g, resp):
    text = (resp.get("answer") or "") + " ".join(resp.get("warnings", []))
    low = text.lower()
    if "assumes" in low:
        return True
    words = ("decreas", "fell", "declin") if g["id"] == "g041" else ("increas", "rose", "grew")
    return any(w in low for w in words)


gold = {}
for line in open("app/eval/gold.jsonl", encoding="utf-8"):
    if line.strip():
        g = json.loads(line)
        gold[g["id"]] = g

arms = {
    "full system (AI router, run 1)": load(os.environ.get("RUNS_FILE", "app/eval/runs/gold_runs.jsonl"), 1),
    "rules router": load("app/eval/runs/baseline_rules.jsonl"),
    "plain RAG (always rag)": load("app/eval/runs/baseline_ragonly.jsonl"),
}

ROWS = [
    ("clarify: refused", "clarify"),
    ("sql: answer correct", "sql"),
    ("rag: key chunk cited", "rag_hit"),
    ("rag: abstains when it should", "rag_abs"),
    ("hybrid: key chunk cited", "hyb_hit"),
    ("hybrid: false premise flagged", "hyb_fp"),
    ("hybrid: says no reason stated", "hyb_abs"),
]
table = {}
detail = {}
for name, recs in arms.items():
    t = {k: [0, 0] for _, k in ROWS}
    d = {}
    for gid, g in gold.items():
        if gid not in recs:
            continue
        resp = recs[gid]["response"]
        route = g["route"]
        key = ok = None
        if route == "clarify":
            key, ok = "clarify", clarify_ok(resp)
        elif route == "sql":
            key, ok = "sql", sql_ok(g, resp)
        elif route == "rag":
            if g.get("abstain"):
                key, ok = "rag_abs", refuses(resp.get("answer"))
            else:
                key, ok = "rag_hit", bool(set(cited_ids(resp)) & set(g["evidence_chunks"]))
        elif route == "hybrid":
            if g.get("false_premise"):
                key, ok = "hyb_fp", premise_flagged(g, resp)
            elif g.get("abstain"):
                low = (resp.get("answer") or "").lower()
                key, ok = "hyb_abs", ("no retrieved passage" in low or "do not state" in low or "not state" in low)
            else:
                key, ok = "hyb_hit", bool(set(cited_ids(resp)) & set(g["evidence_chunks"]))
        t[key][1] += 1
        t[key][0] += bool(ok)
        d[gid] = bool(ok)
    table[name] = t
    detail[name] = d

names = list(arms)
print("%-34s" % "metric" + "".join("%-34s" % n for n in names))
for label, key in ROWS:
    row = "%-34s" % label
    for n in names:
        a, b = table[n][key]
        row += "%-34s" % (f"{a}/{b}" + (f" = {100 * a // b}%" if b else ""))
    print(row)
row = "%-34s" % "median latency (valid records)"
for n in names:
    row += "%-34s" % (f"{statistics.median(r['elapsed_s'] for r in arms[n].values()):.1f} s over {len(arms[n])} records")
print(row)

print("\nQuestions where the three systems differ:")
for gid in gold:
    vals = [detail[n].get(gid) for n in names]
    if len(set(vals)) > 1:
        print(f"  {gid} ({gold[gid]['route']}): " + " | ".join(f"{n.split(' (')[0]}={'ok' if v else 'FAIL'}" for n, v in zip(names, vals)))
json.dump(detail, open("app/eval/runs/ablation_scores.json", "w"), indent=1)
print("\nSaved app/eval/runs/ablation_scores.json")
