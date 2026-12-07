"""Assemble the run and write it: report.json, report.md, blocks.md, diff.txt, ledger.json."""
import difflib
import json
import os

from drafts import render, run_checks, sentences, DraftRefused
from places import claims, locate, sha

TO_VERIFY = "to verify: Drought Contingency Plan"
KIND_LABEL = {
    "reservoir.combined": "combined level of Lake Corpus Christi and Choke Canyon",
    "restrictions.stage": "drought stage in effect",
    "restrictions.cut": "mandatory cut",
    "restrictions.fine": "fine amount",
}
SHOWN = {"reservoir.combined": "%s%%", "restrictions.stage": "Stage %s",
         "restrictions.cut": "%s%%", "restrictions.fine": "\x24%s"}
KIND_FACT = {"reservoir.combined": "city.combined", "restrictions.stage": "city.stage"}


def assess(kind, value, facts):
    fid = KIND_FACT.get(kind)
    if fid is None:
        return "to verify", None
    f = facts.get(fid)
    if not f or "value" not in f:
        return "not verified", (f or {}).get("not_verified", "not read")
    same = float(value) == float(f["value"])
    return ("in line with source" if same else "source moved"), f["shown"]


def build(run_date, tz, target, page_blocks, place_cfg, facts, sources, drafts):
    places, findings = [], {}
    draft_places = (drafts or {}).get("places", {})
    for p in place_cfg:
        observed = locate(page_blocks, p) if page_blocks is not None else None
        entry = {"id": p["id"], "label": p["label"], "observed": observed, "proposed": None,
                 "alternative": None, "held": [], "findings": [], "checks": [], "uses": [], "note": None}
        places.append(entry)
        if observed is None:
            entry["status"] = "not read" if page_blocks is None else "not found on the page"
            continue
        entry["observed_sha256"] = sha(observed)
        results = []
        for kind, value in claims(observed):
            result, source_shown = assess(kind, value, facts)
            fid = "%s:%s" % (kind, value)
            if result in ("source moved", "to verify", "not verified"):
                f = findings.setdefault(fid, {"id": fid, "kind": kind, "label": KIND_LABEL[kind],
                                              "page_value": value, "page_shown": SHOWN[kind] % value,
                                              "source_value": source_shown,
                                              "result": result, "places": []})
                f["places"].append(p["id"])
                entry["findings"].append(fid)
            results.append(result)
        d = draft_places.get(p["id"])
        changed = d is not None and d.get("observed_sha256") != entry["observed_sha256"]
        moved = "source moved" in results
        verify = "to verify" in results
        if "not verified" in results:
            entry["status"] = "not verified"
            entry["note"] = "; ".join(sorted({(facts.get(KIND_FACT[k], {}) or {}).get("not_verified", "")
                                              for k, _ in claims(observed) if k in KIND_FACT} - {""}))
            continue
        if changed:
            entry["status"] = "page changed since preparation"
            entry["note"] = ("recalculated: in line with source" if not moved and not verify
                             else "recalculated: needs a new draft")
            continue
        if not moved and not verify:
            entry["status"] = "in line with source"
            continue
        if d is None:
            entry["status"] = "needs a new draft"
            continue
        key = "text" if moved else "alternative"
        if moved:
            entry["held"] = [KIND_LABEL[k] for k, v in claims(observed) if assess(k, v, facts)[0] == "to verify"]
        if d.get(key):
            try:
                text, used = render(d[key], facts)
            except KeyError as missing:
                entry["status"] = "not verified"
                entry["note"] = "the text needs %s: %s" % (
                    missing.args[0], (facts.get(missing.args[0]) or {}).get("not_verified", "not read"))
                continue
            checks, used = run_checks(d[key], text, facts, d.get("retired", []))
            entry["checks"], entry["uses"] = checks, used
            if not all(c["ok"] for c in checks):
                entry["status"] = "draft held: a check did not pass"
                continue
            entry["proposed" if moved else "alternative"] = text
        entry["status"] = "updated from source" if moved else TO_VERIFY
        entry["note"] = d.get("note")

    used_ids = sorted({fid for e in places for fid in e["uses"]} | {KIND_FACT[k] for f in findings.values()
                                                                    for k in [f["kind"]] if k in KIND_FACT})
    return {
        "run_date": run_date,
        "timezone": tz,
        "target": target,
        "sources": sources,
        "facts": [facts[k] for k in sorted(facts) if k in used_ids or k.startswith("page.")],
        "findings": list(findings.values()),
        "places": places,
        "drafts_prepared_on": (drafts or {}).get("prepared_on"),
        "drafts_note": (drafts or {}).get("note"),
    }


