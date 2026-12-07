"""Places on the target page that carry a dated fact, and the claims they make.

The recognizers below are deliberately broad: any "Stage N", any percentage
said to be combined, any cut, fine or car washing named on the page counts as
a claim. A place where none is recognized is never called "in line with
source"; it is sent for review.
"""
import hashlib
import re

PCT = r"(\d+(?:\.\d+)?)%"
CLAIMS = [
    ("reservoir.combined", re.compile(r"\bcombined\b[^.%\d]{0,60}?" + PCT, re.I)),
    ("reservoir.combined", re.compile(PCT + r" Reservoir\b", re.I)),
    ("restrictions.stage", re.compile(r"\bStage (\d+)\b", re.I)),
    ("restrictions.cut", re.compile(PCT + r"(?: mandatory)? cut\b", re.I)),
    ("restrictions.fine", re.compile(r"fines? (?:of )?up to \x24(\d[\d,]*)", re.I)),
    ("restrictions.fine", re.compile(r"\x24(\d[\d,]*) Fine\b")),
    ("restrictions.car_washing", re.compile(r"\b(car washing|washing (?:your|a) car)\b", re.I)),
]
AS_OF = re.compile(r"as of ((?:late|early|mid) [A-Z][a-z]+ \d{4}|[A-Z][a-z]+ \d{4})")


def sha(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def locate_blocks(page_blocks, place):
    """(observed text, indices of the blocks it is made of), or (None, [])."""
    texts = [b["text"] for b in page_blocks]
    for i in range(len(texts)):
        t = texts[i]
        if "after" in place and t == place["after"]:
            rest = [j for j in range(i + 1, len(texts))
                    if len(texts[j]) > 20 and re.search(r"[A-Za-z]", texts[j])][:place.get("blocks", 1)]
            if not rest:
                return None, []
            return "\n".join(texts[j] for j in rest), rest
        if "heading" in place and re.fullmatch(place["heading"], t):
            idx = list(range(i, min(len(texts), i + place.get("blocks", 2))))
            return "\n".join(texts[j] for j in idx), idx
    return None, []


def locate(page_blocks, place):
    """Observed text of one place, or None if the page no longer has it."""
    return locate_blocks(page_blocks, place)[0]


def outside(page_blocks, place_cfg):
    """Visible blocks that carry a claim but belong to none of the listed places."""
    used = set()
    for p in place_cfg:
        used.update(locate_blocks(page_blocks, p)[1])
    return [(i, b["text"]) for i, b in enumerate(page_blocks) if i not in used and claims(b["text"])]


def claims(text):
    """[(kind, value)] in order of first appearance, without repeats."""
    one_line = text.replace("\n", " ")
    found = []
    for kind, rx in CLAIMS:
        for m in rx.finditer(one_line):
            value = m.group(1).replace(",", "")
            if kind == "restrictions.car_washing":
                value = "named"
            if (kind, value) not in [(k, v) for k, v, _ in found]:
                found.append((kind, value, m.start()))
    return [(k, v) for k, v, _ in sorted(found, key=lambda x: x[2])]


def as_of(text):
    m = AS_OF.search(text.replace("\n", " "))
    return m.group(1) if m else None
