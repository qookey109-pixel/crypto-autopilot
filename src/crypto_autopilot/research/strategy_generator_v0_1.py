"""Draw new strategy ideas from a fixed list and screen them on synthetic candles.

No real price reaches this module, so screening cannot pick an idea because it
happened to do well in the past. Every drawn idea stays in the ledger with the
reason it stopped. Submitted candidates still need the real-history evaluation.
"""

from __future__ import annotations

import itertools
import math
import random
import statistics
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Any

from crypto_autopilot.backtest import FundingPoint, LongTradePlan
from crypto_autopilot.lineage import sha256_json
from crypto_autopilot.models import Candle
from crypto_autopilot.research import price_family_evaluation_v0_2 as price
from crypto_autopilot.research import trend_family_evaluation_v0_1 as shared
from crypto_autopilot.risk import RiskConfig
from crypto_autopilot.strategy_research_loop import StrategyCandidate
from crypto_autopilot.technical import (
    _ema,
    _macd_series,
    _rolling_population_stddev,
    _rolling_sma,
    _rsi_wilder,
    _true_ranges,
    _wilder,
)

FUNDING_STEP_MS = 8 * 60 * 60_000
SYNTHETIC_START_MS = shared.utc_ms("2001-01-01T00:00:00Z")
LEDGER_SCHEMA = "qookey-generated-strategy-ledger-v0.1"
Values = tuple[float | None, ...]


class StrategyGenerationError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class Idea:
    trigger: str
    filter: str
    horizon: str
    exit: str

    @property
    def family(self) -> str:
        """The rule without its horizon, as evaluation reports name it."""

        return f"{self.trigger}/{self.filter}/{self.exit}"

    @property
    def key(self) -> str:
        return f"{self.trigger}/{self.filter}/{self.horizon}/{self.exit}"


class Bars:
    """Closed bars of one interval. Each indicator is calculated once."""

    def __init__(
        self,
        series: shared.SymbolSeries,
        horizon: str,
        rules: Mapping[str, Any],
        known: int | None = None,
    ):
        """Read a whole series, or only its first `known` candles."""

        self.symbol = series.symbol
        self.step_ms = series.step_ms
        self.size = series.bars_in(rules["horizon_intervals"][horizon])
        self.candles = shared.aggregate(series.candles[:known], self.size)
        self.closes = tuple(c.close for c in self.candles)
        self.volumes = tuple(c.volume for c in self.candles)
        self._cache: dict[tuple[Any, ...], Any] = {}

    def _get(self, key: tuple[Any, ...], build: Callable[[], Any]) -> Any:
        if key not in self._cache:
            self._cache[key] = build()
        return self._cache[key]

    def ema(self, window: int) -> Values:
        return self._get(("ema", window), lambda: _ema(self.closes, window))

    def atr(self, window: int = 14) -> Values:
        return self._get(("atr", window), lambda: _wilder(_true_ranges(self.candles), window))

    def rsi(self, window: int) -> Values:
        return self._get(("rsi", window), lambda: _rsi_wilder(self.closes, window))

    def macd(self, fast: int, slow: int) -> Values:
        return self._get(
            ("macd", fast, slow),
            lambda: _macd_series(self.closes, fast_period=fast, slow_period=slow)[2],
        )

    def band(self, window: int) -> tuple[Values, Values]:
        """Upper Bollinger band and band width as a fraction of the average."""

        def build() -> tuple[Values, Values]:
            mean = _rolling_sma(self.closes, window)
            deviation = _rolling_population_stddev(self.closes, window)
            pairs = [(m, d) if m and d is not None else None for m, d in zip(mean, deviation)]
            return (
                tuple(p and p[0] + 2 * p[1] for p in pairs),
                tuple(p and 4 * p[1] / p[0] for p in pairs),
            )

        return self._get(("band", window), build)

    def volume_z(self, window: int = 20) -> Values:
        """Volume of each bar against the bars before it."""

        def build() -> Values:
            mean = _rolling_sma(self.volumes, window)
            deviation = _rolling_population_stddev(self.volumes, window)
            return (None,) + tuple(
                (v - m) / d if m is not None and d else None
                for v, m, d in zip(self.volumes[1:], mean, deviation)
            )

        return self._get(("volume_z", window), build)

    def calm(self) -> tuple[bool | None, ...]:
        def build() -> tuple[bool | None, ...]:
            level = [a / c if a is not None else None for a, c in zip(self.atr(), self.closes)]
            known = tuple(v for v in level if v is not None)
            skipped = len(level) - len(known)
            mean = (None,) * skipped + _rolling_sma(known, 200)
            return tuple(None if m is None else v < m for v, m in zip(level, mean))

        return self._get(("calm",), build)


