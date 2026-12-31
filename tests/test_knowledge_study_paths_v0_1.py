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


ORIGINAL_SECTIONS = (
    "participants", "structure", "flow", "rotation", "forecast",
    "casebook", "wyckoff", "breadth", "options", "macro",
)
EXTRA_SECTIONS = {
    "behavior": 20, "attribution": 20, "falsification": 20, "onchain": 25,
    "derivatives": 25, "microstructure": 20, "fundamentals": 25,
    "events": 20, "professionals": 20, "model_bias": 20,
}


class KnowledgeStudyPathTests(unittest.TestCase):
    def test_topics_have_one_home_and_stable_round_trip_links(self) -> None:
        index, notes = study_paths(PATHS, GUIDE)
        self.assertEqual(index, (STUDY / "paths.md").read_text("utf-8"))
        counts = {s["id"]: len(s["items"]) for s in PATHS["sections"]}
        self.assertEqual(counts, {**dict.fromkeys(ORIGINAL_SECTIONS, 6), **EXTRA_SECTIONS})
        self.assertEqual(sum(counts[k] for k in ORIGINAL_SECTIONS), 60)
        self.assertEqual(sum(EXTRA_SECTIONS.values()), 215)
        self.assertEqual(len(notes), 275)
        self.assertEqual(len(TOPICS), 328)
        self.assertEqual(len(set(TOPICS) - set(notes)), 53)
        self.assertEqual(len({t["example"] for t in TOPICS.values()}), len(TOPICS))
        self.assertEqual(len({v[2] for v in notes.values()}), len(notes))
        self.assertEqual(index.count('id="basics"'), 1)
        self.assertIn(f"{len(TOPICS)} 筆條目", (STUDY.parent / "README.md").read_text("utf-8"))
        self.assertIn("research/paths.md", (STUDY.parent / "README.md").read_text("utf-8"))
        self.assertEqual(index.count('id="topics"'), 1)
        for section in PATHS["sections"]:
            self.assertEqual(index.count(f'id="path-{section["id"]}"'), 1)
        linked = set()
        for group in GUIDE["groups"]:
            body = (STUDY / (group["id"] + ".md")).read_text("utf-8")
            for t in group["topics"]:
                key = t["id"]
                target = f'({group["id"]}.md#note-{key})'
                self.assertEqual(index.count(target), 1)
                self.assertEqual(body.count(f'id="note-{key}"'), 1)
                part = body.split(f'id="note-{key}"', 1)[1].split('<a id="note-', 1)[0]
                if key not in notes:
                    self.assertIn(target, index.split('id="basics"', 1)[1])
                    self.assertIn("(paths.md#basics)", part)
                    for field in ("question", "method", "example", "check"):
                        self.assertIn(t[field], part)
                    continue
                slug, label, limitation = notes[key]
                for value in [t["question"], t["method"], t["example"], t["check"], label,
                              limitation, f"(paths.md#path-{slug})"]:
                    self.assertIn(value, part)
                self.assertGreaterEqual(len(t["refs"]), 2)
                self.assertTrue(any(r in GUIDE["sources"] for r in t["refs"]))
                self.assertEqual(slug == "casebook", t["example"].startswith("專案紀錄｜"))
                self.assertEqual(slug == "casebook", label == PATHS["evidence"]["record"])
                linked.add(key)
        self.assertEqual(linked, set(notes))

    def test_public_history_is_separate_from_examples_and_project_receipts(self) -> None:
        self.assertEqual(PATHS["evidence"]["public_case"], "公開案例")
        primary_sources = set()
        for section in PATHS["sections"]:
            if section["id"] not in EXTRA_SECTIONS:
                continue
            for item in section["items"]:
                key = item["topic"]
                with self.subTest(key=key):
                    topic = TOPICS[key]
                    self.assertRegex(topic["example"], r"[0-9]")
                    prefix = "跨市場自述｜" if key == "rule_exception" else "教學算例｜"
                    self.assertTrue(topic["example"].startswith(prefix))
                    self.assertNotEqual(item["evidence"], "record")
                    case = section["id"] == "events"
                    self.assertEqual(item["evidence"] == "public_case", case)
                    if case:
                        source = GUIDE["sources"][topic["refs"][0]]["path"]
                        self.assertTrue(source.startswith("https://"))
                        primary_sources.add(source)
        self.assertEqual(len(primary_sources), 20)

    def test_evidence_labels_reject_relabeling_and_support_the_original_vocabulary(self) -> None:
        original = copy.deepcopy(PATHS)
        original["sections"] = [s for s in original["sections"] if s["id"] in ORIGINAL_SECTIONS]
        del original["evidence"]["public_case"]
        _, notes = study_paths(original, GUIDE)
        self.assertEqual(len(notes), 60)
        for kind in ("definition", "record", "public_case", "approved"):
            bad = copy.deepcopy(PATHS)
            bad["evidence"][kind] = "approved"
            with self.subTest(kind=kind), self.assertRaises(ValueError):
                study_paths(bad, GUIDE)
        bad = copy.deepcopy(PATHS)
        del bad["evidence"]["public_case"]
        with self.assertRaises(ValueError):
            study_paths(bad, GUIDE)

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

    def test_recompute_examples_across_all_new_sections(self) -> None:
        cases = {
            "realize_bias": [f"{4/(4+6):.0%}", f"{1/(1+9):.0%}"],
            "attention_bias": [f"{100*(8/20-4/20):.0f} 個百分點"],
            "compound_active": [f"{110/105-1:.2%}"],
            "dietz_weight": [f"{(152-100-40)/(100+40/2):.0%}"],
            "numeraire": [f"{1.1*.98-1:.1%}"],
            "fee_ceiling": [f"{(60-10)/100_000*10_000:.0f} 個基點"],
            "family_error": [f"{.05/20:.2%}"],
            "label_vintage": [f"{15/40:.1%}"],
            "change_output": [f"{100-90-.001:.3f} BTC"],
            "spent_ratio": [f"{(120+300)/(100+300):.2f}"],
            "gas_actual": [f"{21_000*30/10**9:.5f} ETH"],
            "inverse_pnl": [f"{10_000*(1/50_000-1/62_500):.2f} BTC"],
            "dated_basis": [f"{(101/100-1)*365/30:.2%}"],
            "mixed_fee": [f"{600*.0005+400*.0002:.2f}"],
            "microprice": [f"{(101*3+99)/4:.1f}"],
            "pool_curve": [f"{10_000-100*10_000/110:.2f} B"],
            "staking_dilution": [f"{1.08/1.05-1:.2%}"],
            "loan_health": [f"{(100*.8+50*.6)/100:.1f}"],
            "range_liquidity": [f"{(24-6-2)/24:.1%}"],
            "terra_loop": [f"{.6*.4+.4*.8:.0%}"],
            "flash_print": [f"−{1-60/99:.2%}"],
            "solana_halt": [f"{(60-18)/60:.0%}"],
            "vote_abstain": [f"{3/4:.0%}", f"{3/7:.2%}"],
            "fee_hurdle": [f"{(12-5)*.2:.1f}", f"{12*.2:.1f}"],
            "precision_shift": [f"{15/(15+49):.2%}"],
            "log_surprise": [f"{-math.log(.01):.3f}", f"{-math.log(.2):.3f}"],
            "interval_score": [f"＝{110-90+2*(115-110)/.2:.0f}"],
            "tail_share": [f"{6**2/(4+6**2):.0%}"],
        }
        _, notes = study_paths(PATHS, GUIDE)
        self.assertEqual({notes[key][0] for key in cases}, set(EXTRA_SECTIONS))
        for key, values in cases.items():
            for expected in values:
                with self.subTest(key=key, expected=expected):
                    self.assertIn(expected, TOPICS[key]["example"])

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
