import re
import warnings
from bs4 import BeautifulSoup, XMLParsedAsHTMLWarning

warnings.filterwarnings("ignore", category=XMLParsedAsHTMLWarning)

# A real heading: "Item", a number (maybe with a letter), then a title on the SAME line.
HEADING = re.compile(r"^item\s+(\d+[abc]?)\.?(\s+\S|\s*$)", re.IGNORECASE)

# The sections we will search later
KEEP = ["1", "1A", "1C", "7", "7A"]

def load_lines(path):
    with open(path, "rb") as f:
        soup = BeautifulSoup(f.read(), "lxml")
    text = soup.get_text("\n").replace("\xa0", " ")
    return [ln.strip() for ln in text.split("\n") if ln.strip()]


def split_sections(lines):
    """Return {item_code: {...}} using the longest span for each item.

    The table of contents also contains short 'Item' lines, but their spans
    are tiny, so taking the longest span ignores them.
    """
    marks = []
    for i, ln in enumerate(lines):
        m = HEADING.match(ln)
        if m and len(ln) < 200:
            marks.append((i, m.group(1).upper()))

    best = {}
    for k, (start, code) in enumerate(marks):
        end = marks[k + 1][0] if k + 1 < len(marks) else len(lines)
        chars = sum(len(x) for x in lines[start:end])
        if code not in best or chars > best[code]["chars"]:
            best[code] = {
                "heading": lines[start],
                "start": start,
                "end": end,
                "chars": chars,
                "text": "\n".join(lines[start:end]),
            }
    return best