def _starts(state: Sequence[bool | None]) -> Iterator[int]:
    """Bars where a condition becomes true after a bar where it was false."""

    for i in range(1, len(state)):
        if state[i] is True and state[i - 1] is False:
            yield i


def _above(left: Sequence[float | None], right: Sequence[float | None]) -> list[bool | None]:
    return [None if a is None or b is None else a > b for a, b in zip(left, right)]


def _signals(bars: Bars, trigger: str, p: Mapping[str, Any]) -> Iterator[int]:
    closes, atr = bars.closes, bars.atr()
    if trigger == "momentum":
        lag = int(p["lookback"])
        yield from _starts(
            [
                None
                if i < lag or atr[i] is None
                else closes[i] - closes[i - lag] > p["strength_atr"] * atr[i]
                for i in range(len(closes))
            ]
        )
    elif trigger == "macd_turn":
        histogram = bars.macd(int(p["fast"]), int(p["slow"]))
        yield from _starts([None if h is None else h > 0 for h in histogram])
    elif trigger == "trend_pullback":
        fast, slow = bars.ema(int(p["fast"])), bars.ema(int(p["slow"]))
        rising = _above(fast, slow)
        yield from (i for i in _starts(_above(closes, fast)) if rising[i])
    elif trigger == "squeeze_release":
        upper, width = bars.band(int(p["band_window"]))
        rank = int(p["squeeze_fraction"] * 100)
        for i in _starts(_above(closes, upper)):
            if i < 105 or width[i - 105] is None:
                continue
            # The breakout bar itself widens the band, so only earlier bars count.
            limit = sorted(width[i - 100 : i])[rank - 1]
            if min(width[i - 5 : i]) <= limit:
                yield i
    elif trigger == "volume_thrust":
        volume = bars.volume_z()
        for i, candle in enumerate(bars.candles):
            if atr[i] is None or volume[i] is None:
                continue
            if (
                candle.close - candle.open >= p["body_atr"] * atr[i]
                and volume[i] >= p["volume_z"]
            ):
                yield i
    elif trigger == "volatility_expansion":
        short, base, trend = bars.atr(7), bars.atr(int(p["base_window"])), bars.ema(50)
        grown = [
            None if s is None or b is None else s > p["expansion"] * b
            for s, b in zip(short, base)
        ]
        up = _above(closes, trend)
        yield from (i for i in _starts(grown) if up[i])
    elif trigger == "rsi_recovery":
        rsi = bars.rsi(int(p["rsi_window"]))
        yield from _starts([None if r is None else r > p["oversold"] for r in rsi])
    elif trigger == "range_bounce":
        window = int(p["range_window"])
        outside: list[bool | None] = [None] * len(closes)
        for i in range(window, len(closes)):
            earlier = bars.candles[i - window : i]
            low, high = min(c.low for c in earlier), max(c.high for c in earlier)
            outside[i] = closes[i] > low + p["zone"] * (high - low)
        yield from _starts(outside)
    else:
        raise StrategyGenerationError(f"unknown trigger {trigger}")


