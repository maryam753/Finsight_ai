import os
import collections
import json
import re
import sys

sys.path.insert(0, ".")
from app.data.database import get_connection
from app.rag.retriever import vector_search, hybrid_search

try:
    from app.agents import router_rules
    EXPLAIN = set(router_rules.EXPLAIN)
except Exception:
    EXPLAIN = set()

MARKERS = ("ratelimit", "rate limit", "error code: 429", "router failed",
           "writer failed", "model call failed", "used keyword rules")


def is_bad(rec):
    if rec.get("error"):
        return True
    resp = rec.get("response") or {}
    parts = list(resp.get("warnings", []))
    parts += [str(t.get("summary", "")) for t in resp.get("tool_trace", [])]
    low = " | ".join(parts).lower()
    return any(m in low for m in MARKERS)


def retrieved_ids(resp):
    ids = []
    for c in resp.get("citations") or []:
        cid = c.get("chunk_id")
        if cid and cid not in ids:
            ids.append(cid)
    for k, v in (resp.get("evidence") or {}).items():
        if k.startswith("P"):
            m = re.match(r"([A-Z]+_\d{4}_[0-9A-Z]+_\d+)", str(v))
            if m and m.group(1) not in ids:
                ids.append(m.group(1))
    return ids


def searched_year(resp):
    for t in resp.get("tool_trace") or []:
        if t.get("tool") == "vector_search":
            m = re.search(r"fiscal (\d{4})", str(t.get("input")))
            if m:
                return int(m.group(1))
    return None


def first_rank(ranked, gold):
    pos = [i + 1 for i, c in enumerate(ranked) if c in gold]
    return min(pos) if pos else None


def pct(a, n):
    return f"{a}/{n} = {100 * a / n:.0f}%" if n else "n/a"


gold = {}
for line in open("app/eval/gold.jsonl", encoding="utf-8"):
    if line.strip():
        g = json.loads(line)
        if g["route"] in ("rag", "hybrid") and g.get("evidence_chunks"):
            gold[g["id"]] = g
recs = [json.loads(l) for l in open(os.environ.get("RUNS_FILE", "app/eval/runs/gold_runs.jsonl"), encoding="utf-8") if l.strip()]

print(f"Gold questions with key chunks: {len(gold)} "
      f"(rag {sum(1 for g in gold.values() if g['route'] == 'rag')}, hybrid {sum(1 for g in gold.values() if g['route'] == 'hybrid')})")

print("\n" + "=" * 70)
print("PART 1. END-TO-END: is a key chunk among the passages the graph used?")
for run in sorted({r["run"] for r in recs}):
    mine = [r for r in recs if r["run"] == run and r["id"] in gold and not is_bad(r)]
    if not mine:
        print(f"RUN {run}: no valid records")
        continue
    hit = right_year = hit_right_year = 0
    rr = []
    print(f"\nRUN {run}: valid records {len(mine)} of {len(gold)}")
    for r in sorted(mine, key=lambda x: x["id"]):
        g = gold[r["id"]]
        ids = retrieved_ids(r["response"])
        sy = searched_year(r["response"])
        rank = first_rank(ids, set(g["evidence_chunks"]))
        hit += rank is not None
        rr.append(1 / rank if rank else 0)
        if sy == g["year"]:
            right_year += 1
            hit_right_year += rank is not None
        if rank is None:
            print(f"  MISS {r['id']} ({g['route']}) key {g['evidence_chunks']} | graph searched year {sy}, key year {g['year']} | got {ids}")
    print(f"  Hit (any key chunk in the passages used): {pct(hit, len(mine))}")
    print(f"  Graph searched the key year in {pct(right_year, len(mine))} of records")
    print(f"  Hit among records where it searched the key year: {pct(hit_right_year, right_year)}")
    print(f"  MRR (top 3 used): {sum(rr) / len(rr):.3f}")

print("\n" + "=" * 70)
print("PART 2. SEARCH COMPONENT with the correct company and year given")
con = get_connection()
ciks = dict(con.execute("SELECT ticker, cik FROM companies").fetchall())
con.close()

configs = ["vector, no filter", "vector, graph section filter", "hybrid vector+BM25, no filter"]
stats = {c: collections.defaultdict(list) for c in configs}
misses = collections.defaultdict(list)
for gid, g in sorted(gold.items()):
    cik, year, q = ciks[g["ticker"]], g["year"], g["question"]
    words = set(re.findall(r"[a-z]+", q.lower()))
    sec = ["7"] if (g["route"] == "hybrid" or words & EXPLAIN) else None
    key = set(g["evidence_chunks"])
    ranked = {
        configs[0]: [h["chunk_id"] for h in vector_search(q, cik, year, None, n=20)],
        configs[1]: [h["chunk_id"] for h in vector_search(q, cik, year, sec, n=20)],
        configs[2]: [h["chunk_id"] for h in hybrid_search(q, cik, year, None, k=20)],
    }
    for c in configs:
        top5 = ranked[c][:5]
        found = len(key & set(top5)) / len(key)
        rank = first_rank(ranked[c], key)
        for grp in (g["route"], "all"):
            stats[c][grp].append((found, 1 if found > 0 else 0, 1 / rank if rank else 0))
        if rank is None or rank > 5:
            misses[c].append((gid, g["route"], sorted(key), rank))

for c in configs:
    print(f"\n{c}")
    for grp in ("rag", "hybrid", "all"):
        v = stats[c][grp]
        n = len(v)
        print(f"  {grp:7} n={n:2} | Recall@5 (share of key chunks found) {sum(x[0] for x in v) / n:.2f}"
              f" | Hit@5 {sum(x[1] for x in v)}/{n} | MRR {sum(x[2] for x in v) / n:.3f}")
print("\nQuestions where the first key chunk is NOT in the top 5 (vector, no filter):")
for gid, route, key, rank in misses[configs[0]]:
    print(f"  {gid} ({route}) key {key} first key chunk at rank {rank}")
