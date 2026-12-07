"""page-source-check: compare the dated facts of one public page with their official sources.

    python3 scripts/check.py replay 2026-12-07   # offline, from the recorded excerpts in tests/fixtures/
    python3 scripts/check.py live                # reads the pages in sources.yaml once each

Both write runs/<date>/ (report.json, report.md, blocks.md, diff.txt, ledger.json).
No model is called: the draft texts in drafts/ were written once and recorded;
a run checks them against the facts it reads and fills in every figure itself.
"""
import argparse
import glob
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import drafts as drafts_mod  # noqa: E402
import report  # noqa: E402
from facts import Facts, read_city  # noqa: E402
from places import as_of, claims, locate  # noqa: E402
from sources import LiveReader, RecordedReader, SourceUnavailable, load_config, local_date  # noqa: E402
from visible import blocks  # noqa: E402


def pick_drafts(run_date, folder=None):
    folder = folder or os.path.join(ROOT, "drafts")
    names = sorted(n for n in (os.path.basename(p)[:-5] for p in glob.glob(os.path.join(folder, "*.json")))
                   if n <= run_date)
    return drafts_mod.load(os.path.join(folder, names[-1] + ".json")) if names else None


def run(reader, root=ROOT, drafts_folder=None):
    cfg = load_config(os.path.join(root, "sources.yaml"))
    with open(os.path.join(root, "places.json"), encoding="utf-8") as f:
        place_cfg = json.load(f)["places"]
    tz = cfg["timezone"]
    target_url = cfg["target"]["url"]
    sources = []
    try:
        page = reader.get(target_url)
        read_on = local_date(reader.read_at[target_url], tz).isoformat()
        sources.append({"id": "target", "url": target_url, "status": "read",
                        "read_at": reader.read_at[target_url], "read_on": read_on})
        page_blocks = blocks(page)
    except SourceUnavailable as e:
        sources.append({"id": "target", "url": target_url, "status": "not read", "note": str(e)})
        page_blocks, read_on = None, None
    facts = read_city(reader, cfg["city"], tz, sources) if page_blocks is not None else Facts()

    # The page's own dated figure, kept with the period it names.
    for p in place_cfg:
        text = locate(page_blocks, p) if page_blocks is not None else None
        period = as_of(text) if text else None
        figure = next((v for k, v in claims(text) if k == "reservoir.combined"), None) if text else None
        if period and figure:
            facts.put("page.as_of", period, period, target_url, period, read_on)
            facts.put("page.combined", figure, figure + "%", target_url, period, read_on)
            break
    run_date = read_on or "unknown"
    return report.build(run_date, tz, cfg["target"]["id"], page_blocks, place_cfg, facts, sources,
                        pick_drafts(run_date, drafts_folder))


def main(argv=None):
    ap = argparse.ArgumentParser(prog="check.py", description="Compare a page's dated facts with their sources.")
    sub = ap.add_subparsers(dest="command", required=True, metavar="{replay,live}")
    rp = sub.add_parser("replay", help="offline run on the recorded excerpts of one date")
    rp.add_argument("date", help="a folder name under tests/fixtures/, e.g. 2026-12-07")
    rp.add_argument("--out", help="output folder (default: runs/<date>)")
    lv = sub.add_parser("live", help="read the pages in sources.yaml once each")
    lv.add_argument("--out", help="output folder (default: runs/<date read, America/Chicago>)")
    args = ap.parse_args(argv)

    if args.command == "replay":
        folder = os.path.join(ROOT, "tests", "fixtures", args.date)
        if not os.path.isfile(os.path.join(folder, "index.json")):
            have = sorted(d for d in os.listdir(os.path.join(ROOT, "tests", "fixtures"))
                          if os.path.isfile(os.path.join(ROOT, "tests", "fixtures", d, "index.json")))
            print("No recorded excerpts for %s. Recorded dates: %s" % (args.date, ", ".join(have)), file=sys.stderr)
            return 2
        reader = RecordedReader(folder)
    else:
        reader = LiveReader(cache_dir=os.path.join(ROOT, ".cache"))
    try:
        r = run(reader)
    except drafts_mod.DraftRefused as e:
        print("A recorded draft was refused: %s" % e, file=sys.stderr)
        return 1
    out = args.out or os.path.join(ROOT, "runs", r["run_date"])
    try:
        new = report.write(r, out)
    except OSError as e:
        print("Could not write the run to %s: %s" % (out, e.strerror or e), file=sys.stderr)
        return 1
    except ValueError as e:
        print("The ledger in %s could not be read (%s). Move it aside and run again." % (out, e), file=sys.stderr)
        return 1
    shown = os.path.relpath(out, os.getcwd())
    print("%s run of %s, written to %s" % (args.command, r["run_date"], out if shown.startswith("..") else shown))
    for s in r["sources"]:
        print("  source %-19s %s" % (s["id"], s["status"] if s["status"] == "read" else s["note"]))
    for p in r["places"]:
        print("  %-17s %s" % (p["id"], p["status"]))
    for x in r["outside_places"]:
        print("  %-17s %s" % (x["id"], x["status"]))
    blocks_ready = sum(1 for p in r["places"] if p["proposed"] or p["alternative"])
    print("  %d text blocks ready, %d new to the ledger" % (blocks_ready, new))
    return 0


if __name__ == "__main__":
    sys.exit(main())