def _allowed(bars: Bars, name: str, i: int) -> bool:
    if name == "none":
        return True
    if name == "long_trend":
        average = bars.ema(200)[i]
        return average is not None and bars.closes[i] > average
    if name in ("calm", "active"):
        calm = bars.calm()[i]
        return calm is not None and calm == (name == "calm")
    raise StrategyGenerationError(f"unknown filter {name}")


def plans_from_bars(
    bars: Bars, candidate: StrategyCandidate, rules: Mapping[str, Any]
) -> tuple[LongTradePlan, ...]:
    trigger, condition, exit_name = candidate.family.split("/")
    exits = rules["exits"][exit_name]
    stop_multiple = float(exits["stop_atr14_multiple"])
    target_multiple = stop_multiple * float(exits["target_r_multiple"])
    atr = bars.atr()
    plans = []
    for i in _signals(bars, trigger, dict(candidate.parameters)):
        volatility = atr[i]
        if not volatility or not _allowed(bars, condition, i):
            continue
        stop = bars.closes[i] - stop_multiple * volatility
        if stop <= 0:
            continue
        opened = bars.candles[i].time_ms
        plans.append(
            LongTradePlan(
                plan_id=f"{candidate.candidate_id}:{bars.symbol}:{opened}",
                symbol=bars.symbol,
                # The last candle inside the signal bar. Entry is the next open.
                signal_time_ms=opened + (bars.size - 1) * bars.step_ms,
                stop_price=stop,
                target_price=bars.closes[i] + target_multiple * volatility,
            )
        )
    return tuple(plans)


def build_plans(
    series: shared.SymbolSeries, candidate: StrategyCandidate, rules: Mapping[str, Any]
) -> tuple[LongTradePlan, ...]:
    """Plan builder for the shared evaluation. Uses closed bars only."""

    bars = Bars(series, candidate.horizon, rules)
    return plans_from_bars(bars, candidate, rules)


def candidates_for(idea: Idea, config: Mapping[str, Any]) -> tuple[StrategyCandidate, ...]:
    grid = config["parts"]["triggers"][idea.trigger]["parameter_grid"]
    names = sorted(grid)
    family, prefix = idea.family, config.get("candidate_prefix", "sg-v0-1")
    output = []
    for values in itertools.product(*(grid[name] for name in names)):
        parameters = dict(zip(names, values))
        digest = sha256_json(
            {"family": family, "horizon": idea.horizon, "parameters": parameters}
        )
        output.append(
            StrategyCandidate(
                candidate_id=f"{prefix}-{digest[:16]}",
                family=family,
                horizon=idea.horizon,
                parameters=tuple(parameters.items()),
                hypothesis_sha256=digest,
            )
        )
    if len(output) != config["limits"]["candidates_per_idea"]:
        raise StrategyGenerationError("an idea must have the fixed number of parameter sets")
    return tuple(output)


def _idea(config: Mapping[str, Any], values: Mapping[str, str]) -> Idea:
    if set(values) != {"trigger", "filter", "horizon", "exit"}:
        raise StrategyGenerationError("an idea needs a trigger, filter, horizon and exit")
    parts = config["parts"]
    for name, allowed in (
        ("trigger", parts["triggers"]),
        ("filter", parts["filters"]),
        ("horizon", parts["horizons"]),
        ("exit", parts["exits"]),
    ):
        if values[name] not in allowed:
            raise StrategyGenerationError(f"{name} is not in the fixed list")
    return Idea(**values)


def proposed_idea(config: Mapping[str, Any], proposal: Mapping[str, Any]) -> Idea:
    """Read one feedback proposal. It may only name an idea from the fixed list."""

    evidence = proposal.get("evidence", {})
    if (
        proposal.get("schema") != config["proposals"]["schema"]
        or not str(proposal.get("proposal_id", "")).strip()
        or evidence.get("partition") != config["proposals"]["evidence_partition"]
    ):
        raise StrategyGenerationError("proposal needs an id and UPDATE_ONLY evidence")
    return _idea(config, proposal["hypothesis"])


