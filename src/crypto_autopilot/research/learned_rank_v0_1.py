"""Learn each day which price and volume signals told strong coins from weak ones.

Earlier plans ranked coins by one fixed number. A published model learns from the past year
instead: it measures how well each of 28 common signals ranked the coins, keeps the useful ones
and buys the coins with the best forecast against those with the worst. A later paper questions
its data. This plan runs the published method once on our own data, with costs. The result is
never presented as a Pionex result.
"""

from __future__ import annotations

import math
import statistics
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from itertools import groupby
from operator import mul
from typing import Any

from crypto_autopilot.models import Candle
from crypto_autopilot.research import coin_long_short_v0_1 as pairs
from crypto_autopilot.research import coin_rotation_v0_1 as rotation
from crypto_autopilot.research import pionex_all_coin_evaluation_v0_1 as panel
from crypto_autopilot.research import trend_family_evaluation_v0_1 as shared
from crypto_autopilot.technical import (
    _ema,
    _rolling_population_stddev,
    _rolling_sma,
    _rsi_wilder,
)

DAY_BARS = panel.DAY_BARS
WEEK = 7
AVERAGES = (3, 5, 10, 20, 50, 100, 200)
SIGNALS = (
    "rsi_14", "stochastic_k_14", "stochastic_d_3", "stochastic_rsi_14", "cci_20",
    *(f"price_average_{n}" for n in AVERAGES), "macd", "macd_minus_signal",
    *(f"volume_average_{n}" for n in AVERAGES), "volume_macd", "volume_macd_minus_signal",
    "chaikin_money_flow_20",
    "bollinger_low", "bollinger_middle", "bollinger_high", "bollinger_width",
)
Column = Sequence[float | None]


def _window(values: Column, n: int) -> list[Sequence[float] | None]:
    """The last `n` values of each day, or nothing while one of them is missing."""

    rows: list[Sequence[float] | None] = []
    for i in range(len(values)):
        row = values[max(0, i - n + 1) : i + 1]
        rows.append(None if len(row) < n or None in row else row)
    return rows


def _place(value: float | None, row: Sequence[float] | None) -> float | None:
    """Where a value lies between the lowest and the highest of its window, from 0 to 1."""

    if row is None or max(row) == min(row):
        return None
    return (value - min(row)) / (max(row) - min(row))


def _each(function, *columns: Column) -> list[float | None]:
    return [None if None in row else function(*row) for row in zip(*columns, strict=True)]


def _macd(values: tuple[float, ...]) -> tuple[list[float | None], list[float | None]]:
    """The 12-day against the 26-day average, and its distance to its own 9-day average."""

    line = _each(lambda fast, slow: (fast - slow) / fast, _ema(values, 12), _ema(values, 26))
    known = tuple(v for v in line if v is not None)
    signal = [None] * (len(line) - len(known)) + list(_ema(known, 9))
    return line, _each(lambda a, b: a - b, line, signal)


def signals(candles: Sequence[Candle]) -> tuple[list[float | None], ...]:
    """The published signals after each closed day, in the order of `SIGNALS`."""

    bars = [candles[i : i + DAY_BARS] for i in range(0, len(candles), DAY_BARS)]
    close = tuple(bar[-1].close for bar in bars)
    high = tuple(max(c.high for c in bar) for bar in bars)
    low = tuple(min(c.low for c in bar) for bar in bars)
    volume = tuple(sum(c.close * c.volume for c in bar) for bar in bars)

    rsi = list(_rsi_wilder(close, 14))
    k = [
        None if highs is None or max(highs) == min(lows)
        else (c - min(lows)) / (max(highs) - min(lows))
        for c, highs, lows in zip(close, _window(high, 14), _window(low, 14), strict=True)
    ]
    d = [None if row is None else statistics.fmean(row) for row in _window(k, 3)]
    stochastic_rsi = [_place(v, row) for v, row in zip(rsi, _window(rsi, 14), strict=True)]
    typical = [(h + x + c) / 3 for h, x, c in zip(high, low, close, strict=True)]
    cci: list[float | None] = []
    for value, row in zip(typical, _window(typical, 20), strict=True):
        mean = statistics.fmean(row) if row else 0.0
        distance = statistics.fmean(abs(v - mean) for v in row) if row else 0.0
        cci.append((value - mean) / (0.015 * distance) if distance else None)
    flow = [
        v * ((c - x) - (h - c)) / (h - x) if h > x else 0.0
        for h, x, c, v in zip(high, low, close, volume, strict=True)
    ]
    money = _each(lambda a, b: a / b if b else 0.0, _rolling_sma(tuple(flow), 20),
                  _rolling_sma(volume, 20))
    middle, spread = _rolling_sma(close, 20), _rolling_population_stddev(close, 20)

    def averages(values: tuple[float, ...]) -> list[list[float | None]]:
        return [
            _each(lambda a, v: a / v if v > 0 else 0.0, _rolling_sma(values, n), values)
            for n in AVERAGES
        ]

    return (
        rsi, k, d, stochastic_rsi, cci,
        *averages(close), *_macd(close),
        *averages(volume), *_macd(volume),
        money,
        _each(lambda m, s, c: (m - 2 * s) / c, middle, spread, close),
        _each(lambda m, c: m / c, middle, close),
        _each(lambda m, s, c: (m + 2 * s) / c, middle, spread, close),
        _each(lambda m, s: 4 * s / m, middle, spread),
    )


