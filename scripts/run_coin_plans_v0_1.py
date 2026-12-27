"""Refresh the per-coin plan pages from public Pionex data.

Reads the pages of the previous run, asks Pionex only for the bars that are due,
and writes them back. It needs no key, opens no R2 object and never writes to the
Paper ledger.
"""
from __future__ import annotations

import argparse
import json
import threading
import time
from collections import Counter
from collections.abc import Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import fields
from datetime import UTC, datetime
from pathlib import Path
from urllib.error import HTTPError

from crypto_autopilot.exchanges.pionex_public import PionexAPIError, PionexPublicClient
from crypto_autopilot.features.regime import MarketRegimeSnapshot
from crypto_autopilot.models import Candle
from crypto_autopilot.paper.cloud_report_reader_v0_3 import (
    committed_report,
    latest_committed_slot,
)
from crypto_autopilot.paper.shared_record_store_v0_1 import SharedRecordStore
from crypto_autopilot.exchanges.pionex_usdt_pairs import CoinMarket, discover_coins, load_pair_rules
from crypto_autopilot.research.coin_market_v0_1 import market_rows
from crypto_autopilot.research import strategy_fit_v0_1 as strategy_fit
from crypto_autopilot.research.coin_plans_v0_1 import (
    PlanRules,
    chart_bars,
    chart_candles,
    coin_file_name,
    due_periods,
    evaluate_period,
    last_close_ms,
    regime_usable,
    summary,
    usable_candles,
    weekly_from_daily,
)

CONFIG = "config/coin_plan_view_v0_1.json"
SCHEMA = "qookey-coin-plans-v0.1"
MARKET_SCHEMA = "qookey-coin-market-v0.1"
BARS_SCHEMA = "qookey-coin-bars-v0.1"
BARS_FOLDER = "bars"
WORKERS = 4
PAGE_BARS = 500
# A weekly plan uses the last four pages of daily bars. Its chart shows every week there is.
WEEKLY_PLAN_DAYS = 4 * PAGE_BARS
WEEKLY_PAGES = 8
WEEKLY_PLAN_BARS = WEEKLY_PLAN_DAYS // 7
# The Paper account reads the market state once a day and decides at most twelve times a day.
REGIME_LOOKBACK_SLOTS = 36
SAFETY_BOUNDARY = {
    "strategyValidated": False,
    "paperAccountInput": False,
    "holdoutEvaluated": False,
    "strategyPromotionAuthorized": False,
    "realMoneyOrderAuthorized": False,
    "liveTradingAuthorized": False,
}


class RunStopped(RuntimeError):
    """No more requests in this run. What is already refreshed is still published."""


class PlanClient(PionexPublicClient):
    """Share one request rate and one request limit between a few threads."""

    def __init__(self, *, request_limit: int, failure_limit: int, **options: float) -> None:
        super().__init__(**options)
        self.request_limit = request_limit
        self.failure_limit = failure_limit
        self.requests = 0
        self.failures_in_a_row = 0
        self.stopped_by: str | None = None
        self._lock = threading.Lock()

    def _pace(self) -> None:
        with self._lock:
            if self.stopped_by is None and self.requests >= self.request_limit:
                self.stopped_by = "REQUEST_LIMIT"
            if self.stopped_by is not None:
                raise RunStopped(self.stopped_by)
            super()._pace()
            self.requests += 1

    def _get_json(self, path: str, params: dict[str, object]) -> dict:
        try:
            payload = super()._get_json(path, params)
        except RunStopped:
            raise
        except PionexAPIError:
            self.failures_in_a_row = 0
            raise
        except Exception as error:
            self.failures_in_a_row += 1
            if isinstance(error, HTTPError) and error.code == 429:
                self.stopped_by = "RATE_LIMITED"
            elif self.failures_in_a_row >= self.failure_limit:
                self.stopped_by = "PROVIDER_UNAVAILABLE"
            raise
        self.failures_in_a_row = 0
        return payload

    def rows(self, path: str, key: str, **params: object) -> list[dict]:
        rows = self._get_json(path, params)["data"][key]
        if not rows:
            raise PionexAPIError(f"empty Pionex catalog: {path} {params}")
        return rows


