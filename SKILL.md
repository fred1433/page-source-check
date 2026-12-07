---
name: page-source-check
description: Compare the dated facts of a public page with the official pages they come from, and prepare sourced replacement text for every place a fact appears. Use when a page cites reservoir levels, drought stages or other figures a city publishes and may have moved since.
---

# Checking a page against its sources

1. Run `python3 scripts/check.py live`. It reads each page in `sources.yaml`
   once and writes `runs/<date>/`. If a source answers 403 or 429, stop and
   say so; do not retry or read around it.
2. Read `runs/<date>/report.md`. Each place has one status. Anything listed
   under "Outside the listed places" needs a person: add a place to
   `places.json` or say why it is left as is.
3. For a place marked "needs a new draft" or "page changed since
   preparation", write a new `drafts/<date>.json`:
   - copy the place's `observed_sha256` from `report.json`;
   - write the text with words and slots only. Slots are listed in
     `scripts/drafts.py` (`SLOTS`). Never type a figure, a month, a stage or
     the word "combined": the code writes those from facts it read;
   - list the earlier wording in `retired`;
   - a `note` is free text and carries no numbers or names of people.
4. Run `python3 scripts/check.py live` again. Offer only places whose checks
   all pass, as the blocks in `blocks.md`. Do not edit the site.
5. Keep the tone of a prepared update. A figure that was right for its own
   date stays, with that date. "Not verified" is never turned into "moved",
   and a rule no source covers stays "to verify".
6. Record the run: `python3 scripts/check.py replay <date>` must give back
   the same files once the day's excerpts are saved in `tests/fixtures/<date>/`.
