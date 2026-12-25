from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

from crypto_autopilot.research import smart_money_v0_1 as smart

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import run_smart_money_v0_1 as runner  # noqa: E402

CONFIG = json.loads((ROOT / "config/smart_money_v0_1.json").read_text(encoding="utf-8"))
RULES = CONFIG["entries"]
DAY, HOUR = smart.DAY_MS, smart.HOUR_MS
NOW = 1_798_156_800_000  # 2026-12-25 00:00 UTC
GOOD, BUSY, LOSER = ("0x" + digit * 40 for digit in "abc")


def fill(tid: int, at_ms: int, side: str, size: float, start: float, *, coin="SOL", price=100.0) -> dict:
    return {"tid": tid, "time": at_ms, "coin": coin, "side": side, "px": str(price), "sz": str(size),
            "startPosition": str(start)}


def test_an_entry_starts_from_flat_and_joins_additions_of_a_day() -> None:
    entries = smart.find_entries([
        fill(2, 2 * HOUR, "B", 300, 300, price=110.0),
        fill(1, 0, "B", 300, 0),
        fill(3, 30 * HOUR, "B", 500, 600),          # adds later: no new entry
        fill(4, 40 * HOUR, "A", 1100, 1100),        # closes
        fill(5, 50 * HOUR, "A", 400, 0),            # short from flat
        fill(6, 80 * HOUR, "B", 1000, -400),        # flips: only 600 opens
        fill(7, 0, "B", 10, 0, coin="ETH"),         # too small
        fill(8, 0, "B", 9000, 0, coin="@107"),      # spot
        fill(10, 0, "B", 9000, 0, coin="#199900"),  # a prediction
        fill(9, 0, "B", 9000, 0, coin="xyz:TSLA"),  # another operator's market
    ], RULES)
    assert [(row.side, row.at_ms // HOUR, row.price, row.usd) for row in entries] == [
        ("LONG", 0, 105.0, 63_000), ("SHORT", 50, 100.0, 40_000), ("LONG", 80, 100.0, 60_000)]


def test_a_gain_counts_only_beyond_what_the_coin_usually_does() -> None:
    # The coin rises one percent every four hours, so buying it at any time needs no skill.
    closes = {bar * smart.BAR_MS: 1.01 ** bar for bar in range(200)}
    usual = smart.Entry("SOL", "LONG", 40 * smart.BAR_MS, 1.01 ** 40, 1e5)
    assert smart.entry_gain(usual, closes, 72) == pytest.approx(0)
    lower = smart.Entry("SOL", "LONG", 40 * smart.BAR_MS, 1.01 ** 40 * .9, 1e5)
    assert smart.entry_gain(lower, closes, 72) > .1
    assert smart.entry_gain(smart.Entry("SOL", "SHORT", *(40 * smart.BAR_MS, 1.01 ** 40 * .9, 1e5)), closes, 72) < -.1
    assert smart.entry_gain(smart.Entry("SOL", "LONG", 199 * smart.BAR_MS, 1, 1e5), closes, 72) is None


def test_many_entries_of_one_lucky_day_do_not_qualify() -> None:
    rules = CONFIG["score"]
    assert not smart.qualifies(smart.summarize([(hour * HOUR, .1) for hour in range(20)]), rules)
    steady = [(day * DAY, .02 if day % 4 else -.01) for day in range(20)]
    assert smart.qualifies(smart.summarize(steady), rules)
    faded = [(day * DAY, .05 if day < 10 else -.01 if day % 2 else .005) for day in range(20)]
    assert not smart.qualifies(smart.summarize(faded), rules)


def leaderboard_row(address: str, *, account=5e6, profit=9e6, month=1e5, volume=2e7) -> dict:
    return {"ethAddress": address, "accountValue": str(account), "windowPerformances": [
        ["month", {"pnl": str(month), "vlm": str(volume)}], ["allTime", {"pnl": str(profit), "vlm": "1"}]]}


def test_market_makers_and_accounts_that_lost_are_no_candidates() -> None:
    rows = [leaderboard_row(GOOD), leaderboard_row(BUSY, volume=9e8), leaderboard_row(LOSER, month=-1),
            leaderboard_row("0x" + "d" * 40, account=50), leaderboard_row("0x" + "f" * 40, volume=1), leaderboard_row("0x" + "e" * 40, profit=2e7)]
    assert smart.candidates(rows, CONFIG["candidates"]) == ["0x" + "e" * 40, GOOD]


def position(coin: str, size: float, entry: float, price: float) -> dict:
    return {"position": {"coin": coin, "szi": str(size), "entryPx": str(entry),
                         "positionValue": str(abs(size) * price)}}


def test_coins_with_more_holders_come_first_and_keep_both_sides() -> None:
    prices = {"SOL": 120.0, "BTC": 50_000.0}
    def read(*rows):
        return smart.read_positions({"marginSummary": {"accountValue": "1000000"}, "assetPositions": rows},
                                    prices, CONFIG["display"])
    held = {"a": read(position("SOL", 1000, 100, 120), position("BTC", 2, 40_000, 50_000)),
            "b": read(position("SOL", 3000, 110, 120)), "c": read(position("SOL", -1000, 130, 120))}
    coin, other = smart.held_coins(held)
    assert other["coin"] == "BTC"
    assert (coin["coin"], coin["long"]["traders"], coin["short"]["traders"]) == ("SOL", 2, 1)
    assert coin["long"]["entryPrice"] == pytest.approx(107.5)
    assert held["c"][0]["gainPct"] == pytest.approx(100 / 13)


def test_a_filing_links_to_the_newest_report_of_current_events() -> None:
    recent = {"form": ["4", "8-K", "8-K"], "accessionNumber": ["1-26-1", "0001-26-2", "0001-26-1"],
              "acceptanceDateTime": ["2026-12-22T00:00:00.000Z", "2026-12-21T13:45:21.000Z", "2026-12-14T13:45:21.000Z"],
              "primaryDocument": ["a.xml", "form8-k.htm", "old.htm"]}
    item = runner.read_company(CONFIG["companies"][0], CONFIG,
                               lambda url: json.dumps({"filings": {"recent": recent}}).encode())
    assert item["url"] == "https://www.sec.gov/Archives/edgar/data/1050446/0001262/form8-k.htm"
    assert item["atMs"] == 1_797_860_721_000


class Web:
    """Answers like the sources do. GOOD buys before each rise of a coin that otherwise stands still."""

    def __init__(self) -> None:
        self.asked: list[str] = []
        self.down: set[str] = set()
        start = NOW - 90 * DAY
        self.jumps = [start + (4 + 5 * number) * DAY for number in range(16)]
        self.fills = []
        for number, jump in enumerate(self.jumps):
            price = self.price(jump - DAY)
            self.fills += [fill(2 * number, jump - DAY, "B", 1000, 0, price=price),
                           fill(2 * number + 1, jump + 3 * DAY, "A", 1000, 1000, price=price)]

    def price(self, at_ms: int) -> float:
        return 100 * 1.05 ** sum(jump <= at_ms for jump in self.jumps)

    def __call__(self, url: str, body: dict | None = None) -> bytes:
        kind = body["type"] if body else url
        self.asked.append(kind)
        if any(part in url for part in self.down):
            raise OSError("down")
        return json.dumps(self.answer(url, body)).encode() if "substack" not in url else (
            b"<rss><channel><item><title>Santa</title><link>https://cryptohayes.substack.com/p/a</link>"
            b"<pubDate>Mon, 14 Dec 2026 12:00:00 GMT</pubDate></item></channel></rss>")

    def answer(self, url: str, body: dict | None) -> object:
        if url.endswith("leaderboard"):
            return {"leaderboardRows": [leaderboard_row(GOOD), leaderboard_row(BUSY, profit=8e6)]}
        if body is None:
            raise OSError("no such page")
        if body["type"] == "allMids":
            return {"SOL": str(self.price(NOW)), "@107": "1"}
        if body["type"] == "clearinghouseState":
            return {"marginSummary": {"accountValue": "1000000"},
                    "assetPositions": [position("SOL", 1000, 100, self.price(NOW))]}
        if body["type"] == "candleSnapshot":
            return [{"t": time, "c": str(self.price(time + smart.BAR_MS))}
                    for time in range(NOW - 90 * DAY, NOW, smart.BAR_MS)]
        if body["user"] == BUSY:  # Every page is full of new trades.
            return [fill(len(self.asked) * 1000 + number, body["startTime"] + number, "B", 1, 0)
                    for number in range(5)]
        return [row for row in self.fills if row["time"] >= body["startTime"]]


def refresh(folder: Path, web: Web, now_ms: int = NOW) -> dict:
    return runner.refresh(folder, now_ms=now_ms, config=CONFIG, fetcher=web, sleep=lambda _: None,
                          listed=lambda: {"SOL"})


def test_the_early_trader_is_chosen_once_a_week_and_read_every_hour(tmp_path: Path) -> None:
    web = Web()
    view = refresh(tmp_path, web)
    traders = view["traders"]
    assert (view["status"], traders["checked"], traders["passed"]) == ("READY", 2, 1)
    trader, = traders["traders"]
    assert trader["address"] == GOOD and trader["record"]["hitRate"] == 1
    assert trader["positions"][0]["listed"] is True
    assert traders["afterChoice"]["entries"] == 0  # Earlier entries do not prove the choice.
    assert view["publications"][0]["title"] == "Santa"
    json.dumps(view, allow_nan=False)

    web.asked.clear()
    refresh(tmp_path, web, NOW + HOUR)
    assert CONFIG["sources"]["leaderboard"] not in web.asked and "candleSnapshot" not in web.asked


def test_entries_after_the_choice_are_judged_after_three_days(tmp_path: Path) -> None:
    web = Web()
    refresh(tmp_path, web)
    web.fills.append(fill(999, NOW + HOUR, "B", 1000, 0, price=web.price(NOW) / 1.1))
    assert refresh(tmp_path, web, NOW + 2 * HOUR)["traders"]["entries"][0]["atMs"] == NOW + HOUR
    state = json.loads((tmp_path / "state.json").read_text(encoding="utf-8"))
    assert [row["gain"] for row in state["followed"].values()] == [None]
    web.answer = lambda url, body, answer=web.answer: (
        [{"t": time, "c": "100"} for time in range(NOW - 85 * DAY, NOW + 4 * DAY, smart.BAR_MS)]
        if body and body["type"] == "candleSnapshot" else answer(url, body))
    after = refresh(tmp_path, web, NOW + 4 * DAY)["traders"]["afterChoice"]
    assert after["entries"] == 1


def test_a_source_that_is_down_keeps_the_last_answer_with_its_time(tmp_path: Path) -> None:
    web = Web()
    refresh(tmp_path, web)
    web.down = {"hyperliquid"}
    view = refresh(tmp_path, web, NOW + 5 * HOUR)
    assert view["traders"]["readAtMs"] == NOW
    web.down = {"hyperliquid", "substack"}
    with pytest.raises(SystemExit):
        refresh(tmp_path, web, NOW + 9 * HOUR)


def test_the_feature_is_free_display_only_and_below_the_official_limits() -> None:
    limits = CONFIG["limits"]
    assert limits["hyperliquid_weight_per_minute"] < limits["hyperliquid_official_weight_per_minute"]
    assert limits["sec_requests_per_second"] < limits["sec_official_requests_per_second"]
    assert CONFIG["monthly_budget_usd"] == 0 and not any(CONFIG["authority"].values())
    receipt = json.loads((ROOT / CONFIG["authority_receipt"]).read_text(encoding="utf-8"))
    workflow = (ROOT / receipt["workflow"]).read_text(encoding="utf-8")
    for denied in ("secrets.", ": write", "pull_request", "schedule:"):
        assert denied not in workflow
    readers = [path for folder in ("src", "scripts") for path in (ROOT / folder).rglob("*.py")
               if "smart_money" in path.read_text(encoding="utf-8")]
    assert {path.name for path in readers} == {"run_smart_money_v0_1.py", "validate_dashboard_static.py"}
