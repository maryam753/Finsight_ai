import glob
import sys

sys.path.insert(0, ".")
from app.data.database import get_connection, create_tables
from app.rag.parser import load_lines, split_sections, KEEP
from app.rag.chunker import chunk_text, SECTION_NAMES


def ingest():
    con = get_connection()
    create_tables(con)

    filings = con.execute("""
        SELECT c.ticker, f.cik, f.fiscal_year, f.accession_no, f.source_url
        FROM filings f JOIN companies c ON c.cik = f.cik
        ORDER BY c.ticker, f.fiscal_year
    """).fetchall()

    for ticker, cik, fy, accn, url in filings:
        paths = glob.glob(f"data/raw/filings/{ticker}_{fy}_{accn}.htm")
        if not paths:
            print("MISSING FILE:", ticker, fy)
            continue

        sections = split_sections(load_lines(paths[0]))

        # delete this filing's old chunks first, so re-running never leaves stale rows
        con.execute("DELETE FROM chunks WHERE accession_no = ?", [accn])

        counts = []
        for code in KEEP:
            if code not in sections:
                counts.append(f"{code}: none")
                continue
            pieces = chunk_text(sections[code]["text"])
            for i, piece in enumerate(pieces):
                con.execute(
                    "INSERT INTO chunks VALUES (?,?,?,?,?,?,?,?,?)",
                    [f"{ticker}_{fy}_{code}_{i:03d}", accn, cik, fy, code,
                     SECTION_NAMES[code], i, piece, url],
                )
            counts.append(f"{code}: {len(pieces)}")
        print(f"{ticker} {fy}".ljust(11), " | ".join(counts))

    total = con.execute("SELECT COUNT(*) FROM chunks").fetchone()[0]
    print()
    print("Total chunks:", total)

    sizes = con.execute(
        "SELECT MIN(LENGTH(text)), ROUND(AVG(LENGTH(text))), MAX(LENGTH(text)) FROM chunks"
    ).fetchone()
    print("Chunk length (min / average / max):", sizes)

    print()
    print("== Sample chunk: Tesla 2024, Item 7, chunk 5 ==")
    row = con.execute("""
        SELECT chunk_id, section_name, text FROM chunks
        WHERE chunk_id = 'TSLA_2024_7_005'
    """).fetchone()
    if row:
        print(row[0], "|", row[1])
        print(row[2])
    con.close()


if __name__ == "__main__":
    ingest()