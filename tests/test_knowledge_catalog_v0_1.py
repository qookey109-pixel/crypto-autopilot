"""The catalog covers every entry and note once, and never offers a rejected rule as usable."""

from __future__ import annotations

import copy
import json
import unittest

from crypto_autopilot.knowledge.catalog import ANALYSTS, expand
from crypto_autopilot.knowledge.entries import load_entries
from scripts.build_knowledge_base import ROOT, unique_fields
from tests.test_knowledge_collections_v0_1 import DOCUMENTS
from tests.test_knowledge_study_paths_v0_1 import PATHS, TOPICS

TAGS = json.loads((ROOT / "knowledge" / "tags.json").read_text("utf-8"),
                  object_pairs_hook=unique_fields)
ENTRIES = load_entries(ROOT)


def build(tags: dict) -> dict:
    return expand(tags, ENTRIES, PATHS, DOCUMENTS)


class CatalogTests(unittest.TestCase):
    def test_every_entry_and_note_is_listed_with_its_own_result(self) -> None:
        items = build(TAGS)["items"]
        self.assertEqual(set(items), set(ENTRIES) | {f"note.{k}" for k in TOPICS})
        for key, entry in ENTRIES.items():
            rejected = entry["evidence"]["crypto_history"] == "REJECTED"
            self.assertEqual(items[key]["status"] == "REJECTED", rejected, key)
        self.assertEqual(items["strategy.range_bounce"]["use"], ["ENTRY", "EXIT"])
        self.assertEqual(items["indicator.adx"],
                         {"use": ["REGIME"], "role": "TOOL", "status": "REFERENCE",
                          "subject": "indicator", "analysts": []})
        self.assertIn("reviews.grid_lock", items["note.grid_lock"]["linked"])

    def test_a_rejected_rule_is_a_counterexample_and_its_variant_stays_usable(self) -> None:
        catalog = build(TAGS)
        self.assertEqual(catalog["variants"]["range_bounce.volume_sweep"]["analysts"], ["aoa"])
        self.assertIn("strategy.range_bounce", catalog["analysts"]["aoa"]["counterexamples"])
        self.assertEqual(catalog["items"]["strategy.range_bounce"]["analysts"], [])
        self.assertEqual(set(catalog["analysts"]), set(ANALYSTS))

    def test_bad_tags_are_refused(self) -> None:
        def change(edit) -> dict:
            tags = copy.deepcopy(TAGS)
            edit(tags)
            return tags

        cases = {
            "rejected rule in use": lambda t: t["analysts"]["aoa"]["uses"].update(
                {"strategy.range_bounce": ["ENTRY"]}),
            "duplicate note in use": lambda t: t["analysts"]["gcr"]["uses"].update(
                {"note.btc_relative": ["REGIME"]}),
            "untested rule as counterexample": lambda t: t["analysts"]["gcr"][
                "counterexamples"].append("strategy.supertrend"),
            "used by two but not shared": lambda t: t["analysts"]["gcr"]["uses"].update(
                {"note.stop_cluster": ["ENTRY"]}),
            "unknown id": lambda t: t["exceptions"].update({"note.nothing": ["DATA"]}),
            "unknown use": lambda t: t["exceptions"].update({"note.drift": ["PROFIT"]}),
            "subject without a use": lambda t: t["subjects"].pop("mining"),
            "basic note without a use": lambda t: t["exceptions"].pop("note.drift"),
            "variant claims a result": lambda t: t["variants"]["range_bounce.volume_sweep"].update(
                status="PASSED"),
            "missing analyst": lambda t: t["analysts"].pop("sam"),
        }
        for name, edit in cases.items():
            with self.subTest(name), self.assertRaises(ValueError):
                build(change(edit))


if __name__ == "__main__":
    unittest.main()
