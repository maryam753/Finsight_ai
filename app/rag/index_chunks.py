import sys
import time

import chromadb

sys.path.insert(0, ".")
from app.common.embeddings import embed_documents
from app.data.database import get_connection

CHROMA_PATH = "data/chroma"
COLLECTION = "filing_chunks"
BATCH = 64


def main():
    con = get_connection()
    all_rows = con.execute("""
        SELECT ch.chunk_id, ch.text, c.ticker, ch.cik, ch.fiscal_year,
               ch.section_code, ch.accession_no, ch.source_url
        FROM chunks ch JOIN companies c ON c.cik = ch.cik
        ORDER BY ch.chunk_id
    """).fetchall()
    con.close()

    client = chromadb.PersistentClient(path=CHROMA_PATH)
    collection = client.get_or_create_collection(
        COLLECTION, metadata={"hnsw:space": "cosine"}
    )

    # skip chunks that already have a vector
    existing = set(collection.get(include=[])["ids"])
    rows = [r for r in all_rows if r[0] not in existing]
    print("Chunks in DuckDB:", len(all_rows))
    print("Already in Chroma:", len(existing))
    print("To index now:", len(rows))

    started = time.time()
    for i in range(0, len(rows), BATCH):
        batch = rows[i : i + BATCH]
        texts = [r[1] for r in batch]
        collection.upsert(
            ids=[r[0] for r in batch],
            documents=texts,
            embeddings=embed_documents(texts),
            metadatas=[
                {
                    "ticker": r[2],
                    "cik": r[3],
                    "fiscal_year": r[4],
                    "section_code": r[5],
                    "accession_no": r[6],
                    "source_url": r[7],
                }
                for r in batch
            ],
        )
        done = min(i + BATCH, len(rows))
        print(f"  {done}/{len(rows)}  ({time.time() - started:.0f} s)")

    print()
    print("Vectors in Chroma now:", collection.count())


if __name__ == "__main__":
    main()