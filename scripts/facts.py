"""Facts read from the city's public pages. Code reads them; nothing here is written by a model.

A fact is either verified (value, how it is shown, its source URL, the date it
describes and the date it was read) or not verified, with the reason. A fact
that cannot be read, or that two city pages give differently, is never
guessed: anything that depends on it is reported as not verified.
"""
import re
import urllib.parse
from datetime import date

from sources import SourceUnavailable, local_date
from visible import blocks, flat

MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
BANNER = re.compile(r"Stage (\d+) Drought Restrictions are In Effect", re.I)
EMERGENCY_IN_BANNER = re.compile(r"Water Emergency", re.I)
STAGE_HEADING = re.compile(r"DROUGHT STATUS STAGE (\d+)", re.I)
AS_OF = re.compile(r"Reservoir storage levels as of (\d{1,2})/(\d{1,2})/(\d{2,4})", re.I)
PCT = r"(\d+(?:\.\d+)?)%"
COMBINED = re.compile(r"Combined Capacity (?:of )?Lake Corpus Christi and Choke Canyon:? " + PCT, re.I)
CHOKE = re.compile(r"(?<!and )Choke Canyon:? " + PCT, re.I)
LAKE_CC = re.compile(r"Lake Corpus Christi:? " + PCT, re.I)
DECLARES = re.compile(r"Declares Stage (\d+) Water Restrictions", re.I)
RELEASE_DATE = re.compile(r"\b(%s)[a-z]* (\d{1,2}), (\d{4})\b" % "|".join(MONTHS))
MOVES = re.compile(r"moves the City from Stage (\d+) to Stage (\d+)", re.I)
SPRINKLERS = re.compile(
    r"sprinklers is permitted (\w+ (?:per|a) week) on each customer's designated watering day, "
    r"before (\d{1,2}:\d{2} [ap]\.m\.) and after (\d{1,2}:\d{2} [ap]\.m\.)", re.I)
HREF = re.compile(r"""href\s*=\s*["']([^"']+)["']""", re.I)
FAQ_PATH = re.compile(r"faq[^/]*/?$", re.I)
FAQ_TITLE = re.compile(r"<title>\s*Stage (\d+) Water Restrictions FAQs", re.I)
FAQ_FINE = re.compile(r"fines of up to \x24(\d[\d,]*) per day", re.I)
FAQ_CAR = re.compile(r"There are no restrictions on vehicle washing during Stage (\d+)", re.I)
EMERGENCY_TITLE = re.compile(r"Final Approval of Level (\d+) Water Emergency Policies", re.I)
EMERGENCY_CUT = re.compile(r"During a Level (\d+) Water Emergency, the curtailment percentage is " + PCT, re.I)
EMERGENCY_ONLY_IF = re.compile(r"only go into effect if and when the City officially declares a Level \w+ Water Emergency",
                               re.I)


def shown_date(d):
    return "%s %d, %d" % (MONTHS[d.month - 1], d.day, d.year)


def us_date(m, d, y):
    y = int(y)
    return date(y + 2000 if y < 100 else y, int(m), int(d))


def on_domain(url, allowed):
    """True only for the domain itself or one of its subdomains: a look-alike
    such as notcorpuschristitx.gov or corpuschristitx.gov.example.com is refused."""
    host = (urllib.parse.urlsplit(url).hostname or "").lower().rstrip(".")
    allowed = allowed.lower().strip(".")
    return host == allowed or host.endswith("." + allowed)


def levels(text):
    """Reservoir levels after 'Reservoir storage levels as of MM/DD/YY'."""
    m = AS_OF.search(text)
    if not m:
        return None
    part = text[m.end():m.end() + 600]
    found = {}
    c = COMBINED.search(part)
    if c:
        found["combined"] = c.group(1)
        part = part[:c.start()] + " " + part[c.end():]
    for key, rx in (("choke_canyon", CHOKE), ("lake_corpus_christi", LAKE_CC)):
        x = rx.search(part)
        if x:
            found[key] = x.group(1)
    if len(found) < 3:
        return None
    found["as_of"] = us_date(*m.groups())
    return found


def release_date(text, after=0):
    when = RELEASE_DATE.search(text[after:])
    if not when:
        return None
    return date(int(when.group(3)), MONTHS.index(when.group(1)) + 1, int(when.group(2)))


