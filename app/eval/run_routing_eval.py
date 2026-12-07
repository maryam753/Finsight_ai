import collections
import json
import sys

sys.path.insert(0, ".")
from app.agents.router_rules import route_by_rules
from app.agents.router_llm import route_by_llm

METHODS = {
    "rules": lambda q: route_by_rules(q)["route"],
    "llm": lambda q: route_by_llm(q)["route"],
}


def main(path="app/eval/routing_dev.jsonl"):
    with open(path) as f:
        items = [json.loads(line) for line in f if line.strip()]

    for name, fn in METHODS.items():
        print("=====", name)
        right = 0
        by_label = collections.defaultdict(lambda: [0, 0])
        confusion = collections.Counter()
        for item in items:
            got = fn(item["question"])
            ok = got == item["label"]
            right += ok
            by_label[item["label"]][1] += 1
            by_label[item["label"]][0] += ok
            if not ok:
                confusion[(item["label"], got)] += 1
                print(f"WRONG {item['id']}: expected {item['label']}, got {got}")
                print("      ", item["question"])
        print()
        print(f"Accuracy: {right}/{len(items)} = {100 * right / len(items):.0f}%")
        for label, (r, n) in sorted(by_label.items()):
            print(f"  {label:8} {r}/{n}")
        if confusion:
            print("Confusions (expected -> got):", dict(confusion))
        print()


if __name__ == "__main__":
    main()