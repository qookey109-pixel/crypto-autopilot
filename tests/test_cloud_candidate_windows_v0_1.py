"""Synthetic inputs only. Exercise the offline slot and both candidate clocks."""
import json
import unittest
from dataclasses import replace
from pathlib import Path

from test_cloud_four_hour_slot_v0_1 import windows
from test_cloud_multiframe_inputs_v0_1 import AS_OF, _bars

from crypto_autopilot.historical import INTERVAL_MS
from crypto_autopilot.models import Candle
from crypto_autopilot.paper.cloud_candidate_windows_v0_1 import prepare_candidate_windows
from crypto_autopilot.paper.cloud_four_hour_slot_v0_1 import SYMBOLS, ClosedWindow

SOL = "SOL_USDT_PERP"
ETH = "ETH_USDT_PERP"
QUARTER = 900_000
HOUR = 4 * QUARTER


def _aligned(window: ClosedWindow) -> ClosedWindow:
    # Same linear path at every resolution, priced in USDT per base asset.
    base = window.symbol.split("_")[0]
    width = INTERVAL_MS[window.interval] // QUARTER

    def bar(time_ms: int) -> Candle:
        start = 1000 + (time_ms - AS_OF) // QUARTER
        end = start + width
        return Candle(time_ms, start, end + 1, start - 1, end, width / 10)

    return replace(window, bars=tuple(bar(c.time_ms) for c in window.bars),
                   price_unit=f"USDT/{base}", volume_unit=base)


def supplied(*symbols: str, elapsed: int = 0) -> dict:
    def group(interval: str, step: int) -> dict:
        offset = elapsed // step * step
        bars = tuple(replace(c, time_ms=c.time_ms + offset) for c in _bars(step, 200))
        return {s: _aligned(ClosedWindow(s, "PIONEX_PUBLIC", interval, AS_OF + elapsed, bars))
                for s in symbols}

    return dict(as_of_ms=AS_OF + elapsed, remaining_calls=18, required_position_calls=0,
                cached={s: _aligned(w) for s, w in windows().items()},
                refreshed={}, selected=symbols,
                setup=group("60M", HOUR), entry=group("15M", QUARTER))


def _rollover(symbol: str, elapsed_bars: int) -> dict:
    # The same synthetic path observed in a previous slot, after its 4H close.
    data = supplied(SOL, elapsed=HOUR + QUARTER)
    current = data["cached"][symbol]
    shift = elapsed_bars * 4 * HOUR
    older = tuple(replace(b, time_ms=b.time_ms - shift) for b in current.bars)
    data["cached"][symbol] = _aligned(
        replace(current, bars=older, observed_ms=AS_OF - shift + QUARTER)
    )
    data["refreshed"][symbol] = current
    return data


