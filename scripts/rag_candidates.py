import sys

sys.path.insert(0, ".")
from app.data.database import get_connection

DRAFTS = [
    ("g021", "how does amazon describe seasonality in its business", "AMZN", 2024, "1", ["seasonal", "fourth quarter", "holiday"]),
    ("g022", "What does Amazon say about the risk of holding too much or too little inventory?", "AMZN", 2025, "1A", ["inventory", "excess", "obsolete"]),
    ("g023", "What does Alphabet say about antitrust and regulatory actions that could affect its business?", "GOOGL", 2024, "1A", ["antitrust", "regulat", "competition law"]),
    ("g024", "which businesses does alphabet include under other bets", "GOOGL", 2023, "1", ["Other Bets", "Waymo", "Verily"]),
    ("g025", "What are Johnson & Johnson's business segments?", "JNJ", 2024, "1", ["Innovative Medicine", "MedTech", "segments"]),
    ("g026", "what does j&j say about drug pricing pressure and its effect on results", "JNJ", 2025, "1A", ["pricing", "Inflation Reduction Act", "price controls", "reimbursement"]),
    ("g027", "What does Coca-Cola say about health concerns such as obesity and sugar taxes?", "KO", 2024, "1A", ["obesity", "sugar", "health"]),
    ("g028", "who oversees cybersecurity risk at coca-cola", "KO", 2023, "1C", ["cybersecurity", "Audit Committee", "Board", "oversee"]),
    ("g029", "What does Tesla say about its reliance on Elon Musk?", "TSLA", 2023, "1A", ["Elon Musk", "dependent", "services"]),
    ("g030", "how does tesla describe its supercharger network", "TSLA", 2025, "1", ["Supercharger", "charging"]),
    ("g031", "How much capital expenditure does Tesla expect in 2025?", "TSLA", 2024, "7", ["capital expenditures", "2025", "expect"]),
    ("g032", "How did exchange rates affect Amazon's net sales in 2023?", "AMZN", 2023, "7", ["foreign exchange", "exchange rates", "net sales"]),
    ("g033", "what does coca cola say about currency exchange rate effects on 2025 results", "KO", 2025, "7", ["exchange rates", "foreign currency", "net operating revenues"]),
    ("g034", "What is the vesting period of Amazon's restricted stock units?", "AMZN", 2025, None, ["restricted stock unit", "vest"]),
    ("g035", "over how many years does tesla depreciate its solar energy systems", "TSLA", 2024, None, ["useful life", "solar energy systems", "depreciat"]),
]

start = int(sys.argv[1]) if len(sys.argv) > 1 else 1
end = int(sys.argv[2]) if len(sys.argv) > 2 else len(DRAFTS)

con = get_connection()
for n, (gid, question, ticker, year, section, keywords) in enumerate(DRAFTS, 1):
    if not (start <= n <= end):
        continue
    sql = ("SELECT ch.chunk_id, ch.section_code, ch.text FROM chunks ch "
           "JOIN companies c ON c.cik = ch.cik WHERE c.ticker = ? AND ch.fiscal_year = ?")
    params = [ticker, year]
    if section:
        sql += " AND ch.section_code = ?"
        params.append(section)
    rows = con.execute(sql, params).fetchall()

    scored = []
    for chunk_id, code, text in rows:
        low = text.lower()
        present = sum(1 for k in keywords if k.lower() in low)
        if present:
            hits = sum(low.count(k.lower()) for k in keywords)
            scored.append((present, hits, chunk_id, code, text))
    scored.sort(reverse=True)

    print("=" * 70)
    print(gid, "|", question)
    print(f"{ticker} {year} | sections: {section or 'all indexed'} | keywords: {keywords}")
    print(f"{len(scored)} of {len(rows)} chunks contain at least one keyword")
    for present, hits, chunk_id, code, text in scored[:3]:
        low = text.lower()
        pos = min(low.find(k.lower()) for k in keywords if k.lower() in low)
        window = text[max(0, pos - 80): pos + 420].replace("\n", " ")
        print(f"\n  {chunk_id} (Item {code}, {present} keyword(s), {hits} hit(s))")
        print("   ..." + window + "...")
    print()
con.close()