"""Places on the target page that carry a dated fact, and the claims they make."""
import hashlib
import re

PCT = r"(\d+(?:\.\d+)?)%"
CLAIMS = [
    ("reservoir.combined", re.compile(r"combined " + PCT + r"(?: of)? capacity", re.I)),
    ("reservoir.combined", re.compile(PCT + r" Reservoir Combined capacity", re.I)),
    ("restrictions.stage", re.compile(r"Stage (\d+)(?: drought)? restrictions", re.I)),
    ("restrictions.cut", re.compile(PCT + r" mandatory cut", re.I)),
    ("restrictions.cut", re.compile(PCT + r" Cut\b")),
    ("restrictions.fine", re.compile(r"fines (?:of )?up to \x24(\d[\d,]*)", re.I)),
    ("restrictions.fine", re.compile(r"\x24(\d[\d,]*) Fine\b")),
]
AS_OF = re.compile(r"as of ((?:late|early|mid) [A-Z][a-z]+ \d{4}|[A-Z][a-z]+ \d{4})")


def sha(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def locate(page_blocks, place):
    """Observed text of one place, or None if the page no longer has it."""
    texts = [b["text"] for b in page_blocks]
    for i in range(len(texts)):
        t = texts[i]
        if "after" in place and t == place["after"]:
            rest = [x for x in texts[i + 1:] if len(x) > 20 and re.search(r"[A-Za-z]", x)]
            return "\n".join(rest[:place.get("blocks", 1)]) or None
        if "heading" in place and re.fullmatch(place["heading"], t):
            return "\n".join(texts[i:i + place.get("blocks", 2)])
    return None


def claims(text):
    """[(kind, value)] in order of first appearance, without repeats."""
    one_line = text.replace("\n", " ")
    found = []
    for kind, rx in CLAIMS:
        for m in rx.finditer(one_line):
            item = (kind, m.group(1).replace(",", ""))
            if item not in [(k, v) for k, v, _ in found]:
                found.append((kind, item[1], m.start()))
    return [(k, v) for k, v, _ in sorted(found, key=lambda x: x[2])]


def as_of(text):
    m = AS_OF.search(text.replace("\n", " "))
    return m.group(1) if m else None
