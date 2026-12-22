from __future__ import annotations

import copy
import json
import unittest
from pathlib import Path

from crypto_autopilot.lineage import sha256_json
from crypto_autopilot.research import price_family_evaluation_v0_2 as price
from crypto_autopilot.research import strategy_generator_v0_1 as generator
from crypto_autopilot.research import trend_family_evaluation_v0_1 as shared
from scripts import run_strategy_generation_v0_1 as command

ROOT = Path(__file__).resolve().parents[1]


def _load(path: str) -> dict:
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


CONFIG = _load("config/strategy_generation_v0_1.json")
BUDGET = _load(CONFIG["trial_budget"])
PLAN = _load(CONFIG["shared_plan"])
LEDGER = _load(CONFIG["ledger"])
PANEL = _load("config/strategy_generation_v0_2.json")
PANEL_BUDGET = _load(PANEL["trial_budget"])
PANEL_PLAN = _load(PANEL["shared_plan"])
PANEL_LEDGER = _load(PANEL["ledger"])


def _small(days: int = 120) -> dict:
    config = copy.deepcopy(CONFIG)
    config["synthetic_markets"].update(days=days, paths_per_market=1)
    return config


def _lab(config: dict) -> generator.Laboratory:
    return generator.Laboratory(
        config, PLAN, shared.risk_from_config(_load("config/strategy_v0_1.json"))
    )


def _proposal(**changes) -> dict:
    return {
        "schema": CONFIG["proposals"]["schema"],
        "proposal_id": "p1",
        "evidence": {"partition": "UPDATE_ONLY"},
        "hypothesis": {
            "trigger": "momentum",
            "filter": "active",
            "horizon": "SWING",
            "exit": "wide",
        },
        **changes,
    }


def _screened(key: str, daily: tuple[float, ...]) -> generator.Screened:
    idea = generator.Idea(*key.split("/"))
    return generator.Screened(idea, "DRAW", generator.candidates_for(idea, CONFIG), {}, daily)


class TrialCapTests(unittest.TestCase):
    def test_the_shared_budget_covers_every_registered_plan(self) -> None:
        trials = {a["name"]: a["trials"] for a in BUDGET["allocations"]}
        counts = _load("config/price_family_historical_evaluation_v0_2.json")["trial_registry"][
            "candidate_count_by_family"
        ]
        self.assertEqual(trials["trend_following"], counts["trend_following"])
        self.assertEqual(
            trials["breakout_and_mean_reversion"], counts["breakout"] + counts["mean_reversion"]
        )
        fibonacci = _load("config/fibonacci_pullback_research_plan_v0_1.json")["candidate_count"]
        self.assertEqual(
            trials["fibonacci_pullback"], fibonacci["fibonacci"] + fibonacci["control"]
        )
        self.assertLessEqual(sum(trials.values()), BUDGET["maximum_trials"])
        self.assertFalse(BUDGET["rules"]["maximum_may_be_raised_after_results"])
        limits = CONFIG["limits"]
        self.assertEqual(
            trials["generated"],
            limits["maximum_batches"]
            * limits["ideas_submitted_per_batch"]
            * limits["candidates_per_idea"],
        )

    def test_nothing_is_authorized_beyond_synthetic_screening(self) -> None:
        self.assertFalse(any(CONFIG["authority"].values()))
        self.assertFalse(LEDGER["real_history_used"])

    def test_generation_stops_at_the_cap(self) -> None:
        full = copy.deepcopy(BUDGET)
        next(a for a in full["allocations"] if a["name"] == "generated")["trials"] = 24
        submitted = [i for b in LEDGER["batches"] for i in b["ideas"] if i["status"] == "SUBMITTED"]
        self.assertEqual(len(submitted), 6)
        with self.assertRaisesRegex(generator.StrategyGenerationError, "cap is reached"):
            generator.add_batch(
                LEDGER,
                config=CONFIG,
                budget=full,
                lab=_lab(CONFIG),
                registered=(),
                registered_rules={},
            )