def read_coins(client: PlanClient, root: Path, pairs: str) -> tuple[CoinMarket, ...]:
    tickers: list[dict] = []
    books: list[dict] = []
    for kind in ("PERP", "SPOT"):
        tickers += client.rows("/api/v1/market/tickers", "tickers", type=kind)
        books += client.rows("/api/v1/market/bookTickers", "tickers", type=kind)
    return discover_coins(
        perp_symbols=client.rows("/api/v1/common/symbols", "symbols", type="PERP"),
        spot_symbols=client.rows("/api/v1/common/symbols", "symbols", type="SPOT"),
        tickers=tickers, books=books, rules=load_pair_rules(root, pairs))


def chart_symbol(coin: CoinMarket, spec: Mapping) -> str | None:
    """Return the pair of a chart. A coin without a perpetual has its spot bars in the usual files."""
    if spec.get("market") != "SPOT":
        return coin.symbol
    return coin.spot_symbol if coin.market == "PERP" else None


def read_candles(
    client: PlanClient, coin: CoinMarket, interval: str, symbol: str,
) -> tuple[Sequence[Candle], Sequence[Candle]]:
    """Return the bars for the plan and those for the chart."""
    if interval != "1W":
        page = client.get_klines(symbol, interval, limit=PAGE_BARS)
        return page, page
    # Pionex has no weekly bars. The spot market usually has the longer history.
    symbol = coin.spot_symbol or coin.symbol
    daily: list[Candle] = []
    end_ms = None
    for _ in range(WEEKLY_PAGES):
        page = client.get_klines(symbol, "1D", limit=PAGE_BARS, end_time_ms=end_ms)
        daily = page + daily
        if len(page) < PAGE_BARS:
            break
        end_ms = page[0].time_ms - 1
    return weekly_from_daily(daily[-WEEKLY_PLAN_DAYS:]), weekly_from_daily(daily)


def read_regime(checkout: Path | None) -> MarketRegimeSnapshot | None:
    """Return the newest market state in the verified Paper decisions, if there is one.

    The first decision of a day reads it, and the later ones repeat it while it is valid.
    """
    if checkout is None:
        return None
    store = SharedRecordStore((checkout / "ledger").resolve())
    slots = sorted(store.list_json_ids("cloud-result"), key=int)
    if not slots:
        return None
    latest_committed_slot(
        store, current_slot=str(int(slots[-1]) + 1), before_external=lambda: None)
    for slot in reversed(slots[-REGIME_LOOKBACK_SLOTS:]):
        report = committed_report(store, slot)
        context = ((report or {}).get("market") or {}).get("daily_context") or {}
        if regime := context.get("regime"):
            return MarketRegimeSnapshot(
                **{field.name: regime[field.name] for field in fields(MarketRegimeSnapshot)})
    return None


def load_state(state: Path) -> dict[str, dict]:
    """Read the coins of the previous run. An unknown layout starts from nothing."""
    try:
        index = json.loads((state / "index.json").read_text(encoding="utf-8"))
        if index["schema"] != SCHEMA:
            return {}
        return {
            coin["id"]: json.loads(
                (state / f"{coin['file']}.json").read_text(encoding="utf-8"))["periods"]
            for coin in index["coins"]
        }
    except (OSError, ValueError, KeyError, TypeError):
        return {}