def draw_ideas(
    config: Mapping[str, Any],
    used: set[str],
    proposals: Sequence[Mapping[str, Any]] = (),
    closed: Sequence[Mapping[str, str]] = (),
) -> list[tuple[Idea, str]]:
    """Return the next ideas in a fixed order. Proposals come first and add no slots."""

    parts, limit = config["parts"], config["limits"]["ideas_drawn_per_batch"]
    shut = {(item["family"], item["horizon"]) for item in closed}
    used = used | set(config.get("tried_on_other_history", ()))

    def usable(idea: Idea) -> bool:
        names = (idea.trigger, idea.family)
        return idea.key not in used and not any((n, idea.horizon) in shut for n in names)

    drawn: dict[Idea, str] = {}
    for proposal in proposals:
        idea = proposed_idea(config, proposal)
        if usable(idea):
            drawn.setdefault(idea, str(proposal["proposal_id"]))
    queues = {}
    for trigger in sorted(parts["triggers"]):
        ideas = (
            Idea(trigger, *rest)
            for rest in itertools.product(parts["filters"], parts["horizons"], parts["exits"])
        )
        ordered = sorted(ideas, key=lambda i: sha256_json([config["seed"], i.key]))
        queues[trigger] = [i for i in ordered if usable(i) and i not in drawn]
    while len(drawn) < limit and any(queues.values()):
        for queue in queues.values():
            if queue and len(drawn) < limit:
                drawn[queue.pop(0)] = "DRAW"
    return list(drawn.items())[:limit]


def synthetic_series(settings: Mapping[str, Any], pattern: str, path: int) -> shared.SymbolSeries:
    """One invented price path. NONE has no pattern that a strategy could use."""

    rng = random.Random(f"{pattern}:{path}")
    steps = int(settings["steps_per_bar"])
    step_ms = int(settings.get("candle_minutes", 15)) * 60_000
    bars_per_day = shared.DAY_MS // step_ms
    per_day = bars_per_day * steps
    daily = float(settings["annual_volatility"]) / math.sqrt(365)
    keep = math.exp(-1 / (settings["volatility_persistence_days"] * bars_per_day))
    spread = float(settings["volatility_of_log_volatility"])
    switch = 1 / (settings["trend_mean_days"] * bars_per_day)
    pull = math.log(2) / (settings["range_half_life_days"] * per_day)
    level = log_volatility = 0.0
    direction = rng.choice((-1, 1))
    candles = []
    for index in range((settings["warmup_days"] + settings["days"]) * bars_per_day):
        log_volatility = keep * log_volatility + spread * math.sqrt(1 - keep**2) * rng.gauss(0, 1)
        # Subtract the mean of the lognormal so that average volatility stays as configured.
        scale = daily * math.exp(log_volatility - spread**2) / math.sqrt(per_day)
        if rng.random() < switch:
            direction = -direction
        drift = direction * settings["trend_daily_sharpe"] * daily / per_day
        points = [level]
        for _ in range(steps):
            move = scale * rng.gauss(0, 1) - scale**2 / 2
            if pattern == "TRENDING":
                move += drift
            elif pattern == "RANGING":
                move -= pull * level
            level += move
            points.append(level)
        prices = [100 * math.exp(value) for value in points]
        activity = abs(points[-1] - points[0]) / (scale * math.sqrt(steps))
        candles.append(
            Candle(
                SYNTHETIC_START_MS + index * step_ms,
                prices[0],
                max(prices),
                min(prices),
                prices[-1],
                math.exp(0.5 * rng.gauss(0, 1)) * (1 + activity),
            )
        )
    symbol = f"SYNTHETIC_{pattern}_{path}"
    end = SYNTHETIC_START_MS + len(candles) * step_ms
    funding = tuple(
        FundingPoint(symbol, time_ms, float(settings["funding_rate_per_8h"]))
        for time_ms in range(SYNTHETIC_START_MS, end, FUNDING_STEP_MS)
    )
    return shared.SymbolSeries(symbol, tuple(candles), funding, step_ms)


