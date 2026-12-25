"""Test the 48 score models of the paper contest once on past prices.

All models trade the first three years. A rule that was fixed beforehand picks at most one of
them, and only that one trades the two later years. The scores are calculated by the code of
the contest. The history is that of Binance and is never presented as a Pionex result.
"""

from __future__ import annotations

import bisect
import itertools
import random
import statistics
from array import array
from collections import Counter
from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from types import SimpleNamespace
from typing import Any

from crypto_autopilot.models import Candle
from crypto_autopilot.research import pionex_all_coin_evaluation_v0_1 as panel
from crypto_autopilot.research import score_models_v0_1 as contest
from crypto_autopilot.research import trend_family_evaluation_v0_1 as shared
from crypto_autopilot.research.daily_breakout_earlier_years_v0_1 import (
    _sharpe,
    split_at_redenominations,
)
from crypto_autopilot.research.strategy_generator_v0_1 import Bars
from crypto_autopilot.strategy_edge_validation import (
    policy_from_dict,
    stationary_bootstrap_mean_test,
)

HOUR_MS, DAY_MS = contest.HOUR_MS, contest.DAY_MS
DAY_HOURS = DAY_MS // HOUR_MS
STEP_HOURS = panel.STEP_MS // HOUR_MS
REFERENCE = "BTCUSDT"


class ScoreHistoryError(ValueError):
    pass


@dataclass(slots=True)
class Lane:
    """One unbroken stretch of one coin in hours, counted from ``start`` hours after 1970."""

    symbol: str
    start: int
    opens: array[float]
    highs: array[float]
    lows: array[float]
    closes: array[float]
    paid_at: list[int]
    paid: list[float]
    volumes: dict[int, float]
    atr: dict[str, array[float]] = field(default_factory=dict)

    @property
    def end(self) -> int:
        return self.start + len(self.closes)

    def funding(self, after: int, until: int) -> float:
        """Rates paid after the hour ``after`` begins and before the hour ``until`` begins."""
        return (self.paid[bisect.bisect_left(self.paid_at, until * HOUR_MS)]
                - self.paid[bisect.bisect_right(self.paid_at, after * HOUR_MS)])


@dataclass(frozen=True, slots=True)
class Trade:
    """One position. Hours count from 1970, and the entry is at the open of ``entry``."""

    lane: int
    side: int
    entry: int
    last: int
    bought: float
    sold: float


@dataclass(frozen=True, slots=True)
class Wish:
    """A model wants a position at the open of ``entry``, with the ATR of the bar before it."""

    entry: int
    score: float
    lane: int
    side: int


@dataclass(slots=True)
class Account:
    daily: list[float]
    exposure: list[float]
    trades: list[tuple[Trade, float]]
    # Sums over all trades, each in parts of the account at its entry.
    parts: dict[str, float]


def _median_volumes(item: shared.SymbolSeries, rules: Mapping[str, Any]) -> dict[int, float]:
    """The median daily volume before each month in which the coin may be traded."""
    bars, window = panel.DAY_BARS, int(rules["volume_median_days"])
    first, output = item.candles[0].time_ms, {}
    for month in panel.eligible_months(item, rules):
        end = (month - first) // DAY_MS * bars
        output[month] = statistics.median(
            sum(c.close * c.volume for c in item.candles[i : i + bars])
            for i in range(end - window * bars, end, bars))
    return output


