"""Visible text of an HTML page, as an ordered list of blocks.

A block is the text of one paragraph, heading, list item, table cell or
similar element, with the links found inside it. Text a visitor cannot see
is left out: scripts and styles, elements with the hidden attribute, and
elements whose inline style hides them (display none, visibility hidden,
zero width or height, zero font size, zero opacity) or that carry a common
screen-reader-only class. There is no CSS engine here: hiding done by a
stylesheet is not detected, and the README says so.
"""
import re
from html.parser import HTMLParser

SKIP = {"script", "style", "noscript", "template", "svg", "head", "iframe", "canvas"}
VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta",
        "param", "source", "track", "wbr"}
BLOCK = {"p", "div", "li", "ul", "ol", "h1", "h2", "h3", "h4", "h5", "h6", "section",
         "article", "header", "footer", "main", "nav", "aside", "td", "th", "tr", "table",
         "thead", "tbody", "dt", "dd", "dl", "blockquote", "figure", "figcaption", "form",
         "details", "summary", "br", "hr"}
HIDDEN_STYLE = re.compile(
    r"display\s*:\s*none|visibility\s*:\s*hidden"
    r"|(?<![-\w])(?:width|height|max-width|max-height)\s*:\s*0(?:px|rem|em|%)?\s*(?:!important\s*)?(?:;|\Z)"
    r"|font-size\s*:\s*0(?:px|rem|em)?\s*(?:!important\s*)?(?:;|\Z)"
    r"|opacity\s*:\s*0(?:\.0+)?\s*(?:!important\s*)?(?:;|\Z)",
    re.I)
HIDDEN_CLASSES = {"w-condition-invisible", "sr-only", "visually-hidden", "screen-reader-text"}
INVISIBLE_CHARS = dict.fromkeys(map(ord, "​‌‍⁠﻿"), None)
QUOTES = {ord("’"): "'", ord("‘"): "'", ord("“"): '"', ord("”"): '"', ord("\xa0"): " "}


def clean(text):
    text = text.translate(INVISIBLE_CHARS).translate(QUOTES)
    return re.sub(r"\s+", " ", text).strip()


def is_hidden(attrs):
    a = dict(attrs)
    if "hidden" in a:
        return True
    if HIDDEN_STYLE.search(a.get("style") or ""):
        return True
    return bool(HIDDEN_CLASSES & set((a.get("class") or "").split()))


class _Parser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack = []          # (tag, invisible)
        self.blocks = []
        self.text = []
        self.links = []

    def _invisible(self):
        return bool(self.stack) and self.stack[-1][1]

    def _flush(self):
        t = clean("".join(self.text))
        if t:
            self.blocks.append({"text": t, "links": self.links})
        self.text, self.links = [], []

    def handle_starttag(self, tag, attrs):
        if tag in BLOCK:
            if self.stack and self.stack[-1][0] == "p" and tag != "br":
                self.handle_endtag("p")
            self._flush()
        if tag in VOID:
            return
        invisible = self._invisible() or tag in SKIP or is_hidden(attrs)
        self.stack.append((tag, invisible))
        if tag == "a" and not invisible:
            href = dict(attrs).get("href")
            if href:
                self.links.append(href.strip())

    def handle_startendtag(self, tag, attrs):
        if tag in BLOCK:
            self._flush()

    def handle_endtag(self, tag):
        if not any(t == tag for t, _ in self.stack):
            return
        while self.stack:
            t, _ = self.stack.pop()
            if t == tag:
                break
        if tag in BLOCK:
            self._flush()

    def handle_data(self, data):
        if not self._invisible():
            self.text.append(data)

    def close(self):
        super().close()
        self._flush()


def blocks(html_text):
    """Return the visible blocks of a page: [{"text": str, "links": [href, ...]}]."""
    p = _Parser()
    p.feed(html_text)
    p.close()
    return p.blocks


def flat(html_text):
    """All visible text of a page on one line, blocks joined by spaces."""
    return " ".join(b["text"] for b in blocks(html_text))
