"""Knowledge-only checks. No market feed, holdout, model fitting or order path."""

from __future__ import annotations

import copy
import json
import re
import unittest

from crypto_autopilot.knowledge.bars import Bars, KnowledgeError, TalibUnavailableError
from crypto_autopilot.knowledge.research import feature_columns, load_research, validate_research
from tests.test_knowledge_base_v0_1 import ENTRIES, HAS_TALIB, ROOT, random_candles

GUIDE, FEATURES = load_research(ROOT, ENTRIES)
STUDY = ROOT / "knowledge" / "research"

# Independent list of enabled output names in the pinned notebook, in model-input order.
EXPECTED = """
ADX ADXR APO AROONOSC AROON_aroondown AROON_aroonup BBANDS_lowerband BBANDS_middleband
BBANDS_upperband BETA CCI DEMA DX EMA HT_DCPERIOD HT_DCPHASE HT_PHASOR_inphase
HT_PHASOR_quadrature HT_TRENDLINE HT_TRENDMODE KAMA LINEARREG LINEARREG_ANGLE
LINEARREG_INTERCEPT LINEARREG_SLOPE MA MACD_macd MACD_macdhist MACD_macdsignal MFI
MIDPOINT MOM RSI STDDEV STOCHF_fastk STOCH_slowd STOCH_slowk T3 TEMA TRIMA ULTOSC WILLR WMA
""".split()


