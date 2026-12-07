import os
import json
import random

MARK = ("ratelimit", "rate limit", "error code: 429", "router failed",
        "writer failed", "model call failed", "used keyword rules")


def is_bad(rec):
    if rec.get("error"):
        return True
    resp = rec.get("response") or {}
    txt = " | ".join(list(resp.get("warnings", [])) + [str(t.get("summary", "")) for t in resp.get("tool_trace", [])]).lower()
    return any(m in txt for m in MARK)


gold = {}
for l in open("app/eval/gold.jsonl", encoding="utf-8"):
    if l.strip():
        g = json.loads(l)
        gold[g["id"]] = g
recs = {}
for line in open(os.environ.get("RUNS_FILE", "app/eval/runs/gold_runs.jsonl"), encoding="utf-8"):
    r = json.loads(line)
    if not is_bad(r):
        recs[(r["run"], r["id"])] = r

rng = random.Random(1124)
picked = []
for route, k in {"sql": 5, "clarify": 2, "rag": 5, "hybrid": 8}.items():
    ids = sorted(i for i, g in gold.items() if g["route"] == route)
    for i in rng.sample(ids, k):
        picked.append((i, rng.choice([1, 2, 3])))
rng.shuffle(picked)

out = ["HAND-CHECK SAMPLE. 20 answers drawn at random (seed 1124). Judge each answer ONLY from its own evidence and the filing.\n"]
for n, (gid, run) in enumerate(picked, 1):
    r = recs[(run, gid)]
    resp = r["response"]
    out.append("=" * 78)
    out.append(f"h{n:02d} | question: {r['question']}")
    out.append(f"route: {resp['route']}")
    out.append("")
    out.append("ANSWER:")
    out.append(resp.get("answer") or "")
    out.append("")
    if resp.get("sql"):
        out.append("SQL: " + resp["sql"])
        res = resp.get("result") or {}
        out.append("RESULT COLUMNS: " + str(res.get("columns")))
        out.append("RESULT ROWS: " + str((res.get("rows") or [])[:12]))
    if resp.get("calculations"):
        out.append("CALCULATIONS: " + json.dumps(resp["calculations"], ensure_ascii=False)[:1200])
    if resp.get("evidence"):
        out.append("EVIDENCE LIST:")
        for k, v in resp["evidence"].items():
            out.append(f"  {k}: {v}")
    for c in resp.get("citations") or []:
        out.append(f"CITATION {c.get('chunk_id')} | {c.get('page_or_section')} | {c.get('source_url')}")
        out.append("  QUOTE: " + (c.get("quoted_evidence") or ""))
    if resp.get("warnings"):
        out.append("WARNINGS: " + " || ".join(resp["warnings"]))
    out.append("")
    out.append("YOUR JUDGMENT:  N = ?   C = ?")
    out.append("")

open("app/eval/runs/handcheck_sample.txt", "w", encoding="utf-8").write("\n".join(out))
print("Wrote app/eval/runs/handcheck_sample.txt with", len(picked), "answers")
print("Items:", ", ".join(f"h{n:02d}={gid}/run{run}" for n, (gid, run) in enumerate(picked, 1)))