class Market:
    """Every coin in hours, the coins of each month, and the wishes of every rule."""

    def __init__(self, parts: Sequence[shared.SymbolSeries], proposal: Mapping[str, Any]):
        self.proposal, self.models = proposal, contest.models(proposal)
        self.lanes: list[Lane] = []
        self.months: dict[int, list[int]] = {}
        self.wishes: dict[tuple[str, float, str, int], list[Wish]] = {}
        self._exits: dict[tuple[int, int, int, str, int], Trade | None] = {}
        reference_start, reference, self.reference_gap_hours = _reference(parts)
        for item, volumes in self._chosen(parts, proposal):
            self._add(item, volumes, reference_start, reference)
        for lane, values in enumerate(self.lanes):
            for month in values.volumes:
                self.months.setdefault(month, []).append(lane)
        for rows in self.months.values():
            rows.sort(key=lambda lane: self.lanes[lane].symbol)
        for rows in self.wishes.values():
            rows.sort(key=lambda wish: (wish.entry, -wish.score, wish.lane))

    @staticmethod
    def _chosen(
        parts: Sequence[shared.SymbolSeries], proposal: Mapping[str, Any]
    ) -> list[tuple[shared.SymbolSeries, dict[int, float]]]:
        """Keep the busiest coins of each month, ranked by the days before it."""
        found = [(item, _median_volumes(item, proposal["eligibility"])) for item in parts]
        months: dict[int, list[tuple[float, str]]] = {}
        for item, volumes in found:
            for month, volume in volumes.items():
                months.setdefault(month, []).append((-volume, item.symbol))
        kept = {month: {symbol for _, symbol in sorted(rows)[: proposal["rules"]["coins_per_month"]]}
                for month, rows in months.items()}
        return [(item, rest) for item, volumes in found
                if (rest := {m: v for m, v in volumes.items() if item.symbol in kept[m]})]

    def _add(
        self, item: shared.SymbolSeries, volumes: dict[int, float], reference_start: int,
        reference: array[float],
    ) -> None:
        columns = [_column(item, n) for n in range(5)]
        start = item.candles[0].time_ms // HOUR_MS
        funding = sorted(item.funding, key=lambda point: point.time_ms)
        lane = Lane(
            item.symbol, start, *columns[:4], [point.time_ms for point in funding],
            [0.0, *itertools.accumulate(point.rate for point in funding)], volumes)
        number = len(self.lanes)
        self.lanes.append(lane)
        candles = tuple(Candle((start + i) * HOUR_MS, *row)
                        for i, row in enumerate(zip(*columns, strict=True)))
        hourly = shared.SymbolSeries(item.symbol, candles, item.funding, HOUR_MS)
        sets = {(m.weight_set, m.weights) for m in self.models}
        minimums = self.proposal["minimum_scores"]
        for period, rule in self.proposal["periods"].items():
            bars = Bars(hourly, period, {"horizon_intervals": {period: rule["interval"]}})
            size = bars.size
            market = SimpleNamespace(
                closes=reference[start - reference_start + size - 1 :: size])
            lane.atr[period] = array("d", [value or 0.0 for value in bars.atr()])
            spans = [((month - start * HOUR_MS) // (size * HOUR_MS),
                      (panel._next_month(month) - start * HOUR_MS) // (size * HOUR_MS))
                     for month in volumes]
            for side in (1, -1):
                parts = contest.score_parts(bars, market, item.funding, side)
                for (name, weights), (first, stop) in itertools.product(sets, spans):
                    before = _score(weights, parts[first - 1])
                    for bar in range(first, min(stop, len(parts))):
                        score = _score(weights, parts[bar])
                        if score is not None and before is not None and score > before:
                            for minimum in minimums:
                                if before < minimum <= score:
                                    self.wishes.setdefault(
                                        (name, float(minimum), period, side), []
                                    ).append(Wish(start + (bar + 1) * size, score, number, side))
                        before = score

    def of(self, model: contest.Model) -> list[Wish]:
        rows = [self.wishes.get((model.weight_set, model.minimum, model.period, side), [])
                for side in contest.SIDES[model.sides]]
        return sorted(itertools.chain(*rows), key=lambda w: (w.entry, -w.score, w.lane, -w.side))

    def coins(self, hour: int) -> list[int]:
        return self.months.get(panel.month_start(hour * HOUR_MS), [])

    def twins(self, wishes: Iterable[Wish]) -> list[Wish]:
        """The same wishes later in another coin of that month, so the choice means nothing."""
        rule, output = self.proposal["random_twins"], []
        for wish in wishes:
            # The bar closed just before the entry, so its month is that of the hour before.
            before = self.coins(wish.entry - 1)
            entry = wish.entry + int(rule["delay_hours"])
            later = self.coins(entry - 1)
            if later:
                place = (before.index(wish.lane) + int(rule["coin_offset"])) % len(later)
                output.append(Wish(entry, wish.score, later[place], wish.side))
        output.sort(key=lambda w: (w.entry, -w.score, w.lane, -w.side))
        return output

    def trade(self, wish: Wish, period: str, stop_hour: int) -> Trade | None:
        """Follow one position hour by hour. A stop counts before a target in the same hour."""
        key = (wish.lane, wish.side, wish.entry, period, stop_hour)
        if key not in self._exits:
            self._exits[key] = self._follow(wish, period, stop_hour)
        return self._exits[key]

    def forget_trades(self) -> None:
        self._exits.clear()

    def _follow(self, wish: Wish, period: str, stop_hour: int) -> Trade | None:
        lane, side = self.lanes[wish.lane], wish.side
        first, end = wish.entry - lane.start, min(lane.end, stop_hour) - lane.start
        size = shared.INTERVAL_BARS[self.proposal["periods"][period]["interval"]] // 4
        bar = first // size - 1
        if first >= end or bar < 0 or not (volatility := lane.atr[period][bar]):
            return None
        exits, close = self.proposal["exits"], lane.closes[first - 1]
        risk = side * float(exits["stop_atr14_multiple"]) * volatility
        stop, target = close - risk, close + float(exits["target_r_multiple"]) * risk
        opened = lane.opens[first]
        slip = self.proposal["costs_bps_per_side"]["base"]["slippage"] / 10_000
        if min(stop, target) <= 0 or side * (target - opened * (1 + side * slip)) <= 0:
            return None
        hold = self.proposal["periods"][period]["maximum_holding_hours"]
        adverse, helpful = (lane.lows, lane.highs) if side > 0 else (lane.highs, lane.lows)
        last, price = end - 1, lane.closes[end - 1]
        for hour in range(first, end):
            if side * (lane.opens[hour] - stop) <= 0:
                last, price = hour, lane.opens[hour]
            elif side * (adverse[hour] - stop) <= 0:
                last, price = hour, stop
            elif side * (helpful[hour] - target) >= 0:
                last, price = hour, target
            elif hour - first >= hold:
                last, price = hour, lane.closes[hour]
            else:
                continue
            break
        return Trade(wish.lane, side, wish.entry, lane.start + last, opened, price)

    def trades(self, wishes: Iterable[Wish], period: str, start: int, stop: int) -> Iterator[Trade]:
        """The positions of one rule. A coin has one position per side at a time."""
        busy: dict[tuple[int, int], int] = {}
        for wish in wishes:
            if (not start <= wish.entry < stop
                    or wish.entry <= busy.get((wish.lane, wish.side), -1)):
                continue
            if trade := self.trade(wish, period, stop):
                busy[wish.lane, wish.side] = trade.last
                yield trade

    def account(
        self, trades: Iterable[Trade], start: int, stop: int, cost: Mapping[str, float],
    ) -> Account:
        """Take the trades in order while a place is free, and value the account every day."""
        rules = self.proposal["account_rules"]["signals"]
        fee, slip = cost["fee"] / 10_000, cost["slippage"] / 10_000
        days, share = (stop - start) // DAY_HOURS, rules["position_share_of_equity"]
        profit, invested = [0.0] * days, [0.0] * days
        money, opened = 1.0, Counter()
        running: list[tuple[Trade, float]] = []
        taken: list[tuple[Trade, float]] = []
        parts = dict.fromkeys(("price", "funding", "fees", "slippage"), 0.0)
        for trade in trades:
            money += sum(result for other, result in running if other.last < trade.entry)
            running = [item for item in running if item[0].last >= trade.entry]
            day = (trade.entry - start) // DAY_HOURS
            if (len(running) >= rules["maximum_open_positions"] or money <= 0
                    or opened[day] >= rules["maximum_new_positions_per_day"]
                    or any(other.lane == trade.lane for other, _ in running)):
                continue
            opened[day] += 1
            lane, side, size = self.lanes[trade.lane], trade.side, money * share
            bought = trade.bought * (1 + side * slip)
            sold = trade.sold * (1 - side * slip)
            price = side * (trade.sold / trade.bought - 1)
            result = {
                "price": price, "slippage": side * (sold / bought - 1) - price,
                "fees": -fee * (1 + sold / bought),
                "funding": -side * lane.funding(trade.entry, trade.last + 1)}
            for name, value in result.items():
                parts[name] += share * value
            final = size * sum(result.values())
            final_day = (trade.last - start) // DAY_HOURS
            for number in range(day, final_day):
                close = start + (number + 1) * DAY_HOURS
                profit[number] += size * (
                    side * (lane.closes[close - 1 - lane.start] / bought - 1) - fee
                    - side * lane.funding(trade.entry, close))
                invested[number] += size
            for number in range(final_day, days):
                profit[number] += final
            running.append((trade, final))
            taken.append((trade, final))
        daily, exposure, before = [], [], 1.0
        for value, held in zip(profit, invested, strict=True):
            now = max(0.0, 1.0 + value)
            daily.append(now / before - 1 if before else 0.0)
            exposure.append(held / now if now else 0.0)
            before = now
        return Account(daily, exposure, taken, parts)

    def every_coin(self, start: int, stop: int) -> list[float]:
        """All coins of the month in equal parts, each day, without trading costs."""
        output = []
        for hour in range(start, stop, DAY_HOURS):
            changes = []
            for number in self.coins(hour):
                lane = self.lanes[number]
                close = hour + DAY_HOURS
                if lane.start < hour and close <= lane.end:
                    changes.append(
                        lane.closes[close - 1 - lane.start] / lane.closes[hour - 1 - lane.start]
                        - 1 - lane.funding(hour - 1, close))
            output.append(statistics.fmean(changes) if changes else 0.0)
        return output


def _column(item: shared.SymbolSeries, number: int) -> array[float]:
    return array("d", itertools.chain.from_iterable(c.hours[number::5] for c in item.candles))


def _reference(parts: Sequence[shared.SymbolSeries]) -> tuple[int, array[float], int]:
    """The hourly closes of Bitcoin. Hours without one repeat the close before them."""
    known = {item.candles[0].time_ms // HOUR_MS: _column(item, 3)
             for item in parts if item.symbol == REFERENCE}
    start = min(item.candles[0].time_ms for item in parts) // HOUR_MS
    stop = max(item.candles[-1].time_ms for item in parts) // HOUR_MS + STEP_HOURS
    if min(known, default=stop) != start:
        raise ScoreHistoryError("the history of Bitcoin must start with that of the others")
    closes = array("d")
    for first, values in sorted(known.items()):
        closes.extend([closes[-1]] * (first - start - len(closes)) if closes else ())
        closes.extend(values)
    gap = stop - start - sum(map(len, known.values()))
    closes.extend([closes[-1]] * (stop - start - len(closes)))
    return start, closes, gap


def _score(weights: Sequence[float], parts: contest.Parts) -> float | None:
    if parts is None:
        return None
    return sum(weight * part for weight, part in zip(weights, parts, strict=True))


def _hours(marks: Sequence[int]) -> list[int]:
    return [mark // HOUR_MS for mark in marks]


def _years(daily: Sequence[float], edges: Sequence[int]) -> list[float]:
    return [panel._compound_pct(
        daily[(a - edges[0]) // DAY_HOURS : (b - edges[0]) // DAY_HOURS])
        for a, b in itertools.pairwise(edges)]


def _trades_by_year(account: Account, edges: Sequence[int]) -> list[int]:
    entries = [trade.entry for trade, _ in account.trades]
    return [sum(a <= entry < b for entry in entries) for a, b in itertools.pairwise(edges)]


def select(rows: Sequence[Mapping[str, Any]], limits: Mapping[str, Any]) -> str | None:
    """The one model that may open the later years. The rule is part of the plan."""
    luck = max(row["twin_return_pct"] for row in rows)
    total = {row["model"]: row["total_return_pct"] for row in rows}

    def neighbours(row: Mapping[str, Any]) -> list[float]:
        same = ("weight_set", "period", "sides")
        return [total[other["model"]] for other in rows
                if other["model"] != row["model"] and all(other[k] == row[k] for k in same)]

    passed = [row for row in rows
              if min(row["year_return_pct"]) > 0
              and min(row["year_trades"]) >= limits["minimum_trades_per_year"]
              and row["total_return_pct"] > max(0.0, luck)
              and all(value > 0 for value in neighbours(row))]
    if not passed:
        return None
    return max(passed, key=lambda row: (row["annualized_sharpe"], row["model"]))["model"]


def random_coins_test(
    market: Market, account: Account, period: str, start: int, stop: int,
    cost: Mapping[str, float], *, samples: int, seed: int,
) -> dict[str, Any]:
    """Compare with the same moments and sides in random coins of the same month."""
    observed = statistics.fmean(account.daily)
    draw, better, reached = random.Random(seed), 0, []
    entries = [(trade.entry, trade.side, market.coins(trade.entry - 1))
               for trade, _ in account.trades]
    for _ in range(samples):
        found = (market.trade(Wish(entry, 0.0, draw.choice(coins), side), period, stop)
                 for entry, side, coins in entries)
        value = statistics.fmean(
            market.account((t for t in found if t), start, stop, cost).daily)
        reached.append(value)
        better += value >= observed
    return {"method": "random_coins_at_the_same_moments", "p_value": (better + 1) / (samples + 1),
            "samples": samples, "observed_mean_daily_return": observed,
            "median_random_mean_daily_return": statistics.median(reached)}


def _later_years(
    market: Market, model: contest.Model, edges: Sequence[int], proposal: Mapping[str, Any],
    edge_policy: Mapping[str, Any],
) -> dict[str, Any]:
    """Judge the selected model once on the years that the selection never read."""
    start, stop, limits = edges[0], edges[-1], proposal["limits"]
    costs, periods = proposal["costs_bps_per_side"], proposal["decision"]["periods_per_year"]
    trades = list(market.trades(market.of(model), model.period, start, stop))
    account = market.account(trades, start, stop, costs["base"])
    by_coin: Counter[str] = Counter()
    for trade, result in account.trades:
        by_coin[market.lanes[trade.lane].symbol] += result
    best = sorted(by_coin, key=lambda s: (-by_coin[s], s))[: proposal["gates"]["best_coins_removed"]]
    without_best = panel._compound_pct(market.account(
        [t for t in trades if market.lanes[t.lane].symbol not in best], start, stop,
        costs["base"]).daily)
    stressed = panel._compound_pct(market.account(trades, start, stop, costs["stress"]).daily)
    policy = policy_from_dict(edge_policy)
    alpha = policy.alpha / proposal["strategy"]["versions_on_later_years"]
    bootstrap = stationary_bootstrap_mean_test(
        account.daily, samples=policy.bootstrap_samples,
        mean_block_length=policy.stationary_bootstrap_mean_block_length,
        seed=policy.deterministic_seed + 1)
    coins = random_coins_test(
        market, account, model.period, start, stop, costs["base"],
        samples=policy.permutation_samples, seed=policy.deterministic_seed + 3)
    control = market.every_coin(start, stop)
    total, drawdown = panel._compound_pct(account.daily), shared._drawdown_pct(account.daily)
    sharpe, held = _sharpe(account.daily, periods), _sharpe(control, periods)
    returns, counts = _years(account.daily, edges), _trades_by_year(account, edges)
    checks = {
        "profit_in_every_year": min(returns) > 0,
        "enough_trades_in_every_year": min(counts) >= limits["minimum_trades_per_year"],
        "enough_coins": len(by_coin) >= limits["minimum_held_coins_in_total"],
        "profit_without_best_coins": without_best > 0,
        "profit_after_stress_costs": stressed > 0,
        "mean_return_is_significant": bootstrap["p_value"] <= alpha,
        "choice_of_coins_is_significant": coins["p_value"] <= alpha,
        "better_sharpe_than_always_held": sharpe is not None and sharpe > (held or 0.0),
        "profit_exceeds_drawdown": total > drawdown,
    }
    return {
        "outcome": proposal["strategy"]["outcome_if_passed"] if all(checks.values()) else "REJECT",
        "checks": checks, "alpha_used": alpha, "year_return_pct": returns, "year_trades": counts,
        "year_buy_and_hold_return_pct": _years(control, edges), "total_return_pct": total,
        "total_return_with_stress_costs_pct": stressed,
        "total_return_without_best_coins_pct": without_best, "annualized_sharpe": sharpe,
        "always_held_sharpe": held, "daily_drawdown_pct": drawdown,
        "worst_day_pct": 100 * min(account.daily),
        "average_exposure": statistics.fmean(account.exposure),
        "result_parts_pct": {name: 100 * value for name, value in account.parts.items()},
        "bootstrap": bootstrap,
        "random_coins": coins, "coins_held": len(by_coin), "best_coins": best,
        "contribution_by_coin": dict(sorted(by_coin.items())),
    }


def evaluate(
    *,
    series: Sequence[shared.SymbolSeries],
    proposal: Mapping[str, Any],
    registry_config: Mapping[str, Any],
    edge_policy: Mapping[str, Any],
    strategy_config: Mapping[str, Any],
) -> dict[str, Any]:
    """Select one of the models on the earlier years and test it once on the later ones."""

    data, costs = proposal["data"], proposal["costs_bps_per_side"]["base"]
    if not {item.symbol for item in series} <= {c["symbol"] for c in data["coins"]}:
        raise ScoreHistoryError("a coin is outside the plan")
    marks = [shared.utc_ms(v) for v in proposal["partitions"]["year_boundaries_utc"]]
    if any(item.candles[-1].time_ms >= marks[-1] for item in series):
        raise ScoreHistoryError("later years must not be read")
    split = marks.index(shared.utc_ms(proposal["partitions"]["new_years_start_utc"]))
    learning, later = _hours(marks[: split + 1]), _hours(marks[split:])
    parts = split_at_redenominations(series, float(data["maximum_open_to_previous_close_ratio"]))
    market = Market(parts, proposal)
    if len(market.models) != proposal["strategy"]["settings"]:
        raise ScoreHistoryError("the number of models differs from the plan")
    start, stop, rows = learning[0], learning[-1], []
    for model in market.models:
        wishes = market.of(model)
        account, twin = (market.account(
            market.trades(chosen, model.period, start, stop), start, stop, costs)
            for chosen in (wishes, market.twins(wishes)))
        rows.append({
            "model": model.model_id, "weight_set": model.weight_set, "minimum": model.minimum,
            "period": model.period, "sides": model.sides,
            "year_return_pct": _years(account.daily, learning),
            "year_trades": _trades_by_year(account, learning),
            "total_return_pct": panel._compound_pct(account.daily),
            "annualized_sharpe": _sharpe(account.daily, proposal["decision"]["periods_per_year"]),
            "daily_drawdown_pct": shared._drawdown_pct(account.daily),
            "result_parts_pct": {name: 100 * value for name, value in account.parts.items()},
            "twin_return_pct": panel._compound_pct(twin.daily),
        })
    chosen_id = select(rows, proposal["limits"])
    market.forget_trades()
    result = None if chosen_id is None else _later_years(
        market, next(m for m in market.models if m.model_id == chosen_id), later, proposal,
        edge_policy)
    return {
        "schema": "qookey-score-models-history-report-v0.1",
        "provider": data["provider"],
        "relabeled_as_pionex": False,
        "coverage": {
            "coins_with_candles": len({item.symbol for item in series}),
            "coins_traded_in_some_month": len({lane.symbol for lane in market.lanes}),
            "splits_at_a_new_price_unit": len(parts) - len(series),
            "bitcoin_hours_without_a_price": market.reference_gap_hours,
            "coins_per_month": {"lowest": min(map(len, market.months.values())),
                                "highest": max(map(len, market.months.values()))},
        },
        "learning_years": {
            "models": rows,
            "best_twin_return_pct": max(row["twin_return_pct"] for row in rows),
            "models_with_profit": sum(row["total_return_pct"] > 0 for row in rows),
            "every_coin_year_return_pct": _years(market.every_coin(start, stop), learning),
        },
        "selected_model": chosen_id,
        "later_years_opened": result is not None,
        "result": result,
        "outcome": result["outcome"] if result else "REJECT",
        "authority": {name: False for name in proposal["authority"]},
    }
