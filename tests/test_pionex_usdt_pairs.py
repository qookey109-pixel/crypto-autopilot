from __future__ import annotations

import json
from pathlib import Path

import pytest

from crypto_autopilot.exchanges.pionex_usdt_pairs import (
    CONFIG,
    PairRules,
    discover_coins,
    load_pair_rules,
)

ROOT = Path(__file__).resolve().parents[1]
RULES = PairRules(frozenset({"HIDDEN"}), {"XAU": "commodity", "AVAX": "crypto"})


def perp(base: str, **extra: object) -> dict:
    return {"symbol": f"{base}_USDT_PERP", "baseCurrency": base, "status": "TRADING", **extra}


def spot(base: str, **extra: object) -> dict:
    return {"symbol": f"{base}_USDT", "baseCurrency": base, "enable": True, **extra}


def ticker(symbol: str, close: str, amount: str = "10") -> dict:
    return {"symbol": symbol, "close": close, "open": "1", "amount": amount, "count": 3}


def discover(perps: list, spots: list, tickers: list, books: list | None = None) -> dict:
    coins = discover_coins(perp_symbols=perps, spot_symbols=spots, tickers=tickers,
                           books=books or [], rules=RULES)
    return {coin.base: coin for coin in coins}


def test_shipped_list_classifies_known_names_and_flags_unknown_stock_like_names() -> None:
    rules = load_pair_rules(ROOT)
    assert rules.exclude == frozenset()
    expected = {
        "BTC": "crypto", "AVAX": "crypto", "NVDAX": "stock", "HYUNDAI": "stock",
        "SOXLX": "fund", "XAU": "commodity", "PAXG": "commodity", "NEWCOX": "unclassified",
    }
    assert {base: rules.classify(base) for base in expected} == expected
    # Pionex names this market ANT and its asset ANTX.
    assert rules.classify("NEWCO", "NEWCOX") == "unclassified"
    assert "NVDAX" in rules.bases_of("stock", "fund")
    assert "AVAX" not in rules.bases_of("stock", "fund", "commodity")


def test_one_coin_in_two_classes_is_rejected(tmp_path: Path) -> None:
    config = json.loads((ROOT / CONFIG).read_text(encoding="utf-8"))
    config["classes"]["crypto"].append("NVDAX")
    path = tmp_path / "pairs.json"
    path.write_text(json.dumps(config), encoding="utf-8")
    with pytest.raises(ValueError, match="two asset classes"):
        load_pair_rules(ROOT, str(path))


def test_every_live_usdt_coin_appears_once_and_prefers_the_perpetual() -> None:
    coins = discover(
        [perp("BTC"), perp("HALTED", status="SUSPEND"), perp("HIDDEN")],
        [spot("BTC"), spot("OLD"), spot("OFF", enable=False),
         {"symbol": "ETH_BTC", "enable": True}],
        [ticker("BTC_USDT_PERP", "100", "9"), ticker("BTC_USDT", "101"), ticker("OLD_USDT", "2")],
        [{"symbol": "BTC_USDT_PERP", "bidPrice": "99.95", "askPrice": "100.05"},
         {"symbol": "OLD_USDT", "bidPrice": "", "askPrice": "2"}],
    )
    assert list(coins) == ["OLD", "BTC"]
    assert (coins["BTC"].symbol, coins["BTC"].market) == ("BTC_USDT_PERP", "PERP")
    assert coins["BTC"].spot_symbol == "BTC_USDT"
    assert coins["BTC"].spread_bps == pytest.approx(10)
    assert (coins["BTC"].price, coins["BTC"].spot_price) == (100, 101)
    assert (coins["BTC"].quote_amount_24h, coins["BTC"].spot_quote_amount_24h) == (9, 10)
    assert coins["OLD"].spot_price is None
    assert (coins["OLD"].symbol, coins["OLD"].market) == ("OLD_USDT", "SPOT")
    assert coins["OLD"].spread_bps is None


def test_same_name_with_a_different_price_is_not_joined() -> None:
    coins = discover([perp("LIT")], [spot("LIT")],
                     [ticker("LIT_USDT_PERP", "2.3"), ticker("LIT_USDT", "0.4")])
    assert coins["LIT"].spot_symbol is None


def test_coin_without_a_ticker_stays_in_the_list() -> None:
    coin = discover([], [spot("QUIET")], [])["QUIET"]
    assert (coin.price, coin.quote_amount_24h, coin.trade_count_24h) == (None, 0.0, 0)
