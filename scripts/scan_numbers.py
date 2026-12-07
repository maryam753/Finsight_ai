import json
import os
import re
import sys

sys.path.insert(0, ".")
from app.data.database import get_connection

MARK = ("ratelimit", "rate limit", "error code: 429", "router failed",
        "writer failed", "model call failed", "used keyword rules")
UNITS = {"trillion": 1e12, "billion": 1e9, "million": 1e6, "thousand": 1e3}
PAT = re.compile(r"(?<![\w.])(\d[\d,]*(?:\.\d+)?)\s*(trillion|billion|million|thousand|%|percent)?", re.I)


def is_bad(rec):
    if rec.get("error"):
        return True
    resp = rec.get("response") or {}
    txt = " | ".join(list(resp.get("warnings", [])) + [str(t.get("summary", "")) for t in resp.get("tool_trace", [])]).lower()
    return any(m in txt for m in MARK)


def nums(text):
    text = re.sub(r"\[[A-Z]\d+\]", " ", text or "")
    out = []
    for m in PAT.finditer(text):
        try:
            v = float(m.group(1).rstrip(",").replace(",", ""))
        except ValueError:
            continue
        out.append((v, (m.group(2) or "").lower(), m.group(1), text[max(0, m.start() - 35): m.end() + 25].replace("\n", " ")))
    return out


def canon(v, u):
    return v * UNITS[u] if u in UNITS else v


def pool_values(text):
    vals = set()
    for v, u, _, _ in nums(text):
        if u in UNITS:
            vals.add(v * UNITS[u])
        elif u in ("%", "percent"):
            vals.add(v)
        else:
            vals.update({v, v * 1e3, v * 1e6, v * 1e9})
    return vals


def close(a, b):
    if b == 0:
        return a == 0
    if max(abs(a), abs(b)) < 1000:
        return abs(abs(a) - abs(b)) <= 0.011
    return abs(abs(a) - abs(b)) <= 0.003 * abs(b)


def skip(v, u):
    if u:
        return False
    if float(v).is_integer() and (1990 <= v <= 2100 or v <= 12):
        return True
    return False


con = get_connection()
cache = {}


def chunk_text(cid):
    if cid not in cache:
        row = con.execute("SELECT text FROM chunks WHERE chunk_id = ?", [cid]).fetchone()
        cache[cid] = row[0] if row else ""
    return cache[cid]


recs = {}
for line in open(os.environ.get("RUNS_FILE", "app/eval/runs/gold_runs.jsonl"), encoding="utf-8"):
    r = json.loads(line)
    if not is_bad(r):
        recs[(r["run"], r["id"])] = r

flagged = {}
summary = {}
for (run, gid), r in sorted(recs.items()):
    resp = r["response"]
    ids = [c.get("chunk_id") for c in resp.get("citations") or [] if c.get("chunk_id")]
    for k, v in (resp.get("evidence") or {}).items():
        m = re.match(r"([A-Z]+_\d{4}_[0-9A-Z]+_\d+)", str(v))
        if m:
            ids.append(m.group(1))
    pool = " ".join([r["question"], resp.get("sql") or "", json.dumps(resp.get("result")),
                     json.dumps(resp.get("calculations")), json.dumps(resp.get("evidence")),
                     " ".join((c.get("quoted_evidence") or "") for c in resp.get("citations") or [])]
                    + [chunk_text(i) for i in ids])
    pv = pool_values(pool)
    bad = []
    n_nums = 0
    for v, u, raw, ctx in nums((resp.get("answer") or "") + os.environ.get("CANARY", "")):
        if skip(v, u):
            continue
        n_nums += 1
        c = canon(v, u)
        if not any(close(c, p) for p in pv):
            bad.append((raw + (" " + u if u else ""), ctx))
    s = summary.setdefault(run, [0, 0, 0, 0])
    s[0] += 1
    s[1] += n_nums > 0
    if bad:
        s[2] += 1
        s[3] += len(bad)
        flagged[(run, gid)] = (resp["route"], bad)
con.close()

for run, (n, with_nums, nflag, total) in sorted(summary.items()):
    print(f"RUN {run}: valid answers {n}, with numbers {with_nums}, answers with an unmatched number {nflag}, unmatched numbers {total}")

print("\nRUN 1 flagged answers (candidates, not proof):")
shown = 0
for (run, gid), (route, bad) in sorted(flagged.items()):
    if run != 1:
        continue
    for raw, ctx in bad[:3]:
        if shown < 45:
            print(f"  {gid} {route}: {raw} | ...{ctx}...")
        shown += 1
if shown > 45:
    print(f"  ({shown - 45} more not shown)")

for run in (2, 3):
    only_here = sorted(g for (r, g) in flagged if r == run and (1, g) not in flagged)
    only_run1 = sorted(g for (r, g) in flagged if r == 1 and (run, g) not in flagged)
    print(f"\nRUN {run}: flagged here but not in run 1: {only_here or 'none'} | flagged in run 1 but not here: {only_run1 or 'none'}")
