from __future__ import annotations

import copy
import io
import json
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest import mock

from crypto_autopilot.research import learned_rank_v0_1 as learned
from crypto_autopilot.research import trend_family_evaluation_v0_1 as shared
from tests.test_coin_long_short_v0_1 import DAY, START, STEP, _load
from tests.test_daily_breakout_earlier_years_v0_1 import _script
from tests.test_learned_rank_v0_1 import _trending

ROOT = Path(__file__).resolve().parents[1]
NAME = "learned-rank-later-years-v0-1"
PASS = "PIONEX_CLOSED_YEAR_TEST"


class LaterYearsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.script = _script()
        cls.path = cls.script.PLANS[NAME][0]
        cls.plan = cls.script.load_plan(cls.path)

    def _combined(self, new: str, every: str, known_shift: float = 0.0) -> tuple[dict, list]:
        """Combine two made-up parts. The years are those of the plan."""

        before, asked = self.plan["finished_version"]["year_return_pct"], []

        def part(*, proposal, **_):
            years = proposal["partitions"]["year_boundaries_utc"]
            asked.append((years, proposal["strategy"]["versions_on_these_years"]))
            returns = [before[0] + known_shift, *before[1:], 9.0, 8.0][-(len(years) - 1):]
            outcome = every if len(asked) == 2 else new
            return {
                "outcome": outcome, "coverage": {}, "model": {}, "setting_year_return_pct": {},
                "result": {"year_return_pct": returns, "outcome": outcome},
            }

        with mock.patch.object(learned, "evaluate", side_effect=part):
            report = learned.evaluate_later_years(
                series=(), proposal=self.plan, registry_config={}, edge_policy={},
                strategy_config={},
            )
        return report, asked

    def test_the_new_years_and_all_years_are_judged_apart(self) -> None:
        report, asked = self._combined(PASS, PASS)
        years = self.plan["partitions"]["year_boundaries_utc"]
        # The new years stand alone. All five years share the policy alpha with nine others.
        self.assertEqual(asked, [(years[3:], 1), (years, 10)])
        self.assertEqual(years[3], self.plan["partitions"]["new_years_start_utc"])
        self.assertEqual(report["outcome"], PASS)
        self.assertEqual(report["result"]["year_return_pct"], [9.0, 8.0])
        self.assertEqual(len(report["all_years"]["result"]["year_return_pct"]), 5)

    def test_one_failed_part_or_a_changed_version_is_a_rejection(self) -> None:
        self.assertEqual(self._combined("REJECT", PASS)[0]["outcome"], "REJECT")
        self.assertEqual(self._combined(PASS, "REJECT")[0]["outcome"], "REJECT")
        changed = self._combined(PASS, PASS, known_shift=1.5)[0]
        self.assertFalse(changed["known_years"]["version_is_unchanged"])
        self.assertEqual(changed["outcome"], "REJECT")
        self.assertEqual(self._combined(PASS, PASS, known_shift=-0.5)[0]["outcome"], PASS)

    def test_the_version_is_the_finished_one(self) -> None:
        first = self.script.load_plan(self.plan["finished_version"]["plan"])
        self.assertEqual(learned.settings(self.plan), learned.settings(first))
        for name in ("model", "days_to_replace_the_portfolio", "minimum_ranked_coins",
                     "minimum_held_coins", "direction"):
            self.assertEqual(self.plan["rules"][name], first["rules"][name])
        for name in ("limits", "eligibility", "costs_bps_per_side", "gates"):
            self.assertEqual(self.plan[name], first[name])
        report = _load(self.plan["finished_version"]["report"])
        self.assertEqual(self.plan["finished_version"]["year_return_pct"],
                         report["result"]["year_return_pct"])
        self.assertEqual(self.plan["finished_version"]["p_value"],
                         report["result"]["bootstrap"]["p_value"])

    def test_the_coins_continue_the_earlier_list(self) -> None:
        first = _load("config/daily_breakout_earlier_years_plan_v0_1.json")["data"]
        data = self.plan["data"]
        now = {c["symbol"]: c for c in data["coins"]}
        self.assertEqual(len(now), len(data["coins"]))
        for coin in first["coins"]:
            later = now[coin["symbol"]]
            self.assertEqual(later["first_month"], coin["first_month"])
            if coin["last_month"] < "2023-07":
                self.assertEqual(later["last_month"], coin["last_month"])
        for coin in data["coins"]:
            self.assertLessEqual(coin["first_month"], "2025-04")
            self.assertLessEqual(coin["last_month"], "2025-07")
        self.assertFalse(set(data["left_out_not_a_coin"]) & now.keys())
        self.assertEqual(data["daily_files"], first["daily_files"])
        # The closed Pionex year starts where this plan ends.
        self.assertEqual(data["end_exclusive_utc"], "2025-08-01T00:00:00Z")
        self.assertEqual(self.plan["partitions"]["year_boundaries_utc"][-1],
                         data["end_exclusive_utc"])

    def test_the_plan_grants_one_run(self) -> None:
        receipt = _load(self.plan["authority_receipt"])
        self.assertEqual((receipt["plan"], receipt["maximum_results"]), (self.path, 1))
        self.assertIn(f"- {NAME}\n", (ROOT / receipt["workflow"]).read_text(encoding="utf-8"))
        granted = {name for name, value in self.plan["authority"].items() if value}
        self.assertEqual(
            granted, {"execution_authorized", "provider_access_authorized", "workflow_created"}
        )
        self.assertFalse(self.plan["partitions"]["pionex_validation_year_opened"])
        self.assertEqual(self.plan["monthly_budget_usd"], 0)
        before = _load("config/learned_rank_plan_v0_1.json")["trial_budget"]
        used = before["used_before"] + before["used_by_this_plan"]
        self.assertEqual(self.plan["trial_budget"]["used_before"], used)
        self.assertEqual(self.plan["strategy"]["parts"]["all_years"]["versions"], used + 1)

    def test_the_workflow_script_runs_the_plan(self) -> None:
        plan = copy.deepcopy(self.plan)
        # Short years keep this test quick.
        plan["partitions"]["year_boundaries_utc"] = [
            f"{month}-01T00:00:00Z"
            for month in ("2024-12", "2025-03", "2025-05", "2025-06", "2025-07", "2025-08")
        ]
        end = shared.utc_ms("2025-08-01T00:00:00Z")
        days, shift = 640, end - START - 640 * DAY
        coins = [
            replace(
                s,
                candles=tuple(replace(c, time_ms=c.time_ms + shift) for c in s.candles),
                funding=tuple(replace(p, time_ms=p.time_ms + shift) for p in s.funding),
            )
            for s in _trending([c["symbol"] for c in plan["data"]["coins"]][:12], 0.0, 2, days)
        ]
        self.assertEqual(coins[0].candles[-1].time_ms + STEP, end)
        hosted = {
            "GITHUB_ACTIONS": "true", "GITHUB_REPOSITORY": self.script.REPOSITORY,
            "GITHUB_REF": "refs/heads/main", "GITHUB_RUN_ATTEMPT": "1",
            "GITHUB_SHA": "0" * 40, "GITHUB_RUN_ID": "1",
        }
        sources = self.script.pionex_all_coin_sources_v0_1
        with (
            tempfile.TemporaryDirectory() as folder,
            mock.patch.object(self.script, "load_plan", return_value=plan),
            mock.patch.object(sources, "load_delisted", return_value=(coins, {})),
            mock.patch.dict("os.environ", hosted),
            mock.patch("sys.argv", ["x", "--plan", NAME, "--output", f"{folder}/report.json"]),
            mock.patch("sys.stdout", io.StringIO()),
        ):
            self.assertEqual(self.script.main(), 0)
            report = json.loads(Path(folder, "report.json").read_text(encoding="utf-8"))
        self.assertEqual(report["schema"], "qookey-learned-rank-later-years-report-v0.1")
        self.assertEqual(report["outcome"], "REJECT")
        self.assertEqual(len(report["result"]["year_return_pct"]), 2)
        every = report["all_years"]["result"]
        self.assertEqual(len(every["year_return_pct"]), 5)
        self.assertAlmostEqual(report["result"]["alpha_used"], 0.05)
        self.assertAlmostEqual(every["alpha_used"], 0.005)


if __name__ == "__main__":
    unittest.main()
