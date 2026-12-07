import re

MAX_CHARS = 1200
OVERLAP_CHARS = 200
MIN_LAST_CHUNK = 200

SECTION_NAMES = {
    "1": "Business",
    "1A": "Risk Factors",
    "7": "Management's Discussion and Analysis",
    "7A": "Quantitative and Qualitative Disclosures About Market Risk",
     "1C": "Cybersecurity",
}


def _split_long(line):
    """Split a very long line at sentence ends so no piece exceeds MAX_CHARS."""
    if len(line) <= MAX_CHARS:
        return [line]
    pieces, cur = [], ""
    for sent in re.split(r"(?<=[.!?])\s+", line):
        while len(sent) > MAX_CHARS:  # one giant sentence: hard cut
            if cur:
                pieces.append(cur)
                cur = ""
            pieces.append(sent[:MAX_CHARS])
            sent = sent[MAX_CHARS:]
        if cur and len(cur) + 1 + len(sent) > MAX_CHARS:
            pieces.append(cur)
            cur = sent
        else:
            cur = (cur + " " + sent).strip()
    if cur:
        pieces.append(cur)
    return pieces


def chunk_text(text):
    lines = [p for ln in text.split("\n") for p in _split_long(ln)]

    chunks = []
    current, size, new_chars = [], 0, 0

    for line in lines:
        if size + len(line) > MAX_CHARS and new_chars > 0:
            chunks.append(" ".join(current))
            keep, kept = [], 0
            for prev in reversed(current):
                if kept + len(prev) > OVERLAP_CHARS:
                    break
                keep.insert(0, prev)
                kept += len(prev)
            current, size, new_chars = keep, kept, 0
        current.append(line)
        size += len(line)
        new_chars += len(line)

    if new_chars > 0:
        chunks.append(" ".join(current))

    # a tiny leftover at the end joins the chunk before it
    if len(chunks) > 1 and len(chunks[-1]) < MIN_LAST_CHUNK:
        chunks[-2] = chunks[-2] + " " + chunks[-1]
        chunks.pop()
    return chunks