class LedgerTests(unittest.TestCase):
    def test_the_recorded_ledger_is_complete(self) -> None:
        generator.verify_ledger(LEDGER, CONFIG, BUDGET)
        rows = LEDGER["batches"][0]["ideas"]
        self.assertEqual(len(rows), CONFIG["limits"]["ideas_drawn_per_batch"])
        self.assertEqual(sum(len(r["candidates"]) for r in rows), 4 * len(rows))

    def test_a_dropped_or_edited_idea_is_noticed(self) -> None:
        for change in ("drop", "edit", "drop_and_reseal"):
            ledger = copy.deepcopy(LEDGER)
            batch = ledger["batches"][0]
            if change == "edit":
                batch["ideas"][0]["status"] = "SUBMITTED"
            else:
                batch["ideas"].pop(0)
            if change == "drop_and_reseal":
                body = {k: v for k, v in batch.items() if k != "batch_sha256"}
                batch["batch_sha256"] = sha256_json(body)
            with self.subTest(change), self.assertRaises(generator.StrategyGenerationError):
                generator.verify_ledger(ledger, CONFIG, BUDGET)

    def test_submitted_candidates_fit_the_shared_evaluation(self) -> None:
        groups = generator.submitted_candidates(LEDGER, CONFIG, 1)
        candidates = [c for group in groups.values() for c in group]
        self.assertEqual(len({c.hypothesis_sha256 for c in candidates}), 24)
        for group in groups.values():
            for candidate in group:
                self.assertEqual(len(shared._neighbors(group, candidate)), 2)


