import re

SCALES = {"thousand": 1e3, "million": 1e6, "billion": 1e9, "trillion": 1e12}
NUMBER = re.compile(
    r"(?<![\w.,])(?P<dollar>\$\s?)?(?P<int>\d{1,3}(?:,\d{3})+|\d+)(?P<dec>\.\d+)?"
    r"(?:\s?(?P<scale>thousand|million|billion|trillion)\b)?(?!-[KQ]\b)(?!\w)",
    re.IGNORECASE,
)


def _parse(match):
    dec = match.group("dec") or ""
    value = float(match.group("int").replace(",", "") + dec)
    places = len(dec) - 1 if dec else 0
    scale = SCALES.get((match.group("scale") or "").lower(), 1.0)
    return value * scale, places, scale


def answer_numbers(text):
    """Numbers in an answer, with the rounding tolerance implied by how they are written."""
    found = []
    for m in NUMBER.finditer(text):
        digits = m.group("int")
        is_year = (not m.group("dollar") and "," not in digits and not m.group("dec")
                   and not m.group("scale") and 1900 <= int(digits) <= 2100)
        if is_year:
            continue
        value, places, scale = _parse(m)
        found.append({"text": m.group(0).strip(), "value": value,
                      "tol": 0.5 * 10 ** (-places) * scale * 1.001 + 1e-9})
    return found


def evidence_values(texts):
    """Every number in the evidence, also scaled x1e3, x1e6, x1e9 (tables are often 'in millions')."""
    values = []
    for text in texts:
        for m in NUMBER.finditer(text):
            value, _, _ = _parse(m)
            values.extend([value, value * 1e3, value * 1e6, value * 1e9])
    return values
PROTECTED = ["U.S.", "U.K.", "e.g.", "i.e.", "vs."]


def split_sentences(text):
    """Split at sentence ends, but not inside abbreviations such as 'U.S.'."""
    for abbr in PROTECTED:
        text = text.replace(abbr, abbr.replace(".", "\u2024"))  # a look-alike dot, restored below
    parts = re.split(r"(?<=[.!?])\s+(?=[A-Z0-9$\[(\"“])", text)
    return [p.replace("\u2024", ".") for p in parts]

def audit_answer(answer, evidence):
    """evidence maps ids ('F1', 'P2') to their full text.

    Returns the numbers that do not appear in the evidence cited by their own sentence,
    and the sentences that contain numbers but cite nothing.
    """
    unsupported, uncited, checked = [], [], 0
    for sentence in split_sentences(answer):
        numbers = answer_numbers(sentence)
        if not numbers:
            continue
        checked += len(numbers)
        cited = [i for i in re.findall(r"\[([FP]\d+)\]", sentence) if i in evidence]
        if not cited:
            uncited.append(sentence.strip()[:100])
            continue
        available = evidence_values([evidence[i] for i in cited])
        for n in numbers:
            if not any(abs(e - n["value"]) <= n["tol"] for e in available):
                unsupported.append(f"{n['text']} (cited {', '.join(cited)})")
    return {"checked": checked, "unsupported": unsupported, "uncited": uncited}