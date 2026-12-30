"""Regenerate the study atlas from synthetic fixtures with the existing knowledge detectors.

Run as a module from the repository root. No prices are downloaded and no market is selected.
"""

from __future__ import annotations

import argparse
import json
from collections.abc import Iterator
from typing import Any

from crypto_autopilot.knowledge.bars import Bars
from crypto_autopilot.knowledge.chart_patterns import chart_events
from crypto_autopilot.knowledge.rules import plans, signals
from crypto_autopilot.models import Candle
from tests.test_knowledge_base_v0_1 import ENTRIES, HAS_TALIB, HOUR, ROOT, path_candles
from tests.test_knowledge_chart_patterns_v0_1 import MIRROR, SHAPES, candles_of

BASE = ROOT / "knowledge" / "atlas"
FIXTURES = ROOT / "tests" / "fixtures" / "knowledge_candlesticks_v0_1.json"

# Synthetic closes for the five gap-free variants. Opens equal the previous close.
GAP_FREE = {
    "half_recovery_no_gap": [77, 79],
    "star_no_gap": [77, 77.1, 79.5],
    "three_inside_no_gap": [77, 78, 80.5],
    "three_outside_no_gap": [77, 81, 82],
    "three_methods_no_gap": [125, 124, 123, 122, 126],
}
IMPULSE = [(100, 100.2, 99.4, 99.6, 100), (99.6, 103, 99.5, 102.9, 100)]
SMALL = {
    "breakaway_gap": [(102, 103, 101.8, 102.8, 300)],
    "island_reversal": [(97, 97.5, 96.5, 97, 100), (97, 97.4, 96, 97.2, 100),
                        (99, 99.8, 98.8, 98.95, 100)],
    "liquidity_sweep": [(100, 100.2, 98, 99.8, 100)],
    "fair_value_gap": [*IMPULSE, (102.9, 104, 102.5, 103.8, 100)],
    "order_block": IMPULSE,
}


def examples() -> Iterator[tuple[str, str, list[Candle]]]:
    seen: set[str] = set()
    for case in json.loads(FIXTURES.read_text("utf-8")):
        key = case["id"]
        if key not in seen:
            seen.add(key)
            rows = [Candle(i * HOUR, *row, 100.0) for i, row in enumerate(case["ohlc"])]
            yield key, case["direction"], rows
    for name, tail in GAP_FREE.items():
        step = 1 if name == "three_methods_no_gap" else -1
        prices = [100 + i * step for i in range(21)] + tail
        rows = [
            Candle(i * HOUR, a, max(a, b) + 0.2, min(a, b) - 0.2, b, 100)
            for i, (a, b) in enumerate(zip(prices, prices[1:]))
        ]
        yield f"candlestick.{name}", "LONG", rows
    for name in SHAPES:
        yield f"chart_pattern.{name}", "LONG", candles_of(name)
        if name in MIRROR:
            yield f"chart_pattern.{MIRROR[name]}", "SHORT", candles_of(name, True)
    quiet = [(100, 100.6, 99.4, 100.1 if i % 2 else 99.9, 100) for i in range(30)]
    for name, extra in SMALL.items():
        yield f"chart_pattern.{name}", "LONG", [
            Candle(i * HOUR, *row) for i, row in enumerate([*quiet, *extra])
        ]
    yield "chart_pattern.high_tight_flag", "LONG", path_candles(
        [(0, 100), (50, 100.5), (80, 200), (95, 190), (102, 215)]
    )
    yield "chart_pattern.harmonic", "LONG", path_candles(
        [(0, 112), (20, 113), (35, 100), (50, 120), (62, 107.64), (72, 115.1),
         (84, 104.3), (95, 112)], noise=0.02
    )


def observe(key: str, direction: str, rows: list[Candle]) -> dict[str, Any]:
    entry = ENTRIES[key]
    level = None
    at = len(rows) - 1
    if key.startswith("chart_pattern."):
        hits = chart_events(Bars(rows), key.split(".")[1])
        (event,) = [e for e in hits if e.direction == direction]
        at, level = event.index, event.level
    # Remove the tail of the drawing before asking what was actually knowable.
    bars = Bars(rows[:at + 1])
    if not any(s.index == at and s.direction == direction for s in signals(entry, bars)):
        raise ValueError(f"missing signal at the cutoff: {key}")
    matches = [p for p in plans(entry, bars) if p.signal_index == at
               and (direction == "NEUTRAL" or p.direction == direction)]
    stop = target = None
    if entry["rule"]["setups"]:
        if len(matches) != 1 or matches[0].target is None:
            raise ValueError(f"expected one complete example: {key}")
        stop, target = matches[0].stop, matches[0].target
    elif matches or direction != "NEUTRAL":
        raise ValueError(f"unplanned direction: {key}")

    def value(x: float | None) -> float | None:
        return None if x is None else round(x, 6)

    return dict(id=key, signal=direction, side=matches[0].direction if matches else None,
                bar=at + 1, reference=value(bars.close[-1]),
                level=value(level), stop=value(stop), target=value(target))


def drawing(key: str, rows: list[Candle], count: int) -> list[Any]:
    bars = Bars(rows[:count])
    if key.startswith("candlestick.") or key.split(".")[1] in SMALL:
        return [[round(x, 6) for x in candle] for candle in
                list(zip(bars.open, bars.high, bars.low, bars.close))[-10:]]
    return [round(c, 6) for c in bars.close]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--audit", action="store_true")
    args = parser.parse_args()
    errors = []
    for key, side, rows in examples():
        if not HAS_TALIB and ENTRIES[key]["talib"]:
            continue
        try:
            example = observe(key, side, rows)
        except ValueError as exc:
            errors.append(f"{key}: {exc}")
            continue
        if args.audit:
            example["plot"] = drawing(key, rows, example["bar"])
            print("ATLAS", json.dumps(example, separators=(",", ":")))
    if errors:
        raise ValueError(" | ".join(errors))


if __name__ == "__main__":
    main()
