"""Cross-check evidence, case arithmetic and both directions of each curated link."""

from __future__ import annotations

import copy
import json
import unittest

from crypto_autopilot.knowledge.collections import TITLES, collection_pages
from scripts.build_knowledge_base import study_paths, unique_fields
from tests.test_knowledge_research_v0_1 import GUIDE, STUDY
from tests.test_knowledge_study_paths_v0_1 import (
    EXPANSION,
    PATHS,
    PRACTICE,
    TOPICS,
)

DOCUMENTS = {
    k: json.loads((STUDY / f"{k}.json").read_text("utf-8"), object_pairs_hook=unique_fields)
    for k in TITLES
}


class ResearchCollectionTests(unittest.TestCase):
    def test_expansion_preserves_the_prior_508_note_map(self) -> None:
        paths, guide = copy.deepcopy(PATHS), copy.deepcopy(GUIDE)
        _, notes = study_paths(paths, guide)
        added = {k for k, v in notes.items() if v[0] in EXPANSION}
        self.assertEqual(len(added), 80)
        self.assertEqual(sum(notes[k][1] == "待驗證假說" for k in added), 30)
        for key in added:
            topic = TOPICS[key]
            self.assertIn(notes[key][1], {"定義與計算", "待驗證假說"})
            self.assertRegex(topic["example"], r"^計算示例｜.*[0-9]")
            self.assertGreaterEqual(len(set(topic["refs"])), 2)
            self.assertTrue(any(guide["sources"][k]["path"].startswith("https://")
                                for k in topic["refs"] if k in guide["sources"]))
        added |= {k for k, v in notes.items() if v[0] in PRACTICE}
        paths["sections"] = [s for s in paths["sections"]
                             if s["id"] not in EXPANSION | set(PRACTICE)]
        for group in guide["groups"]:
            group["topics"] = [t for t in group["topics"] if t["id"] not in added]
        page, previous = study_paths(paths, guide)
        self.assertIn("共 508 筆研究條目。36 個主題收錄 455 筆", page)
        self.assertEqual(previous, {k: v for k, v in notes.items() if k not in added})

    def test_examples_span_the_sixteen_subjects(self) -> None:
        checks = {
            "mine_energy": f"{3.84 / (20 * 100 / 1000 * 24):.2f} 美元",
            "etf_create": f"股數效果 {(110 - 100) * 22}",
            "heat_shift": f"重合度 {len({3, 4, 5} & {4, 5, 6}) / 4:.0%}",
            "dealer_center": f"中心為 {100 - 4 * .1 * 2 * .5:g}",
            "meme_exit": f"{10000 * 98 / 1098:.2f} 美元",
            "cash_bridge": f"準備金減 {50 - 30 - 8}",
            "por_hidden": f"降至 {110 / 115:.2%}",
            "auction_revision": f"留存 {360 / 900:.0%}",
            "abuse_audit": f"約 {3 * 900 // 90} 筆",
            "dealer_gamma": f"折算 {100 * .02 * 2 * 200:g}",
            "btc_relative": f"−{1 - 1.04 / 1.1:.2%}",
            "cycle_overlap": f"{(365 - 30) / 365:.2%}",
            "wallet_delay": f"只剩 {13 / 12 - 1:.2%}",
            "news_retract": f"{(108 - 102) / (108 - 100):.0%}",
            "defi_fire": f"為 {104 * (1 - .5 * .1) / 100:.3f}",
            "ai_recal": f"變 {((1 - .6)**2 + .6**2) / 2:.2f}",
        }
        _, notes = study_paths(PATHS, GUIDE)
        self.assertEqual({notes[k][0] for k in checks}, EXPANSION)
        for key, expected in checks.items():
            with self.subTest(topic=key):
                self.assertIn(expected, TOPICS[key]["example"])

    def test_public_candles_are_separate_from_the_review_receipts(self) -> None:
        pages, _ = collection_pages(DOCUMENTS, GUIDE)
        expected = {
            "2020-03-12": ("day20", "-37.17%", "+11.93%", "1.40"),
            "2021-05-19": ("day21", "-13.77%", "+10.22%", "2.25"),
            "2022-11-09": ("day22", "-14.35%", "+10.74%", "0.86"),
            "2024-01-09": ("dayjan", "-1.77%", "+1.06%", "0.93"),
            "2024-04-20": ("dayh", "+1.80%", "-0.10%", "0.46"),
            "2024-08-05": ("day24", "-7.10%", "+3.78%", "3.43"),
            "2025-02-21": ("day2502", "-2.16%", "+0.38%", "1.89"),
            "2025-04-07": ("day2504", "+0.93%", "-3.59%", "2.81"),
            "2025-10-10": ("day2510", "-6.98%", "-2.13%", "2.05"),
            "2026-02-05": ("day2602", "-14.02%", "+12.19%", "2.77"),
        }
        events = DOCUMENTS["cases"]["items"]
        self.assertEqual([r["date"] for r in events], list(expected))
        for row in events:
            source, today, after, ratio = expected[row["date"]]
            self.assertEqual(row["refs"][0], source)
            section = pages["cases"].split(f'id="cases-{row["id"]}"')[1].split("<a id=")[0]
            self.assertIn(f"當日 {today}，次日 {after}", section)
            self.assertIn(f"為前日 {ratio} 倍", section)
            for ref in row["refs"]:
                self.assertIn(GUIDE["sources"][ref]["path"], section)
        records = {k for k, t in TOPICS.items() if t["example"].startswith("專案紀錄｜")}
        self.assertEqual({r["id"] for r in DOCUMENTS["reviews"]["items"]}, records)
        self.assertEqual(len(records), 20)
        for key in records:
            self.assertIn(TOPICS[key]["example"], pages["reviews"])

    def test_view_navigation_and_btc_chain(self) -> None:
        pages, reverse = collection_pages(DOCUMENTS, GUIDE)
        catalog = (STUDY.parent / "README.md").read_text("utf-8")
        index = (STUDY / "paths.md").read_text("utf-8")
        groups = {t["id"]: g["id"] for g in GUIDE["groups"] for t in g["topics"]}
        bodies = {k: (STUDY / f"{k}.md").read_text("utf-8") for k in set(groups.values())}
        for kind, page in pages.items():
            self.assertEqual(page, (STUDY / f"{kind}.md").read_text("utf-8"))
            self.assertIn(f"(research/{kind}.md)", catalog)
            self.assertIn(f"({kind}.md)", index)
            for row in DOCUMENTS[kind]["items"]:
                anchor = f"{kind}-{row['id']}"
                self.assertEqual(page.count(f'id="{anchor}"'), 1)
                section = page.split(f'id="{anchor}"')[1].split("<a id=")[0]
                keys = list(row["related"]) if "related" in row else [row["from"], row["to"]]
                if kind == "reviews":
                    keys.append(row["id"])
                for key in keys:
                    self.assertIn(f"({groups[key]}.md#note-{key})", section)
                    part = bodies[groups[key]].split(f'id="note-{key}"')[1].split("<a id=")[0]
                    self.assertIn(f"({kind}.md#{anchor})", part)
                    self.assertTrue(all(link in part for link in reverse[key]))
        relations = DOCUMENTS["relations"]["items"]
        self.assertEqual(len(relations), 30)
        chain = ["btc_relative", "open_contracts", "funding_estimate", "heat_scale", "effective_lev"]
        pairs = [(r["from"], r["to"]) for r in relations[:4]]
        self.assertEqual(pairs, list(zip(chain[:-1], chain[1:], strict=True)))

    def test_inconsistent_evidence_and_action_fields_fail_closed(self) -> None:
        for kind, fields in [
            ("cases", {"refs": ["day20", "absent"]}), ("cases", {"before": " "}),
            ("cases", {"date": "2021-02-29"}), ("cases", {"market": "BTC"}),
            ("reviews", {"reopen": " "}), ("reviews", {"id": "heat_shift"}),
            ("reviews", {"related": []}), ("relations", {"from": "absent"}),
            ("relations", {"alternative": ""}), ("relations", {"to": "btc_relative"}),
        ]:
            doc = copy.deepcopy(DOCUMENTS)
            doc[kind]["items"][0].update(fields)
            with self.subTest(kind=kind, fields=fields), self.assertRaises(ValueError):
                collection_pages(doc, GUIDE)
        for kind in TITLES:
            for shift in ("status", "action", "duplicate"):
                doc = copy.deepcopy(DOCUMENTS)
                if shift == "status":
                    doc[kind]["status"] = "approved"
                elif shift == "action":
                    doc[kind]["items"][0]["rule"] = {"entry": "invalid"}
                else:
                    doc[kind]["items"].append(doc[kind]["items"][0])
                with self.subTest(kind=kind, shift=shift), self.assertRaises(ValueError):
                    collection_pages(doc, GUIDE)
        for field, value in [("low", 999999), ("prior_volume", 0), ("open", float("nan")),
                             ("close", True), ("order", 1)]:
            doc = copy.deepcopy(DOCUMENTS)
            doc["cases"]["items"][0]["candle"][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                collection_pages(doc, GUIDE)
