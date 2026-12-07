import sys

sys.path.insert(0, ".")
from app.rag.retriever import hybrid_search, vector_search

DROP = {"tesla", "johnson", "j", "2024"}  # company names and the year are handled by the filter

CASES = [
    {
        "name": "J&J net income drop", "cik": 200406, "year": 2024, "expected": "JNJ_2024_7_043",
        "variants": {
            "A original question": "Which company had the biggest drop in net income in 2024, and what reason did it give?",
            "B company named": "Why did Johnson & Johnson's net income decrease in 2024?",
            "C 'net earnings' wording": "Why did Johnson & Johnson's net earnings decrease in 2024?",
            "D both wordings": "Why did Johnson & Johnson's net income (net earnings) decrease in 2024?",
            "E company + size of change": "Why did Johnson & Johnson's net income decrease by $21.1 billion in 2024?",
        },
    },
    {
        "name": "Tesla net income drop", "cik": 1318605, "year": 2024, "expected": "TSLA_2024_7_003",
        "variants": {
            "A original question": "What was Tesla's net income in 2024 and why did it fall?",
            "B company named": "Why did Tesla's net income decrease in 2024?",
            "C 'net earnings' wording": "Why did Tesla's net earnings decrease in 2024?",
            "D both wordings": "Why did Tesla's net income (net earnings) decrease in 2024?",
            "E company + size of change": "Why did Tesla's net income decrease by $7.9 billion in 2024?",
        },
    },
]


def rank_of(results, expected):
    ids = [r["chunk_id"] for r in results]
    return ids.index(expected) + 1 if expected in ids else "-"


for case in CASES:
    print("=====", case["name"], "| expected:", case["expected"], "| Item 7, top 20")
    print(f"{'wording':28} {'vector':>7} {'hybrid':>7}")
    for label, question in case["variants"].items():
        vec = vector_search(question, case["cik"], case["year"], sections=["7"], n=20)
        hyb = hybrid_search(question, case["cik"], case["year"], sections=["7"], k=20, drop=DROP)
        print(f"{label:28} {rank_of(vec, case['expected']):>7} {rank_of(hyb, case['expected']):>7}")
    print()

    print("Top 3 vector results for wording B:")
    for r in vector_search(case["variants"]["B company named"], case["cik"], case["year"],
                           sections=["7"], n=3):
        print("  ", r["chunk_id"], "|", r["text"][:110].replace("\n", " "))
    print()