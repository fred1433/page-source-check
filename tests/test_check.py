"""Offline tests: recorded excerpts and labeled test scenarios only. No network, no model."""
import filecmp
import json
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))

import check  # noqa: E402
import drafts  # noqa: E402
import report  # noqa: E402
from sources import RecordedReader, local_date  # noqa: E402
from facts import levels  # noqa: E402
from visible import blocks, flat  # noqa: E402

DAY = os.path.join(ROOT, "tests", "fixtures", "2026-12-07")
SCEN = os.path.join(ROOT, "tests", "fixtures", "scenarios")
TARGET = "https://www.aquaria.world/for-corpus-christi"
ENTRY = "https://www.corpuschristitx.gov/department-directory/corpus-christi-water"
STAGE1 = "https://stage1.corpuschristitx.gov/"
STAGE2 = "https://stage2.corpuschristitx.gov/"
RELEASE = ("https://www.corpuschristitx.gov/news/posts/"
           "city-manager-peter-zanoni-declares-stage-1-water-restrictions/")
READ_AT = "2026-12-07T14:53:00Z"


def scenario(name):
    return (os.path.join(SCEN, name), READ_AT)


def run(**kw):
    return check.run(RecordedReader(DAY, **kw))


def by_id(r):
    return {p["id"]: p for p in r["places"]}


class RealCase(unittest.TestCase):
    """(a) The page as read on 2026-12-07: every place that carries the facts is covered."""

    @classmethod
    def setUpClass(cls):
        cls.r = run()
        cls.p = by_id(cls.r)

    def test_every_place_found_and_settled(self):
        self.assertEqual({k: v["status"] for k, v in self.p.items()}, {
            "why-now": "updated from source",
            "card-reservoir": "updated from source",
            "card-cut": "to verify: Drought Contingency Plan",
            "card-fine": "to verify: Drought Contingency Plan",
            "faq-restrictions": "updated from source",
        })

    def test_facts_read_from_the_city(self):
        f = {x["id"]: x for x in self.r["facts"]}
        self.assertEqual(f["city.stage"]["value"], 1)
        self.assertEqual(f["city.combined"]["value"], "40.2")
        self.assertEqual(f["city.choke_canyon"]["value"], "20.6")
        self.assertEqual(f["city.measured_on"]["value"], "2026-12-04")
        self.assertEqual(f["city.stage_since"]["value"], "2026-08-27")
        self.assertEqual(f["page.combined"]["value"], "8.5")
        self.assertEqual(f["page.as_of"]["value"], "late April 2026")

    def test_each_finding_listed_once_with_all_its_places(self):
        f = {x["id"]: x["places"] for x in self.r["findings"]}
        self.assertEqual(f, {
            "reservoir.combined:8.5": ["why-now", "card-reservoir", "faq-restrictions"],
            "restrictions.stage:3": ["why-now", "card-reservoir", "faq-restrictions"],
            "restrictions.cut:25": ["why-now", "card-cut", "faq-restrictions"],
            "restrictions.fine:500": ["why-now", "card-fine", "faq-restrictions"],
        })

    def test_april_figure_kept_with_its_date_and_never_called_false(self):
        text = self.p["why-now"]["proposed"]
        sentence = next(s for s in drafts.sentences(text) if "8.5%" in s)
        self.assertIn("late April 2026", sentence)
        for p in self.p.values():
            for t in (p["proposed"] or "", p["alternative"] or ""):
                self.assertNotRegex(t.lower(), r"\b(false|wrong|incorrect|outdated|stale)\b")

    def test_stage_scoped_to_the_city_and_cut_and_fine_not_declared_gone(self):
        for p in self.p.values():
            self.assertNotIn("South Texas", p["proposed"] or "")
        self.assertIsNone(self.p["card-cut"]["proposed"])
        self.assertIsNone(self.p["card-fine"]["proposed"])
        self.assertEqual(self.p["why-now"]["held"], ["mandatory cut", "fine amount"])

    def test_every_offered_text_passed_its_checks(self):
        for p in self.p.values():
            if p["proposed"] or p["alternative"]:
                self.assertTrue(p["checks"] and all(c["ok"] for c in p["checks"]), p["id"])


