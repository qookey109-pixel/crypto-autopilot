from __future__ import annotations

import copy
import json
import unittest
from pathlib import Path

from crypto_autopilot.lineage import sha256_json
from crypto_autopilot.research import price_family_evaluation_v0_2 as price
from crypto_autopilot.research import strategy_generator_v0_1 as generator
from crypto_autopilot.research import trend_family_evaluation_v0_1 as shared

ROOT = Path(__file__).resolve().parents[1]


def _load(path: str) -> dict:
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


CONFIG = _load("config/strategy_generation_v0_1.json")
BUDGET = _load(CONFIG["trial_budget"])
PLAN = _load(CONFIG["shared_plan"])
LEDGER = _load(CONFIG["ledger"])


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
