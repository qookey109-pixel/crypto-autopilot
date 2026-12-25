"""Find every live Pionex USDT coin and say what kind of asset it is.

The market list always comes from the public catalog. The config file only adds
asset classes the catalog does not give, and coins the owner wants hidden.
"""
from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

CONFIG = "config/pionex_usdt_pairs_v0_1.json"
SCHEMA = "qookey-pionex-usdt-pairs-v0.1"
CLASSES = ("crypto", "stock", "fund", "commodity")
PERP_SUFFIX = "_USDT_PERP"
SPOT_SUFFIX = "_USDT"
# The same name can be two different assets, so the two prices must agree.
SAME_ASSET_PRICE_TOLERANCE = 0.10


@dataclass(frozen=True, slots=True)
class PairRules:
    exclude: frozenset[str]
    asset_class: Mapping[str, str]

    def classify(self, base: str, provider_base: str | None = None) -> str:
        """Return the listed class, or ``unclassified`` for an unlisted stock-like name."""
        known = self.asset_class.get(base)
        if known:
            return known
        if base.endswith("X") or (provider_base or "").endswith("X"):
            return "unclassified"
        return "crypto"

    def bases_of(self, *classes: str) -> frozenset[str]:
        return frozenset(base for base, kind in self.asset_class.items() if kind in classes)


@dataclass(frozen=True, slots=True)
class CoinMarket:
    base: str
    symbol: str
    market: str
    asset_class: str
    spot_symbol: str | None
    price: float | None
    open_24h: float | None
    quote_amount_24h: float
    trade_count_24h: int
    spread_bps: float | None
    # The spot market of a coin whose own market is the perpetual. Only the chart shows it.
    spot_price: float | None = None
    spot_open_24h: float | None = None
    spot_quote_amount_24h: float = 0.0


def load_pair_rules(root: str | Path = ".", path: str = CONFIG) -> PairRules:
    root = Path(root)
    config = json.loads((root / path).read_text(encoding="utf-8"))
    if config.get("schema") != SCHEMA:
        raise ValueError("unexpected Pionex USDT pair list schema")
    registry = json.loads((root / config["registry"]).read_text(encoding="utf-8"))["registry"]
    listed = [
        (config["registry_classes"][name], bases) for name, bases in registry.items()
    ] + list(config["classes"].items())
    asset_class: dict[str, str] = {}
    for kind, bases in listed:
        if kind not in CLASSES:
            raise ValueError(f"unknown asset class: {kind}")
        for base in bases:
            if asset_class.setdefault(base, kind) != kind:
                raise ValueError(f"{base} is listed under two asset classes")
    return PairRules(frozenset(config["exclude"]), asset_class)


def _number(value: object) -> float | None:
    try:
        number = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
    return number if number > 0 else None


def _spread_bps(book: Mapping | None) -> float | None:
    bid, ask = _number((book or {}).get("bidPrice")), _number((book or {}).get("askPrice"))
    if bid is None or ask is None or ask < bid:
        return None
    return (ask - bid) / ((ask + bid) / 2) * 10_000


def discover_coins(
    *,
    perp_symbols: Sequence[Mapping],
    spot_symbols: Sequence[Mapping],
    tickers: Sequence[Mapping],
    books: Sequence[Mapping],
    rules: PairRules,
) -> tuple[CoinMarket, ...]:
    """Return one market per coin, the perpetual when there is one, by 24-hour turnover."""
    ticker = {row["symbol"]: row for row in tickers}
    book = {row["symbol"]: row for row in books}
    perps = {
        row["symbol"][: -len(PERP_SUFFIX)]: row
        for row in perp_symbols
        if row.get("status") == "TRADING" and str(row["symbol"]).endswith(PERP_SUFFIX)
    }
    spots = {
        row["symbol"][: -len(SPOT_SUFFIX)]: row
        for row in spot_symbols
        if row.get("enable") is True and str(row["symbol"]).endswith(SPOT_SUFFIX)
    }
    coins = []
    for base in (perps.keys() | spots.keys()) - rules.exclude:
        row = perps.get(base) or spots[base]
        symbol = str(row["symbol"])
        latest = ticker.get(symbol, {})
        price = _number(latest.get("close"))
        spot_symbol = str(spots[base]["symbol"]) if base in spots else None
        if base in perps and spot_symbol:
            spot_price = _number(ticker.get(spot_symbol, {}).get("close"))
            if (price is None or spot_price is None
                    or abs(price / spot_price - 1) > SAME_ASSET_PRICE_TOLERANCE):
                spot_symbol = None
        spot = ticker.get(spot_symbol or "", {}) if base in perps else {}
        coins.append(CoinMarket(
            base=base,
            symbol=symbol,
            market="PERP" if base in perps else "SPOT",
            asset_class=rules.classify(base, row.get("baseCurrency")),
            spot_symbol=spot_symbol,
            price=price,
            open_24h=_number(latest.get("open")),
            quote_amount_24h=_number(latest.get("amount")) or 0.0,
            trade_count_24h=int(latest.get("count") or 0),
            spread_bps=_spread_bps(book.get(symbol)),
            spot_price=_number(spot.get("close")),
            spot_open_24h=_number(spot.get("open")),
            spot_quote_amount_24h=_number(spot.get("amount")) or 0.0,
        ))
    return tuple(sorted(coins, key=lambda coin: (-coin.quote_amount_24h, coin.base)))