def _md_report(r):
    out = ["# Prepared update for %s" % r["target"], "",
           "Run of %s (%s). Pages read once each, read-only." % (r["run_date"], r["timezone"]), "",
           "## Sources", ""]
    for s in r["sources"]:
        when = "read %s (%s)" % (s["read_on"], s["read_at"]) if s["status"] == "read" else s["note"]
        out.append("- %s: %s, %s" % (s["id"], s["url"], when))
    out += ["", "## Facts", ""]
    for f in r["facts"]:
        if "value" in f:
            out.append("- %s: %s (describes %s, read %s, %s)" % (f["id"], f["shown"], f["observed_on"],
                                                               f["read_on"], f["source"]))
        else:
            out.append("- %s: not verified (%s)" % (f["id"], f["not_verified"]))
    out += ["", "## What moved, once each", ""]
    for f in r["findings"]:
        src = " Source now: %s." % f["source_value"] if f["source_value"] else ""
        out.append("- %s: the page gives %s; %s.%s Places: %s." % (
            f["label"], f["page_shown"], f["result"], src, ", ".join(f["places"])))
    out += ["", "## Places", ""]
    for p in r["places"]:
        out += ["### %s (%s)" % (p["label"], p["id"]), "", "Status: " + p["status"]]
        if p["held"]:
            out.append("Held until the Drought Contingency Plan is read: " + ", ".join(p["held"]))
        if p["note"]:
            out.append("Note: " + p["note"])
        for c in p["checks"]:
            out.append("- [%s] %s: %s" % ("x" if c["ok"] else " ", c["check"], c["detail"]))
        out.append("")
    return "\n".join(out).rstrip() + "\n"


def _md_blocks(r):
    out = ["# Text blocks for %s" % r["target"], "",
           "Ready to paste into the page editor. Each block replaces the text shown above it.", ""]
    for p in r["places"]:
        if not (p["proposed"] or p["alternative"] or p["status"].startswith("to verify")):
            continue
        out += ["## %s" % p["label"], "", "On the page:", ""] + ["> " + l for l in p["observed"].split("\n")] + [""]
        if p["proposed"]:
            out += ["Proposed:", ""] + ["> " + l for l in p["proposed"].split("\n")] + [""]
        if p["status"].startswith("to verify"):
            out += ["Kept as is until the Drought Contingency Plan is read.", ""]
        if p["alternative"]:
            out += ["Sourced option for the same slot:", ""] + ["> " + l for l in p["alternative"].split("\n")] + [""]
    return "\n".join(out).rstrip() + "\n"


def _diff(r):
    out = []
    for p in r["places"]:
        new = p["proposed"] or p["alternative"]
        if not new:
            continue
        out += list(difflib.unified_diff(sentences(p["observed"]), sentences(new),
                                         fromfile=p["id"] + " (on the page)", tofile=p["id"] + " (proposed)",
                                         lineterm=""))
        out.append("")
    return "\n".join(out).rstrip() + "\n"


def write(r, out_dir):
    """Write the run. Returns how many blocks were new to the ledger."""
    os.makedirs(out_dir, exist_ok=True)
    files = {"report.json": json.dumps(r, indent=2, sort_keys=True, ensure_ascii=False) + "\n",
             "report.md": _md_report(r), "blocks.md": _md_blocks(r), "diff.txt": _diff(r)}
    for name, body in files.items():
        with open(os.path.join(out_dir, name), "w", encoding="utf-8") as f:
            f.write(body)
    path = os.path.join(out_dir, "ledger.json")
    ledger = []
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            ledger = json.load(f)
    known, new = {e["id"] for e in ledger}, 0
    for p in r["places"]:
        text = p["proposed"] or p["alternative"]
        if not text:
            continue
        bid = sha("%s\n%s\n%s" % (p["id"], p["observed_sha256"], text))[:16]
        if bid not in known:
            ledger.append({"id": bid, "place": p["id"], "status": p["status"]})
            known.add(bid)
            new += 1
    ledger.sort(key=lambda e: (e["place"], e["id"]))
    with open(path, "w", encoding="utf-8") as f:
        f.write(json.dumps(ledger, indent=2, sort_keys=True) + "\n")
    return new