class Lane(rotation.Lane):
    """One unbroken stretch of one coin with its signals."""

    def __init__(self, coin: panel.Coin):
        super().__init__(coin)
        self.signals = signals(coin.series.candles)

    def known(self, day: int) -> list[float | None]:
        """All signals at this day's open. They end with the day before."""

        return [column[day - 1 - self.first] for column in self.signals]

    def week(self, day: int) -> float:
        """Price change from this day's open over seven days, or until the coin stops."""

        start = day - self.first
        return math.prod(1 + move for move in self.moves[start : start + WEEK]) - 1


def ranks(values: Column) -> list[float]:
    """Ranks from -0.5 to 0.5. Equal values share a rank, and a missing one gets the middle."""

    output = [0.0] * len(values)
    order = sorted((i for i, v in enumerate(values) if v is not None), key=values.__getitem__)
    if len(order) < 2:
        return output
    before = 0
    for _, same in groupby(order, key=values.__getitem__):
        group = list(same)
        rank = (before + (len(group) - 1) / 2) / (len(order) - 1) - 0.5
        for i in group:
            output[i] = rank
        before += len(group)
    return output


@dataclass(frozen=True, slots=True)
class Lesson:
    """One past day: how the ranks went together with each other and with the next week."""

    coins: int
    together: tuple[tuple[float, ...], ...]
    with_return: tuple[float, ...]
    return_squares: float


def truncated(returns: Sequence[float], share: float) -> list[float]:
    """Cut the most extreme returns of one week, so that one coin does not teach everything."""

    order = sorted(returns)

    def limit(place: float) -> float:
        low = int(place)
        high = min(low + 1, len(order) - 1)
        return order[low] + (place - low) * (order[high] - order[low])

    lowest, highest = (limit(q * (len(order) - 1)) for q in (share, 1 - share))
    return [min(max(r, lowest), highest) for r in returns]


def lesson(columns: Sequence[Sequence[float]], returns: Sequence[float]) -> Lesson:
    mean = statistics.fmean(returns)
    centred = [r - mean for r in returns]
    # Row j holds the products with the signals 0 to j. The rest is the mirror image.
    return Lesson(
        len(returns),
        tuple(
            tuple(sum(map(mul, columns[j], columns[k])) for k in range(j + 1))
            for j in range(len(columns))
        ),
        tuple(sum(map(mul, column, centred)) for column in columns),
        sum(r * r for r in centred),
    )


def _solve(matrix: list[list[float]], right: list[float]) -> list[float]:
    """Gaussian elimination. The matrix is symmetric and positive definite, so no row moves."""

    size, rows = len(right), [[*row, value] for row, value in zip(matrix, right, strict=True)]
    for i, pivot in enumerate(rows):
        for row in rows[i + 1 :]:
            factor = row[i] / pivot[i]
            for k in range(i, size + 1):
                row[k] -= factor * pivot[k]
    output = [0.0] * size
    for i in reversed(range(size)):
        known = sum(rows[i][k] * output[k] for k in range(i + 1, size))
        output[i] = (rows[i][size] - known) / rows[i][i]
    return output


def _weights(
    together: Sequence[Sequence[float]], target: Sequence[float], ridge: float, lasso: float,
    weights: list[float],
) -> list[float]:
    """The exact weights of zero or more for one penalty (Lawson and Hanson, 1974).

    The search starts at the weights of the previous penalty, which are close.
    """

    weights = list(weights)
    held = [j for j, w in enumerate(weights) if w > 0]
    for _ in range(10 * len(target)):  # Rounding must never keep it going.
        while held:
            wanted = _solve(
                [[together[j][k] + (ridge if j == k else 0.0) for k in held] for j in held],
                [target[j] - lasso for j in held],
            )
            below = [(weights[j], w) for j, w in zip(held, wanted) if w <= 0]
            # Go only as far as all weights stay at zero or more, and drop the one that hits it.
            step = min((old / (old - new) if old > new else 0.0 for old, new in below), default=1.0)
            for j, w in zip(held, wanted):
                weights[j] += step * (w - weights[j])
            if not below:
                break
            lowest = min(held, key=weights.__getitem__)
            held = [j for j in held if weights[j] > 1e-14 and j != lowest]
            weights = [w if j in held else 0.0 for j, w in enumerate(weights)]
        gains = {
            j: target[j] - lasso - sum(together[j][k] * weights[k] for k in held)
            for j in range(len(target)) if j not in held
        }
        best = max(gains, key=gains.__getitem__, default=None)
        if best is None or gains[best] <= 1e-12:
            break
        held.append(best)
    return weights


