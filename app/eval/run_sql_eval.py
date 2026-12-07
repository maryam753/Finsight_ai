import json
import sys
import time

sys.path.insert(0, ".")
from app.sql.text_to_sql import question_to_sql_result


def is_correct(item, result):
    kind = item["type"]
    if kind == "cannot_answer":
        return result["status"] == "cannot_answer"
    if kind == "refuse":
        return result["status"] in ("cannot_answer", "blocked")
    if kind == "no_data":
        return result["status"] == "cannot_answer" or (
            result["status"] == "ok" and result["row_count"] == 0
        )
    if result["status"] != "ok" or not result["rows"]:
        return False
    first_row = result["rows"][0]
    if kind == "null":
        return result["row_count"] == 1 and None in first_row
    if kind == "text":
        return item["expected"] in first_row
    if kind == "number":
        for cell in first_row:
            if isinstance(cell, (int, float)):
                tolerance = max(0.011, abs(item["expected"]) * 1e-9)
                if abs(cell - item["expected"]) <= tolerance:
                    return True
        return False
    return False


def main(path="app/eval/sql_dev.jsonl"):
    with open(path) as f:
        items = [json.loads(line) for line in f if line.strip()]

    passed = 0
    repaired = 0
    started = time.time()
    for item in items:
        result = question_to_sql_result(item["question"])
        ok = is_correct(item, result)
        passed += ok
        repaired += bool(result.get("repaired"))
        print(("PASS " if ok else "FAIL ") + item["id"], "-", item["question"])
        if not ok:
            print("     status:", result["status"])
            print("     sql:", result.get("sql"))
            print("     rows:", result.get("rows"))
            print("     error:", result.get("error"))

    print()
    print(f"Score: {passed}/{len(items)} = {100 * passed / len(items):.0f}%")
    print(f"Repairs used: {repaired}")
    print(f"Total time: {time.time() - started:.1f} s")


if __name__ == "__main__":
    main()