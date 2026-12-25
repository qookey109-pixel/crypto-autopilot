"""Hold one coin on two exchanges, short where funding is higher and long where it is lower.

Every perpetual pays its own funding, so the same coin can cost more to hold on one exchange
than on another. Equal and opposite positions cancel the price and keep the difference. Earlier
plans hedged with spot on the same exchange and earned the whole rate. This one earns only the
gap between two rates, which can exist while funding itself is low. The rules for entry, exit
and slots are those of the funding portfolio. The result is never a Pionex result.
"""

from __future__ import annotations

import statistics
import time
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from itertools import accumulate, product
from typing import Any

from crypto_autopilot.lineage import sha256_json
from crypto_autopilot.research import daily_breakout_earlier_years_v0_1 as fixed
from crypto_autopilot.research import funding_portfolio_v0_1 as portfolio
from crypto_autopilot.research import pionex_all_coin_evaluation_v0_1 as panel
from crypto_autopilot.research import trend_family_evaluation_v0_1 as shared
from crypto_autopilot.strategy_edge_validation import (
    policy_from_dict,
    stationary_bootstrap_mean_test,
)

HOUR_MS, DAY_MS = 60 * 60_000, panel.DAY_MS
STEP_MS, STEPS = 8 * HOUR_MS, 3  # The second exchange serves candles of 8 hours since 2023.
MERGED = STEP_MS // panel.STEP_MS
START_EQUITY = 1.0


class VenueFundingGapError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class Bar:
    open: float
    high: float
    low: float
    close: float
    volume: float = 0.0


@dataclass(frozen=True, slots=True)
class Venue:
    """One coin on the second exchange. Funding holds the time and rate of each payment."""

    bars: Mapping[int, Bar]
    funding: Sequence[tuple[int, float]]


@dataclass(frozen=True, slots=True)
class Setting:
    setting_id: str
    lookback_days: int
    entry_yearly_rate: float
    exit_yearly_rate: float


def settings(proposal: Mapping[str, Any]) -> tuple[Setting, ...]:
    grid = proposal["strategy"]["parameters"]
    names = ("lookback_days", "entry_yearly_rate", "exit_yearly_rate")
    if set(grid) != set(names):
        raise VenueFundingGapError("the settings differ from the plan")
    found = []
    for values in product(*(grid[name] for name in names)):
        parameters = dict(zip(names, values, strict=True))
        digest = sha256_json({"family": "venue_funding_gap", "parameters": parameters})
        found.append(Setting(f"vg-{digest[:12]}", **parameters))
    if len(found) != proposal["strategy"]["settings"]:
        raise VenueFundingGapError("the number of settings differs from the plan")
    return tuple(found)