def elastic_net(
    together: Sequence[Sequence[float]],
    target: Sequence[float],
    variance: float,
    observations: int,
    model: Mapping[str, Any],
) -> list[float]:
    """Weights of zero or more for standardized forecasts, or all zero if none helps.

    `together` holds their correlations and `target` their covariance with the return. The
    penalty with the lowest corrected Akaike criterion (AICc) wins.
    """

    size, mix, steps = len(target), float(model["elastic_net_mix"]), int(model["penalties"])
    weights = best = [0.0] * size
    strongest = max(target)
    if strongest <= 0 or variance <= 0:
        return best
    lowest = observations * math.log(variance)
    for step in range(1, steps):
        penalty = strongest / mix * float(model["smallest_penalty"]) ** (step / (steps - 1))
        ridge, lasso = penalty * (1 - mix), penalty * mix
        weights = _weights(together, target, ridge, lasso, weights)
        held = [j for j, w in enumerate(weights) if w > 0]
        error = variance + sum(
            weights[j] * (sum(together[j][k] * weights[k] for k in held) - 2 * target[j])
            for j in held
        )
        spare = observations - len(held) - 1
        if error <= 0 or spare <= 0:
            continue
        criterion = (
            observations * math.log(error)
            + 2 * len(held)
            + 2 * len(held) * (len(held) + 1) / spare
        )
        if criterion < lowest:
            lowest, best = criterion, weights
    return best


def learn(lessons: Sequence[Lesson], model: Mapping[str, Any]) -> dict[int, float]:
    """The weight of each kept signal in the forecast. Empty if no signal was useful."""

    size = len(lessons[0].with_return)
    slopes = []
    for j in range(size):
        weeks = [x.with_return[j] / x.together[j][j] for x in lessons if x.together[j][j] > 0]
        enough = len(weeks) >= int(model["minimum_training_weeks"])
        slopes.append(statistics.fmean(weeks) if enough else 0.0)
    usable = [j for j in range(size) if slopes[j]]
    if not usable:
        return {}
    count = sum(x.coins for x in lessons)
    totals = [
        [sum(values) for values in zip(*(x.together[j] for x in lessons), strict=True)]
        for j in range(size)
    ]
    # A forecast is a rank times its slope. Standardizing it leaves the sign of the slope.
    scale = {j: math.copysign(math.sqrt(totals[j][j] / count), slopes[j]) for j in usable}
    together = [
        [totals[max(j, k)][min(j, k)] / count / scale[j] / scale[k] for k in usable]
        for j in usable
    ]
    target = [sum(x.with_return[j] for x in lessons) / count / scale[j] for j in usable]
    variance = sum(x.return_squares for x in lessons) / count
    weights = elastic_net(together, target, variance, count, model)
    kept = [j for j, weight in zip(usable, weights, strict=True) if weight > 0]
    # As published, the kept forecasts count equally. The weights only decide which ones stay.
    return {j: slopes[j] / len(kept) for j in kept}


