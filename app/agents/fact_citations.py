import logging

from app.data.database import get_connection

log = logging.getLogger("finsight")


def _lookup(con, ticker, metric, year, value):
    row = con.execute(
        """SELECT f.value, f.period_end, f.accession_no, f.source_tag, fl.source_url
           FROM financial_facts f
           JOIN companies c ON c.cik = f.cik
           LEFT JOIN filings fl ON fl.accession_no = f.accession_no
           WHERE c.ticker = ? AND f.metric_code = ? AND f.fiscal_year = ?
           ORDER BY f.period_end DESC LIMIT 1""",
        [ticker, metric, year]).fetchone()
    if not row or row[0] is None or abs(float(row[0]) - float(value)) > 1:
        return None
    return row


def fact_citations(sql_result, calculations, strict=False):
    """Citations of type sql_fact for database values used in an answer. A value is cited only if a stored fact has the same value."""
    wanted = []
    if sql_result:
        cols = [str(c).lower() for c in sql_result.get("columns", [])]
        for r in sql_result.get("rows", []):
            rec = dict(zip(cols, r))
            t, y = rec.get("ticker"), rec.get("fiscal_year")
            if not t or y is None:
                continue
            for col, v in rec.items():
                if col.endswith("_usd") and isinstance(v, (int, float)) and not isinstance(v, bool):
                    wanted.append((t, col[:-4], int(y), v))
    for c in calculations or []:
        if str(c.get("name", "")).startswith("change_in") and c.get("ticker") and c.get("metric"):
            m = c["metric"][:-4] if c["metric"].endswith("_usd") else c["metric"]
            wanted.append((c["ticker"], m, int(c["from_year"]), c["from_value"]))
            wanted.append((c["ticker"], m, int(c["to_year"]), c["to_value"]))
    if not wanted:
        return []
    out, seen = [], set()
    try:
        con = get_connection()
        try:
            for ticker, metric, year, value in wanted:
                row = _lookup(con, ticker, metric, year, value)
                if row is None:
                    continue
                fact_id = f"{ticker}:{metric}:{row[1]}"
                if fact_id in seen:
                    continue
                seen.add(fact_id)
                out.append({
                    "source_type": "sql_fact", "filing_id": row[2], "source_url": row[4],
                    "page_or_section": f"Database fact (XBRL tag {row[3]})", "fact_id": fact_id,
                    "chunk_id": None,
                    "quoted_evidence": f"{ticker} {metric.replace('_', ' ')}, fiscal {year}: {float(row[0]):,.0f} USD",
                })
        finally:
            con.close()
    except Exception:
        if strict:
            raise
        log.exception("fact citations failed")
        return []
    return out