class AllCoinVersionTests(unittest.TestCase):
    """V0.2 reuses the parts of V0.1 on the 4h and daily bars of the all-coin plan."""

    def test_only_the_horizons_changed_in_the_parts(self) -> None:
        for name in ("triggers", "filters", "exits"):
            self.assertEqual(PANEL["parts"][name], CONFIG["parts"][name])
        self.assertEqual(PANEL["limits"], CONFIG["limits"])
        self.assertEqual(
            set(PANEL["parts"]["horizons"]), set(PANEL_PLAN["rules"]["horizon_intervals"])
        )
        self.assertFalse(any(PANEL["authority"].values()))

    def test_the_budget_keeps_the_cap_of_the_all_coin_plan(self) -> None:
        trials = {a["name"]: a["trials"] for a in PANEL_BUDGET["allocations"]}
        cap = PANEL_PLAN["trial_budget"]
        self.assertEqual(PANEL_BUDGET["maximum_trials"], cap["maximum_trials"])
        self.assertEqual(trials["registered_all_coin"], cap["used_by_this_plan"])
        reversal = _load("config/trendline_reversal_evaluation_plan_v0_1.json")["candidate_count"]
        self.assertEqual(trials["trendline_reversal"], reversal["reversal"] + reversal["control"])
        self.assertLessEqual(sum(trials.values()), cap["maximum_trials"])
        self.assertFalse(PANEL_BUDGET["rules"]["maximum_may_be_raised_after_results"])

    def test_the_recorded_ledger_is_complete(self) -> None:
        generator.verify_ledger(PANEL_LEDGER, PANEL, PANEL_BUDGET)
        groups = generator.submitted_candidates(PANEL_LEDGER, PANEL, 1)
        candidates = [c for group in groups.values() for c in group]
        self.assertEqual(len({c.candidate_id for c in candidates}), 24)
        self.assertTrue(all(c.candidate_id.startswith("sg-v0-2-") for c in candidates))
        with self.assertRaises(generator.StrategyGenerationError):
            generator.verify_ledger(PANEL_LEDGER, CONFIG, BUDGET)

    def test_ideas_submitted_for_the_first_history_are_not_drawn(self) -> None:
        horizons = PANEL["parts"]["horizons"]
        submitted = {
            row["idea"]
            for row in LEDGER["batches"][0]["ideas"]
            if row["status"] == "SUBMITTED" and row["idea"].split("/")[2] in horizons
        }
        self.assertEqual(set(PANEL["tried_on_other_history"]), submitted)
        everything = copy.deepcopy(PANEL)
        everything["limits"]["ideas_drawn_per_batch"] = 10_000
        drawn = {idea.key for idea, _ in generator.draw_ideas(everything, set())}
        self.assertEqual(len(drawn), 8 * 4 * 2 * 3 - len(submitted))
        self.assertFalse(drawn & submitted)

    def test_a_family_closed_on_other_prices_stays_open(self) -> None:
        closed = [
            {"family": "momentum", "horizon": "SWING", "data_window": {"provider": provider}}
            for provider in ("binance_usdm", "pionex_public_futures")
        ]
        self.assertEqual(command.closed_on_this_history(CONFIG, closed), closed[:1])
        self.assertEqual(command.closed_on_this_history(PANEL, closed), closed[1:])

    def test_daily_and_4h_bars_run_on_4h_candles_without_future_bars(self) -> None:
        config = copy.deepcopy(PANEL)
        config["synthetic_markets"]["paths_per_market"] = 1
        lab = generator.Laboratory(
            config, PANEL_PLAN, shared.risk_from_config(_load("config/strategy_v0_1.json"))
        )
        for horizon, bars in (("SWING", 1), ("POSITION", 6)):
            for trigger in config["parts"]["triggers"]:
                idea = generator.Idea(trigger, "none", horizon, "quick")
                candidate = generator.candidates_for(idea, config)[0]
                plans = lab.plans(candidate, "NONE", 0)
                with self.subTest(idea.key):
                    self.assertTrue(plans)
                    self.assertFalse(generator.uses_future_bars(lab, candidate))
                    closing = {(p.signal_time_ms // (240 * 60_000)) % bars for p in plans}
                    self.assertEqual(closing, {bars - 1})
        swing, daily = (lab.series("NONE", h)[0] for h in ("SWING", "POSITION"))
        self.assertEqual((swing.step_ms, daily.step_ms), (240 * 60_000,) * 2)
        self.assertEqual(len(daily.candles) - len(swing.candles), 300 * 6)


class DrawTests(unittest.TestCase):
    def test_draws_are_fixed_and_spread_over_triggers(self) -> None:
        drawn = generator.draw_ideas(CONFIG, set())
        self.assertEqual(drawn, generator.draw_ideas(CONFIG, set()))
        triggers = [idea.trigger for idea, _ in drawn]
        self.assertEqual({triggers.count(t) for t in CONFIG["parts"]["triggers"]}, {6})

    def test_a_proposal_moves_an_idea_forward_without_adding_a_slot(self) -> None:
        drawn = generator.draw_ideas(CONFIG, set(), [_proposal()])
        self.assertEqual((drawn[0][0].key, drawn[0][1]), ("momentum/active/SWING/wide", "p1"))
        self.assertEqual(len(drawn), CONFIG["limits"]["ideas_drawn_per_batch"])
        repeated = generator.draw_ideas(CONFIG, {"momentum/active/SWING/wide"}, [_proposal()])
        self.assertNotIn("p1", [source for _, source in repeated])

    def test_a_proposal_cannot_use_validation_results_or_new_parts(self) -> None:
        idea = _proposal()["hypothesis"]
        for bad in (
            _proposal(evidence={"partition": "VALIDATION"}),
            _proposal(hypothesis={**idea, "trigger": "new_rule"}),
            _proposal(hypothesis={**idea, "lookback": "30"}),
            _proposal(proposal_id=""),
        ):
            with self.assertRaises(generator.StrategyGenerationError):
                generator.draw_ideas(CONFIG, set(), [bad])

    def test_a_closed_family_and_horizon_is_skipped(self) -> None:
        closed = [{"family": "momentum", "horizon": "SWING"}]
        drawn = generator.draw_ideas(CONFIG, set(), [_proposal()], closed)
        self.assertFalse(any((i.trigger, i.horizon) == ("momentum", "SWING") for i, _ in drawn))
        one = [{"family": "momentum/active/wide", "horizon": "SWING"}]
        drawn = generator.draw_ideas(CONFIG, set(), [_proposal()], one)
        self.assertNotIn("momentum/active/SWING/wide", [i.key for i, _ in drawn])


class ScreenTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.config = _small()
        cls.lab = _lab(cls.config)

    def _screen(self, key: str, tried: frozenset[str] = frozenset(), **limits):
        config = {**self.config, "screens": {**self.config["screens"], **limits}}
        idea = generator.Idea(*key.split("/"))
        return generator.screen_idea(self.lab, config, idea, "DRAW", set(tried))

    def test_no_trigger_or_filter_uses_future_bars(self) -> None:
        filters = list(CONFIG["parts"]["filters"])
        for n, trigger in enumerate(CONFIG["parts"]["triggers"]):
            idea = generator.Idea(trigger, filters[n % 4], "MULTIDAY", "quick")
            candidate = generator.candidates_for(idea, CONFIG)[0]
            with self.subTest(trigger):
                self.assertTrue(self.lab.plans(candidate, "NONE", 0))
                self.assertFalse(generator.uses_future_bars(self.lab, candidate))

    def test_a_rule_that_sees_the_next_bar_is_caught(self) -> None:
        original = generator._signals

        def peeking(bars, trigger, parameters):
            closes = bars.closes
            return (i for i in range(100, len(closes) - 1) if closes[i + 1] > closes[i] * 1.01)

        lab = _lab(self.config)
        candidate = generator.candidates_for(
            generator.Idea("momentum", "none", "MULTIDAY", "quick"), CONFIG
        )[0]
        generator._signals = peeking
        try:
            self.assertTrue(generator.uses_future_bars(lab, candidate))
            noise = generator._t_statistic(generator._daily(lab.run(candidate, "NONE", free=True)))
        finally:
            generator._signals = original
        self.assertGreater(noise, CONFIG["screens"]["maximum_noise_t_statistic"])

    def test_each_screen_reports_its_reason(self) -> None:
        key = "trend_pullback/none/MULTIDAY/balanced"
        loose = {"minimum_trades_per_year_all_paths": 1, "minimum_pattern_return_pct_exclusive": -99}
        first = generator.candidates_for(generator.Idea(*key.split("/")), CONFIG)[0]
        cases = {
            "REPEATED": self._screen(key, frozenset({first.hypothesis_sha256})),
            "COSTS_TOO_HIGH": self._screen("trend_pullback/none/INTRADAY/balanced"),
            "TOO_FEW_TRADES": self._screen(key, minimum_trades_per_year_all_paths=10_000),
            "PROFIT_FROM_NOISE": self._screen(key, **loose, maximum_noise_t_statistic=-99),
            "MISSES_ITS_OWN_PATTERN": self._screen(
                key, minimum_trades_per_year_all_paths=1, minimum_pattern_return_pct_exclusive=999
            ),
            "PASSED": self._screen(key, **loose, maximum_noise_t_statistic=99),
        }
        self.assertEqual({k: v.status for k, v in cases.items()}, {k: k for k in cases})
        self.assertEqual(len(cases["PASSED"].daily), self.config["synthetic_markets"]["days"])

    def test_similar_ideas_and_full_slots(self) -> None:
        up, down = (0.01, -0.01, 0.02, 0.0), (-0.01, 0.01, -0.02, 0.0)
        items = [
            _screened("momentum/none/SWING/quick", up),
            _screened("momentum/calm/SWING/quick", up),
            _screened("macd_turn/none/SWING/quick", down),
            _screened("range_bounce/none/SWING/quick", (0.0, 0.0, 0.01, -0.01)),
        ]
        generator.choose_submissions(items, lambda horizon: {}, CONFIG, slots=2)
        self.assertEqual(
            [i.status for i in items], ["SUBMITTED", "TOO_SIMILAR", "SUBMITTED", "PASSED_NO_SLOT"]
        )
        known = [_screened("momentum/none/SWING/quick", up)]
        generator.choose_submissions(known, lambda horizon: {"registered": up}, CONFIG, slots=2)
        self.assertEqual((known[0].status, known[0].detail["nearest"]), ("TOO_SIMILAR", "registered"))

    def test_registered_candidates_run_on_the_same_prices(self) -> None:
        plan = _load("config/price_family_historical_evaluation_v0_2.json")
        trials = price.load_trials(plan, _load(plan["trial_registry"]["registry_config"]))
        some = [c for c in trials if c.horizon == "SWING"][:1]
        rules = self.lab.rules
        daily = generator.registered_daily(self.lab, some, plan["rules"], "SWING")
        self.assertEqual(len(daily[some[0].candidate_id]), self.config["synthetic_markets"]["days"])
        self.assertIs(self.lab.rules, rules)

    def test_synthetic_prices_repeat_exactly(self) -> None:
        again = generator.synthetic_series(self.config["synthetic_markets"], "NONE", 0)
        self.assertEqual(again, self.lab.series("NONE")[0])


if __name__ == "__main__":
    unittest.main()
