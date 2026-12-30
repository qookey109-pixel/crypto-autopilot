"""Verify navigation, teaching examples and existing research evidence without new trials."""

from __future__ import annotations

import copy
import json
import math
import unittest

from scripts.build_knowledge_base import study_paths, unique_fields
from tests.test_knowledge_research_v0_1 import GUIDE, ROOT, STUDY

PATHS = json.loads((STUDY / "paths.json").read_text("utf-8"), object_pairs_hook=unique_fields)
TOPICS = {t["id"]: t for g in GUIDE["groups"] for t in g["topics"]}
RECEIPTS = ROOT / "research" / "receipts"


class KnowledgeStudyPathTests(unittest.TestCase):
    def test_topics_have_one_home_and_stable_round_trip_links(self) -> None:
        index, notes = study_paths(PATHS, GUIDE)
        self.assertEqual(index, (STUDY / "paths.md").read_text("utf-8"))
        self.assertEqual(len(PATHS["sections"]), 10)
        self.assertEqual(len(notes), 60)
        self.assertGreaterEqual(len(TOPICS), 113)
        self.assertEqual(len(set(t["example"] for t in (TOPICS[k] for k in notes))), 60)
        self.assertEqual(len(set(v[2] for v in notes.values())), 60)
        self.assertIn("research/paths.md", (STUDY.parent / "README.md").read_text("utf-8"))
        self.assertEqual(index.count('id="topics"'), 1)
        for section in PATHS["sections"]:
            self.assertEqual(len(section["items"]), 6)
            self.assertEqual(index.count(f'id="path-{section["id"]}"'), 1)
        linked = set()
        for group in GUIDE["groups"]:
            body = (STUDY / (group["id"] + ".md")).read_text("utf-8")
            for t in group["topics"]:
                key = t["id"]
                if key not in notes:
                    continue
                slug, label, limitation = notes[key]
                target = f'({group["id"]}.md#note-{key})'
                self.assertEqual(index.count(target), 1)
                self.assertEqual(body.count(f'id="note-{key}"'), 1)
                part = body.split(f'id="note-{key}"', 1)[1].split('<a id="note-', 1)[0]
                for value in [t["question"], t["method"], t["example"], t["check"], label,
                              limitation, f"(paths.md#path-{slug})"]:
                    self.assertIn(value, part)
                self.assertGreaterEqual(len(t["refs"]), 2)
                self.assertTrue(any(r in GUIDE["sources"] for r in t["refs"]))
                self.assertEqual(slug == "casebook", t["example"].startswith("專案紀錄｜"))
                self.assertEqual(slug == "casebook", label == PATHS["evidence"]["record"])
                linked.add(key)
        self.assertEqual(linked, set(notes))

    def test_broken_cross_references_and_executable_fields_are_rejected(self) -> None:
        with self.assertRaises(ValueError):
            json.loads('{"x":1,"x":2}', object_pairs_hook=unique_fields)
        for patch in ({"topic": "missing_reference"}, {"evidence": "approved"},
                      {"invalid_if": " "}, {"rule": {"entry": "unauthorized"}}):
            bad = copy.deepcopy(PATHS)
            bad["sections"][0]["items"][0].update(patch)
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                study_paths(bad, GUIDE)
        for kind in ("section", "topic", "status"):
            bad = copy.deepcopy(PATHS)
            if kind == "section":
                bad["sections"].append(bad["sections"][0])
            elif kind == "topic":
                bad["sections"][1]["items"].append(bad["sections"][0]["items"][0])
            else:
                bad["status"] = "not_research"
            with self.subTest(kind=kind), self.assertRaises(ValueError):
                study_paths(bad, GUIDE)

    def test_independent_calculations_match_the_examples(self) -> None:
        def check(key: str, *values: str) -> None:
            for value in values:
                self.assertIn(value, TOPICS[key]["example"], key)

        check("inventory_proxy", f"{(103-96)/(104-96):.1%}", f"{1/8:.1%}")
        check("markup_participation", f"{106/101-1:.2%}")
        check("ob_gap_overlap", f"{(103-101)/(105-98):.1%}")
        check("footprint_diagonal", str(90/20), str(90/60))
        check("sector_overlap", str(round(.12 * .1 * 100, 2)))
        check("rank_ic", str(1 - 6 * 2 / (3 * (3**2 - 1))))
        check("topk_precision", f"{2/3:.1%}", f"{3/10:.0%}")
        check("forecast_missingness", str((80 + 20 * 5) / 100))
        check("breadth_universe", f"{45/90:.0%}", f"{45/80:.2%}")
        check("high_low_denominators", f"{9/10:.0%}", f"{8/200:.0%}")
        check("implied_realized_vol", f"{.03*math.sqrt(365):.2%}")
        check("volatility_move", f"{.6/math.sqrt(365):.2%}", f"{.6*math.sqrt(7/365):.2%}")
        check("option_curve", f"{math.sqrt((.6**2*28-.8**2*7)/21):.2%}")
        check("option_gamma_local", f"{.4+.03*2:.2f}", f"{.4*2+.5*.03*4:.2f}")
        check("fomc_windows", f"{1-99/103:.2%}")
        check("release_clock", f"{8+4+8}:30", f"{8+5+8}:30")

    def test_preserved_forecast_and_timing_receipts(self) -> None:
        def receipt(source: str, filename: str) -> dict:
            self.assertIn(source, TOPICS["state_placebo" if source == "shifted"
                                        else "historical_forecast_gate"]["refs"])
            self.assertTrue(GUIDE["sources"][source]["path"].endswith("/research/receipts/" + filename))
            return json.loads((RECEIPTS / filename).read_text("utf-8"))

        summary = receipt("forecast_done", "2026-12-22-forecast-history-trial-v0-1-completion.json")
        table = receipt("forecast_table", "2026-12-22-forecast-history-trial-v0-1-report.json")
        self.assertEqual((summary["tests_passed"], summary["tests_total"]), (0, 9))
        self.assertEqual(len(table["tests"]), 9)
        self.assertFalse(any(t["passed"] for t in table["tests"]))
        self.assertEqual(summary["decision"]["ensemble"], "NOT_USED")
        _, notes = study_paths(PATHS, GUIDE)
        self.assertIn("0/9", notes["historical_forecast_gate"][2])
        for result in table["tests"]:
            if result["model"] == "kronos-mini":
                self.assertIn(f"{result['failed_share']:.2%}", TOPICS["historical_forecast_gate"]["example"])
            elif result["kind"] == "POINT":
                self.assertLess(result["improvement"], 0)
                self.assertEqual(result["failed_share"], 0)
        outcome = receipt("shifted", "2026-12-22-market-state-selection-v0-1-completion.json")["result"]
        self.assertEqual(outcome["outcome"], "REJECT")
        self.assertFalse(outcome["validation_opened"])
        self.assertTrue(outcome["gates"]["beats_cash"])
        self.assertFalse(outcome["gates"]["beats_shifted_labels"])
        self.assertFalse(outcome["gates"]["beats_best_single_candidate"])
        example = TOPICS["state_placebo"]["example"]
        for period in outcome["test_years"]:
            self.assertIn(f"{period['return_pct']:.2f}%", example)
        for key in ("shift_percentile", "required_shift_percentile"):
            self.assertIn(str(outcome[key]), example)

    def test_each_remaining_case_matches_its_own_report_section(self) -> None:
        for key, source, numbers in [
            ("rotation_control", "winners", ["87.2%", "94.2%", "31.9%", "0.154", "0.025"]),
            ("model_paired_controls", "forty_eight", ["48 個", "19 個", "23.2%", "353.0%"]),
            ("retracement_placebo", "retracement", ["18 個", "兩年", "普通回撤比例"]),
            ("carry_hard_gate", "carry_set", ["28.4%", "2.0%", "25.0%", "0.2%"]),
        ]:
            path, heading = GUIDE["sources"][source]["path"].split("#")
            self.assertIn(source, TOPICS[key]["refs"])
            report = (ROOT / path).read_text("utf-8")
            section = report.split("## " + heading + "\n", 1)[1].split("\n## ", 1)[0]
            self.assertIn("不合格", section)
            for value in numbers:
                with self.subTest(key=key, value=value):
                    self.assertIn(value, section)
                    self.assertIn(value, TOPICS[key]["example"])
