import json
import sys

sys.path.insert(0, ".")
from app.rag.retriever import vector_search, bm25_search, hybrid_search, rerank
# company and year words are already handled by the filter, so BM25 ignores them
DROP = {"tesla", "amazon", "alphabet", "google", "coca", "cola", "johnson", "j",
        "2023", "2024", "2025"}

METHODS = {
    "vector": lambda q, c, y: vector_search(q, c, y),
    "bm25": lambda q, c, y: bm25_search(q, c, y, drop=DROP),
    "hybrid": lambda q, c, y: hybrid_search(q, c, y, k=10, drop=DROP),
    "hybrid_item7": lambda q, c, y: hybrid_search(q, c, y, sections=["7"], k=10, drop=DROP),
    "vector+rerank": lambda q, c, y: rerank(q, vector_search(q, c, y, n=20), k=10),
    "hybrid+rerank": lambda q, c, y: rerank(q, hybrid_search(q, c, y, k=20, drop=DROP), k=10),
}


def first_rank(results, expected):
    for rank, r in enumerate(results[:10], start=1):
        if r["chunk_id"] in expected:
            return rank
    return None


def main(path="app/eval/retrieval_dev.jsonl"):
    with open(path) as f:
        items = [json.loads(line) for line in f if line.strip()]

    ranks = {name: [] for name in METHODS}
    for item in items:
        line = []
        for name, fn in METHODS.items():
            rank = first_rank(fn(item["question"], item["cik"], item["year"]), set(item["expected"]))
            ranks[name].append(rank)
            line.append(f"{name}={rank if rank else '-'}")
        print(item["id"], "  ".join(line))

    print()
    print(f"{'method':14} {'Recall@5':>9} {'MRR':>7}")
    for name, rs in ranks.items():
        hits = sum(1 for r in rs if r and r <= 5)
        mrr = sum(1 / r for r in rs if r) / len(rs)
        print(f"{name:14} {hits}/{len(rs):<7} {mrr:7.3f}")
    print()
    print("(a '-' means the answer chunk was not in the top 10)")


if __name__ == "__main__":
    main()