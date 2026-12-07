import json
import re
import sys

sys.path.insert(0, ".")
from app.data.database import get_connection
from app.rag.retriever import vector_search, hybrid_search, rerank

try:
    from app.agents import router_rules
    EXPLAIN = set(router_rules.EXPLAIN)
except Exception:
    EXPLAIN = set()

SUFFIX = " primarily due to increase decrease compared to the prior year"

gold = {}
for line in open("app/eval/gold.jsonl", encoding="utf-8"):
    if line.strip():
        g = json.loads(line)
        if g["route"] in ("rag", "hybrid") and g.get("evidence_chunks"):
            gold[g["id"]] = g
con = get_connection()
ciks = dict(con.execute("SELECT ticker, cik FROM companies").fetchall())
con.close()


def ids(hits):
    return [h["chunk_id"] for h in hits]


VARIANTS = {
    "A graph today: vector, section filter": lambda q, c, y, s: ids(vector_search(q, c, y, s, n=20)),
    "B vector, no filter": lambda q, c, y, s: ids(vector_search(q, c, y, None, n=20)),
    "C hybrid (vector+BM25), no filter": lambda q, c, y, s: ids(hybrid_search(q, c, y, None, k=20)),
    "D hybrid + section filter": lambda q, c, y, s: ids(hybrid_search(q, c, y, s, k=20)),
    "E hybrid + section filter + 'reason words'": lambda q, c, y, s: ids(hybrid_search(q + SUFFIX, c, y, s, k=20)),
    "F hybrid + section filter + reranker": lambda q, c, y, s: ids(rerank(q, hybrid_search(q, c, y, s, k=20), k=20)),
}

results = {}
for name, fn in VARIANTS.items():
    rows = {}
    try:
        for gid, g in sorted(gold.items()):
            q = g["question"]
            words = set(re.findall(r"[a-z]+", q.lower()))
            sec = ["7"] if (g["route"] == "hybrid" or words & EXPLAIN) else None
            ranked = fn(q, ciks[g["ticker"]], g["year"], sec)
            key = set(g["evidence_chunks"])
            pos = [i + 1 for i, c in enumerate(ranked) if c in key]
            rows[gid] = {"route": g["route"], "hit3": bool(set(ranked[:3]) & key), "hit5": bool(set(ranked[:5]) & key),
                         "rec5": len(set(ranked[:5]) & key) / len(key), "rr": 1 / min(pos) if pos else 0}
    except Exception as e:
        print(f"{name}: skipped ({type(e).__name__}: {str(e)[:80]})")
        continue
    results[name] = rows

print("%-46s %-9s %-9s %-8s %-8s %-8s %-6s" % ("variant (27 questions)", "rag H@5", "hyb H@5", "all H@3", "all H@5", "Recall5", "MRR"))
for name, rows in results.items():
    def n_of(route, k):
        v = [r for r in rows.values() if route in (None, r["route"])]
        return sum(r[k] for r in v), len(v)
    a, an = n_of("rag", "hit5")
    b, bn = n_of("hybrid", "hit5")
    h3, n = n_of(None, "hit3")
    h5, _ = n_of(None, "hit5")
    rec = sum(r["rec5"] for r in rows.values()) / len(rows)
    mrr = sum(r["rr"] for r in rows.values()) / len(rows)
    print("%-46s %-9s %-9s %-8s %-8s %-8.2f %-6.3f" % (name, f"{a}/{an}", f"{b}/{bn}", f"{h3}/{n}", f"{h5}/{n}", rec, mrr))
print("\nQuestions with no key chunk in the top 5, per variant:")
for name, rows in results.items():
    print(" ", name[:46], "->", ", ".join(g for g, r in rows.items() if not r["hit5"]) or "none")
