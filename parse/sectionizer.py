# parse/sectionizer.py
import re
from bs4 import BeautifulSoup, XMLParsedAsHTMLWarning
import warnings

warnings.filterwarnings("ignore", category=XMLParsedAsHTMLWarning)

ITEM_PAT = re.compile(r'\bItem\s+(1A?|2|3|4)\b', re.I)

def html_to_sections(html: str):
    soup = BeautifulSoup(html, "lxml")
    text = soup.get_text("\n")
    # naive split by Item headings
    parts = []
    for m in ITEM_PAT.finditer(text):
        parts.append((m.start(), m.group(0)))
    sections = {}
    for i, (pos, title) in enumerate(parts):
        end = parts[i+1][0] if i+1 < len(parts) else len(text)
        body = text[pos:end].strip()
        sections[title.upper()] = body
    return sections
