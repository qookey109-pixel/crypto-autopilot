"""Verify navigation, teaching examples and existing research evidence without new trials."""

from __future__ import annotations

import copy
import json
import math
import statistics
import unicodedata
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

AUDITS = {
    "account_audit", "sample_audit", "ownership_audit",
    "settlement_audit", "stress_audit", "ensemble_audit",
}
ADVANCED = {
    "regime_filter": 12,
    "integrity": 15,
    "price_lead": 12,
    "uncertainty": 15,
    "jump_tail": 12,
    "pair_stats": 12,
    "perp_rules": 10,
    "defi_data": 12,
    "venue_change": 10,
    "stat_power": 10,
}
EXPANSION = {
    "mining", "fund_flows", "heatmap", "dealer_quotes",
    "meme_launch", "world_liquidity", "venue_solvency", "listing",
    "abuse_review", "options_surface", "cross_asset", "cycle_history",
    "wallet_follow", "news_timeline", "defi_network", "ai_reliability",
}
PRACTICE = {
    "regulation": 6, "uptrend": 7, "grid_rules": 6, "launch_unlock": 6,
    "liquidity_call": 4, "stablecoin_use": 4, "event_calendar": 3, "miner_cost": 4,
    "coin_classes": 3, "scam_check": 3, "free_data": 4, "trade_habits": 18, "ratio_plays": 10,
    "rejected_ideas": 10,
}
BASE_RECORDS = {"cluster_loss", "grid_lock", "cost_reversal", "regime_decay"}


