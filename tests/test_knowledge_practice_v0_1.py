"""Check the arithmetic, sources and free-data labels of the subjects added from public sources."""

from __future__ import annotations

import copy
import math
import unittest
from datetime import date

from crypto_autopilot.knowledge.catalog import ACCESS
from scripts.build_knowledge_base import study_paths
from tests.test_knowledge_catalog_v0_1 import TAGS, build
from tests.test_knowledge_research_v0_1 import GUIDE
from tests.test_knowledge_study_paths_v0_1 import PATHS, PRACTICE, TOPICS


class PracticeNoteTests(unittest.TestCase):
    def test_examples_can_be_recomputed(self) -> None:
        cases = {
            "reg_clock": f"已有 {(date(2027, 3, 31) - date(2026, 6, 30)).days} 天",
            "reg_tw": f"比全業務的 {5 + 1.3:g} 億元少 {5 + 1.3 - (1 + .3):g} 億元",
            "reg_news": f"約跌 {1 - 95 / (.4 * 120 + .6 * 95):.2%}",
            "trend_ladder": f"只虧 {5 * (110 - 103) - 10 * (103 - 100)}",
            "trend_giveback": f"共賺 {(120 - 100) + (120 - 110)}",
            "trend_trail": f"停損升到 {(126 + 104) / 2:g}",
            "trend_vol_size": f"{.25 / .8:.2%}",
            "trend_vote": f"降到 {3 / 9:.2%}",
            "grid_step_cost": f"淨賺約 {1 - .0005 * (100 + 101):.2f}",
            "grid_outside": f"虧 {95000 - 88000:,} 美元",
            "grid_open": f"寬度是 {(110 - 100) / 1.25:g} 倍",
            "grid_stop": f"仍虧 {round(10 * (95 - 88.2)) - 40}",
            "grid_reset_cost": f"總共虧 {1 - .94**3:.2%}",
            "prelist_runup": f"從首筆買進虧 {1 - 1.01 / 1.56:.2%}，從公告時買進虧 {1 - 1.01 / 1.3:.2%}",
            "list_short_tail": f"平均每個虧 {(4 - 9 * .4) / 10:.0%}",
            "list_dead": f"全部平均是虧 {-(80 * 10 - 20 * 95) / 100:g}%",
            "unlock_window": f"約跌 {1 - .88 / .95:.2%}",
            "unlock_receiver": f"共 {600 * .5 + 300 * .4 + 100 * .1:g} 萬枚",
            "liq_units": f"多算 {22 * 1000 - 22:,} 百萬美元",
            "liq_samples": f"有 {260 - 13 + 1} 個重疊樣本，真正不重疊的只有 {260 // 13} 個",
            "stable_bills": f"約 {70 / 35 * .71:.2f} 個基點",
            "cal_quiet": f"多付 {10000 * (.001 - .0002):g} 美元",
            "cost_listed": f"加權後是 {.3 * 80000 + .7 * 60000:,.0f} 美元",
            "cost_layers": f"全部成本卻虧 {50000 + 30000 + 25000 - 90000:,}",
            "class_bets": f"約等於 {10 / (1 + 9 * .8):.2f} 個",
            "class_crash": f"從 {10 / (1 + 9 * .5):.2f} 降到 {10 / (1 + 9 * .9):.2f}",
            "scam_address": f"約損失 {83_800_000 / 6633:,.0f} 美元",
            "scam_daily": f"約 {1.01**365:.2f} 倍",
            "scam_recover": f"約 {1_400_000_000 / 10516:,.0f} 美元",
            "habit_time_stop": f"共賺 {6 * 1.2 - 4 * .2:g} 倍",
            "habit_no_retest": f"剩 {4 * .5 + 6 * 2 - 8:g} 倍",
            "habit_exit_regime": f"賺 {(122 - 100) / (100 - 95):g} 倍",
            "habit_weekend": f"同樣共虧 {20 * .4:g} 倍",
            "habit_news_reaction": f"低了約 {(2 - .1) / .5:g} 個",
            "habit_two_hands": f"仍虧 {.8 * .3 - .2 * .1:.0%}",
            "habit_scale_against": f"總共賺 {77 - 23 * 3}",
            "habit_net_coins": f"收回 {50 * 20 * .999:g} 元，還差 {1000 - 50 * 20 * .999:g} 元",
            "call_ledger": f"約 {5 / 7:.0%}，",
            "habit_level_wear": f"守住率 {30 / 50:.0%}。第三次以後 20 次守住 9 次，只有 {9 / 20:.0%}",
            "habit_late_retest": f"是 {14 / 25:.0%}。",
            "habit_quiet_box": f"約 {104 / 92 - 1:.0%}，符合 15% 以內。30 日 ATR 是 3，買進停損單放在 104 加 {3 * .5:g}，也就是 {104 + 3 * .5:g}",
            "habit_cover_most": f"已經是預期的 {(100 - 52) / (100 - 40):.0%}。再抱下去最多多賺 {52 - 40}，反彈到 70 卻會少賺 {70 - 52}",
            "habit_divergence_trim": f"平均 {2 / 3 + 1 * 2 / 3:.2f} 倍，比不收的 1 倍好。若漲到 5 倍才出場，平均只有 {2 / 3 + 5 * 2 / 3:g} 倍",
            "habit_losing_shrink": f"約虧 {1 - .99**4:.2%}。改成 1%、0.75%、0.5%、0.25%，約虧 {1 - .99 * .9925 * .995 * .9975:.2%}",
            "habit_extreme_basis": f"約 {30 / 365:.2%}。10 天後溢價降到 20%，剩 20 天的價差約 {.2 * 20 / 365:.2%}，扣成本前約賺 {30 / 365 - .2 * 20 / 365:.2%}",
            "ratio_ladder": f"約虧 {1 - (.2 + .618 * .236 * .8) / (.2 + .236 * .8):.2%}",
            "ratio_second_break": f"約虧 {1 - (60 + .236 * 40) / (60 + .382 * 40):.2%}",
            "ratio_giveback": f"上移到 {100 + .618 * 200:g}",
            "ratio_short_out": f"平均賺 {.75 * .786 * 20 + .25 * 20:.2f}",
            "ratio_equal_legs": f"約虧 {1 - 71.5 / ((92 - .786 * 20 + 72) / 2):.2%}",
            "shape_neck_stop": f"從 {.45 * 19 / 12 - .55:.2f} 倍風險降到 {.1 * 19 / 2 - .9:.2f} 倍",
            "shape_half_retest": f"平均約 {1000 / (500 / 100 + 500 / 96):.2f}",
            "shape_broad_wait": f"貴約 {110 / 105 - 1:.2%}",
            "habit_one_side": f"共虧 {sum(range(96, 101)) - 5 * 94}",
            "data_forward": f"約 {288 * 100 * 365 / 10000:,.0f} 萬筆",
        }
        for key, text in cases.items():
            with self.subTest(key):
                self.assertIn(text, TOPICS[key]["example"])
        self.assertTrue(math.isclose(.8 * 1 - .2 * 4, 0, abs_tol=1e-12))

    def test_every_note_is_sourced_and_stays_unvalidated(self) -> None:
        _, notes = study_paths(PATHS, GUIDE)
        added = [k for k, v in notes.items() if v[0] in PRACTICE and v[0] != "rejected_ideas"]
        self.assertEqual(len(added), sum(PRACTICE.values()) - PRACTICE["rejected_ideas"])
        for key in added:
            with self.subTest(key):
                self.assertIn(notes[key][1], {"定義與計算", "待驗證假說"})
                self.assertRegex(TOPICS[key]["example"], r"^計算示例｜.*[0-9]")
                refs = TOPICS[key]["refs"]
                self.assertGreaterEqual(len(refs), 2)
                self.assertTrue(any(GUIDE["sources"][r]["path"].startswith("https://")
                                    for r in refs if r in GUIDE["sources"]))

    def test_knowledge_without_free_data_cannot_open_a_trade(self) -> None:
        catalog = build(TAGS)
        self.assertEqual(catalog["items"]["note.unlock_window"]["data"], "BACKGROUND")
        self.assertEqual(catalog["items"]["note.list_dead"]["data"], "FORWARD")
        self.assertNotIn("data", catalog["items"]["note.drift"])
        self.assertEqual({v["access"] for v in TAGS["data"].values()}, set(ACCESS))
        for edit in (
            lambda t: t["analysts"]["gcr"]["uses"].update({"note.unlock_supply": ["ENTRY"]}),
            lambda t: t["data"]["note.unlock_supply"].update(access="PAID"),
            lambda t: t["data"].update(nothing=t["data"]["uptrend"]),
        ):
            tags = copy.deepcopy(TAGS)
            edit(tags)
            with self.assertRaises(ValueError):
                build(tags)


if __name__ == "__main__":
    unittest.main()
