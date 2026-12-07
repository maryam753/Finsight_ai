import os
import json
import re

MARK = ("ratelimit", "rate limit", "error code: 429", "router failed",
        "writer failed", "model call failed", "used keyword rules")
MARKER = re.compile(r"\[([FP]\d+)\]")
NUM = re.compile(r"(?<![\w.])(\d[\d,]*(?:\.\d+)?)\s*(trillion|billion|million|thousand|%)?", re.I)


def is_bad(rec):
    if rec.get("error"):
        return True
    resp = rec.get("response") or {}
    txt = " | ".join(list(resp.get("warnings", [])) + [str(t.get("summary", "")) for t in resp.get("tool_trace", [])]).lower()
    return any(m in txt for m in MARK)


def has_number(text):
    clean = MARKER.sub(" ", text)
    for m in NUM.finditer(clean):
        raw = m.group(1).rstrip(",").replace(",", "")
        unit = m.group(2)
        try:
            v = float(raw)
        except ValueError:
            continue
        if not unit and v.is_integer() and (1990 <= v <= 2100 or v <= 12):
            continue
        return True
    return False


def units(answer):
    lines = []
    for ln in answer.split("\n"):
        if not ln.strip():
            continue
        if ln.startswith((" ", "\t")) and lines:
            lines[-1] += " " + ln.strip()
        else:
            lines.append(ln.strip())
    out = []
    for ln in lines:
        if ln.startswith("Note:"):
            continue
        out += [u for u in re.split(r"(?<=[.!?])\s+", ln) if len(u) > 25]
    return out


recs = {}
for line in open(os.environ.get("RUNS_FILE", "app/eval/runs/gold_runs.jsonl"), encoding="utf-8"):
    if line.strip():
        r = json.loads(line)
        if not is_bad(r):
            recs[(r["run"], r["id"])] = r

REFUSAL = ("can't answer", "could not find supporting evidence", "do not state", "does not state", "do not provide",
           "does not provide", "not provide", "cannot be", "does not include", "do not include", "no retrieved passage")
flagged = []
for run in sorted({k[0] for k in recs}):
    mine = [r for (rn, _), r in recs.items() if rn == run]
    with_claims = fully = n_units = n_marked = num_units = num_marked = bad_ids = 0
    for r in mine:
        resp = r["response"]
        ev = set((resp.get("evidence") or {}).keys())
        us = units(resp.get("answer") or "")
        if not us:
            continue
        ok_answer = True
        has_claim = False
        for u in us:
            marks = MARKER.findall(u)
            if any(p in u.lower() for p in REFUSAL) and not marks and not has_number(u):
                continue
            n_units += 1
            n_marked += bool(marks)
            has_claim = True
            invalid = [m for m in marks if m not in ev]
            bad_ids += len(invalid)
            if has_number(u):
                num_units += 1
                num_marked += bool(marks)
                if not marks or invalid:
                    ok_answer = False
                    flagged.append((run, r["id"], u[:150], "no marker" if not marks else "unknown id " + ",".join(invalid)))
        if has_claim:
            with_claims += 1
            fully += ok_answer
    print(f"RUN {run}: valid answers {len(mine)} | answers with claims {with_claims}")
    print(f"   answers where every number sentence has a valid marker: {fully}/{with_claims}")
    print(f"   sentences with a number that carry a marker: {num_marked}/{num_units}")
    print(f"   all assertion sentences that carry a marker: {n_marked}/{n_units} | markers with an unknown id: {bad_ids}")

print("\nFlagged sentences in run 1 (read them; abbreviations can cause false flags):")
shown = 0
for run, gid, text, why in flagged:
    if run == 1 and shown < 25:
        print(f"  {gid} [{why}] {text}")
        shown += 1
print(f"({sum(1 for f in flagged if f[0] == 1)} flagged in run 1)")
