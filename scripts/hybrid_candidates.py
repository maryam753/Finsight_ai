import re, sys
sys.path.insert(0, ".")
from app.data.database import get_connection

Q = {
 41: ("TSLA", 2025, ["total revenues", "decreased", "average selling price", "automotive sales"]),
 42: ("GOOGL", 2024, ["net income", "increased", "other income", "revenues"]),
 43: ("AMZN", 2025, ["operating income", "increased", "primarily due"]),
 44: ("TSLA", 2025, ["income from operations", "decreased", "lower", "operating income"]),
 45: ("JNJ", 2025, ["net earnings", "increase", "compared to", "charge"]),
 46: ("KO", 2024, ["operating income", "other operating charges", "impairment", "decrease"]),
 47: ("GOOGL", 2025, ["other income (expense), net", "gains", "equity securities", "non-marketable"]),
 48: ("TSLA", 2024, ["income from operations", "restructuring", "decrease", "operating income"]),
 49: ("JNJ", 2025, ["operating activities", "cash flows", "net cash"]),
 50: ("KO", 2024, ["net income attributable", "net income", "decrease"]),
 51: ("AMZN", 2024, ["operating activities", "cash provided by", "increase"]),
 52: ("GOOGL", 2024, ["operating income", "increase", "cost of revenues"]),
 53: ("TSLA", 2025, ["cost of revenues", "decrease", "automotive"]),
 54: ("KO", 2025, ["net operating revenues", "price/mix", "concentrate"]),
 55: ("GOOGL", 2025, ["revenues", "increase", "Google Cloud", "Google Search"]),
}
start, end = int(sys.argv[1]), int(sys.argv[2])
con = get_connection()
for n in range(start, end + 1):
    t, y, kws = Q[n]
    rows = con.execute("SELECT chunk_id, text FROM chunks WHERE chunk_id LIKE ? ORDER BY chunk_id",
                       [f"{t}_{y}_7_%"]).fetchall()
    scored = []
    for cid, text in rows:
        low = text.lower()
        hits = [k for k in kws if k.lower() in low]
        if hits:
            scored.append((len(hits), sum(low.count(k.lower()) for k in hits), cid, text, hits))
    scored.sort(reverse=True)
    print("=" * 70)
    print(f"g0{n} | {t} {y} | Item 7 | keywords: {kws}")
    print(f"{len(scored)} of {len(rows)} chunks contain a keyword\n")
    for _, _, cid, text, hits in scored[:4]:
        first = min(text.lower().find(k.lower()) for k in hits)
        s = text[max(0, first - 100): first + 450].replace("\n", " ")
        print(f"  {cid} ({len(hits)} keyword(s))\n   ...{s}...\n")
con.close()