class KnowledgeStudyPathTests(unittest.TestCase):
    def test_topics_have_one_home_and_stable_round_trip_links(self) -> None:
        index, notes = study_paths(PATHS, GUIDE)
        self.assertEqual(index, (STUDY / "paths.md").read_text("utf-8"))
        counts = {s["id"]: len(s["items"]) for s in PATHS["sections"]}
        self.assertEqual(counts, {
            **dict.fromkeys(ORIGINAL_SECTIONS, 6), **EXTRA_SECTIONS,
            **dict.fromkeys(AUDITS, 10), **ADVANCED,
            **dict.fromkeys(EXPANSION, 5), **PRACTICE, "basics": 53,
        })
        self.assertEqual(sum(counts[k] for k in ORIGINAL_SECTIONS), 60)
        self.assertEqual(sum(EXTRA_SECTIONS.values()), 215)
        self.assertEqual(sum(counts[k] for k in AUDITS), 60)
        self.assertEqual(sum(counts[k] for k in ADVANCED), 120)
        self.assertEqual(sum(counts[k] for k in EXPANSION), 80)
        self.assertEqual(len(TOPICS), 676)
        self.assertEqual(set(TOPICS), set(notes))
        self.assertIn("66 個主題收錄 623 筆，另有 53 筆基本條目", index)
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
                slug, label, limitation = notes[key]
                if slug == "basics":
                    self.assertIn(target, index.split('id="basics"', 1)[1])
                    self.assertIn("### " + group["title"], index.split('id="basics"', 1)[1])
                for value in [t["question"], t["method"], t["example"], t["check"], label,
                              limitation, f"(paths.md#path-{slug})"]:
                    self.assertIn(value, part)
                if slug == "basics":
                    self.assertTrue(t["refs"])
                else:
                    self.assertGreaterEqual(len(t["refs"]), 2)
                    self.assertTrue(any(r in GUIDE["sources"] for r in t["refs"]))
                record = slug in ("casebook", "rejected_ideas") or key in BASE_RECORDS
                self.assertEqual(record, t["example"].startswith("專案紀錄｜"))
                self.assertEqual(record, label == PATHS["evidence"]["record"])
                linked.add(key)
        self.assertEqual(linked, set(notes))

    def test_public_history_is_separate_from_examples_and_project_receipts(self) -> None:
        self.assertEqual(PATHS["evidence"]["public_case"], "公開案例")
        primary_sources = set()
        for section in PATHS["sections"]:
            if section["id"] not in EXTRA_SECTIONS and section["id"] not in AUDITS:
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

    def test_previously_unassigned_topics_match_the_explicit_basics(self) -> None:
        previous = copy.deepcopy(PATHS)
        previous["sections"] = [s for s in previous["sections"]
                                if s["id"] in ORIGINAL_SECTIONS or s["id"] in EXTRA_SECTIONS]
        guide = copy.deepcopy(GUIDE)
        _, notes = study_paths(PATHS, GUIDE)
        recent = AUDITS | set(ADVANCED) | EXPANSION | set(PRACTICE)
        for group in guide["groups"]:
            group["topics"] = [t for t in group["topics"] if notes[t["id"]][0] not in recent]
        index, old_notes = study_paths(previous, guide)
        self.assertEqual(len(old_notes), 275)
        self.assertIn("共 328 筆研究條目", index)
        self.assertEqual(index.count('id="basics"'), 1)
        basics = {key for key, note in notes.items() if note[0] == "basics"}
        self.assertEqual(len(basics), 53)
        for key in basics:
            self.assertIn(f".md#note-{key})", index.split('id="basics"', 1)[1])
        for key, note in old_notes.items():
            self.assertEqual(note, notes[key])

    def test_advanced_research_is_reference_only(self) -> None:
        previous = copy.deepcopy(PATHS)
        previous["sections"] = [s for s in previous["sections"]
                                if s["id"] not in set(ADVANCED) | EXPANSION | set(PRACTICE)]
        guide = copy.deepcopy(GUIDE)
        _, notes = study_paths(PATHS, GUIDE)
        added = {k for k, (slug, _, _) in notes.items() if slug in ADVANCED}
        self.assertEqual(len(added), 120)
        excluded = added | {k for k, v in notes.items() if v[0] in EXPANSION | set(PRACTICE)}
        for group in guide["groups"]:
            group["topics"] = [t for t in group["topics"] if t["id"] not in excluded]
        index, old_notes = study_paths(previous, guide)
        self.assertIn("共 388 筆研究條目。26 個主題收錄 335 筆", index)
        self.assertEqual(old_notes, {k: v for k, v in notes.items() if k not in excluded})
        for key in added:
            with self.subTest(key=key):
                topic = TOPICS[key]
                self.assertIn(notes[key][1], {"定義與計算", "待驗證假說"})
                self.assertTrue(topic["example"].startswith("計算示例｜"))
                self.assertRegex(topic["example"], r"[0-9]")
                self.assertGreaterEqual(len(set(topic["refs"])), 2)
                self.assertTrue(any(GUIDE["sources"][r]["path"].startswith("https://")
                                    for r in topic["refs"] if r in GUIDE["sources"]))
        bad = copy.deepcopy(PATHS)
        section = next(s for s in bad["sections"] if s["id"] == "uncertainty")
        section["items"][0]["evidence"] = "record"
        with self.assertRaisesRegex(ValueError, "invalid or duplicate"):
            study_paths(bad, GUIDE)

    def test_advanced_calculations_cover_all_ten_sections(self) -> None:
        cases = {
            "state_prior": f"先驗為{.8 * .1 + .2 * .7:.2f}",
            "state_horizon": f"＝{.8**2 + .2 * .3:.2f}",
            "state_hazard": f"{(1 - 1 / 50)**2:.2%}",
            "wash_round": f"{120 / statistics.mean([40, 60]):g}倍",
            "wash_echo": f"聯集為{80 + 70 - 60}筆",
            "lead_is": f"＝{3**2 / (3**2 + 4**2):.0%}",
            "lead_delay": f"乙早{(100 - 20) - (160 - 90)}毫秒",
            "cp_rank": f"第{math.ceil(20 * .9)}小值",
            "cp_aci": f"變為{.10 + .02 * (.10 - 1):.3f}",
            "ood_prior": f"{8 / (8 + 99):.2%}",
            "unc_weight": f"{10**2 / (3 + 7**2):.2f}筆",
            "jump_bv": f"{math.pi / 2 * (2 + 6):.2f}平方基點",
            "jump_gpd": f"{math.exp(-2 / 2):.2%}",
            "jump_garch": f"預測{.1 + .15 * 9 + .8 * 4:.2f}",
            "pair_half": f"{math.log(.5) / math.log(.8):.2f}小時",
            "pair_universe": f"{math.comb(20, 2) * 2}次檢定",
            "fund_floor": f"絕對額{20000 * .0004:g}",
            "index_drop": f"{.5 / (1 - .2):.1%}",
            "lst_parity": f"{1 - .98 * .97:.2%}",
            "seq_backlog": f"降到{110 * .8 / 100:.2f}",
            "venue_twap": f"均價{(90 * 2 + 105 * 8) / 10:g}",
            "venue_mult": f"等量為{30 * .1 / .25:g}張",
            "stat_psr": f"{statistics.NormalDist().cdf((.3 - .1) / .1):.2%}",
            "stat_dsr": f"{statistics.NormalDist().cdf((.3 - .2) / .1):.2%}",
            "stat_wilson": f"{10 / (10 + 1.96**2):.2%}",
            "stat_zero": f"{1 - .05**.01:.2%}",
            "stat_hac": f"標準誤{math.sqrt((4 + 2 * .5 * 2) / 150):g}",
        }
        _, notes = study_paths(PATHS, GUIDE)
        self.assertEqual({notes[k][0] for k in cases}, set(ADVANCED))
        for key, value in cases.items():
            with self.subTest(key=key):
                self.assertIn(value, TOPICS[key]["example"])

    def test_research_examples_are_distinct_even_after_normalization(self) -> None:
        for field in ("question", "method", "example", "check"):
            seen: dict[str, str] = {}
            for key, topic in TOPICS.items():
                value = unicodedata.normalize("NFKC", topic[field]).casefold()
                normalized = "".join(c for c in value if c.isalnum())
                self.assertTrue(normalized, key)
                self.assertNotIn(normalized, seen, (field, key, seen.get(normalized)))
                seen[normalized] = key

    def test_missing_items_and_false_evidence_labels_are_rejected(self) -> None:
        bad = copy.deepcopy(PATHS)
        bad["sections"][-1]["items"].pop()
        with self.assertRaisesRegex(ValueError, "missing study references"):
            study_paths(bad, GUIDE)
        for key, label in [("vote_soft", "record"), ("grid_lock", "definition")]:
            bad = copy.deepcopy(PATHS)
            item = next(i for s in bad["sections"] for i in s["items"] if i["topic"] == key)
            item["evidence"] = label
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, "invalid or duplicate"):
                study_paths(bad, GUIDE)

    def test_independent_examples_cover_the_six_audit_subjects(self) -> None:
        cases = {
            "money_weight": str(round(100 * 1.1**2 + 100 * 1.1)),
            "risk_contribution": f"{.3**2 / (.1**2 + .3**2):.0%}",
            "sleeve_fees": f"須付 {20 * .15:.0f}",
            "peak_window": f"回撤 {(200 - 170)/200:.0%}",
            "linked_effects": f"{1.2 * 5:.0f} 個百分點",
            "event_cluster": str((9 - 3) / 10),
            "stopping_bias": f"{1 - .95**5:.2%}",
            "simpson_regime": f"{(.8 + 0)/2:.0%} 對 {(1 + .2)/2:.0%}",
            "fill_selection": f"{(-2 * 4 + 6)/10:.1f}".replace("-", "−"),
            "concentration_hhi": f"{.5**2 + .3**2 + .2**2:.2f}",
            "nupl_base": f"{1 - 1/.8:.0%}".replace("-", "−"),
            "wrapped_discount": f"{1 - 114/(1.2 * 100):.0%}",
            "profit_supply": f"{9/(9 + 1):.0%}",
            "inverse_basis": f"{200 / (100/100 + 100/200):.2f}",
            "inverse_funding": f"{2000/20000 * .0001:.5f} BTC",
            "haircut_shock": f"減少 {800 * (.9 - .75):.0f}",
            "partial_liq": f"緩衝為 {95 - 4 - 70}",
            "bankruptcy_gap": f"價格 {100 - 40 + 5}",
            "compound_shock": f"{1 - .8 * .85:.0%}",
            "collateral_chain": f"{1.1 * .85:.3f}",
            "counterparty_chain": f"曝險 {70 - 25 - 30}",
            "reverse_stress": f"{1 - (95 - 20)/100:.0%}",
            "tail_mean": f"平均損失為 {(12 + 30)/2:.0f}",
            "class_macro": f"{2/3:.2%}",
            "vote_soft": f"{(.51 + .51 + .01)/3:.4f}",
            "vote_disagreement": f"單模型合計 {4+7-6}、團隊合計 {4+2}",
            "feature_perm": f"{.78 - .61:.2f}",
            "threshold_cost": f"成本 {2 * 8 + 3}",
            "arrival_vwap": f"較前者貴 {102 - 100}、較後者便宜 {103 - 102}",
            "netting_cross": f"節省 {8 + 5 - abs(8 - 5)} 單位",
            "settlement_index": f"兩者相差 {103 - (99 + 101 + 100)/3:.0f}",
            "factor_neutral": f"市場等效多 {100 * 1.5 - 100 * .6:.0f}",
            "vol_scaling": f"從 {.1/.2:g} 降為 {.1/.4:g}",
            "linear_exposure": f"名目 {40 * .01 * 25000:,.0f} USDT",
            "reserve_orders": f"剩 {900 - 300 - 120 - 20}",
            "insurance_gap": f"缺口 {3 * (80 - 78)}",
            "margin_spiral": f"由 {100 / .1:,.0f} 降到 {100 / .2:,.0f}",
            "ldi_duration": f"現金仍差 {35 - 20}",
            "collateral_lag": f"截止仍缺 {60 - 25}",
            "deposit_duration": f"面額 {45 / .9:.0f}，差 {45 / .9 - 45:.0f}",
            "event_identity": f"去重後是 {len(set([4, 5, 5]))} 個事件",
            "zero_spam": f"正額收款地址為 {100 - 35}",
            "consolidation": f"差 {50 * .1 - 4.999:.3f} 為費用",
            "cohort_return": f"留存率 {20/80:.0%}",
            "reward_source": f"使用費占 {15/(30+15+5):.0%}",
            "buyback_stock": f"總供給仍增 {70 - 40}",
            "locked_market": f"實際重疊 {max(0, 3 - 4)} 秒",
            "decision_funnel": f"成交率 {36/48:.0%}，全程 {36/100:.0%}",
            "clock_placebo": f"差只剩 {12 - 11} 基點",
            "overlap_horizon": f"最多保留 {48 // 24} 段",
            "bar_origin": f"重合率 {3/12:.0%}",
            "bidask_bounce": f"中價始終 {(99 + 101)/2:.0f}",
            "regime_known": f"偷用 {13 - 8} 天",
            "data_outlier": f"該成交的 {5/.01:.0f} 倍",
            "crash_feedback": f"次輪缺口 {max(0, 90 - 60)}",
            "cross_pair_leak": f"另 {50 - 40} 種",
            "train_serve_skew": f"尺度差 {2 / .02:.0f} 倍",
            "prediction_collapse": f"輸出變異數為 {statistics.pvariance([.5] * 500):g}",
            "selective_labels": f"其他 {100 - 15} 筆",
        }
        _, notes = study_paths(PATHS, GUIDE)
        # The stacking illustration describes time splits, not a numerical estimate.
        stacking = TOPICS["stack_out_of_fold"]["example"]
        for last in (3, 4):
            self.assertIn(f"第 1 到 {last} 月訓練後預測第 {last + 1} 月", stacking)
        self.assertIn("第 6 月另留比較", stacking)
        self.assertEqual(
            set(cases) | {"stack_out_of_fold"},
            {key for key, (slug, _, _) in notes.items() if slug in AUDITS},
        )
        for key, value in cases.items():
            with self.subTest(key=key):
                self.assertIn(value, TOPICS[key]["example"])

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
