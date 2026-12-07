import argparse
import hashlib
import json
import os
import sys
import time

sys.path.insert(0, ".")
from app.agents import router_llm, router_rules
from app.agents.graph import ask_graph
from app.common import llm

MARKERS = ("ratelimit", "rate limit", "error code: 429", "router failed",
           "writer failed", "model call failed", "used keyword rules")


def to_dict(r):
    for name in ("model_dump", "dict"):
        if hasattr(r, name):
            return getattr(r, name)()
    return r if isinstance(r, dict) else {"raw": str(r)}


def is_bad(rec):
    if rec.get("error"):
        return True
    resp = rec.get("response") or {}
    parts = list(resp.get("warnings", [])) + [str(t.get("summary", "")) for t in resp.get("tool_trace", [])]
    low = " | ".join(parts).lower()
    return any(m in low for m in MARKERS)


def install(arm):
    if arm == "ragonly":
        router_llm.route_by_llm = lambda q: {"route": "rag", "reason": "baseline: always rag"}
    elif arm == "rules":
        router_llm.route_by_llm = lambda q: router_rules.route_by_rules(q)
    else:
        raise SystemExit("arm must be ragonly or rules")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--arm", required=True)
    p.add_argument("--runs", type=int, default=1)
    p.add_argument("--limit", type=int, default=0)
    p.add_argument("--out", default="")
    p.add_argument("--check", action="store_true")
    args = p.parse_args()
    out = args.out or f"app/eval/runs/baseline_{args.arm}.jsonl"

    raw = open("app/eval/gold.jsonl", "rb").read()
    frozen = open("app/eval/gold.sha256").read().strip()
    if hashlib.sha256(raw).hexdigest() != frozen:
        raise SystemExit("gold.jsonl changed since freezing. Stop and tell the assistant.")
    items = [json.loads(l) for l in raw.decode("utf-8").splitlines() if l.strip()]
    if args.limit:
        items = items[: args.limit]

    os.makedirs(os.path.dirname(out), exist_ok=True)
    done = set()
    if os.path.exists(out):
        for line in open(out, encoding="utf-8"):
            if line.strip():
                r = json.loads(line)
                if not is_bad(r):
                    done.add((r["id"], r["run"]))
    if args.check:
        for run in range(1, args.runs + 1):
            ok = sum(1 for it in items if (it["id"], run) in done)
            print(f"arm {args.arm} run {run}: {ok} valid of {len(items)}; to redo: {len(items) - ok}")
        return

    install(args.arm)
    total = len(items) * args.runs
    count = streak = 0
    for run in range(1, args.runs + 1):
        for item in items:
            count += 1
            if (item["id"], run) in done:
                continue
            t0 = time.time()
            rec = {"id": item["id"], "run": run, "arm": args.arm, "question": item["question"],
                   "model": f"{llm.PROVIDER}/{llm.MODEL}", "started_at": time.strftime("%Y-%m-%d %H:%M:%S")}
            try:
                rec["response"] = to_dict(ask_graph(item["question"]))
            except Exception as e:
                rec["error"] = f"{type(e).__name__}: {e}"
            rec["elapsed_s"] = round(time.time() - t0, 2)
            with open(out, "a", encoding="utf-8") as f:
                f.write(json.dumps(rec, ensure_ascii=False, default=str) + "\n")
            bad = is_bad(rec)
            streak = streak + 1 if bad else 0
            resp = rec.get("response") or {}
            print(f"[{count}/{total}] {args.arm} run {run} {item['id']} {rec['elapsed_s']}s route={resp.get('route')} "
                  f"{'BAD' if bad else 'ok'} | {(resp.get('answer') or rec.get('error') or '')[:110]!r}", flush=True)
            if streak >= 3:
                raise SystemExit("3 bad records in a row (probably the Groq limit). Stopped. Run the same command again later.")
    print("Finished. Saved to", out)


main()
