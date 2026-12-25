from __future__ import annotations

import copy
import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from scripts import build_strategy_projection as builder


ROOT = Path(__file__).resolve().parents[1]
POLICY = {"minimum_receipts": 6, "minimum_distinct_assets": 3, "minimum_distinct_regimes": 2}


def _sources() -> dict:
    return {
        name: json.loads((ROOT / path).read_text(encoding="utf-8"))
        for name, path in builder.QUALIFICATION_SOURCES.items()
    }


def _record(strategy_id: str, version: str, state: str, *, latest: bool, paper: str) -> dict:
    record = builder._qualification_record(
        strategy_id, strategy_id, version, (state, "synthetic"), "SYNTHETIC", "synthetic", latest=latest
    )
    record["paper"] = paper
    return record


class StrategyQualificationProjectionTests(unittest.TestCase):
    def test_recorded_evidence_is_projected_without_granting_admission(self) -> None:
        sources = _sources()
        sources["paper_registry"].update(status="EMPTY_NO_ELIGIBLE_STRATEGIES", strategies=[])
        projection = builder.build_qualification(sources)
        self.assertIs(projection["authority"], False)
        self.assertEqual(projection["summary"]["strategyCount"], 33)
        self.assertEqual(projection["summary"]["versionCount"], 34)
        self.assertEqual(
            projection["summary"]["latestResearchCounts"],
            {"PENDING_VERIFICATION": 3, "IN_RESEARCH": 0, "REJECTED": 30, "RESEARCH_QUALIFIED": 0},
        )
        self.assertEqual(projection["summary"]["paperAdmittedCount"], 0)
        self.assertEqual(projection["paperRegistry"]["admittedCount"], 0)
        self.assertEqual(projection["paperRegistry"]["modelQuality"], "REJECT")
        for record in projection["records"]:
            self.assertEqual(record["paper"], "NOT_ADMITTED")
            self.assertTrue((ROOT / record["research"]["evidence"]).is_file())

    def test_only_the_strategies_of_the_paper_registry_are_admitted(self) -> None:
        registry = _sources()["paper_registry"]
        projection = builder.build_qualification()
        admitted = [r for r in projection["records"] if r["paper"] == "PAPER_ADMITTED"]
        self.assertEqual(
            [r["strategyId"] for r in admitted], [e["strategy_id"] for e in registry["strategies"]]
        )
        self.assertEqual(projection["paperRegistry"]["admittedCount"], len(admitted))
        for record in projection["records"]:
            self.assertTrue((ROOT / record["research"]["evidence"]).is_file())

    def test_metrics_match_receipts_and_missing_values_stay_missing(self) -> None:
        sources = _sources()
        records = {(r["strategyId"], r["version"]): r for r in builder.build_qualification()["records"]}
        leader = sources["zec_v0_4"]["development"]["diagnostic_leader"]
        zec = records[("ZEC_STRATEGY", "v0.4")]["metrics"]
        self.assertEqual(zec["netReturnPct"], leader["worst_fold_return_pct"])
        self.assertEqual(zec["tradeCount"], leader["total_realized_trades"])
        self.assertIsNone(zec["winRatePct"])
        self.assertIsNone(zec["sharpe"])
        self.assertIsNone(records[("MOMENTUM", "library-v0.1")]["metrics"])
        family = sources["trend_evaluation"]["families"]["TREND_FOLLOWING"]
        trend = records[("TREND_FOLLOWING", "library-v0.1")]
        self.assertEqual(trend["research"]["state"], "REJECTED")
        self.assertEqual(
            trend["metrics"]["netReturnPct"], family["diagnostic_leader"]["worst_fold_return_pct"]
        )
        breakout = records[("BREAKOUT", "library-v0.1")]["research"]
        self.assertEqual(breakout["state"], "REJECTED")
        self.assertIn("3 個幣種中 3 個不合格", breakout["reason"])

    def test_market_states_match_the_saved_report_and_its_verdict(self) -> None:
        states = builder.build_qualification()["marketStates"]
        receipt = _sources()["selection_evaluation"]
        self.assertEqual(states["source"], receipt["report"]["path"])
        self.assertIs(states["switching"]["beatsFixed"], False)
        table = json.loads((ROOT / "config/strategy_fit_table_v0_1.json").read_text(encoding="utf-8"))
        cells = [cell for row in table["periods"].values() for cell in row["situations"].values()]
        self.assertEqual(states["situations"]["comparedCount"], len(cells))
        self.assertEqual(
            states["situations"]["withAFitCount"], sum(cell["choice"] is not None for cell in cells))
        self.assertEqual(states["situations"]["strategyCount"], sum(
            len(row["strategies"]) for row in table["periods"].values()))
        self.assertEqual(
            [(year["byStatePct"], year["fixedPct"]) for year in states["switching"]["years"]],
            [(year["return_pct"], year["best_single_candidate_return_pct"])
             for year in receipt["result"]["test_years"]],
        )
        report = json.loads((ROOT / states["source"]).read_text(encoding="utf-8"))
        cells = [
            candidate["by_market_state"]["UP"]
            for candidate in report["candidates"].values()
            if candidate["family"] == "breakout"
        ]
        breakout = next(row for row in states["families"] if row["strategyId"] == "BREAKOUT")
        self.assertEqual(breakout["settingCount"], len(cells))
        rising = next(cell for cell in breakout["states"] if cell["state"] == "UP")
        self.assertEqual(
            rising["profitableEveryYearCount"],
            sum(all(value > 0 for value in cell["return_pct"]) for cell in cells),
        )
        self.assertEqual(sum(row["settingCount"] for row in states["families"]), report["trial_count"])

    def test_yearly_results_cover_every_candidate_of_the_saved_reports(self) -> None:
        records = {(r["strategyId"], r["version"]): r for r in builder.build_qualification()["records"]}
        self.assertIsNone(records[("MOMENTUM", "library-v0.1")]["yearlyResults"])
        self.assertIsNone(records[("BITGET_MACD_ZEC", "v0.2")]["yearlyResults"])
        expected = {
            ("TREND_FOLLOWING", "library-v0.1"): (24, 3),
            ("BREAKOUT", "library-v0.1"): (36, 3),
            ("MEAN_REVERSION", "library-v0.1"): (36, 3),
            ("GENERATED_BATCH_1", "v0.1"): (24, 3),
            ("GENERATED_PIONEX_BATCH_1", "v0.1"): (24, 2),
            ("GENERATED_PIONEX_BATCH_2", "v0.1"): (24, 2),
            ("PIONEX_ALL_COIN", "v0.1"): (64, 2),
            ("TRENDLINE_REVERSAL", "v0.1"): (8, 2),
            ("DAILY_BREAKOUT_EARLIER_YEARS", "v0.1"): (24, 3),
            ("TRENDLINE_BREAK_EARLIER_YEARS", "v0.1"): (4, 3),
            ("HEDGED_FUNDING", "v0.1"): (8, 2),
            ("COIN_ROTATION", "v0.1"): (8, 2),
            ("COIN_LONG_SHORT", "v0.1"): (4, 3),
            ("FUNDING_PORTFOLIO_EARLIER_YEARS", "v0.1"): (8, 3),
            ("TREND_ENSEMBLE", "v0.1"): (9, 3),
            ("FUNDING_RANK", "v0.1"): (1, 3),
            ("LEARNED_RANK", "v0.1"): (1, 5),
            ("NEW_LISTING_SHORT", "v0.1"): (1, 5),
            ("ORDER_FLOW_RANK", "v0.1"): (1, 5),
            ("CRASH_REBOUND", "v0.1"): (1, 5),
            ("LOW_VOLUME_REVERSAL", "v0.1"): (1, 5),
            ("DYNAMIC_GRID", "v0.1"): (4, 5),
            ("VENUE_FUNDING_GAP", "v0.1"): (8, 2),
            ("SCORE_MODELS", "v0.1"): (48, 3),
            ("CHANNEL_2140_METHODS", "v0.1"): (16, 2),
            ("VOLUME_THRUST_EARLIER_YEARS", "v0.1"): (4, 3),
            ("ZEC_STRATEGY", "v0.3"): (16, 4),
            ("ZEC_STRATEGY", "v0.4"): (6, 4),
        }
        for key, (candidates, years) in expected.items():
            results = records[key]["yearlyResults"]
            self.assertTrue((ROOT / results["source"]).is_file())
            self.assertEqual(sum(group["candidateCount"] for group in results["groups"]), candidates)
            self.assertEqual(len(results["yearStarts"]), years)
            for group in results["groups"]:
                self.assertEqual(len(group["years"]), years)
                for year in group["years"]:
                    self.assertLessEqual(year["lowestPct"], year["medianPct"])
                    self.assertLessEqual(year["medianPct"], year["highestPct"])
        ideas = records[("GENERATED_PIONEX_BATCH_1", "v0.1")]["yearlyResults"]["groups"]
        self.assertEqual(len(ideas), 6)
        self.assertIn("放量大漲：長線（4 小時 K 線）", [group["name"] for group in ideas])
        swing = records[("TREND_FOLLOWING", "library-v0.1")]["yearlyResults"]["groups"][2]
        leader = _sources()["trend_evaluation"]["families"]["TREND_FOLLOWING"]["diagnostic_leader"]
        for value, year in zip(leader["fold_return_pct"], swing["years"], strict=True):
            self.assertLessEqual(year["lowestPct"], value)
            self.assertLessEqual(value, year["highestPct"])

    def test_the_selected_candidate_is_followed_into_the_validation_year(self) -> None:
        records = {r["strategyId"]: r["yearlyResults"] for r in builder.build_qualification()["records"]}
        self.assertIsNone(records["TREND_FOLLOWING"]["selected"])
        self.assertIsNone(records["MEAN_REVERSION"]["selected"])
        family = _sources()["price_evaluation"]["families"]["BREAKOUT"]
        selected = records["BREAKOUT"]["selected"]
        self.assertEqual(selected["returnsPct"], family["diagnostic_leader"]["fold_return_pct"])
        self.assertAlmostEqual(selected["validation"]["returnPct"], -3.8288, places=4)
        self.assertEqual(
            {row["symbol"]: row["returnPct"] for row in selected["validation"]["symbols"]},
            {symbol: check["base_return_pct"] for symbol, check in family["validation"].items()},
        )

    def test_a_multi_family_report_is_read_and_a_changed_report_is_refused(self) -> None:
        candidate = {"horizon": "SWING", "fold_return_pct": [1.0, -2.0]}
        report = {"families": {"breakout": {"candidates": {"a": candidate}}}}
        with tempfile.NamedTemporaryFile("w", suffix=".json", encoding="utf-8") as file:
            json.dump(report, file)
            file.flush()
            digest = hashlib.sha256(Path(file.name).read_bytes()).hexdigest()
            receipt = {
                "report": {"path": file.name, "sha256": digest},
                "update_period": ["2022-08-01", "2024-08-01"],
                "families": {"BREAKOUT": {"validation": None}},
            }
            results = builder._family_yearly_results(receipt, "BREAKOUT")
            self.assertEqual(results["yearStarts"], ["2022-08-01", "2023-08-01"])
            self.assertEqual([y["profitableCount"] for y in results["groups"][0]["years"]], [1, 0])
            receipt["report"]["sha256"] = "0" * 64
            with self.assertRaisesRegex(RuntimeError, "does not match its receipt"):
                builder._family_yearly_results(receipt, "BREAKOUT")

    def test_fixed_versions_are_read_without_a_selection(self) -> None:
        saved = _sources()["daily_breakout_years"]
        records = {r["strategyId"]: r for r in builder.build_qualification()["records"]}
        record = records["DAILY_BREAKOUT_EARLIER_YEARS"]
        self.assertEqual(record["research"]["state"], "REJECTED")
        self.assertIn("3 年中有 1 年獲利", record["research"]["reason"])
        worst = saved["result"]["versions"]["EVERY_SIGNAL"]["year_return_pct"][2]
        self.assertEqual(record["metrics"]["netReturnPct"], worst)
        record = records["TRENDLINE_BREAK_EARLIER_YEARS"]
        self.assertEqual(record["research"]["state"], "REJECTED")
        self.assertEqual(record["research"]["reason"], "3 年都有獲利，但無法排除只是運氣")
        record = records["VOLUME_THRUST_EARLIER_YEARS"]
        self.assertEqual(record["research"]["reason"], "3 年中只有 1 年獲利")
        self.assertIn("4 小時 K 線", record["yearlyResults"]["groups"][0]["name"])
        record = records["HEDGED_FUNDING"]
        self.assertEqual(record["research"]["state"], "REJECTED")
        self.assertIn("比一直持有同樣的部位還少", record["research"]["reason"])
        self.assertEqual(record["metrics"]["provider"], "pionex_public_futures")
        record = records["COIN_ROTATION"]
        self.assertEqual(record["research"]["reason"], "2 年中只有 1 年獲利")
        self.assertIsNone(record["metrics"]["tradeCount"])  # Only a turnover is known.
        self.assertNotIn("交易數", record["metrics"]["basis"])
        record = records["COIN_LONG_SHORT"]
        self.assertEqual(record["research"]["reason"], "3 年中只有 1 年獲利")
        self.assertEqual(record["metrics"]["provider"], "binance_usdm")
        record = records["FUNDING_PORTFOLIO_EARLIER_YEARS"]
        self.assertEqual(record["research"]["state"], "REJECTED")
        self.assertEqual(record["research"]["reason"], "3 年中只有 2 年獲利")
        record = records["FUNDING_RANK"]
        self.assertEqual(record["research"]["state"], "REJECTED")
        self.assertEqual(record["research"]["reason"], "3 年中只有 2 年獲利")
        record = records["LEARNED_RANK"]
        self.assertEqual(record["research"]["state"], "REJECTED")
        self.assertEqual(record["research"]["reason"], "5 年中只有 3 年獲利")
        record = records["NEW_LISTING_SHORT"]
        self.assertEqual(record["research"]["state"], "REJECTED")
        self.assertEqual(record["research"]["reason"], "5 年中只有 4 年獲利")
        record = records["ORDER_FLOW_RANK"]
        self.assertEqual(record["research"]["state"], "REJECTED")
        self.assertEqual(record["research"]["reason"], "5 年中只有 3 年獲利")
        record = records["CRASH_REBOUND"]
        self.assertEqual(record["research"]["state"], "REJECTED")
        self.assertEqual(record["research"]["reason"], "5 年中只有 1 年獲利")
        record = records["LOW_VOLUME_REVERSAL"]
        self.assertEqual(record["research"]["state"], "REJECTED")
        self.assertEqual(record["research"]["reason"], "5 年都虧損")
        record = records["DYNAMIC_GRID"]
        self.assertEqual(record["research"]["state"], "REJECTED")
        self.assertEqual(
            record["research"]["reason"], "5 年中有 4 年獲利，但賺得比直接持有還少")
        record = records["VENUE_FUNDING_GAP"]
        self.assertEqual(record["research"]["state"], "REJECTED")
        self.assertEqual(
            record["research"]["reason"], "2 年都有獲利，但交易成本再高一些就會虧損")
        record = records["SCORE_MODELS"]
        self.assertEqual(record["research"]["state"], "REJECTED")
        self.assertIn("48 組沒有一組每年都獲利", record["research"]["reason"])
        record = records["TREND_ENSEMBLE"]
        self.assertEqual(record["research"]["state"], "REJECTED")
        self.assertEqual(record["research"]["reason"], "3 年中只有 1 年獲利")
        passed = {**saved["result"], "outcome": "FORWARD_SHADOW_REVIEW"}
        self.assertEqual(builder.classify_fixed_versions(passed)[0], "IN_RESEARCH")
        for broken in ({}, {**passed, "versions": {}}, {**passed, "outcome": "PASS"}):
            self.assertEqual(builder.classify_fixed_versions(broken)[0], "PENDING_VERIFICATION")

    def test_eight_directions_expose_library_gaps(self) -> None:
        directions = {d["id"]: d["libraryFamilies"] for d in builder.build_qualification()["directions"]}
        self.assertEqual(len(directions), 8)
        self.assertEqual(directions["VOLATILITY"], ["HIGH_VOLATILITY_TREND", "LOW_VOLATILITY_RANGE"])
        for gap in ("AI_HYBRID", "REGIME_ADAPTIVE", "ENSEMBLE"):
            self.assertEqual(directions[gap], [])

    def test_a_paper_registry_that_contradicts_itself_fails_closed(self) -> None:
        sources = _sources()
        sources["paper_registry"].update(
            status="EMPTY_NO_ELIGIBLE_STRATEGIES", strategies=[{"strategy_id": "SYNTHETIC"}]
        )
        with self.assertRaisesRegex(RuntimeError, "status does not match"):
            builder.build_qualification(sources)

    def test_family_review_readiness_is_not_a_qualification(self) -> None:
        expected = {
            "REJECT": "REJECTED",
            "INSUFFICIENT_GENERALIZATION_COVERAGE": "IN_RESEARCH",
            "FAMILY_EVIDENCE_READY_FOR_HUMAN_REVIEW": "IN_RESEARCH",
            "PASS": "PENDING_VERIFICATION",
        }
        for source, state in expected.items():
            with self.subTest(source=source):
                self.assertEqual(builder.classify_family_report({"state": source}, POLICY)[0], state)
        state, reason = builder.classify_family_report(None, POLICY)
        self.assertEqual(state, "PENDING_VERIFICATION")
        self.assertIn("6 份證據", reason)

    def test_incomplete_or_unknown_development_evidence_is_pending(self) -> None:
        receipt = _sources()["zec_v0_4"]
        self.assertEqual(builder.classify_development_receipt(receipt)[0], "REJECTED")
        for change in (
            {"complete_matrix": False},
            {"candidate_count": None},
            {"minimum_worst_fold_return_pct_exclusive_gate": None},
            {"selection_status": "PASS"},
        ):
            with self.subTest(change=change):
                changed = copy.deepcopy(receipt)
                changed["development"].update(change)
                self.assertEqual(
                    builder.classify_development_receipt(changed)[0], "PENDING_VERIFICATION"
                )
        self.assertEqual(builder.classify_development_receipt({})[0], "PENDING_VERIFICATION")

    def test_a_family_evaluation_never_becomes_qualified(self) -> None:
        result = _sources()["trend_evaluation"]["families"]["TREND_FOLLOWING"]
        passed = {"selection_status": "CANDIDATE_FROZEN", "outcome": "STAGE_TWO_REVIEW"}
        for change, state in (
            ({}, "REJECTED"),
            ({"selection_status": "NO_ELIGIBLE_CANDIDATE"}, "REJECTED"),
            ({"selection_status": "CANDIDATE_FROZEN"}, "REJECTED"),
            (passed, "IN_RESEARCH"),
            ({**passed, "complete_matrix": False}, "PENDING_VERIFICATION"),
            ({"outcome": "STAGE_TWO_REVIEW"}, "PENDING_VERIFICATION"),
            ({"candidate_count": None}, "PENDING_VERIFICATION"),
        ):
            with self.subTest(change=change):
                self.assertEqual(
                    builder.classify_family_evaluation({**result, **change})[0], state
                )

    def test_the_market_state_result_names_every_missed_gate(self) -> None:
        receipt = _sources()["selection_evaluation"]
        state, reason = builder.classify_selection_receipt(receipt)
        self.assertEqual(state, "REJECTED")
        self.assertEqual(reason, "沒有贏過固定用同一個策略、沒有贏過隨機錯開的市場狀態")
        gates = {name: True for name in receipt["result"]["gates"]}
        for change, expected in (
            ({"gates": gates}, "REJECTED"),
            ({"gates": gates, "outcome": "FORWARD_SHADOW_REVIEW"}, "IN_RESEARCH"),
            ({"outcome": "FORWARD_SHADOW_REVIEW"}, "PENDING_VERIFICATION"),
            ({"gates": {}}, "PENDING_VERIFICATION"),
        ):
            with self.subTest(change=change):
                changed = {"result": {**receipt["result"], **change}}
                self.assertEqual(builder.classify_selection_receipt(changed)[0], expected)

    def test_a_completion_receipt_matches_its_saved_report(self) -> None:
        for key in (*builder.FAMILY_EVALUATIONS, "selection_evaluation"):
            receipt = _sources()[key]
            data = (ROOT / receipt["report"]["path"]).read_bytes()
            self.assertEqual(hashlib.sha256(data).hexdigest(), receipt["report"]["sha256"])

    def test_claimed_confirmation_pass_never_becomes_qualified(self) -> None:
        receipt = _sources()["macd_zec_v0_2"]
        self.assertEqual(builder.classify_confirmation_receipt(receipt)[0], "REJECTED")
        claimed = copy.deepcopy(receipt)
        claimed["interpretation"]["strategy_evidence_passed"] = True
        self.assertEqual(builder.classify_confirmation_receipt(claimed)[0], "IN_RESEARCH")
        self.assertEqual(
            builder.classify_confirmation_receipt({"interpretation": {"strategy_evidence_passed": True}})[0],
            "PENDING_VERIFICATION",
        )

    def test_versions_share_one_strategy_and_stages_stay_separate(self) -> None:
        records = [
            _record("SYNTHETIC", "v1", "RESEARCH_QUALIFIED", latest=False, paper="PAPER_ADMITTED"),
            _record("SYNTHETIC", "v2", "RESEARCH_QUALIFIED", latest=True, paper="NOT_ADMITTED"),
        ]
        summary = builder.summarize_qualification(records)
        self.assertEqual(summary["strategyCount"], 1)
        self.assertEqual(summary["versionCount"], 2)
        self.assertEqual(summary["latestResearchCounts"]["RESEARCH_QUALIFIED"], 1)
        self.assertEqual(summary["paperAdmittedCount"], 1)
        self.assertEqual(records[1]["paper"], "NOT_ADMITTED")
        records[0]["latest"] = True
        with self.assertRaisesRegex(RuntimeError, "exactly one latest"):
            builder.summarize_qualification(records)

    def test_candidate_resource_is_held_until_every_check_is_settled(self) -> None:
        settled = {
            "intended_use": "CANDIDATE", "license": "MIT", "observed_commit": "a" * 40,
            "cost": "ZERO_CONFIRMED", "added_permissions": [],
        }
        self.assertEqual(builder.classify_resource(settled)[0], "READY_FOR_SYNTHETIC_TEST")
        for change, reason in (
            ({"added_permissions": ["network"]}, "需要額外權限：network"),
            ({"added_permissions": None}, "所需權限未查核"),
            ({"cost": "UNKNOWN"}, "尚未確認零額外費用"),
            ({"license": None}, "授權未確認"),
            ({"observed_commit": "main"}, "版本未固定"),
            ({"intended_use": "ADMITTED"}, "用途無法辨識"),
        ):
            with self.subTest(change=change):
                self.assertEqual(
                    builder.classify_resource({**settled, **change}), ("ON_HOLD", reason)
                )

    def test_resources_never_change_qualification_or_the_paper_runner(self) -> None:
        projection = builder.build_research_resources()
        self.assertIs(projection["authority"], False)
        states = {item["id"]: item["state"] for item in projection["items"]}
        self.assertEqual(len(states), 8)
        for candidate in ("tradingagents", "kronos-mini", "timesfm-2-5"):
            self.assertEqual(states[candidate], "ON_HOLD")
        self.assertNotIn(builder.RESOURCE_CONFIG, builder.QUALIFICATION_SOURCES.values())
        runner = (ROOT / "scripts/run_github_paper_continuous_v0_1.py").read_text(encoding="utf-8")
        self.assertNotIn("strategy_research_resources", runner)
        source = json.loads((ROOT / builder.RESOURCE_CONFIG).read_text(encoding="utf-8"))
        with self.assertRaisesRegex(RuntimeError, "must not carry authority"):
            builder.build_research_resources({**source, "authority": True})


if __name__ == "__main__":
    unittest.main()