def load_market(state: Path) -> dict | None:
    """Read the previous coin table. An unknown layout starts a new price history."""
    try:
        market = json.loads((state / "market.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return market if market.get("schema") == MARKET_SCHEMA else None


def bars_file_name(base: str, period: str) -> str:
    return f"{coin_file_name(base)}-{period}.json"


def load_chart_names(state: Path) -> dict[str, dict | None]:
    """List the chart files of the previous run. ``None`` means that the file stays as it is."""
    return {path.name: None for path in (state / BARS_FOLDER).glob("*.json")}


def start_ms(spec: Mapping) -> int | None:
    """Return the first moment that a period may read."""
    if not spec["not_before_utc"]:
        return None
    return int(datetime.fromisoformat(spec["not_before_utc"]).timestamp() * 1000)


class ChartFiles:
    """The chart files of the previous run and those that this run changes.

    ``complete`` in a file says that Pionex or our own limits hold nothing older for it.
    """

    def __init__(self, specs: Mapping, charts: dict[str, dict | None], folder: Path | None) -> None:
        self.specs = specs
        self.charts = charts
        self.folder = folder

    def read(self, base: str, period: str) -> dict | None:
        name = bars_file_name(base, period)
        if (payload := self.charts.get(name)) is not None or self.folder is None:
            return payload
        try:
            return json.loads((self.folder / name).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None

    def write(self, base: str, period: str, candles: Sequence[Candle], *, complete: bool) -> None:
        spec = self.specs[period]
        self.charts[bars_file_name(base, period)] = {
            "schema": BARS_SCHEMA, "authority": False, "source": "PIONEX_PUBLIC",
            "id": base, "period": period, "complete": complete or len(candles) >= spec["bars"],
            **chart_bars(candles[-spec["bars"]:], spec["interval"])}

    def add_newest(
        self, base: str, period: str, candles: Sequence[Candle], *, complete: bool,
    ) -> None:
        """Put newly read bars after the stored ones. A gap between them drops the stored ones."""
        stored = self.read(base, period)
        if stored:
            older = [bar for bar in chart_candles(stored) if bar.time_ms < candles[0].time_ms]
            if older and older[-1].time_ms + stored["stepMs"] == candles[0].time_ms:
                candles = (*older, *candles)
                complete = stored.get("complete", False)
        self.write(base, period, candles, complete=complete)

    def add_older(self, client: PlanClient, coin: CoinMarket, period: str, *, now_ms: int) -> None:
        """Read back in time until the file is complete. Every page that was read is kept."""
        spec = self.specs[period]
        interval, first = spec["interval"], start_ms(spec)
        stored = self.read(coin.base, period)
        assert stored is not None
        candles = chart_candles(stored)
        complete = False
        while not complete:
            limit = PAGE_BARS
            if first is not None:
                # Never ask for a bar before the first allowed one.
                limit = min(limit, (candles[0].time_ms - first) // stored["stepMs"])
            page: Sequence[Candle] = ()
            if limit > 0:
                try:
                    page = client.get_klines(
                        chart_symbol(coin, spec), interval, limit=limit, end_time_ms=candles[0].time_ms - 1)
                except PionexAPIError as error:
                    # Pionex keeps only the last 10,000 bars of an interval below one day.
                    if "INVALID_TIME" not in str(error):
                        raise
            joined = usable_candles(
                (*page, *candles), interval, now_ms=now_ms, not_before_ms=first)
            complete = (len(page) < PAGE_BARS or len(joined) < len(page) + len(candles)
                        or len(joined) >= spec["bars"])
            candles = joined
            self.write(coin.base, period, candles, complete=complete)


def _write(path: Path, payload: Mapping[str, object]) -> None:
    path.write_text(
        json.dumps(payload, ensure_ascii=False, separators=(",", ":"), allow_nan=False) + "\n",
        encoding="utf-8")


def answers_from(table: Mapping):
    """Return a function that says which strategy fits a coin. The table covers crypto only."""
    strategies = {
        period: strategy_fit.load_strategies(table, period) for period in table["periods"]}
    no_table = {**table, "periods": {}}

    def answer(coin: CoinMarket, period: str, candles: Sequence[Candle]) -> dict | None:
        return strategy_fit.describe(
            candles, period, table if coin.asset_class == "crypto" else no_table, coin.symbol,
            strategies=strategies.get(period)) if candles else None

    return answer


def renew_answers(
    *, config: Mapping, coins: Sequence[CoinMarket], stored: dict[str, dict], folder: Path,
    table: Mapping,
) -> int:
    """Answer again from the stored bars after the strategy table has changed.

    It sends no request. Bars that are not stored yet are read by a later refresh.
    """
    rules = PlanRules.from_config(config)
    answer = answers_from(table)
    renewed = 0
    for coin in coins:
        for period, plan in stored.get(coin.base, {}).items():
            path = folder / bars_file_name(coin.base, period)
            if (plan["status"] == "NO_DATA" or not path.exists()
                    or plan.get("fit", {}).get("version") == table["version"]):
                continue
            candles = chart_candles(json.loads(path.read_text(encoding="utf-8")))
            candles = candles[-(WEEKLY_PLAN_BARS if period == "1W" else PAGE_BARS):]
            fit = answer(coin, period, candles)
            if fit["reason"] in (strategy_fit.FITS, strategy_fit.NONE_FITS):
                plan = {
                    **evaluate_period(
                        candles, config["periods"][period]["interval"], regime=None, crypto=True,
                        quote_amount=coin.quote_amount_24h, spread_bps=coin.spread_bps,
                        now_ms=plan["checkedCloseMs"], rules=rules, fit=fit),
                    "checkedCloseMs": plan["checkedCloseMs"]}
            stored[coin.base][period] = {**plan, "fit": fit}
            renewed += 1
    return renewed


def refresh(
    *,
    config: Mapping,
    client: PlanClient,
    coins: Sequence[CoinMarket],
    regime: MarketRegimeSnapshot | None,
    stored: dict[str, dict],
    charts: dict[str, dict | None],
    table: Mapping,
    clock_ms,
    folder: Path | None = None,
) -> dict[str, object]:
    """Refresh the due periods in ``stored`` and ``charts`` and return what happened."""
    rules = PlanRules.from_config(config)
    intervals = {name: spec["interval"] for name, spec in config["periods"].items()}
    not_before = {name: start_ms(spec) for name, spec in config["charts"].items()}
    files = ChartFiles(config["charts"], charts, folder)
    market = {coin.base: coin for coin in coins}
    limits = config["refresh"]
    regime_ready = regime_usable(regime, now_ms=clock_ms(), rules=rules)
    if not regime_ready:
        print("::warning::No current market state. Crypto coins get no plan in this run.")
    due = due_periods(
        [(coin.base, stored.get(coin.base, {})) for coin in coins], intervals,
        now_ms=clock_ms(), hourly_coins=limits["hourly_1h_coins"],
        other_hourly_bars=limits["other_1h_every_bars"],
        missing_retry_ms=limits["retry_missing_market_hours"] * 3_600_000,
        regime_ready=regime_ready)
    # Periods that only the chart shows follow the plans. Short ones are read as often as 1H,
    # the others after each close. Spot bars come last.
    for period, spec in config["charts"].items():
        if period in intervals:
            continue
        often = limits["hourly_spot_coins" if spec.get("market") == "SPOT" else "hourly_1h_coins"]
        for rank, coin in enumerate(coins):
            if chart_symbol(coin, spec) is None:
                continue
            if stored.get(coin.base, {}).get("1H", {}).get("status") == "NO_DATA":
                continue
            chart = files.read(coin.base, period)
            hours = 1 if rank < often else limits["other_1h_every_bars"]
            every = max(3_600_000 * hours, chart["stepMs"] if chart else 0)
            if chart is None or (last_close_ms(spec["interval"], clock_ms())
                                 - chart["startMs"] - len(chart["bars"]) * chart["stepMs"]) >= every:
                due.append((coin.base, period))
    # A period without a chart file is read again after everything else. That fills the
    # charts over a few runs, because the request limit of a run stays the same.
    listed = set(due)
    due += [
        (coin.base, period) for coin in coins for period in intervals
        if (coin.base, period) not in listed
        and stored[coin.base][period]["status"] != "NO_DATA"
        and bars_file_name(coin.base, period) not in charts
    ]
    answer = answers_from(table)

    def update(item: tuple[str, str]) -> str:
        base, period = item
        coin, spec = market[base], config["charts"][period]
        interval = spec["interval"]
        now_ms = clock_ms()
        try:
            candles, shown = read_candles(client, coin, interval, chart_symbol(coin, spec))
        except RunStopped:
            return "LEFT_FOR_NEXT_RUN"
        except PionexAPIError as error:
            if "INVALID_SYMBOL" not in str(error):
                return "FAILED"
            candles = shown = ()
        except (OSError, ValueError, KeyError, TypeError):
            return "FAILED"
        # A short answer means that the market has no older bars.
        whole = period == "1W" or len(shown) < PAGE_BARS
        candles, shown = (usable_candles(
            bars, interval, now_ms=now_ms, not_before_ms=not_before[period])
            for bars in (candles, shown))
        if shown:
            files.add_newest(base, period, shown, complete=whole)
        if period not in intervals:
            return "REFRESHED"
        result = evaluate_period(
            candles, interval, regime=regime, crypto=coin.asset_class == "crypto",
            quote_amount=coin.quote_amount_24h, spread_bps=coin.spread_bps,
            now_ms=now_ms, rules=rules, fit=answer(coin, period, candles))
        result["checkedCloseMs"] = last_close_ms(interval, now_ms)
        stored.setdefault(base, {})[period] = result
        return "REFRESHED"

    def lengthen(item: tuple[str, str]) -> str:
        base, period = item
        coin, now_ms = market[base], clock_ms()
        try:
            if period == "1W":
                _, shown = read_candles(client, coin, "1W", coin.symbol)
                shown = usable_candles(shown, "1W", now_ms=now_ms)
                files.write(base, period, shown, complete=True)
            else:
                files.add_older(client, coin, period, now_ms=now_ms)
        except RunStopped:
            return "LEFT_FOR_NEXT_RUN"
        except (PionexAPIError, OSError, ValueError, KeyError, TypeError):
            return "FAILED"
        return "REFRESHED"

    with ThreadPoolExecutor(WORKERS) as pool:
        outcomes = Counter(pool.map(update, due))
        # What is left of the request limit reads older bars, the most traded coins first.
        short = [(coin.base, period) for coin in coins for period in config["charts"]
                 if (chart := files.read(coin.base, period)) and not chart.get("complete")]
        history = Counter(pool.map(lengthen, short))
    return {
        "due": len(due),
        "refreshed": outcomes["REFRESHED"],
        "failed": outcomes["FAILED"],
        "leftForNextRun": outcomes["LEFT_FOR_NEXT_RUN"],
        "history": {"due": len(short), "refreshed": history["REFRESHED"],
                    "failed": history["FAILED"], "leftForNextRun": history["LEFT_FOR_NEXT_RUN"]},
        "requests": client.requests,
        "stoppedBy": client.stopped_by,
    }


def publish(
    output: Path,
    *,
    config: Mapping,
    coins: Sequence[CoinMarket],
    regime: MarketRegimeSnapshot | None,
    stored: Mapping[str, dict],
    charts: Mapping[str, dict | None],
    run: Mapping[str, object],
    prices_at_ms: int,
    now_ms: int,
) -> dict[str, object]:
    output.mkdir(parents=True, exist_ok=True)
    rows = []
    for coin in coins:
        periods = {
            name: stored.get(coin.base, {}).get(name, {"status": "PENDING"})
            for name in config["periods"]
        }
        row = {
            "id": coin.base,
            "file": coin_file_name(coin.base),
            "symbol": coin.symbol,
            "market": coin.market,
            "class": coin.asset_class,
            "price": coin.price,
            "open24h": coin.open_24h,
            "amount24h": round(coin.quote_amount_24h),
            "spreadBps": None if coin.spread_bps is None else round(coin.spread_bps, 1),
            "spot": {
                "symbol": coin.spot_symbol, "price": coin.spot_price, "open24h": coin.spot_open_24h,
                "amount24h": round(coin.spot_quote_amount_24h),
            } if coin.market == "PERP" and coin.spot_symbol else None,
        }
        _write(output / f"{row['file']}.json", {
            "schema": SCHEMA, "id": coin.base, "weeklySymbol": coin.spot_symbol or coin.symbol,
            "periods": {k: v for k, v in periods.items() if v["status"] != "PENDING"}})
        rows.append({
            **row,
            "plans": {name: summary(item) for name, item in periods.items()},
            "charts": [name for name in config["charts"] if bars_file_name(coin.base, name) in charts],
        })
    index = {
        "schema": SCHEMA,
        "authority": False,
        "mode": "RESEARCH_DISPLAY_ONLY",
        "status": "READY",
        "source": "PIONEX_PUBLIC",
        "generatedAtMs": now_ms,
        "pricesAtMs": prices_at_ms,
        "regime": None if regime is None else {
            "state": regime.state, "availableAtMs": regime.available_at_ms},
        "refresh": config["refresh"],
        "run": run,
        "coins": rows,
        "safetyBoundary": SAFETY_BOUNDARY,
    }
    _write(output / "index.json", index)
    files = ChartFiles(config["charts"], dict(charts), output / BARS_FOLDER)

    def spot_bars(base: str, period: str) -> Sequence[Candle]:
        chart = files.read(base, f"SPOT-{period}")
        return chart_candles(chart) if chart else ()

    priced = market_rows(
        coins, stored, load_market(output), at_ms=prices_at_ms, spot_bars=spot_bars)
    _write(output / "market.json", {
        "schema": MARKET_SCHEMA,
        "authority": False,
        "mode": "RESEARCH_DISPLAY_ONLY",
        "status": "READY",
        "source": "PIONEX_PUBLIC",
        "pricesAtMs": prices_at_ms,
        "withoutPrice": len(coins) - len(priced),
        "coins": priced,
    })
    keep = {f"{row['file']}.json" for row in rows} | {"index.json", "market.json", "binance.json"}
    for path in output.glob("*.json"):
        if path.name not in keep:
            path.unlink()
    folder = output / BARS_FOLDER
    folder.mkdir(exist_ok=True)
    for name, payload in charts.items():
        if payload is not None:
            _write(folder / name, payload)
    wanted = {bars_file_name(coin.base, name) for coin in coins for name in config["charts"]}
    for path in folder.glob("*.json"):
        if path.name not in wanted:
            path.unlink()
    return index


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state", type=Path, required=True)
    parser.add_argument("--ledger", type=Path)
    parser.add_argument("--request-limit", type=int)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    config = json.loads((root / CONFIG).read_text(encoding="utf-8"))
    table = json.loads((root / config["strategy_fit_table"]).read_text(encoding="utf-8"))
    limits = config["refresh"]
    client = PlanClient(
        request_limit=args.request_limit or limits["requests_per_run"],
        failure_limit=limits["stop_after_consecutive_failures"],
        requests_per_second=limits["requests_per_second"])

    def clock_ms() -> int:
        return time.time_ns() // 1_000_000

    try:
        regime = read_regime(args.ledger)
    except (ValueError, TypeError, KeyError, RuntimeError, OSError) as error:
        print(f"::warning::Paper ledger not verified: {type(error).__name__}: {error}")
        regime = None
    coins = read_coins(client, root, config["pairs"])
    prices_at_ms = clock_ms()
    stored = load_state(args.state)
    charts = load_chart_names(args.state)
    run = refresh(config=config, client=client, coins=coins, regime=regime,
                  stored=stored, charts=charts, table=table, clock_ms=clock_ms,
                  folder=args.state / BARS_FOLDER)
    run["answeredAgain"] = renew_answers(
        config=config, coins=coins, stored=stored, folder=args.state / BARS_FOLDER, table=table)
    index = publish(args.state, config=config, coins=coins, regime=regime,
                    stored=stored, charts=charts, run=run, prices_at_ms=prices_at_ms, now_ms=clock_ms())
    states = Counter(
        f"{period} {plan['status']}" for coin in index["coins"]
        for period, plan in coin["plans"].items())
    print(json.dumps({
        "at": datetime.now(UTC).isoformat(), "coins": len(coins), "run": run,
        "regime": index["regime"], "states": dict(sorted(states.items()))},
        ensure_ascii=False, indent=1))
    if run["due"] and not run["refreshed"]:
        raise SystemExit("No coin could be refreshed")


if __name__ == "__main__":
    main()
