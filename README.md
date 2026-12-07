# page-source-check

A prepared update for a page whose source moved.

This repository compares the dated facts on one public page,
[aquaria.world/for-corpus-christi](https://www.aquaria.world/for-corpus-christi),
with the City of Corpus Christi's own pages, and prepares replacement text for
the five places on the page that carry those facts. It also scans the rest of
the page and flags any figure or stage it finds outside those five places. It never touches the site: the
output is text blocks to paste into the page editor, each with its source and
the date it was read.

## What the run of Dec 7, 2026 found

| Fact | On the page | City of Corpus Christi |
|---|---|---|
| Combined level of Lake Corpus Christi and Choke Canyon | 8.5%, as of late April 2026 | 40.2% on Dec 4, 2026 (Choke Canyon 20.6%, Lake Corpus Christi 90.9%), [stage page](https://stage1.corpuschristitx.gov/) |
| Drought stage | Stage 3 | Stage 1 since Aug 27, 2026, [city banner](https://www.corpuschristitx.gov/department-directory/corpus-christi-water) and [release](https://www.corpuschristitx.gov/news/posts/city-manager-peter-zanoni-declares-stage-1-water-restrictions/) |
| Mandatory cut | 25%, "proposed" | 25% is the curtailment the city approved on Jun 3, 2026 for a Level 1 Water Emergency, applied only once one is declared; the banner shows Stage 1, [release](https://www.corpuschristitx.gov/news/posts/city-council-gives-final-approval-of-level-1-water-emergency-policies/) |
| Fine | $500, for washing a car or running sprinklers | up to $500 per day for breaking the Stage 1 rules; no restriction on vehicle washing in Stage 1, [Stage 1 FAQ](https://stage1.corpuschristitx.gov/stage1faq) |

The 8.5% figure is the page's own figure for late April 2026. The proposed
text keeps it, with its date, next to the city's December reading.

The city's Drought Contingency Plan (2025 Plan, amended June 2026) says the
same: a 25% curtailment during a Level 1 Water Emergency (section 11.3), a
5% demand reduction target in Stage 1 (section 10.2), and a fine of not more
than $500 per violation per day (section 13). The plan is a PDF that this
version does not parse; those sections were read by hand on Dec 7, 2026. The
check itself reads the two HTML pages above, which state the same rules.

Five places carry these facts: the "Why now" paragraph, the three figure
cards and one FAQ answer. Nothing else on the page carried one on Dec 7. Each finding is listed once, with every place it
appears in. Results are in [`runs/2026-12-07/`](runs/2026-12-07/):
`blocks.md` (text ready to paste), `report.md`, `report.json`, `diff.txt`,
`ledger.json`.

## Two commands

```
python3 scripts/check.py replay 2026-12-07   # offline: recorded excerpts, no network, no model
python3 scripts/check.py live                # reads the six pages once each, writes runs/<date>/
python3 -m unittest discover -s tests        # offline tests
```

Python 3.9 or later, standard library only. The replay writes exactly the
files in `runs/2026-12-07/`; the GitHub Action checks that on every push.

## How a run works

1. Read the target page and keep only the text a visitor can see.
2. Read the city's Corpus Christi Water page. Its banner gives the stage in
   effect and links to the stage page; that address is taken from the banner
   on every run, and links are followed only on corpuschristitx.gov.
3. Read the stage page: measurement date and reservoir levels. When the entry
   page shows the same date, both tables must agree.
4. Read the FAQ linked from the stage page: the fine and what is restricted.
   It must be the FAQ of the stage the banner shows.
5. Read the release that set the water emergency curtailment, and the
   release that declared the stage (it must declare the stage the banner
   shows; otherwise its date and rules are not used).
6. Find each claim in each of the five places and group places by claim.
   Then scan every other visible block: a claim found there is reported as
   "needs review: found outside the listed places".
7. Fill in the recorded draft texts. Every figure, date, stage and amount is
   written by the code from a fact it read; four checks run on each text
   before it is offered.

Three dates are kept apart: the date a level was measured (Dec 4, 2026), the
date the stage came into effect (Aug 27, 2026), and the date the pages were read
(Dec 7, 2026, America/Chicago). The stage is always read from the city, never
inferred from a reservoir level.

## Who wrote the texts

The wording was drafted once, on Dec 7, 2026, in a Claude Code session on a
subscription plan, checked against the city's pages before sending, and recorded in
[`drafts/2026-12-07.json`](drafts/2026-12-07.json) as templates. A template
holds words and slot names only; one that writes a number, a dollar sign, a
month, a stage or the word "combined" itself is refused when the file is loaded. A run, live or
replayed, redoes every check; it does not redo the wording. There is no API
key and no API call anywhere in this repository.

[`SKILL.md`](SKILL.md) tells Claude Code how to run the check and write a new
draft when the page or the sources change.

## Statuses

- **updated from source**: the source moved; a checked text is ready.
- **to verify**: the page states a rule no source of this version covers. The
  text is kept as written; nothing is declared gone.
- **needs review**: no figure, stage or rule was recognized in a place, or one
  was found outside the five places. Nothing is called in line by default.
- **not verified**: a source could not be read, had no usable figure, or two
  city pages disagree. Never reported as moved.
- **page changed since preparation**: the page no longer matches the text the
  draft was written for. The draft is set aside and the place recalculated
  ("in line with source" or "needs a new draft").
- **in line with source**: nothing to do.

## What the tests prove

All offline, on the recorded excerpts in `tests/fixtures/2026-12-07/` and on
scenarios in `tests/fixtures/scenarios/`, each labeled as a test scenario.

- The real case: all five places found, each finding listed once with its
  places, nothing found elsewhere on the page.
- A stage added outside the five places is flagged; a place reworded with the
  old figures in new words is never called in line; a place with no figure at
  all goes to review.
- The banner link is followed only on corpuschristitx.gov and its subdomains:
  a look-alike such as stage1.notcorpuschristitx.gov is refused.
- An unreachable FAQ or emergency release holds the fine card or the cut card.
- A second run adds no block to the ledger; the replay gives back `runs/2026-12-07/` byte for byte.
- An unreachable page, a refusal (which stops reads on that host), a stage page
  without levels, or two city pages that disagree give "not verified".
- A page reworded after the drafts were written sets the draft aside and recalculates.
- Hidden text (zero size, zero font size, `hidden`, an invisible class) is never read.
- When the banner names another stage, the stage page is read from the banner
  and every figure is recalculated (scenario with invented values).
- Read dates are Chicago calendar dates; city dates are read month first.
- Plausible false drafts are refused: a figure or a dollar sign typed into a template, a lake
  name glued to another figure, a stage or month typed by hand, a page figure
  without its date, a city figure without the measurement date, earlier wording
  left in, a free note carrying a number.

## Polite reading

One request per URL per run, a user agent naming this repository, a pause
between requests, no retries. A 403 or 429 stops all further reads on that
host. Nothing is crawled: the only links followed are the one in the city
banner and the FAQ link on the stage page it leads to. Page text is read as data only: nothing in it is followed.

## Limits

- Hidden text is detected from the HTML and inline styles. There is no CSS
  engine, so text hidden only by a stylesheet would be read.
- The Drought Contingency Plan (PDF) is not parsed; the check reads the HTML
  pages that state the same rules, and the plan was read by hand once.
- Claims are recognized by patterns (a percentage said to be combined, "Stage
  N", a cut, a fine, car washing). A figure phrased in a way none of them
  knows is not seen; a place where nothing is recognized goes to review.
- The place locators in `places.json` are written for this page; another page
  needs its own.