class Laboratory:
    """Synthetic markets and the simulations that run on them."""

    def __init__(
        self, config: Mapping[str, Any], shared_plan: Mapping[str, Any], risk: RiskConfig
    ):
        self.settings = config["synthetic_markets"]
        self.rules = {**shared_plan["rules"], "exits": config["parts"]["exits"]}
        self.cost = shared_plan["costs_bps_per_side"]["base"]
        self.risk = risk
        self._series: dict[tuple[str, str | None], list[shared.SymbolSeries]] = {}
        self._bars: dict[tuple[str, int, str], Bars] = {}

    def market(self, horizon: str | None) -> Mapping[str, Any]:
        """The market settings of one horizon. Without its own settings it shares the rest."""

        return {**self.settings, **self.settings.get("by_horizon", {}).get(horizon, {})}

    def series(self, pattern: str, horizon: str | None = None) -> list[shared.SymbolSeries]:
        own = horizon if horizon in self.settings.get("by_horizon", {}) else None
        if (pattern, own) not in self._series:
            market = self.market(own)
            self._series[pattern, own] = [
                synthetic_series(market, pattern, path)
                for path in range(market["paths_per_market"])
            ]
        return self._series[pattern, own]

    def plans(
        self, candidate: StrategyCandidate, pattern: str, path: int
    ) -> tuple[LongTradePlan, ...]:
        key = (pattern, path, candidate.horizon)
        if key not in self._bars:
            item = self.series(pattern, candidate.horizon)[path]
            self._bars[key] = Bars(item, candidate.horizon, self.rules)
        return plans_from_bars(self._bars[key], candidate, self.rules)

    def run(
        self,
        candidate: StrategyCandidate,
        pattern: str,
        *,
        free: bool = False,
        plans: Callable[..., Sequence[LongTradePlan]] | None = None,
        holding: shared.HoldingRule = shared.holding_minutes,
    ) -> list[shared.WindowResult]:
        """Simulate one year on every path, after the warm-up period."""

        results = []
        market = self.market(candidate.horizon)
        start = SYNTHETIC_START_MS + market["warmup_days"] * shared.DAY_MS
        for path, item in enumerate(self.series(pattern, candidate.horizon)):
            active = (
                self.plans(candidate, pattern, path)
                if plans is None
                else plans(item, candidate, self.rules)
            )
            if free:
                item = replace(item, funding=())
            results.append(
                shared.run_window(
                    item,
                    active,
                    start_ms=start,
                    end_ms=start + market["days"] * shared.DAY_MS,
                    cost={"fee": 0.0, "slippage": 0.0} if free else self.cost,
                    maximum_holding_minutes=holding(candidate, self.rules),
                    risk=self.risk,
                )
            )
        return results


