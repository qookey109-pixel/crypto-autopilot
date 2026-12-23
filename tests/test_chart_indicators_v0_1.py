"""The chart page's JavaScript indicators are tested against this fixture."""
import json
from pathlib import Path

import pytest

from crypto_autopilot.models import Candle
from crypto_autopilot.technical import build_technical_series

FIXTURE = json.loads(
    (Path(__file__).parent / "fixtures/chart_indicators_v0_1.json").read_text(encoding="utf-8"))


def test_the_fixture_holds_the_values_of_the_python_indicators() -> None:
    candles = [Candle(index * 3_600_000, close, close * 1.01, close * 0.99, close, 10)
               for index, close in enumerate(FIXTURE["closes"])]
    series = build_technical_series(candles, "60M")
    for index, expected in FIXTURE["at"].items():
        for name, value in expected.items():
            assert getattr(series[int(index)], name) == pytest.approx(value, abs=1e-9), (index, name)