class KnowledgeResearchTests(unittest.TestCase):
    def test_studies_are_separate_from_the_rule_index(self) -> None:
        index = json.loads((STUDY.parent / "index.json").read_text(encoding="utf-8"))
        self.assertEqual([e["id"] for e in index["entries"]], list(ENTRIES))
        self.assertEqual(len(GUIDE["groups"]), 6)
        self.assertEqual(GUIDE["status"], "RESEARCH_ONLY")
        self.assertEqual(FEATURES["status"], "RESEARCH_ONLY")
        for group in GUIDE["groups"]:
            self.assertTrue(group["topics"])
            self.assertNotIn("rule", group)

    def test_links_and_failure_index_follow_the_sources(self) -> None:
        catalog = STUDY.parent / "README.md"
        for page in [catalog, *STUDY.glob("*.md")]:
            body = page.read_text(encoding="utf-8")
            for href in re.findall(r"\]\(([^)]+)\)", body):
                if href.startswith("https://"):
                    continue
                if href.startswith("#"):
                    self.assertIn(f'id="{href[1:]}"', body)
                else:
                    self.assertTrue((page.parent / href.split("#")[0]).is_file(), href)
        failure = (STUDY / "failures.md").read_text(encoding="utf-8")
        linked = re.findall(r"^- \[.*?\]\(\.\./entries/(.*?)\.md\)$", failure, re.M)
        rejected = [k.replace(".", "/") for k, v in ENTRIES.items()
                    if v["evidence"]["crypto_history"] == "REJECTED"]
        self.assertEqual(linked, rejected)

    def test_duplicate_or_executable_notes_and_invalid_links_fail(self) -> None:
        original = GUIDE["groups"][0]["topics"][0]
        for patch in (
            {"id": original["id"]}, {"question": original["question"] + " ？"},
            {"method": original["method"]}, {"question": "指數移動平均"},
            {"refs": ["indicator.absent"]}, {"refs": ["risk", "risk"]}, {"refs": []},
            {"rule": {}}, {"check": ""},
        ):
            guide = copy.deepcopy(GUIDE)
            guide["groups"][1]["topics"][0].update(patch)
            with self.subTest(fields=list(patch)), self.assertRaises(KnowledgeError):
                validate_research(ROOT, ENTRIES, guide, FEATURES)
        for path in ("docs/missing.md", "docs/STRATEGY_INDEX_V0_1.md#不存在", "../outside"):
            guide = copy.deepcopy(GUIDE)
            guide["sources"]["catalog"]["path"] = path
            with self.subTest(source=path), self.assertRaises(KnowledgeError):
                validate_research(ROOT, ENTRIES, guide, FEATURES)

    def test_no_extra_indicator_entries_or_silent_aliases(self) -> None:
        names = sorted(k for r in FEATURES["recipes"] for k in r["columns"])
        self.assertEqual(names, EXPECTED)
        self.assertEqual(len(names), 43)
        self.assertEqual(len(FEATURES["recipes"]), 36)
        by_fn = {r["fn"]: r for r in FEATURES["recipes"]}
        self.assertEqual(by_fn["BETA"]["inputs"], ["high", "low"])
        self.assertEqual(by_fn["MIDPOINT"]["inputs"], ["close"])
        self.assertEqual(by_fn["STOCHF"]["columns"], ["STOCHF_fastk"])
        self.assertEqual(by_fn["MA"]["params"], {"matype": 0, "timeperiod": 30})
        known = {e["talib"] for e in ENTRIES.values() if e["kind"] == "INDICATOR"}
        self.assertTrue(all("note" in by_fn[name] for name in set(by_fn) - known))

    def test_feature_map_rejects_bad_rows(self) -> None:
        for patch in (
            {"fn": "ADXR"}, {"columns": ["ADX", "ADX"]}, {"columns": []},
            {"scale": "future"}, {"inputs": ["future"]}, {"params": {"timeperiod": "bad"}},
        ):
            features = copy.deepcopy(FEATURES)
            features["recipes"][0].update(patch)
            with self.subTest(patch=patch), self.assertRaises(KnowledgeError):
                validate_research(ROOT, ENTRIES, GUIDE, features)
        features = copy.deepcopy(FEATURES)
        features["recipes"].pop()
        with self.assertRaises(KnowledgeError):
            validate_research(ROOT, ENTRIES, GUIDE, features)

    @unittest.skipIf(HAS_TALIB, "TA-Lib is installed")
    def test_missing_library_does_not_synthesize_inputs(self) -> None:
        with self.assertRaises(TalibUnavailableError):
            feature_columns(Bars(random_candles(10, 5)), FEATURES)

    @unittest.skipUnless(HAS_TALIB, "checked by the dedicated knowledge workflow")
    def test_all_features_use_only_completed_history(self) -> None:
        candles = random_candles(71, 480)
        bars = Bars(candles)
        whole = feature_columns(bars, FEATURES)
        self.assertEqual(list(whole), EXPECTED)
        for n in (20, 220, 411):
            prefix = feature_columns(Bars(candles[:n]), FEATURES)
            for name in EXPECTED:
                with self.subTest(name=name, n=n):
                    self.assertEqual(whole[name][:n], prefix[name])
                    self.assertIsNotNone(whole[name][-1])
        self.assertIsNone(whole["EMA"][28])
        self.assertIsNotNone(whole["EMA"][29])
        close = bars.close[-1]
        mid = (bars.high[-1] + bars.low[-1]) / 2
        self.assertAlmostEqual(whole["MA"][-1], (sum(bars.close[-30:]) / 30 - mid) / close)
        self.assertAlmostEqual(whole["BBANDS_middleband"][-1], (sum(bars.close[-5:]) / 5 - mid) / close)
        recent = bars.close[-14:]
        midpoint = (max(recent) + min(recent)) / 2
        self.assertAlmostEqual(whole["MIDPOINT"][-1], (midpoint - mid) / close)
        self.assertAlmostEqual(whole["MOM"][-1], (close - bars.close[-11]) / close)
        self.assertAlmostEqual(whole["RSI"][-1], bars.series("rsi", period=14)[-1])
        self.assertAlmostEqual(whole["MACD_macdhist"][-1],
                               whole["MACD_macd"][-1] - whole["MACD_macdsignal"][-1])
        self.assertAlmostEqual(whole["LINEARREG"][-1],
                               whole["LINEARREG_INTERCEPT"][-1] + 13 * whole["LINEARREG_SLOPE"][-1])