class Replay(unittest.TestCase):
    """(b) Running again prepares nothing twice, and the replay gives back runs/2026-12-07 exactly."""

    def test_second_run_adds_no_block(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(report.write(run(), tmp), 4)
            self.assertEqual(report.write(run(), tmp), 0)
            with open(os.path.join(tmp, "ledger.json")) as f:
                self.assertEqual(len(json.load(f)), 4)

    def test_replay_gives_back_the_recorded_run(self):
        recorded = os.path.join(ROOT, "runs", "2026-12-07")
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(check.main(["replay", "2026-12-07", "--out", tmp]), 0)
            names = sorted(os.listdir(recorded))
            self.assertEqual(sorted(os.listdir(tmp)), names)
            _, mismatch, errs = filecmp.cmpfiles(recorded, tmp, names, shallow=False)
            self.assertEqual((mismatch, errs), ([], []))


class NotVerified(unittest.TestCase):
    """(c) A source that cannot be read, or that disagrees with itself, gives "not verified", never "moved"."""

    def assert_nothing_claimed_moved(self, r):
        p = by_id(r)
        for pid in ("why-now", "card-reservoir", "faq-restrictions"):
            self.assertEqual(p[pid]["status"], "not verified", pid)
            self.assertIsNone(p[pid]["proposed"])
        self.assertFalse([f for f in r["findings"] if f["result"] == "source moved"])

    def test_city_entry_unreachable(self):
        self.assert_nothing_claimed_moved(run(unreachable=[ENTRY]))

    def test_refusal_stops_reads_on_that_host(self):
        reader = RecordedReader(DAY, refused=[ENTRY])
        r = check.run(reader)
        self.assert_nothing_claimed_moved(r)
        self.assertNotIn(RELEASE, reader.requests)

    def test_stage_page_unreachable(self):
        r = run(unreachable=[STAGE1])
        p = by_id(r)
        self.assertEqual(p["card-reservoir"]["status"], "not verified")
        self.assertIn("stage page could not be read", p["card-reservoir"]["note"])

    def test_stage_page_without_levels(self):
        r = run(overrides={STAGE1: scenario("city-stage-page-without-levels.html")})
        self.assertIn("no reservoir levels", by_id(r)["why-now"]["note"])
        self.assertEqual(by_id(r)["why-now"]["status"], "not verified")

    def test_two_city_pages_disagree(self):
        r = run(overrides={ENTRY: scenario("city-entry-levels-differ.html")})
        self.assertEqual(by_id(r)["card-reservoir"]["status"], "not verified")
        self.assertIn("give different levels", by_id(r)["card-reservoir"]["note"])

    def test_target_unreachable(self):
        r = run(unreachable=[TARGET])
        self.assertEqual({p["status"] for p in r["places"]}, {"not read"})


class PageChanged(unittest.TestCase):
    """(d) If the page changed since the drafts were prepared, the draft is set aside and the place recalculated."""

    def test_rewritten_and_now_in_line(self):
        r = run(overrides={TARGET: scenario("target-why-now-rewritten-in-line.html")})
        p = by_id(r)["why-now"]
        self.assertEqual(p["status"], "page changed since preparation")
        self.assertEqual(p["note"], "recalculated: in line with source")
        self.assertIsNone(p["proposed"])
        self.assertEqual(by_id(r)["card-reservoir"]["status"], "updated from source")

    def test_rewritten_with_the_same_figures(self):
        r = run(overrides={TARGET: scenario("target-why-now-rewritten-still-different.html")})
        p = by_id(r)["why-now"]
        self.assertEqual(p["status"], "page changed since preparation")
        self.assertEqual(p["note"], "recalculated: needs a new draft")
        self.assertIsNone(p["proposed"])


class HiddenText(unittest.TestCase):
    """(e) Text a visitor cannot see is never read as a claim."""

    def test_hidden_elements_ignored(self):
        with open(os.path.join(SCEN, "target-with-hidden-text.html")) as f:
            text = flat(f.read())
        for hidden in ("3.0%", "Stage 4", "2.0%", "Stage 5", "1.0%"):
            self.assertNotIn(hidden, text)
        r = run(overrides={TARGET: scenario("target-with-hidden-text.html")})
        self.assertEqual(by_id(r)["why-now"]["status"], "updated from source")
        self.assertNotIn("reservoir.combined:3.0", [f["id"] for f in r["findings"]])

    def test_hidden_label_on_the_real_city_page_ignored(self):
        with open(os.path.join(DAY, "city-entry.html")) as f:
            html = f.read()
        self.assertIn("Drought Status Meter: Stage 1</span>", html)
        self.assertNotIn("Drought Status Meter", " ".join(b["text"] for b in blocks(html)))


class StagePageFromBanner(unittest.TestCase):
    """(f) TEST SCENARIO with invented values: the stage page address is read from the banner, not written in code."""

    def test_banner_names_another_stage(self):
        reader = RecordedReader(DAY, overrides={ENTRY: scenario("city-entry-banner-stage-2.html"),
                                                STAGE2: scenario("city-stage-2-page.html")})
        r = check.run(reader)
        self.assertIn(STAGE2, reader.requests)
        self.assertNotIn(STAGE1, reader.requests)
        f = {x["id"]: x for x in r["facts"]}
        self.assertEqual(f["city.stage"]["value"], 2)
        self.assertEqual(f["city.combined"]["value"], "31.6")
        finding = next(x for x in r["findings"] if x["id"] == "reservoir.combined:8.5")
        self.assertEqual(finding["source_value"], "31.6%")
        # The release on file declares Stage 1, so the start date of Stage 2 is not known:
        # texts that need it are held, not written with the old date.
        self.assertEqual(by_id(r)["why-now"]["status"], "not verified")
        self.assertIn("city.stage_since", by_id(r)["why-now"]["note"])


class ChicagoDates(unittest.TestCase):
    """(g) Read dates are calendar dates in America/Chicago; measurement dates are the city's own."""

    def test_late_evening_in_chicago_is_still_the_seventh(self):
        self.assertEqual(local_date("2026-12-08T03:30:00Z", "America/Chicago").isoformat(), "2026-12-07")
        self.assertEqual(local_date("2026-12-08T06:30:00Z", "America/Chicago").isoformat(), "2026-12-08")

    def test_city_date_is_month_first(self):
        lv = levels("Reservoir storage levels as of 12/04/26: Choke Canyon: 20.6% Lake Corpus Christi: 90.9% "
                    "Combined Capacity Lake Corpus Christi and Choke Canyon: 40.2%")
        self.assertEqual(lv["as_of"].isoformat(), "2026-12-04")
        self.assertEqual((lv["combined"], lv["choke_canyon"], lv["lake_corpus_christi"]), ("40.2", "20.6", "90.9"))

    def test_run_date_is_the_chicago_read_date(self):
        reader = RecordedReader(DAY, overrides={TARGET: (os.path.join(DAY, "target-for-corpus-christi.html"),
                                                         "2026-12-08T03:30:00Z")})
        self.assertEqual(check.run(reader)["run_date"], "2026-12-07")


class DraftGuard(unittest.TestCase):
    """Plausible but false drafts are refused before they can be offered."""

    def refused(self, template):
        with self.assertRaises(drafts.DraftRefused):
            drafts.check_template(template)

    def test_number_written_by_the_template(self):
        self.refused("On {city.measured_on} they held a combined 40.2%.")
        self.refused("They held {city.combined}, up from 8.5 in spring.")

    def test_unknown_slot(self):
        self.refused("They held {city.average}.")

    def test_label_or_stage_or_date_written_by_the_template(self):
        self.refused("Lake Corpus Christi held {city.choke_canyon} combined.")
        self.refused("Stage {city.stage} rules.")
        self.refused("Rules in effect since August.")
        self.refused("Watering is allowed once a week.")

    def test_bare_figure_only_opens_a_card_heading(self):
        self.refused("Lake Corpus Christi held {city.combined_figure}.")
        drafts.check_template("{city.combined_figure} Reservoir\n{city.combined_caption}.")

    def facts(self):
        r = run()
        return {f["id"]: f for f in r["facts"]}

    def test_april_figure_without_its_date_fails_the_check(self):
        F = self.facts()
        t = "Lake Corpus Christi and Choke Canyon stood at {page.combined}. On {city.measured_on} they held {city.combined}."
        text, _ = drafts.render(t, F)
        checks, _ = drafts.run_checks(t, text, F, [])
        self.assertFalse(next(c for c in checks if c["check"] == "each figure carries its own date")["ok"])

    def test_city_figure_without_the_measurement_date_fails_the_check(self):
        F = self.facts()
        t = "Today they hold {city.combined}, with {city.choke}."
        text, _ = drafts.render(t, F)
        checks, _ = drafts.run_checks(t, text, F, [])
        self.assertFalse(next(c for c in checks if c["check"] == "each figure carries its own date")["ok"])

    def test_earlier_wording_left_in_fails_the_check(self):
        F = self.facts()
        t = "Lake Corpus Christi and Choke Canyon sit at {city.combined} on {city.measured_on}."
        text, _ = drafts.render(t, F)
        checks, _ = drafts.run_checks(t, text, F, ["sit at a combined"])
        self.assertFalse(next(c for c in checks if c["check"] == "earlier wording retired")["ok"])

    def test_free_note_with_a_number_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "d.json")
            with open(path, "w") as f:
                json.dump({"places": {"x": {"text": "{city.combined}", "note": "Choke Canyon is at 20.6%"}}}, f)
            with self.assertRaises(drafts.DraftRefused):
                drafts.load(path)


class CommandLine(unittest.TestCase):
    def test_missing_argument_prints_usage(self):
        for argv in ([], ["replay"]):
            with self.assertRaises(SystemExit) as e:
                check.main(argv)
            self.assertEqual(e.exception.code, 2)

    def test_unknown_date(self):
        self.assertEqual(check.main(["replay", "2026-12-99"]), 2)


if __name__ == "__main__":
    unittest.main()