class Market(pairs.Market):
    """Coins ranked by a model that is learned again at every daily open."""

    def __init__(self, coins: Sequence[Lane], rules: Mapping[str, Any], days: range):
        super().__init__(coins, rules, days)
        self.models: dict[int, dict[int, float]] = {}
        self.scores = self._scores(rules["model"])

    def _scores(self, model: Mapping[str, Any]) -> dict[int, dict[int, float]]:
        history, weeks = int(model["minimum_history_days"]), int(model["training_weeks"])
        # Older weeks teach nothing here, because no day looks back that far.
        start = max(min(lane.first for lane in self.lanes), min(self.open) - WEEK * weeks)
        lessons: dict[int, Lesson] = {}
        output = {}
        for day in range(start, self.days.stop):
            coins = [
                i for i, lane in enumerate(self.lanes) if lane.first + history <= day < lane.after
            ]
            if len(coins) < int(self.rules["minimum_ranked_coins"]):
                continue
            rows = [self.lanes[i].known(day) for i in coins]
            columns = [ranks(column) for column in zip(*rows, strict=True)]
            if day in self.open:
                # Each past week starts on the same weekday and is over at this day's open.
                past = [lessons[t] for k in range(1, weeks + 1) if (t := day - WEEK * k) in lessons]
                if len(past) >= int(model["minimum_training_weeks"]):
                    self.models[day] = kept = learn(past, model)
                    if kept:
                        output[day] = {
                            i: sum(w * columns[j][n] for j, w in kept.items())
                            for n, i in enumerate(coins)
                        }
            if day + WEEK <= self.days.stop:
                returns = [self.lanes[i].week(day) for i in coins]
                lessons[day] = lesson(columns, truncated(returns, float(model["truncated_share"])))
        return output

    def ranked(self, day: int, lookback: int) -> tuple[int, ...]:
        """All coins that may be held, the best forecast first. Ties go to the first name."""

        if lookback != WEEK * int(self.rules["model"]["training_weeks"]):
            raise pairs.CoinLongShortError("the setting differs from the model")
        scores = self.scores.get(day, {})
        rows = [(-scores[i], self.lanes[i].symbol, i) for i in self.open[day] if i in scores]
        if len(rows) < int(self.rules["minimum_ranked_coins"]):
            return ()
        return tuple(i for _, _, i in sorted(rows))

    def summary(self) -> dict[str, Any]:
        """What the model learned. It decides nothing."""

        kept = [model for day, model in self.models.items() if day in self.days and model]
        trained = sum(day in self.models for day in self.days)
        return {
            "days": len(self.days),
            "days_before_enough_training": len(self.days) - trained,
            "days_without_a_useful_signal": trained - len(kept),
            "average_number_of_kept_signals": statistics.fmean(map(len, kept)) if kept else 0.0,
            # A positive share buys high values of the signal, and a negative one low values.
            "share_of_days_kept": {
                name: {
                    "high_is_bought": sum(m.get(j, 0.0) > 0 for m in kept) / len(self.days),
                    "low_is_bought": sum(m.get(j, 0.0) < 0 for m in kept) / len(self.days),
                }
                for j, name in enumerate(SIGNALS)
            },
        }


def settings(proposal: Mapping[str, Any]) -> tuple[pairs.Setting, ...]:
    return pairs.settings(proposal, family="learned_rank", prefix="lr")


def evaluate(
    *,
    series: Sequence[shared.SymbolSeries],
    proposal: Mapping[str, Any],
    registry_config: Mapping[str, Any],
    edge_policy: Mapping[str, Any],
    strategy_config: Mapping[str, Any],
) -> dict[str, Any]:
    """Test the learned ranking once."""

    markets: list[Market] = []

    def market_of(*values: Any) -> Market:
        markets.append(Market(*values))
        return markets[-1]

    report = pairs.evaluate_both_sides(
        series=series,
        proposal=proposal,
        edge_policy=edge_policy,
        members=settings(proposal),
        lane=Lane,
        market_of=market_of,
        schema="qookey-learned-rank-report-v0.1",
        with_new_coins=True,
    )
    return {**report, "model": markets[0].summary()}


def evaluate_later_years(
    *,
    series: Sequence[shared.SymbolSeries],
    proposal: Mapping[str, Any],
    registry_config: Mapping[str, Any],
    edge_policy: Mapping[str, Any],
    strategy_config: Mapping[str, Any],
) -> dict[str, Any]:
    """Test the finished version once more, unchanged, with years that it has not seen.

    Every check must pass twice: on the new years alone, and on all years with a stricter
    limit. The top of the report shows the new years, and `all_years` the rest.
    """

    strategy = proposal["strategy"]
    edges = proposal["partitions"]["year_boundaries_utc"]

    def part(name: str) -> dict[str, Any]:
        chosen = strategy["parts"][name]
        return evaluate(
            series=series,
            proposal={
                **proposal,
                "partitions": {"year_boundaries_utc": edges[chosen["first_year"] :]},
                "strategy": {**strategy, "versions_on_these_years": chosen["versions"]},
            },
            registry_config=registry_config,
            edge_policy=edge_policy,
            strategy_config=strategy_config,
        )

    new, every = part("new_years"), part("all_years")
    before = proposal["finished_version"]["year_return_pct"]
    now = every["result"]["year_return_pct"][: len(before)]
    difference = max(abs(a - b) for a, b in zip(before, now, strict=True))
    unchanged = difference <= strategy["largest_difference_of_known_years_pct"]
    passed = strategy["outcome_if_passed"]
    good = unchanged and all(x["outcome"] == passed for x in (new, every))
    return {
        **new,
        "schema": "qookey-learned-rank-later-years-report-v0.1",
        "outcome": passed if good else "REJECT",
        "all_years": {
            name: every[name] for name in ("coverage", "model", "result", "setting_year_return_pct")
        },
        "known_years": {
            "first_test_year_return_pct": before,
            "this_test_year_return_pct": now,
            "version_is_unchanged": unchanged,
        },
    }
