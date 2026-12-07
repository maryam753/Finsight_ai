import re
import sys

sys.path.insert(0, ".")
from app.agents.router_rules import COMPANIES
from app.data.database import get_connection
from app.rag.retriever import tokenize

# company names in the question match page headers, so they are ignored when picking a sentence
NAME_WORDS = {w for names in COMPANIES.values() for n in names for w in re.findall(r"[a-z]+", n)}


def best_sentence(question, text, max_chars=300):
    """Pick the sentence that shares the most words with the question."""
    text = text.replace("Table of Contents", " ")
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", text) if len(s.strip()) >= 40]
    if not sentences:
        return text.strip()[:max_chars]
    q_words = set(tokenize(question)) - NAME_WORDS
    best = max(sentences, key=lambda s: len(q_words & set(tokenize(s))))
    if len(best) <= max_chars:
        return best
    return best[:max_chars].rsplit(" ", 1)[0] + " ..."


def build_citation(chunk_id, question):
    con = get_connection()
    row = con.execute("""
        SELECT ch.accession_no, ch.source_url, ch.section_code, ch.section_name, ch.text
        FROM chunks ch WHERE ch.chunk_id = ?
    """, [chunk_id]).fetchone()
    con.close()
    if row is None:
        raise ValueError(f"Unknown chunk: {chunk_id}")

    accession, url, code, name, text = row
    return {
        "source_type": "filing_chunk",
        "filing_id": accession,
        "source_url": url,
        "page_or_section": f"Item {code}: {name}",
        "chunk_id": chunk_id,
        "quoted_evidence": best_sentence(question, text),
    }