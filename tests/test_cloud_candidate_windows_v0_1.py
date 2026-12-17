"""Synthetic inputs only. Exercise the offline slot and both candidate clocks."""
import json
import unittest
from dataclasses import replace
from pathlib import Path

from test_cloud_four_hour_slot_v0_1 import windows
from test_cloud_multiframe_inputs_v0_1 import AS_OF, _bars

from crypto_autopilot.paper.cloud_candidate_windows_v0_1 import prepare_candidate_windows
from crypto_autopilot.paper.cloud_four_hour_slot_v0_1 import SYMBOLS, ClosedWindow

SOL = "SOL_USDT_PERP"
ETH = "ETH_USDT_PERP"
QUARTER = 900_000
HOUR = 4 * QUARTER


def supplied(*symbols: str, elapsed: int = 0) -> dict:
    def group(interval: str, step: int) -> dict:
        offset = elapsed // step * step
        bars = tuple(replace(c, time_ms=c.time_ms + offset) for c in _bars(step, 200))
        return {s: ClosedWindow(s, "PIONEX_PUBLIC", interval, AS_OF + elapsed, bars)
                for s in symbols}

    return dict(as_of_ms=AS_OF + elapsed, remaining_calls=18, required_position_calls=0,
                cached=windows(), refreshed={}, selected=symbols,
                setup=group("60M", HOUR), entry=group("15M", QUARTER))


class CandidateClockTests(unittest.TestCase):
    def test_one_cutoff_across_independently_closing_grids(self) -> None:
        pool = Path(__file__).resolve().parents[1] / "config/crypto_universe_v0_1.json"
        bases = json.loads(pool.read_text())["base_assets"]
        self.assertTrue(set(SYMBOLS) <= {s + "_USDT_PERP" for s in bases})
        data = supplied(SOL, ETH, elapsed=HOUR + QUARTER + 60_000)
        data["entry"][SOL] = replace(data["entry"][SOL], observed_ms=data["as_of_ms"] - 60_000)
        result = prepare_candidate_windows(**data)
        self.assertEqual(result, prepare_candidate_windows(**data))
        self.assertEqual(result.plan.as_of_ms, data["as_of_ms"])
        self.assertEqual(result.setup_observed_ms[SOL], AS_OF + HOUR + QUARTER + 60_000)
        self.assertEqual(result.entry_observed_ms[SOL], AS_OF + HOUR + QUARTER)
        self.assertEqual(result.context.breadth.available_at_ms, AS_OF)
        self.assertEqual(set(result.setup_60m), {SOL, ETH})
        self.assertEqual(set(result.context.candidate_technical), {SOL, ETH})
        for symbol in data["selected"]:
            setup = result.setup_60m[symbol]
            entry = result.context.candidate_technical[symbol]
            self.assertTrue(setup.ready_v0_2 and entry.ready_v0_2)
            self.assertEqual(setup.available_at_ms, AS_OF + HOUR)
            self.assertEqual(entry.available_at_ms, AS_OF + HOUR + QUARTER)
        self.assertFalse(result.context.source_verified or result.context.strategy_authorized)
        print("PAPER_SYNTHETIC_WINDOWS frames=4H,60M,15M candidates=2 replay_equal=true")

    def test_missing_market_or_wrong_identity_rejects_the_entire_batch(self) -> None:
        for group in ("setup", "entry"):
            data = supplied(SOL, ETH)
            del data[group][ETH]
            with self.assertRaisesRegex(ValueError, "WINDOW_MISMATCH"):
                prepare_candidate_windows(**data)
            data = supplied(SOL, ETH, elapsed=120_000)
            original = data[group][ETH]
            for change in (dict(provider="OTHER"), dict(interval="4H"), dict(symbol=SOL),
                           dict(observed_ms=True), dict(observed_ms=data["as_of_ms"] + 1),
                           dict(observed_ms=data["as_of_ms"] - 60_001)):
                data[group][ETH] = replace(original, **change)
                with self.assertRaisesRegex(ValueError, "PROVENANCE_INVALID"):
                    prepare_candidate_windows(**data)
            data = supplied(SOL)
            data[group][SOL] = replace(data[group][SOL], observed_ms=AS_OF - 1)
            with self.assertRaisesRegex(ValueError, "PROVENANCE_INVALID"):
                prepare_candidate_windows(**data)
        for selection in ((), (SOL, SOL), ("UNLISTED_USDT_PERP",)):
            with self.assertRaisesRegex(ValueError, "SELECTION_INVALID"):
                prepare_candidate_windows(**supplied(*selection))

    def test_no_partial_window_or_fallback_to_earlier_signal(self) -> None:
        for group, step in (("setup", HOUR), ("entry", QUARTER)):
            data = supplied(SOL)
            original = data[group][SOL]
            bars = original.bars
            for changed in (bars[:-1], bars[:50] + bars[49:],
                            bars[:-1] + (replace(bars[-1], time_ms=AS_OF),),
                            tuple(replace(b, time_ms=b.time_ms - step) for b in bars)):
                data[group][SOL] = replace(original, bars=changed)
                with self.assertRaisesRegex(ValueError, "BAR_COUNT_INVALID|BAR_GRID_INVALID"):
                    prepare_candidate_windows(**data)
            quiet = tuple(replace(b, volume=0.3 if i < 180 else 0.0) for i, b in enumerate(bars))
            data[group][SOL] = replace(original, bars=quiet)
            with self.assertRaisesRegex(ValueError, "CANDIDATE_NOT_READY"):
                prepare_candidate_windows(**data)

    def test_positions_and_refresh_are_charged_before_both_candidate_pairs(self) -> None:
        data = supplied(SOL, ETH)
        data["refreshed"] = {SOL: data["cached"].pop(SOL)}
        data["required_position_calls"] = 6
        # 6 position + 1 refresh + 3 shared + 2 * 4 candidate calls.
        result = prepare_candidate_windows(**data)
        self.assertEqual(len(result.setup_60m), 2)
        self.assertEqual(result.plan.maximum_calls, 18)
        with self.assertRaisesRegex(ValueError, "REFRESH_MISMATCH"):
            prepare_candidate_windows(**{**data, "refreshed": {}})
        with self.assertRaisesRegex(ValueError, "CAPACITY_EXCEEDED"):
            prepare_candidate_windows(**{**data, "remaining_calls": 17})
        with self.assertRaisesRegex(ValueError, "POSITION_EVIDENCE_UNKNOWN"):
            prepare_candidate_windows(**{**data, "required_position_calls": None})
        with self.assertRaisesRegex(ValueError, "POSITION_BUDGET_INSUFFICIENT"):
            prepare_candidate_windows(**{**data, "required_position_calls": 19})
