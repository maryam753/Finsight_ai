import os
import collections
import json
import sys

sys.path.insert(0, ".")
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


gold = {}
for line in open("app/eval/gold.jsonl", encoding="utf-8"):
    if line.strip():
        g = json.loads(line)
        gold[g["id"]] = g
recs = [json.loads(l) for l in open(os.environ.get("RUNS_FILE", "app/eval/runs/gold_runs.jsonl"), encoding="utf-8") if l.strip()]

for run in sorted({r["run"] for r in recs}):
    mine = [r for r in recs if r["run"] == run]
    valid = [r for r in mine if not is_bad(r)]
    right = 0
    by = collections.defaultdict(lambda: [0, 0])
    conf = collections.Counter()
    wrong = []
    for r in valid:
        exp = gold[r["id"]]["route"]
        got = r["response"]["route"]
        by[exp][1] += 1
        if got == exp:
            right += 1
            by[exp][0] += 1
        else:
            conf[(exp, got)] += 1
            wrong.append((r["id"], exp, got, r["question"][:70]))
    print("=" * 60)
    print(f"RUN {run}: records {len(mine)}, valid {len(valid)}, not scored (error or fallback) {len(mine) - len(valid)}")
    if valid:
        print(f"Routing correct: {right}/{len(valid)} = {100 * right / len(valid):.0f}%")
        for k, (a, n) in sorted(by.items()):
            print(f"  {k:8} {a}/{n}")
        if conf:
            print("Confusions (expected -> got):", dict(conf))
        for w in wrong:
            print("  WRONG", w[0], "expected", w[1], "got", w[2], "|", w[3])