class Facts(dict):
    def ok(self, fid):
        return fid in self and "value" in self[fid]

    def put(self, fid, value, shown, source, observed_on, read_on):
        self[fid] = {"id": fid, "value": value, "shown": shown, "source": source,
                     "observed_on": observed_on, "read_on": read_on}

    def unverified(self, fid, reason, source=None):
        self[fid] = {"id": fid, "not_verified": reason, "source": source}


RESERVOIR = ("city.measured_on", "city.combined", "city.choke_canyon", "city.lake_corpus_christi")
STAGE_RULES = ("city.stage_since", "city.stage_previous", "city.sprinkler_rule")
FAQ_FACTS = ("city.fine", "city.vehicle_washing")
EMERGENCY = ("city.emergency_cut",)


def read_city(reader, cfg, tz, sources):
    """Fill and return Facts from the city's entry page, the stage page named in
    its banner, that page's FAQ, and the two releases listed in sources.yaml."""
    facts = Facts()

    def fetch(sid, url):
        try:
            html = reader.get(url)
        except SourceUnavailable as e:
            sources.append({"id": sid, "url": url, "status": "not read", "note": str(e)})
            return None, None
        read_on = local_date(reader.read_at[url], tz).isoformat()
        sources.append({"id": sid, "url": url, "status": "read",
                        "read_at": reader.read_at[url], "read_on": read_on})
        return html, read_on

    def all_unverified(ids, reason, source=None):
        for fid in ids:
            facts.unverified(fid, reason, source)

    entry_url = cfg["entry"]
    allowed = cfg["follow_within"]
    everything = ("city.stage",) + RESERVOIR + STAGE_RULES + FAQ_FACTS + EMERGENCY
    entry, entry_read = fetch("city-entry", entry_url)
    if entry is None:
        all_unverified(everything, "the city entry page could not be read", entry_url)
        return facts
    banner = next((b for b in blocks(entry) if BANNER.search(b["text"])), None)
    if banner is None:
        all_unverified(everything, "no drought stage banner on the city entry page", entry_url)
        return facts
    stage = int(BANNER.search(banner["text"]).group(1))
    emergency_declared = bool(EMERGENCY_IN_BANNER.search(banner["text"]))
    stage_url = next((urllib.parse.urljoin(entry_url, h) for h in banner["links"]
                      if on_domain(urllib.parse.urljoin(entry_url, h), allowed)), None)
    facts.put("city.stage", stage, "Stage %d" % stage, entry_url, entry_read, entry_read)

    # Stage page: its address comes from the banner, never from this code.
    faq_url = None
    if stage_url is None:
        all_unverified(RESERVOIR + FAQ_FACTS, "the stage banner links to no page on " + allowed, entry_url)
    else:
        if urllib.parse.urlsplit(stage_url).scheme == "http":
            stage_url = "https" + stage_url[4:]
        page, page_read = fetch("city-stage-page", stage_url)
        if page is None:
            all_unverified(RESERVOIR + FAQ_FACTS, "the stage page could not be read", stage_url)
        else:
            text = flat(page)
            heading = STAGE_HEADING.search(text)
            if heading and int(heading.group(1)) != stage:
                facts.unverified("city.stage", "the banner says Stage %d and the stage page says Stage %s"
                                 % (stage, heading.group(1)), stage_url)
            lv, cross = levels(text), levels(flat(entry))
            if lv is None:
                all_unverified(RESERVOIR, "no reservoir levels found on the stage page", stage_url)
            elif cross and cross["as_of"] == lv["as_of"] and any(
                    float(cross[k]) != float(lv[k]) for k in ("combined", "choke_canyon", "lake_corpus_christi")):
                all_unverified(RESERVOIR, "the entry page and the stage page give different levels for "
                               + shown_date(lv["as_of"]), stage_url)
            else:
                d = lv["as_of"].isoformat()
                facts.put("city.measured_on", d, shown_date(lv["as_of"]), stage_url, d, page_read)
                facts.put("city.combined", lv["combined"], lv["combined"] + "%", stage_url, d, page_read)
                facts.put("city.choke_canyon", lv["choke_canyon"], lv["choke_canyon"] + "%", stage_url, d, page_read)
                facts.put("city.lake_corpus_christi", lv["lake_corpus_christi"], lv["lake_corpus_christi"] + "%",
                          stage_url, d, page_read)
            # The FAQ is the link to a page named "...faq" on that same stage site.
            faq_url = next((u for u in (urllib.parse.urljoin(stage_url, h) for h in HREF.findall(page))
                            if on_domain(u, allowed) and FAQ_PATH.search(urllib.parse.urlsplit(u).path)), None)
            if faq_url is None:
                all_unverified(FAQ_FACTS, "the stage page links to no FAQ on " + allowed, stage_url)

    if faq_url:
        faq, faq_read = fetch("city-stage-faq", faq_url)
        if faq is None:
            all_unverified(FAQ_FACTS, "the stage FAQ could not be read", faq_url)
        else:
            text = flat(faq)
            title = FAQ_TITLE.search(faq)
            if not title or int(title.group(1)) != stage:
                all_unverified(FAQ_FACTS, "the FAQ is for Stage %s; the city banner shows Stage %d"
                               % (title.group(1) if title else "?", stage), faq_url)
            else:
                fine = FAQ_FINE.search(text)
                if fine:
                    amount = fine.group(1).replace(",", "")
                    facts.put("city.fine", amount, "fines of up to \x24%s per day" % amount, faq_url, faq_read, faq_read)
                else:
                    facts.unverified("city.fine", "no fine amount found on the stage FAQ", faq_url)
                car = FAQ_CAR.search(text)
                if car and int(car.group(1)) == stage:
                    facts.put("city.vehicle_washing", "not restricted",
                              "no restrictions on vehicle washing during Stage %d" % stage, faq_url, faq_read, faq_read)
                else:
                    facts.unverified("city.vehicle_washing", "the stage FAQ does not say how vehicle washing is treated",
                                     faq_url)

    # Release that set the water emergency curtailment: listed in sources.yaml.
    em_url = cfg.get("emergency_release")
    if em_url:
        em, em_read = fetch("city-emergency-release", em_url)
        if em is None:
            all_unverified(EMERGENCY, "the water emergency release could not be read", em_url)
        else:
            text = flat(em)
            title, cut, only_if = EMERGENCY_TITLE.search(text), EMERGENCY_CUT.search(text), EMERGENCY_ONLY_IF.search(text)
            approved = release_date(text, title.end()) if title else None
            if not (title and cut and only_if and approved):
                all_unverified(EMERGENCY, "the release does not give the curtailment and when it applies", em_url)
            else:
                level = int(cut.group(1))
                facts.put("city.emergency_cut",
                          {"percent": cut.group(2), "level": level, "approved_on": approved.isoformat(),
                           "in_effect": emergency_declared},
                          "%s%% curtailment in a Level %d Water Emergency" % (cut.group(2), level),
                          em_url, approved.isoformat(), em_read)
    else:
        all_unverified(EMERGENCY, "no water emergency release listed in sources.yaml")

    # Release declaring the stage in effect: listed in sources.yaml, checked against the banner.
    rel_url = cfg["stage_release"]
    rel, rel_read = fetch("city-stage-release", rel_url)
    if rel is None:
        all_unverified(STAGE_RULES, "the stage release could not be read", rel_url)
        return facts
    text = flat(rel)
    declared = DECLARES.search(text)
    if not declared or not facts.ok("city.stage") or int(declared.group(1)) != stage:
        all_unverified(STAGE_RULES, "the release on file declares Stage %s; the city banner shows Stage %d"
                       % (declared.group(1) if declared else "?", stage), rel_url)
        return facts
    d = release_date(text, declared.end())
    if d:
        facts.put("city.stage_since", d.isoformat(), "since " + shown_date(d), rel_url, d.isoformat(), rel_read)
    else:
        facts.unverified("city.stage_since", "no date found on the stage release", rel_url)
    moved = MOVES.search(text)
    if moved and int(moved.group(2)) == stage:
        facts.put("city.stage_previous", int(moved.group(1)), "Stage " + moved.group(1), rel_url,
                  facts["city.stage_since"].get("value"), rel_read)
    else:
        facts.unverified("city.stage_previous", "the release does not name the earlier stage", rel_url)
    rule = SPRINKLERS.search(text)
    if rule:
        freq, t1, t2 = rule.groups()
        facts.put("city.sprinkler_rule", {"frequency": freq, "before": t1, "after": t2},
                  "sprinklers may run %s on your designated watering day, before %s and after %s" % (freq, t1, t2),
                  rel_url, facts["city.stage_since"].get("value"), rel_read)
    else:
        facts.unverified("city.sprinkler_rule", "no sprinkler rule found on the stage release", rel_url)
    return facts
