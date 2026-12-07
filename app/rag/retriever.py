import re
import sys

import chromadb
from rank_bm25 import BM25Okapi

sys.path.insert(0, ".")
from app.common.embeddings import embed_query
from app.data.database import get_connection

STOPWORDS = {
    "a", "an", "the", "and", "or", "of", "to", "in", "on", "for", "at", "by", "with",
    "is", "are", "was", "were", "be", "been", "did", "do", "does", "why", "what",
    "how", "which", "that", "this", "s", "as", "it", "its", "from",
}

_collection = None


def _get_collection():
    global _collection
    if _collection is None:
        client = chromadb.PersistentClient(path="data/chroma")
        _collection = client.get_collection("filing_chunks")
    return _collection


def tokenize(text, drop=()):
    return [w for w in re.findall(r"[a-z0-9]+", text.lower())
            if w not in STOPWORDS and w not in drop]


def vector_search(question, cik, year, sections=None, n=20):
    conditions = [{"cik": cik}, {"fiscal_year": year}]
    if sections:
        conditions.append({"section_code": {"$in": sections}})
    res = _get_collection().query(
        query_embeddings=[embed_query(question)],
        n_results=n,
        where={"$and": conditions},
    )
    return [
        {"chunk_id": cid, "text": text, "section": meta["section_code"],
         "source_url": meta["source_url"]}
        for cid, text, meta in zip(res["ids"][0], res["documents"][0], res["metadatas"][0])
    ]


def bm25_search(question, cik, year, sections=None, n=20, drop=()):
    sql = ("SELECT chunk_id, section_code, text, source_url FROM chunks "
           "WHERE cik = ? AND fiscal_year = ?")
    params = [cik, year]
    if sections:
        sql += " AND section_code IN (" + ",".join("?" * len(sections)) + ")"
        params += sections
    sql += " ORDER BY chunk_id"

    con = get_connection()
    rows = con.execute(sql, params).fetchall()
    con.close()

    bm25 = BM25Okapi([tokenize(r[2]) for r in rows])
    scores = bm25.get_scores(tokenize(question, drop))
    top = sorted(range(len(rows)), key=lambda i: -scores[i])[:n]
    return [
        {"chunk_id": rows[i][0], "section": rows[i][1], "text": rows[i][2],
         "source_url": rows[i][3]}
        for i in top if scores[i] > 0
    ]


def hybrid_search(question, cik, year, sections=None, k=5, drop=()):
    vec = vector_search(question, cik, year, sections)
    kw = bm25_search(question, cik, year, sections, drop=drop)

    points, items = {}, {}
    for results in (vec, kw):
        for rank, item in enumerate(results, start=1):
            points[item["chunk_id"]] = points.get(item["chunk_id"], 0) + 1 / (60 + rank)
            items[item["chunk_id"]] = item
    best = sorted(points, key=lambda cid: -points[cid])[:k]
    return [dict(items[cid], score=round(points[cid], 4)) for cid in best]
_reranker = None


def rerank(question, candidates, k=10):
    """Re-score candidate chunks by reading the question and each chunk together."""
    global _reranker
    if _reranker is None:
        from sentence_transformers import CrossEncoder

        _reranker = CrossEncoder("cross-encoder/ms-marco-MiniLM-L-6-v2")
    scores = _reranker.predict([(question, c["text"]) for c in candidates])
    ranked = sorted(zip(scores, candidates), key=lambda pair: -pair[0])[:k]
    return [dict(c, score=round(float(s), 3)) for s, c in ranked]