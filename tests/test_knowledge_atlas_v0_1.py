"""Check study material against the original entries, synthetic bars and published receipts."""

from __future__ import annotations

import json
import re
import unittest
from pathlib import Path
from typing import Any
from xml.etree import ElementTree

from crypto_autopilot.knowledge.bars import Bars
from crypto_autopilot.knowledge.rules import needs_talib, plans, replay, signals
from crypto_autopilot.models import Candle
from tests.knowledge_atlas_examples import drawing, examples, observe
from tests.test_knowledge_base_v0_1 import ENTRIES, HAS_TALIB, HOUR, ROOT

ATLAS = ROOT / "knowledge" / "atlas"


def unique(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result = dict(pairs)
    if len(pairs) != len(result):
        raise ValueError("duplicate key")
    return result


def read(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text("utf-8"), object_pairs_hook=unique)


INDEX = read(ATLAS / "index.json")
MATRIX = read(ATLAS / "strategies.json")
HISTORY = read(ATLAS / "study_results.json")
CASES = {row["id"]: row for row in INDEX["examples"]}


class KnowledgeAtlasTests(unittest.TestCase):
    def test_sources_are_complete_distinct_and_non_executable(self) -> None:
        for document in (INDEX, MATRIX, HISTORY):
            self.assertEqual(document["status"], "RESEARCH_ONLY")
        self.assertEqual(INDEX["source"], "SYNTHETIC_FIXTURES")
        self.assertEqual(INDEX["bar_numbering"], "ONE_BASED")
        for rows, text, kinds in [
            (INDEX["examples"], "distinguish", ("CANDLESTICK", "CHART_PATTERN")),
            (MATRIX["strategies"], "contrast", ("STRATEGY",)),
        ]:
            expected = [k for k, v in ENTRIES.items() if v["kind"] in kinds]
            self.assertEqual([row["id"] for row in rows], expected)
            self.assertEqual(len({row[text].strip() for row in rows}), len(expected))
            for row in rows:
                fields = {"id", "compare", text}
                if text == "distinguish":
                    fields.update(("signal", "side", "reference", "bar", "level", "stop",
                                   "target", "plot"))
                self.assertEqual(set(row), fields)
                self.assertTrue(row[text].strip())
                self.assertNotEqual(row["id"], row["compare"])
                self.assertEqual(ENTRIES[row["id"]]["kind"], ENTRIES[row["compare"]]["kind"])
        self.assertEqual(len(CASES), 102)
        self.assertEqual(len(MATRIX["strategies"]), 47)
        self.assertEqual(sum(r["side"] is None for r in CASES.values()), 6)
        self.assertEqual(sum(r["signal"] == "NEUTRAL" for r in CASES.values()), 9)
        with self.assertRaises(ValueError):
            unique([("id", 1), ("id", 2)])

    def test_figures_end_at_decision_and_values_match_original_rules(self) -> None:
        checked = set()
        for key, signal, rows in examples():
            with self.subTest(key=key):
                self.assertNotIn(key, checked)
                checked.add(key)
                case = CASES[key]
                count = case["bar"]
                self.assertTrue(1 <= count <= len(rows))
                self.assertEqual(case["plot"], drawing(key, rows, count))
                self.assertEqual(case["reference"], round(rows[count - 1].close, 6))
                self.assertEqual(case["signal"], signal)
                self.assertEqual(bool(case["side"]), bool(ENTRIES[key]["rule"]["setups"]))
                if case["side"] is None:
                    self.assertIsNone(case["stop"])
                    self.assertIsNone(case["target"])
                else:
                    sign = {"LONG": 1, "SHORT": -1}[case["side"]]
                    self.assertGreater(sign * (case["target"] - case["reference"]), 0)
                    self.assertGreater(sign * (case["reference"] - case["stop"]), 0)
                if HAS_TALIB or not needs_talib(ENTRIES[key]["rule"]):
                    actual = observe(key, signal, rows)
                    self.assertEqual(actual, {k: case[k] for k in actual})
        self.assertEqual(checked, set(CASES))

    def test_island_exhausted_target_and_next_bar_outcomes(self) -> None:
        key = "chart_pattern.island_reversal"
        entry = ENTRIES[key]
        rows = next(bars for name, _, bars in examples() if name == key)
        exhausted = [*rows[:-1], Candle(32 * HOUR, 99, 99.8, 98.8, 99.5, 100)]
        self.assertTrue(any(s.index == 32 for s in signals(entry, Bars(exhausted))))
        self.assertFalse(any(p.signal_index == 32 for p in plans(entry, Bars(exhausted))))
        self.assertFalse(replay(entry, rows))
        for high, low, reason in [(100, 98, "target"), (98.98, 95, "stop"), (100, 95, "stop")]:
            with self.subTest(high=high, low=low):
                next_bar = Candle(33 * HOUR, 98.9, high, low, 98.9, 100)
                (trade,) = replay(entry, [*rows, next_bar])
                self.assertEqual((trade.entry_index, trade.entry_price, trade.reason),
                                 (33, 98.9, reason))
        for opened in (95, 100):
            after_gap = Candle(33 * HOUR, opened, opened + 1, opened - 1, opened, 100)
            self.assertFalse(replay(entry, [*rows, after_gap]))

    def test_links_and_svg_are_local_and_resolve(self) -> None:
        pages = list(ATLAS.glob("*.md"))
        for page in pages:
            for link in re.findall(r"\]\(([^)]+)\)", page.read_text("utf-8")):
                path, _, anchor = link.partition("#")
                target = (page.parent / path).resolve()
                self.assertTrue(target.is_relative_to(ROOT) and target.is_file(), link)
                if anchor:
                    self.assertIn(f'id="{anchor}"', target.read_text("utf-8"))
        self.assertEqual({p.stem for p in (ATLAS / "figures").glob("*.svg")},
                         {k.split(".")[1] for k in CASES})
        allowed = {"svg", "title", "rect", "g", "text", "path", "circle", "polyline"}
        for key in CASES:
            fig = ATLAS / "figures" / (key.split(".")[1] + ".svg")
            svg = ElementTree.fromstring(fig.read_text("utf-8"))
            self.assertIn(ENTRIES[key]["name"]["zh"], "".join(svg.itertext()))
            for node in svg.iter():
                self.assertIn(node.tag.split("}")[-1], allowed)
                self.assertFalse(any("href" in a or a.startswith("on") for a in node.attrib))

    def test_historical_examples_cannot_become_a_leaderboard(self) -> None:
        self.assertEqual(MATRIX["qualified_results"], [])
        self.assertEqual(MATRIX["ranking"], [])
        fields = MATRIX["required_fields"]
        self.assertEqual(len(fields), len(set(fields)))
        self.assertTrue({"closed_trades", "trial_count", "max_drawdown_pct", "net_expectancy",
                         "source_receipt", "win_rate", "oos_window", "oos_net_return_pct",
                         "mean_net_win", "mean_net_loss_magnitude", "failure_reason"} <= set(fields))
        failed = [r for r in MATRIX["strategies"]
                  if ENTRIES[r["id"]]["evidence"]["crypto_history"] == "REJECTED"]
        self.assertEqual(len(failed), 12)
        page = (ATLAS / "evidence.md").read_text("utf-8")
        plan = read(ROOT / "config/trend_family_historical_evaluation_proposal_v0_1.json")
        self.assertEqual(plan["rules"]["horizon_intervals"]["SWING"], "4h")
        self.assertEqual(len(HISTORY["studies"]), 3)
        for row in HISTORY["studies"]:
            self.assertEqual(row["relationship"], "RELATED_VARIANT")
            self.assertEqual(row["verdict"], "REJECT")
            self.assertEqual(row["interval"], "4h")
            self.assertIn(row["source"], ENTRIES[row["id"]]["evidence"]["references"])
            receipt = read(ROOT / row["source"])
            family = receipt["families"][row["family"]]
            leader = family["diagnostic_leader"]
            self.assertEqual(leader["horizon"], "SWING")
            self.assertEqual(row["development_trades"], sum(leader["fold_trades"]))
            self.assertEqual(bool(row["validation"]), row["validation_opened"])
            returns = "、".join(f"{v:+.2f}%".replace("-", "−") for v in leader["fold_return_pct"])
            summary = (f"| {row['trial_count']} | {row['development_trades']} | {returns} | "
                       f"{leader['worst_fold_drawdown_pct']:.2f}% |")
            self.assertIn(summary, page)
            for symbol, values in family.get("validation", {}).items():
                detail = (f"| {symbol} | {values['trades']} | {values['base_return_pct']:+.2f}% | "
                          f"{values['stress_return_pct']:+.2f}% | {values['daily_drawdown_pct']:.2f}% |")
                self.assertIn(detail.replace("-", "−"), page)
        self.assertEqual(sum(r["validation_opened"] for r in HISTORY["studies"]), 1)