class Pair:
    """One unbroken stretch of a coin on the first exchange, with its second market."""

    def __init__(self, coin: panel.Coin, venue: Venue, rules: Mapping[str, Any]):
        candles = coin.series.candles
        self.symbol, self.months, self.rules = coin.series.symbol, coin.months, rules
        self.first = candles[0].time_ms
        self.days = len(candles) // panel.DAY_BARS
        self.bars = []
        for i in range(0, self.days * panel.DAY_BARS, MERGED):
            group = candles[i : i + MERGED]
            self.bars.append(Bar(
                group[0].open, max(c.high for c in group), min(c.low for c in group),
                group[-1].close, sum(c.volume for c in group),
            ))
        self.other = [
            venue.bars.get(self.first + i * STEP_MS) for i in range(self.days * STEPS)
        ]
        self.rates, self.paid, self.counts = [], [], []
        for payments, bars in (
            ([(p.time_ms, p.rate) for p in coin.series.funding], self.bars),
            (venue.funding, self.other),
        ):
            rates, counts = [0.0] * self.days, [0] * self.days
            paid = [0.0] * len(bars)
            for moment, rate in payments:
                since = moment - self.first
                if not 0 <= since < self.days * DAY_MS:
                    continue
                rates[since // DAY_MS] += rate
                counts[since // DAY_MS] += 1
                # A payment at the first moment of a candle belongs to the holder before it.
                step = (since - 1) // STEP_MS
                if step >= 0 and (bar := bars[step]) is not None:
                    paid[step] += rate * bar.open
            self.rates.append([0.0, *accumulate(rates)])
            self.counts.append(counts)
            self.paid.append(paid)
        self.volumes = []
        for day in range(self.days):
            bars_of_day = self.other[day * STEPS : (day + 1) * STEPS]
            whole = None not in bars_of_day
            self.volumes.append(sum(b.volume * b.close for b in bars_of_day) if whole else None)

    def gap(self, day: int, lookback: int) -> float | None:
        """Funding of the second exchange above the first, over the closed days before this one.

        Scaled to a year. Nothing is known when one of the days misses too many payments.
        """

        if day < lookback or day > self.days:
            return None
        fewest = (1, int(self.rules["minimum_hourly_payments_per_day"]))
        for counts, minimum in zip(self.counts, fewest, strict=True):
            if min(counts[day - lookback : day]) < minimum:
                return None
        first, second = (sums[day] - sums[day - lookback] for sums in self.rates)
        return (second - first) / lookback * 365

    def tradable(self, day: int) -> bool:
        """Known at this day's open: both markets trade, at one price and with enough volume."""

        window = int(self.rules["second_venue_volume_median_days"])
        if not window <= day < self.days or self.other[day * STEPS] is None:
            return False
        if panel.month_start(self.first + day * DAY_MS) not in self.months:
            return False
        volumes = self.volumes[day - window : day]
        if None in volumes:
            return False
        if statistics.median(volumes) < float(
            self.rules["second_venue_minimum_median_daily_volume_usd"]
        ):
            return False
        one, two = self.bars[day * STEPS - 1].close, self.other[day * STEPS - 1].close
        return abs(two / one - 1) <= float(self.rules["maximum_price_gap_at_entry"])


@dataclass(slots=True)
class Stay:
    """One coin in one slot. The parts are shares of the slot at the entry and add up."""

    symbol: str
    first_day: int  # Counted from the start of the pair.
    side: int  # 1 is short on the second exchange, -1 is short on the first.
    daily: list[float] = field(default_factory=list)
    held: list[float] = field(default_factory=list)  # Share of the day with a position.
    funding: float = 0.0
    price_gap: float = 0.0
    costs: float = 0.0
    liquidated: bool = False
    rebalances: int = 0

    @property
    def result(self) -> float:
        return self.funding + self.price_gap - self.costs


class _Legs:
    """Two margin accounts of one slot. The first belongs to the first exchange."""

    def __init__(self, stay: Stay, cost: Mapping[str, float], rules: Mapping[str, Any]):
        self.stay = stay
        self.signs = (stay.side, -stay.side)
        self.rates = (
            (float(cost["fee"]) + float(cost["slippage"])) / 10_000,
            (float(cost["second_fee"]) + float(cost["second_slippage"])) / 10_000,
        )
        self.lost_share = float(rules["margin_share_lost_at_liquidation"])
        self.margin = [START_EQUITY / 2, START_EQUITY / 2]
        self.start = [0.0, 0.0]
        self.units, self.reference, self.last = 0.0, 0.0, (0.0, 0.0)

    @property
    def equity(self) -> float:
        return sum(self.margin)

    def _pay(self, units: float, prices: Sequence[float]) -> None:
        for leg, price in enumerate(prices):
            cost = units * price * self.rates[leg]
            self.margin[leg] -= cost
            self.stay.costs += cost

    def _balance(self, prices: Sequence[float]) -> None:
        """Half of the money goes to each exchange, and each leg is as large as its margin."""

        half = self.equity / 2
        self.margin, self.start = [half, half], [half, half]
        self.units, self.reference = half / max(prices), prices[0]

    def open(self, prices: tuple[float, float]) -> None:
        self._pay(self.equity / 2 / max(prices), prices)
        self._balance(prices)
        self.last = prices

    def rebalance(self, prices: tuple[float, float]) -> None:
        self._pay(abs(self.equity / 2 / max(prices) - self.units), prices)
        self._balance(prices)
        self.stay.rebalances += 1

    def move(self, prices: tuple[float, float]) -> None:
        for leg, sign in enumerate(self.signs):
            change = sign * self.units * (prices[leg] - self.last[leg])
            self.margin[leg] += change
            self.stay.price_gap += change
        self.last = prices

    def receive(self, paid: Sequence[float]) -> None:
        """`paid` is what one coin of a long position pays on each exchange."""

        for leg, sign in enumerate(self.signs):
            amount = -sign * self.units * paid[leg]
            self.margin[leg] += amount
            self.stay.funding += amount

    def broken(self, bars: Sequence[Bar]) -> int | None:
        """The leg whose margin runs out inside this candle, or nothing."""

        for leg, sign in enumerate(self.signs):
            worst = bars[leg].low if sign > 0 else bars[leg].high
            left = self.margin[leg] + sign * self.units * (worst - self.last[leg])
            if left <= (1 - self.lost_share) * self.start[leg]:
                return leg
        return None

    def close(self, *, discount: float = 0.0) -> None:
        self._pay(self.units, self.last)
        loss = discount * self.units * max(self.last)
        self.margin[0] -= loss
        self.stay.costs += loss
        self.units = 0.0

    def liquidate(self, leg: int, closes: tuple[float, float]) -> None:
        """One leg loses all of its margin. The other is closed at the end of the candle."""

        self.move(closes)
        self.stay.price_gap -= self.margin[leg]
        self.margin[leg] = 0.0
        other = 1 - leg
        cost = self.units * closes[other] * self.rates[other]
        self.margin[other] -= cost
        self.stay.costs += cost
        self.units, self.stay.liquidated = 0.0, True


def stay(
    pair: Pair,
    day: int,
    side: int,
    end: int,
    cost: Mapping[str, float],
    *,
    exit_yearly_rate: float | None,
    lookback: int = 0,
) -> Stay:
    """Open both legs at this day's open and hold them until the gap is gone.

    `end` is the day after the last one. Without an exit rate the pair is held to the end.
    """

    rules, found = pair.rules, Stay(pair.symbol, day, side)
    legs = _Legs(found, cost, rules)
    limit, discount = float(rules["rebalance_move"]), float(rules["missing_market_discount"])
    value = START_EQUITY
    for today in range(day, end):
        held, closed = 0, False
        if today >= pair.days or pair.other[today * STEPS] is None:
            legs.close(discount=discount)  # One of the markets is gone.
            closed = True
        for step in range(today * STEPS, (today + 1) * STEPS):
            if closed:
                break
            one, two = pair.bars[step], pair.other[step]
            missing = two is None
            if missing:  # No trade is possible there, so its last price stays.
                two = Bar(*[legs.last[1]] * 4)
            opens = (one.open, two.open)
            if step == day * STEPS:
                legs.open(opens)
            else:
                legs.move(opens)
                if step == today * STEPS and exit_yearly_rate is not None:
                    gap = pair.gap(today, lookback)
                    if gap is None or side * gap < exit_yearly_rate:
                        legs.close()
                        closed = True
                        break
                if abs(one.open / legs.reference - 1) >= limit and not missing:
                    legs.rebalance(opens)
            held += 1
            broken = legs.broken((one, two))
            if broken is not None:
                legs.liquidate(broken, (one.close, two.close))
                closed = True
                break
            legs.move((one.close, two.close))
            legs.receive([paid[step] for paid in pair.paid])
        if not closed and today == end - 1:
            legs.close()
        if legs.equity <= 0:
            raise VenueFundingGapError("simulated equity is not positive")
        found.daily.append(legs.equity / value - 1)
        found.held.append(held / STEPS)
        value = legs.equity
        if closed:
            break
    return found


@dataclass(slots=True)
class Year:
    account: portfolio.Year
    stays: list[Stay]


def _pair_day(pair: Pair, moment: int) -> int:
    return (moment - pair.first) // DAY_MS


def run_year(
    pairs: Sequence[Pair],
    setting: Setting,
    slots: int,
    start: int,
    end: int,
    cost: Mapping[str, float],
    *,
    without: frozenset[str] = frozenset(),
) -> Year:
    """One account. A free slot takes the coin with the widest gap, in either direction."""

    days = (end - start) // DAY_MS
    account = portfolio.Year([[1.0] * days for _ in range(slots)], [0.0] * days)
    free, held, stays = [0] * slots, [""] * slots, []
    for today in range(days):
        waiting = [n for n in range(slots) if free[n] <= today]
        if not waiting:
            continue
        for n in waiting:
            held[n] = ""
        entries = []
        for i, pair in enumerate(pairs):
            if pair.symbol in held or pair.symbol in without:
                continue
            day = _pair_day(pair, start) + today
            gap = pair.gap(day, setting.lookback_days) if day > 0 else None
            if gap is None or abs(gap) < setting.entry_yearly_rate or not pair.tradable(day):
                continue
            entries.append((-abs(gap), pair.symbol, i, day, 1 if gap > 0 else -1))
        for (_, symbol, i, day, side), n in zip(sorted(entries), waiting):
            found = stay(
                pairs[i], day, side, day + days - today, cost,
                exit_yearly_rate=setting.exit_yearly_rate, lookback=setting.lookback_days,
            )
            stays.append(found)
            # A pair closed at an open frees its slot on that day. A liquidation ends the day.
            closed_at_open = found.held[-1] == 0
            free[n], held[n] = today + len(found.daily) - closed_at_open, symbol
            for k, (value, share) in enumerate(zip(found.daily, found.held, strict=True)):
                account.slots[n][today + k] *= 1 + value
                account.exposure[today + k] += share / slots
    return Year(account, stays)


def always_short_the_second(
    pairs: Sequence[Pair], start: int, end: int, cost: Mapping[str, float]
) -> list[float]:
    """The control: every tradable coin, always short on the second exchange, in equal parts."""

    days = (end - start) // DAY_MS
    rows: list[list[float]] = [[] for _ in range(days)]
    for pair in pairs:
        base, today = _pair_day(pair, start), 0
        while today < days:
            if not pair.tradable(base + today):
                today += 1
                continue
            found = stay(pair, base + today, 1, base + days, cost, exit_yearly_rate=None)
            for k, value in enumerate(found.daily):
                rows[today + k].append(value)
            today += len(found.daily)
    return [statistics.fmean(row) if row else 0.0 for row in rows]


def _coverage(pairs: Sequence[Pair], start: int, end: int) -> dict[str, Any]:
    counts = [
        sum(pair.tradable(_pair_day(pair, moment)) for pair in pairs)
        for moment in range(start, end, 30 * DAY_MS)
    ]
    return {"fewest": min(counts), "median": statistics.median(counts), "most": max(counts)}


def evaluate(
    *,
    series: Sequence[shared.SymbolSeries],
    second_venue: Mapping[str, Venue],
    proposal: Mapping[str, Any],
    registry_config: Mapping[str, Any],
    edge_policy: Mapping[str, Any],
    strategy_config: Mapping[str, Any],
) -> dict[str, Any]:
    """Test all settings together once, each with an equal share. Nothing is selected."""

    data, gates, rules = proposal["data"], proposal["gates"], proposal["rules"]
    if not {item.symbol for item in series} <= {c["symbol"] for c in data["coins"]}:
        raise VenueFundingGapError("a coin is outside the plan")
    edges = [shared.utc_ms(v) for v in proposal["partitions"]["year_boundaries_utc"]]
    folds = tuple(zip(edges, edges[1:]))
    if any(item.candles[-1].time_ms >= edges[-1] for item in series) or any(
        moment >= edges[-1]
        for venue in second_venue.values()
        for moment in (*venue.bars, *(t for t, _ in venue.funding))
    ):
        raise VenueFundingGapError("later years must not be read")
    parts = fixed.split_at_redenominations(
        [portfolio.on_the_minute(item) for item in series],
        float(data["maximum_open_to_previous_close_ratio"]),
    )
    pairs = [
        Pair(coin, second_venue[coin.series.symbol], rules)
        for coin in panel.eligible_coins(parts, proposal["eligibility"])
        if coin.series.symbol in second_venue
    ]
    members, costs = settings(proposal), proposal["costs_bps_per_side"]
    slots = int(proposal["strategy"]["slots"])

    def run(cost: str = "base", without: frozenset[str] = frozenset()) -> list[list[Year]]:
        return [
            [run_year(pairs, s, slots, *fold, costs[cost], without=without) for fold in folds]
            for s in members
        ]

    def daily(rows: Sequence[Sequence[Year]]) -> list[tuple[float, ...]]:
        return [
            fixed._mean([years[f].account.daily() for years in rows]) for f in range(len(folds))
        ]

    base = run()
    by_year = daily(base)
    joined = fixed._joined(by_year)
    returns = [panel._compound_pct(year) for year in by_year]
    trades = [
        sum(len(years[f].stays) for years in base) / len(members) for f in range(len(folds))
    ]
    every = [s for years in base for year in years for s in year.stays]
    share = slots * len(members)
    by_coin: dict[str, dict[str, float]] = {}
    for item in every:
        row = by_coin.setdefault(item.symbol, {"trades": 0.0, "net_result_usd": 0.0})
        row["trades"] += 1 / len(members)
        row["net_result_usd"] += item.result * 10_000 / share
    breadth = panel._breadth(by_coin, gates["minimum_trades_per_judged_coin"])
    best = sorted(by_coin, key=lambda s: (-by_coin[s]["net_result_usd"], s))[
        : gates["best_coins_removed"]
    ]
    trimmed = panel._compound_pct(fixed._joined(daily(run(without=frozenset(best)))))
    stressed = panel._compound_pct(fixed._joined(daily(run("stress"))))
    control = [always_short_the_second(pairs, *fold, costs["base"]) for fold in folds]
    interest = [
        portfolio.dollar_interest(proposal["dollar_interest"]["yearly"], *fold) for fold in folds
    ]
    policy = policy_from_dict(edge_policy)
    alpha = policy.alpha / proposal["strategy"]["versions_on_these_years"]
    bootstrap = stationary_bootstrap_mean_test(
        joined,
        samples=policy.bootstrap_samples,
        mean_block_length=policy.stationary_bootstrap_mean_block_length,
        seed=policy.deterministic_seed + 1,
    )
    total, drawdown = panel._compound_pct(joined), shared._drawdown_pct(joined)
    always, idle = (panel._compound_pct(fixed._joined(rows)) for rows in (control, interest))
    checks = {
        "profit_in_every_year": min(returns) > 0,
        "enough_trades_in_every_year": min(trades) >= gates["minimum_trades_per_year"],
        "enough_coins": breadth["coins_judged"] >= gates["minimum_judged_coins"],
        "most_coins_profit": breadth["share"] >= gates["minimum_share_of_coins_with_profit"],
        "profit_without_best_coins": trimmed > 0,
        "profit_after_stress_costs": stressed > 0,
        "mean_return_is_significant": bootstrap["p_value"] <= alpha,
        "better_than_always_hedged": total > always,
        "better_than_dollar_interest": total > idle,
        "profit_exceeds_drawdown": total > drawdown,
    }
    outcome = proposal["strategy"]["outcome_if_passed"] if all(checks.values()) else "REJECT"
    lengths = [sum(s.held) for s in every]
    return {
        "schema": "qookey-venue-funding-gap-report-v0.1",
        "provider": data["provider"],
        "second_provider": data["second_venue"]["provider"],
        "relabeled_as_pionex": False,
        "coverage": {
            "coins_with_candles": len({item.symbol for item in series}),
            "coins_on_both_exchanges": len({pair.symbol for pair in pairs}),
            "splits_at_a_new_price_unit": len(parts) - len(series),
            "tradable_by_year": [_coverage(pairs, *fold) for fold in folds],
        },
        "settings": {
            s.setting_id: {
                "lookback_days": s.lookback_days,
                "entry_yearly_rate": s.entry_yearly_rate,
                "exit_yearly_rate": s.exit_yearly_rate,
            }
            for s in members
        },
        "setting_year_return_pct": {
            s.setting_id: [panel._compound_pct(year.account.daily()) for year in years]
            for s, years in zip(members, base, strict=True)
        },
        "result": {
            "outcome": outcome,
            "checks": checks,
            "alpha_used": alpha,
            "year_return_pct": returns,
            "year_trades_per_setting": trades,
            "total_return_pct": total,
            "total_return_with_stress_costs_pct": stressed,
            "total_return_without_best_coins_pct": trimmed,
            "always_hedged_year_return_pct": [panel._compound_pct(row) for row in control],
            "always_hedged_total_return_pct": always,
            "dollar_interest_total_return_pct": idle,
            "annualized_sharpe": fixed._sharpe(joined, proposal["decision"]["periods_per_year"]),
            "daily_drawdown_pct": drawdown,
            "worst_day_pct": 100 * min(joined),
            # Both legs together, as a share of the account.
            "average_exposure": statistics.fmean(
                value for years in base for year in years for value in year.account.exposure
            ),
            "average_days_held": statistics.fmean(lengths) if lengths else 0.0,
            "share_of_trades_short_on_the_second_exchange": (
                sum(s.side > 0 for s in every) / len(every) if every else 0.0
            ),
            # Parts of a 10,000 USD account in all years, before any compounding.
            "result_parts": {
                "funding_usd": sum(s.funding for s in every) * 10_000 / share,
                "price_gap_usd": sum(s.price_gap for s in every) * 10_000 / share,
                "costs_usd": sum(s.costs for s in every) * 10_000 / share,
                "liquidations": sum(s.liquidated for s in every) / len(members),
            },
            "bootstrap": bootstrap,
            "breadth": breadth,
            "best_coins": best,
            "by_coin": by_coin,
        },
        "outcome": outcome,
        "authority": {name: False for name in proposal["authority"]},
    }


class _Paced:
    """Count requests and keep their weight under the plan's limit for one minute."""

    def __init__(
        self,
        post: Callable[[Mapping[str, Any]], Any],
        source: Mapping[str, Any],
        sleep: Callable[[float], None],
        clock: Callable[[], float],
    ):
        self.post, self.sleep, self.clock = post, sleep, clock
        self.maximum = int(source["maximum_requests"])
        self.per_minute = float(source["weight_per_minute"])
        self.requests, self.ready = 0, clock()

    def __call__(self, body: Mapping[str, Any], rows_per_weight: int) -> list[dict[str, Any]]:
        if self.requests >= self.maximum:
            raise VenueFundingGapError("request limit reached")
        self.sleep(max(0.0, self.ready - self.clock()))
        self.requests += 1
        rows = self.post(body)
        if not isinstance(rows, list):
            raise VenueFundingGapError("the second exchange did not answer with rows")
        weight = 20 + len(rows) / rows_per_weight + 1
        self.ready = max(self.ready, self.clock()) + weight * 60 / self.per_minute
        return rows


def _funding(
    ask: _Paced, name: str, start: int, end: int, tolerance: int
) -> Iterator[tuple[int, float]]:
    """Every hourly payment, at its full hour. The records are up to some seconds late.

    A record far from a full hour, or a second one for the same hour, is left out. The hour
    then counts as missing, and too many of those stop the run.
    """

    cursor, before = start, -1
    while cursor < end:
        page = ask(
            {"type": "fundingHistory", "coin": name, "startTime": cursor, "endTime": end - 1}, 20
        )
        for row in page:
            moment = (int(row["time"]) + HOUR_MS // 2) // HOUR_MS * HOUR_MS
            if abs(moment - int(row["time"])) > tolerance or not before < moment < end:
                continue
            before = moment
            yield moment, float(row["fundingRate"])
        if len(page) < 500:
            return
        cursor = int(page[-1]["time"]) + 1


def load_second_venue(
    post: Callable[[Mapping[str, Any]], Any],
    data: Mapping[str, Any],
    rules: Mapping[str, Any],
    *,
    sleep: Callable[[float], None] = time.sleep,
    clock: Callable[[], float] = time.monotonic,
) -> tuple[dict[str, Venue], dict[str, Any]]:
    """Read candles of every planned coin, and funding from the first day it could be traded.

    A coin that never reaches the volume limit cannot be traded, so its funding is not read.
    """

    source = data["second_venue"]
    start, end = shared.utc_ms(source["start_utc"]), shared.utc_ms(data["end_exclusive_utc"])
    ask = _Paced(post, source, sleep, clock)
    window = int(rules["second_venue_volume_median_days"])
    limit = float(rules["second_venue_minimum_median_daily_volume_usd"])
    output, receipts, missing = {}, [], 0
    for coin in data["coins"]:
        name = source["names"].get(coin["symbol"], coin["symbol"].removesuffix("USDT"))
        rows = ask({"type": "candleSnapshot", "req": {
            "coin": name, "interval": "8h", "startTime": start, "endTime": end - 1,
        }}, 60)
        bars: dict[int, Bar] = {}
        for row in rows:
            moment = int(row["t"])
            if not start <= moment < end:
                continue
            bar = Bar(*(float(row[key]) for key in ("o", "h", "l", "c", "v")))
            if moment % STEP_MS or moment in bars:
                raise VenueFundingGapError(f"unusable candle time: {name}")
            if bar.low > 0 and bar.high >= max(bar.open, bar.close, bar.low):
                bars[moment] = bar
        volumes: dict[int, float] = {}
        for moment, bar in bars.items():
            day = moment // DAY_MS
            volumes[day] = volumes.get(day, 0.0) + bar.volume * bar.close
        days = sorted(volumes)
        ready = [
            days[i] for i in range(window, len(days))
            if statistics.median(volumes[d] for d in days[i - window : i]) >= limit
        ]
        if not ready:
            receipts.append({"symbol": coin["symbol"], "name": name, "candles": len(bars),
                             "funding_rows": 0})
            continue
        since = max(
            shared.utc_ms(source["funding_start_utc"]),
            (ready[0] - int(rules["funding_days_before_first_trade"])) * DAY_MS,
        )
        until = min(end, (days[-1] + 1) * DAY_MS)
        funding = list(_funding(
            ask, name, since, until, int(source["funding_timestamp_tolerance_ms"])
        ))
        # The first listing hours of a coin have no payment, so count from the first one.
        if funding:
            missing += (until - funding[0][0]) // HOUR_MS - len(funding)
        output[coin["symbol"]] = Venue(bars, funding)
        receipts.append({"symbol": coin["symbol"], "name": name, "candles": len(bars),
                         "funding_rows": len(funding)})
    paid = sum(len(v.funding) for v in output.values())
    if missing > (missing + paid) * float(source["maximum_missing_payment_share"]):
        raise VenueFundingGapError(f"{missing} hourly payments are missing")
    return output, {
        "provider": source["provider"],
        "requests": ask.requests,
        "coins": receipts,
        "coins_with_enough_volume": len(output),
        "missing_payments": missing,
        "payments": paid,
        "rows_sha256": sha256_json([
            [s, [[t, b.open, b.high, b.low, b.close, b.volume] for t, b in v.bars.items()],
             [list(p) for p in v.funding]]
            for s, v in output.items()
        ]),
    }
