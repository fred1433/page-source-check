"""Recorded draft texts and the checks they must pass.

A draft is written once, in a session, as a template. The template chooses
words and slot names only: every number, date, stage and lake name attached
to a figure is written by the code below from a verified fact. Templates that
carry their own digits, a dollar sign, month names, number words, the word "combined" or the
word "Stage" are refused when the file is loaded.
"""
import json
import re

SLOT = re.compile(r"\{([a-z_.]+)\}")
REFUSED_WORDS = re.compile(
    r"\d|\x24|\bcombined\b|(?-i:\bStage\b)|\b(?:January|February|March|April|June|July|August|September|October|"
    r"November|December)\b|\b(?:zero|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|"
    r"once|twice|half|percent)\b", re.I)


def _pct(f):
    return f["value"]


# slot -> (facts it needs, how the code writes it)
SLOTS = {
    "page.as_of": (["page.as_of"], lambda F: F["page.as_of"]["value"]),
    "page.combined": (["page.combined"], lambda F: "a combined %s%% of capacity" % _pct(F["page.combined"])),
    "city.combined": (["city.combined"], lambda F: "a combined %s%%" % _pct(F["city.combined"])),
    "city.combined_figure": (["city.combined"], lambda F: "%s%%" % _pct(F["city.combined"])),
    "city.choke": (["city.choke_canyon"], lambda F: "Choke Canyon at %s%%" % _pct(F["city.choke_canyon"])),
    "city.lake_cc": (["city.lake_corpus_christi"],
                     lambda F: "Lake Corpus Christi at %s%%" % _pct(F["city.lake_corpus_christi"])),
    "city.measured_on": (["city.measured_on"], lambda F: F["city.measured_on"]["shown"]),
    "city.combined_caption": (["city.measured_on"], lambda F: "Combined capacity of Lake Corpus Christi and "
                              "Choke Canyon as of " + F["city.measured_on"]["shown"]),
    "city.stage": (["city.stage"], lambda F: F["city.stage"]["shown"]),
    "city.stage_since": (["city.stage_since"], lambda F: F["city.stage_since"]["shown"]),
    "city.sprinkler_rule": (["city.sprinkler_rule"], lambda F: F["city.sprinkler_rule"]["shown"]),
    "city.fine": (["city.fine"], lambda F: F["city.fine"]["shown"]),
    "city.fine_figure": (["city.fine"], lambda F: "\x24" + F["city.fine"]["value"]),
}
HEADING_ONLY = ("city.combined_figure", "city.fine_figure")
NUMBER = re.compile(r"\d+(?:[.,:]\d+)*")


class DraftRefused(ValueError):
    pass


def check_template(template):
    for name in SLOT.findall(template):
        if name not in SLOTS:
            raise DraftRefused("unknown slot {%s}" % name)
    bare = SLOT.sub(" ", template)
    if "{" in bare or "}" in bare:
        raise DraftRefused("unbalanced braces")
    m = REFUSED_WORDS.search(bare)
    if m:
        raise DraftRefused("the template writes %r itself; numbers, dates, stages and "
                           "'combined' come from slots" % m.group(0))
    for m in SLOT.finditer(template):
        if m.group(1) in HEADING_ONLY and m.start() != template.rfind("\n", 0, m.start()) + 1:
            raise DraftRefused("{%s} may only open a card heading line" % m.group(1))


def load(path):
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    for pid, d in data["places"].items():
        if re.search(r"\d", d.get("note") or ""):
            raise DraftRefused("%s, note: free text carries no numbers" % pid)
        for key in ("text", "alternative"):
            if d.get(key):
                try:
                    check_template(d[key])
                except DraftRefused as e:
                    raise DraftRefused("%s, %s: %s" % (pid, key, e)) from None
    return data


def needs(template):
    out = []
    for name in SLOT.findall(template):
        for fid in SLOTS[name][0]:
            if fid not in out:
                out.append(fid)
    return out


def render(template, facts):
    """(text, used fact ids) or raises KeyError naming the first fact not verified."""
    for fid in needs(template):
        if fid not in facts or "value" not in facts[fid]:
            raise KeyError(fid)
    text = SLOT.sub(lambda m: SLOTS[m.group(1)][1](facts), template)
    text = re.sub(r"\.\.(?=\s|\Z)", ".", text)  # a slot ending in "p.m." followed by a full stop
    return text, needs(template)


def sentences(text):
    return [s for s in re.split(r"(?<=[.!?])\s+(?=[A-Z])|\n", text) if s.strip()]


def run_checks(template, text, facts, retired):
    """The checks every proposed text passes before it is offered."""
    used = needs(template)
    rendered = {name: SLOTS[name][1](facts) for name in SLOT.findall(template)}
    allowed = set()
    for value in rendered.values():
        allowed.update(NUMBER.findall(value))
    stray = [n for n in NUMBER.findall(text) if n not in allowed]
    out = [{"check": "every number comes from a read fact", "ok": not stray,
            "detail": "untraced: " + ", ".join(stray) if stray else "%d numbers traced" % len(NUMBER.findall(text))}]

    dated = True
    period = (facts.get("page.as_of") or {}).get("shown", "\0")
    for s in sentences(text):
        if "page.combined" in rendered and rendered["page.combined"] in s and period not in s:
            dated = False
    city_figures = [k for k in ("city.combined", "city.combined_figure", "city.choke", "city.lake_cc") if k in rendered]
    if city_figures and (facts.get("city.measured_on") or {}).get("shown", "\0") not in text:
        dated = False
    out.append({"check": "each figure carries its own date", "ok": dated,
                "detail": ("page figure dated in its sentence; city figures with the measurement date"
                           if city_figures else "no reservoir figure in this text")
                if dated else "a figure appears without its date"})

    stages = set(re.findall(r"Stage (\d+)", text))
    stage_ok = not stages or (facts.get("city.stage", {}).get("value") is not None
                              and stages == {str(facts["city.stage"]["value"])})
    out.append({"check": "stage named as the city's banner names it", "ok": stage_ok,
                "detail": ("Stage " + ", ".join(sorted(stages))) if stages else "no stage named"})

    left = [r for r in retired if r.lower() in text.lower()]
    out.append({"check": "earlier wording retired", "ok": not left,
                "detail": "still present: " + "; ".join(left) if left
                else ("%d phrases absent" % len(retired) if retired else "nothing to retire")})
    return out, used