class CandidateClockTests(unittest.TestCase):
    def test_refresh_preserves_history_and_charges_one_call_after_missed_slots(self) -> None:
        # One rollover, three closes and an entirely disjoint reference window.
        for symbol, elapsed in ((SOL, 1), (ETH, 3), (ETH, 21)):
            data = _rollover(symbol, elapsed)
            data["required_position_calls"] = 10
            before = dict(data["cached"])
            result = prepare_candidate_windows(**data)
            self.assertEqual(result.plan.refresh_symbols, (symbol,))
            self.assertEqual(result.plan.maximum_calls, 18)
            self.assertFalse(result.context.source_verified or result.context.strategy_authorized)
            self.assertEqual(data["cached"], before)
            self.assertEqual(prepare_candidate_windows(**data), result)
            with self.assertRaisesRegex(ValueError, "CANDIDATE_BUDGET_INSUFFICIENT"):
                prepare_candidate_windows(**{**data, "remaining_calls": 17})

    def test_refresh_rejects_revised_shared_bars_across_the_context(self) -> None:
        # These markets have no candidate grids to expose a conflicting 4H refresh.
        for symbol, elapsed in (("AAVE_USDT_PERP", 1), (ETH, 3)):
            data = _rollover(symbol, elapsed)
            current = data["refreshed"][symbol]
            for field, delta, index in (("open", -0.5, 0), ("high", 1, 1), ("low", -1, 2),
                                        ("close", 0.5, -elapsed - 1),
                                        ("volume", 1e-15, -elapsed - 1)):
                bars = list(current.bars)
                bar = bars[index]
                bars[index] = replace(bar, **{field: getattr(bar, field) + delta})
                data["refreshed"][symbol] = replace(current, bars=tuple(bars))
                reason = f"FOUR_HOUR_HISTORY_REVISED:{symbol}:{bar.time_ms}$"
                with self.subTest(symbol=symbol, field=field), self.assertRaisesRegex(
                    ValueError, reason
                ):
                    prepare_candidate_windows(**data)
        print("PAPER_SYNTHETIC_4H_REFRESH conflicts_rejected=10 breadth=1 reference=1")

    def test_refresh_cannot_hide_a_bad_prior_grid_or_missing_units(self) -> None:
        data = _rollover(ETH, 1)
        prior = data["cached"][ETH]
        for change, reason in ((dict(bars=prior.bars[1:]), "BAR_COUNT_INVALID"),
                               (dict(bars=prior.bars[1:] + prior.bars[-1:]), "BAR_GRID_INVALID"),
                               (dict(bars=list(prior.bars)), "WINDOW_BARS_NOT_IMMUTABLE"),
                               (dict(volume_unit=None), "WINDOW_UNITS_INVALID")):
            data["cached"][ETH] = replace(prior, **change)
            with self.subTest(reason=reason), self.assertRaisesRegex(ValueError, reason):
                prepare_candidate_windows(**data)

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

    def test_former_independent_grids_disagree_despite_matching_clocks(self) -> None:
        data = supplied(SOL)
        for group, step, count in (("cached", 4 * HOUR, 40), ("setup", HOUR, 200),
                                   ("entry", QUARTER, 200)):
            data[group][SOL] = replace(data[group][SOL], bars=_bars(step, count))
        self.assertEqual(sum(c.volume for c in data["entry"][SOL].bars[-4:]), 40)
        self.assertEqual(data["setup"][SOL].bars[-1].volume, 10)
        with self.assertRaisesRegex(ValueError, "CROSS_FRAME"):
            prepare_candidate_windows(**data)

    def test_units_required_on_context_refresh_and_both_candidate_frames(self) -> None:
        for group, symbol in (("cached", ETH), ("refreshed", SOL), ("setup", SOL), ("entry", SOL)):
            data = supplied(SOL)
            if group == "refreshed":
                data[group][symbol] = data["cached"].pop(symbol)
            window = data[group][symbol]
            for change in (dict(price_unit=None), dict(price_unit="USD/SOL"),
                           dict(volume_unit=None), dict(volume_unit="USDT")):
                data[group][symbol] = replace(window, **change)
                with self.subTest(group=group, change=change), self.assertRaisesRegex(
                    ValueError, "WINDOW_UNITS_INVALID"
                ):
                    prepare_candidate_windows(**data)

    def test_full_overlap_checks_all_prices_and_exact_additive_volume(self) -> None:
        data = supplied(SOL, ETH)
        self.assertEqual(prepare_candidate_windows(**data), prepare_candidate_windows(**data))
        # Alter only the second market, including the oldest 4H reference bar
        # and a 60M bar outside 15M coverage. Individual bars remain valid.
        for group, first, last in (("cached", 0, 0), ("setup", -80, -77), ("entry", -200, -1)):
            window = data[group][ETH]
            for field, delta in (("open", -0.5), ("high", 1), ("low", -1),
                                 ("close", 0.5), ("volume", 0.000000000000001)):
                target = last if field in ("high", "close") else first
                bars = list(window.bars)
                value = getattr(bars[target], field) + delta
                bars[target] = replace(bars[target], **{field: value})
                data[group][ETH] = replace(window, bars=tuple(bars))
                reason = "VOLUME" if field == "volume" else "PRICE"
                parent = "60M" if group == "entry" else "4H"
                with self.subTest(group=group, field=field), self.assertRaisesRegex(
                    ValueError, f"CROSS_FRAME_{reason}_MISMATCH:{ETH}:{parent}:"
                ):
                    prepare_candidate_windows(**data)
            data[group][ETH] = window
        print("PAPER_SYNTHETIC_OVERLAP frames=4H,60M,15M candidates=2 conflicts_rejected=15")

    def test_reject_mutable_bars_and_volume_hidden_by_float_rounding(self) -> None:
        data = supplied(SOL)
        window = data["entry"][SOL]
        bars = list(window.bars)
        data["entry"][SOL] = replace(window, bars=bars)
        with self.assertRaisesRegex(ValueError, "WINDOW_BARS_NOT_IMMUTABLE"):
            prepare_candidate_windows(**data)
        for index, quantity in enumerate((0.3, 0.1, 0.0, 1e-30)):
            bars[index] = replace(bars[index], volume=quantity)
        self.assertEqual(sum(b.volume for b in bars[:4]), 0.4)
        data["entry"][SOL] = replace(window, bars=tuple(bars))
        with self.assertRaisesRegex(ValueError, "CROSS_FRAME_VOLUME_MISMATCH"):
            prepare_candidate_windows(**data)

    def test_partial_hour_checks_only_observable_bounds_and_endpoints(self) -> None:
        data = supplied(SOL, elapsed=QUARTER)
        window = data["entry"][SOL]
        # The oldest hour lacks its first quarter. The newest quarter belongs
        # to a still-open hour and must not be compared with the previous one.
        bars = list(window.bars)
        bars[-1] = replace(bars[-1], high=2000, volume=5)
        data["entry"][SOL] = replace(window, bars=tuple(bars))
        result = prepare_candidate_windows(**data)
        self.assertEqual(result.context.candidate_technical[SOL].volume, 5)
        for index, change in ((0, dict(volume=0.3)), (1, dict(high=2000)),
                              (0, dict(low=1)), (2, dict(close=bars[2].close - 0.5))):
            changed = list(bars)
            changed[index] = replace(bars[index], **change)
            data["entry"][SOL] = replace(window, bars=tuple(changed))
            with self.assertRaisesRegex(ValueError, "CROSS_FRAME"):
                prepare_candidate_windows(**data)