def uses_future_bars(lab: Laboratory, candidate: StrategyCandidate, samples: int = 5) -> bool:
    """End the history at a signal bar and check that the same signals remain."""

    full = lab.plans(candidate, "NONE", 0)
    source = lab.series("NONE", candidate.horizon)[0]
    for plan in full[:: max(1, len(full) // samples)][-samples:]:
        known = (plan.signal_time_ms - source.candles[0].time_ms) // source.step_ms + 1
        bars = Bars(source, candidate.horizon, lab.rules, known)
        if plans_from_bars(bars, candidate, lab.rules) != tuple(
            p for p in full if p.signal_time_ms <= plan.signal_time_ms
        ):
            return True
    return False


def _t_statistic(values: Sequence[float]) -> float:
    deviation = statistics.stdev(values)
    return statistics.fmean(values) / deviation * math.sqrt(len(values)) if deviation else 0.0


def _cost_per_trade_r(
    lab: Laboratory, candidate: StrategyCandidate, plans: Sequence[LongTradePlan]
) -> float:
    """Round-trip fees and slippage as a share of the amount at risk."""

    target = float(lab.rules["exits"][candidate.family.split("/")[2]]["target_r_multiple"])
    round_trip = 2 * (lab.cost["fee"] + lab.cost["slippage"]) / 10_000
    shares = []
    for plan in plans:
        close = (plan.target_price + target * plan.stop_price) / (1 + target)
        shares.append(round_trip / (1 - plan.stop_price / close))
    return statistics.fmean(shares) if shares else 0.0


def _daily(results: Sequence[shared.WindowResult]) -> tuple[float, ...]:
    return tuple(value for result in results for value in result.daily_returns)


def _average_path(paths: Sequence[Sequence[float]]) -> tuple[float, ...]:
    return tuple(statistics.fmean(day) for day in zip(*paths))


@dataclass(slots=True)
class Screened:
    idea: Idea
    source: str
    candidates: tuple[StrategyCandidate, ...]
    metrics: dict[str, dict[str, Any]]
    daily: tuple[float, ...] = ()
    status: str = "PASSED"
    detail: Any = None

    def record(self) -> dict[str, Any]:
        return {
            "idea": self.idea.key,
            "source": self.source,
            "status": self.status,
            "detail": self.detail,
            "candidates": [
                {
                    "candidate_id": c.candidate_id,
                    "parameters": dict(c.parameters),
                    "hypothesis_sha256": c.hypothesis_sha256,
                    "synthetic": self.metrics.get(c.candidate_id),
                }
                for c in self.candidates
            ],
        }


def screen_idea(
    lab: Laboratory, config: Mapping[str, Any], idea: Idea, source: str, tried: set[str]
) -> Screened:
    """Run the screens in their fixed order and stop at the first failure."""

    limits = config["screens"]
    pattern = config["parts"]["triggers"][idea.trigger]["pattern"]
    paths = config["synthetic_markets"]["paths_per_market"]
    result = Screened(idea, source, candidates_for(idea, config), {})

    def stop(status: str, candidate: StrategyCandidate) -> Screened:
        result.status, result.detail = status, candidate.candidate_id
        return result

    daily = []
    for candidate in result.candidates:
        if candidate.hypothesis_sha256 in tried:
            return stop("REPEATED", candidate)
        plans = [p for path in range(paths) for p in lab.plans(candidate, "NONE", path)]
        cost = _cost_per_trade_r(lab, candidate, plans)
        row: dict[str, Any] = {"signals": len(plans), "cost_per_trade_r": round(cost, 4)}
        result.metrics[candidate.candidate_id] = row
        if cost > limits["maximum_cost_per_trade_r"]:
            return stop("COSTS_TOO_HIGH", candidate)
        if uses_future_bars(lab, candidate):
            return stop("LOOKAHEAD", candidate)
        net = lab.run(candidate, "NONE")
        row["trades_per_year_all_paths"] = trades = sum(r.trade_count for r in net)
        if trades < limits["minimum_trades_per_year_all_paths"]:
            return stop("TOO_FEW_TRADES", candidate)
        noise = _t_statistic(_daily(lab.run(candidate, "NONE", free=True)))
        row["noise_t_statistic"] = round(noise, 3)
        if noise > limits["maximum_noise_t_statistic"]:
            return stop("PROFIT_FROM_NOISE", candidate)
        earned = statistics.fmean(r.return_pct for r in lab.run(candidate, pattern))
        row["pattern_return_pct"] = round(earned, 3)
        if earned <= limits["minimum_pattern_return_pct_exclusive"]:
            return stop("MISSES_ITS_OWN_PATTERN", candidate)
        daily.append(_daily(net))
    result.daily = _average_path(daily)
    return result


def _correlation(left: Sequence[float], right: Sequence[float]) -> float:
    if len(set(left)) < 2 or len(set(right)) < 2:
        return 0.0
    return statistics.correlation(left, right)


def registered_daily(
    lab: Laboratory,
    candidates: Sequence[StrategyCandidate],
    rules: Mapping[str, Any],
    horizon: str,
) -> dict[str, tuple[float, ...]]:
    """Simulate the candidates that other plans already try, on the same prices."""

    lab_rules = lab.rules
    lab.rules = {**lab_rules, **rules}
    try:
        return {
            c.candidate_id: _daily(
                lab.run(c, "NONE", plans=price.build_plans, holding=price.holding_minutes)
            )
            for c in candidates
            if c.horizon == horizon
        }
    finally:
        lab.rules = lab_rules


def choose_submissions(
    screened: Sequence[Screened],
    known: Callable[[str], Mapping[str, Sequence[float]]],
    config: Mapping[str, Any],
    slots: int,
) -> None:
    """Fill the slots without looking at synthetic profit."""

    ceiling = config["screens"]["maximum_daily_return_correlation"]
    seen: dict[str, int] = {}
    order = []
    for position, item in enumerate(s for s in screened if s.status == "PASSED"):
        turn = seen.get(item.idea.trigger, 0)
        seen[item.idea.trigger] = turn + 1
        order.append((turn, position, item))
    accepted: list[Screened] = []
    for _, _, item in sorted(order, key=lambda row: row[:2]):
        others = {
            **known(item.idea.horizon),
            **{a.idea.key: a.daily for a in accepted if a.idea.horizon == item.idea.horizon},
        }
        close = {name: _correlation(item.daily, values) for name, values in others.items()}
        nearest = max(close, key=lambda name: (close[name], name), default=None)
        item.detail = nearest and {
            "nearest": nearest,
            "daily_return_correlation": round(close[nearest], 3),
        }
        if nearest and close[nearest] > ceiling:
            item.status = "TOO_SIMILAR"
        elif len(accepted) < slots:
            item.status = "SUBMITTED"
            accepted.append(item)
        else:
            item.status = "PASSED_NO_SLOT"


def ledger_sha256(ledger: Mapping[str, Any]) -> str:
    batches = ledger["batches"]
    return batches[-1]["batch_sha256"] if batches else sha256_json([])


def verify_ledger(
    ledger: Mapping[str, Any], config: Mapping[str, Any], budget: Mapping[str, Any]
) -> None:
    """Check that no drawn idea is missing and that the trial cap still holds."""

    limits = config["limits"]
    if ledger["schema"] != LEDGER_SCHEMA or ledger["config_sha256"] != sha256_json(dict(config)):
        raise StrategyGenerationError("the ledger belongs to another configuration")
    used: set[str] = set()
    previous = sha256_json([])
    submitted = 0
    for number, batch in enumerate(ledger["batches"], 1):
        body = {k: v for k, v in batch.items() if k != "batch_sha256"}
        if (
            batch["batch"] != number
            or batch["previous_sha256"] != previous
            or batch["batch_sha256"] != sha256_json(body)
        ):
            raise StrategyGenerationError("the ledger was changed after it was written")
        expected = draw_ideas(config, used, batch["proposals"], batch["closed"])
        rows = batch["ideas"]
        if [(i.key, source) for i, source in expected] != [(r["idea"], r["source"]) for r in rows]:
            raise StrategyGenerationError("the ledger does not hold every drawn idea")
        for (idea, _), row in zip(expected, rows):
            ids = [c.candidate_id for c in candidates_for(idea, config)]
            if ids != [c["candidate_id"] for c in row["candidates"]]:
                raise StrategyGenerationError("the ledger does not hold every parameter set")
        chosen = [r for r in rows if r["status"] == "SUBMITTED"]
        if len(chosen) > limits["ideas_submitted_per_batch"]:
            raise StrategyGenerationError("a batch submitted too many ideas")
        submitted += len(chosen) * limits["candidates_per_idea"]
        # An idea that only missed a slot may return in a later batch.
        used |= {r["idea"] for r in rows if r["status"] != "PASSED_NO_SLOT"}
        previous = batch["batch_sha256"]
    allowance = generated_allowance(budget)
    if len(ledger["batches"]) > limits["maximum_batches"] or submitted > allowance:
        raise StrategyGenerationError("the fixed trial cap is exceeded")


def generated_allowance(budget: Mapping[str, Any]) -> int:
    if sum(a["trials"] for a in budget["allocations"]) > budget["maximum_trials"]:
        raise StrategyGenerationError("allocations exceed the fixed trial cap")
    return next(a["trials"] for a in budget["allocations"] if a["name"] == "generated")


def submitted_candidates(
    ledger: Mapping[str, Any], config: Mapping[str, Any], batch: int
) -> dict[str, tuple[StrategyCandidate, ...]]:
    """Return one batch for the real-history evaluation, grouped by idea."""

    rows = ledger["batches"][batch - 1]["ideas"]
    return {
        row["idea"]: candidates_for(Idea(*row["idea"].split("/")), config)
        for row in rows
        if row["status"] == "SUBMITTED"
    }


def new_ledger(config: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "schema": LEDGER_SCHEMA,
        "config_sha256": sha256_json(dict(config)),
        "real_history_used": False,
        "batches": [],
    }


def add_batch(
    ledger: Mapping[str, Any],
    *,
    config: Mapping[str, Any],
    budget: Mapping[str, Any],
    lab: Laboratory,
    registered: Sequence[StrategyCandidate],
    registered_rules: Mapping[str, Any],
    proposals: Sequence[Mapping[str, Any]] = (),
    closed: Sequence[Mapping[str, str]] = (),
    screen: Callable[[Sequence[tuple[Idea, str]], set[str]], Sequence[Screened]] | None = None,
) -> dict[str, Any]:
    """Draw, screen and record one batch. Refuse when the trial cap is reached."""

    verify_ledger(ledger, config, budget)
    limits = config["limits"]
    rows = [row for batch in ledger["batches"] for row in batch["ideas"]]
    earlier = [r["idea"] for r in rows if r["status"] == "SUBMITTED"]
    left = generated_allowance(budget) // limits["candidates_per_idea"] - len(earlier)
    slots = min(limits["ideas_submitted_per_batch"], left)
    if len(ledger["batches"]) >= limits["maximum_batches"] or slots < 1:
        raise StrategyGenerationError("the fixed trial cap is reached")
    used = {r["idea"] for r in rows if r["status"] != "PASSED_NO_SLOT"}
    tried = {c.hypothesis_sha256 for c in registered}
    drawn = draw_ideas(config, used, proposals, closed)
    if screen is None:
        screened = [screen_idea(lab, config, idea, source, tried) for idea, source in drawn]
    else:
        screened = list(screen(drawn, tried))
    cache: dict[str, dict[str, Sequence[float]]] = {}

    def known(horizon: str) -> Mapping[str, Sequence[float]]:
        if horizon not in cache:
            cache[horizon] = dict(registered_daily(lab, registered, registered_rules, horizon))
            for key in earlier:
                idea = Idea(*key.split("/"))
                if idea.horizon == horizon:
                    cache[horizon][key] = _average_path(
                        [_daily(lab.run(c, "NONE")) for c in candidates_for(idea, config)]
                    )
        return cache[horizon]

    choose_submissions(screened, known, config, slots)
    body = {
        "batch": len(ledger["batches"]) + 1,
        "previous_sha256": ledger_sha256(ledger),
        "proposals": [dict(p) for p in proposals],
        "closed": [dict(c) for c in closed],
        "ideas": [item.record() for item in screened],
    }
    updated = {
        **ledger,
        "batches": [*ledger["batches"], {**body, "batch_sha256": sha256_json(body)}],
    }
    verify_ledger(updated, config, budget)
    return updated
