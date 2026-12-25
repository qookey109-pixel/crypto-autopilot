from __future__ import annotations

import json
import sys
from email.utils import format_datetime
from datetime import UTC, datetime
from pathlib import Path

import pytest

from crypto_autopilot.research import smart_money_v0_1 as smart

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import run_smart_money_v0_1 as runner  # noqa: E402

CONFIG = json.loads((ROOT / "config/smart_money_v0_1.json").read_text(encoding="utf-8"))
PEOPLE = CONFIG["people"]
COINS = {"BTC", "ETH", "SOL", "VVV", "HYPE", "ENA", "UNI", "WLFI"}
DAY, HOUR = smart.DAY_MS, smart.HOUR_MS
NOW = 1_798_156_800_000  # 2026-12-25 00:00 UTC


def read(title: str) -> tuple | None:
    found = smart.mentioned(title, PEOPLE)
    trade = found and smart.read_trade(title, found[1], COINS)
    return trade and (found[0]["id"], trade["action"], trade["coin"], trade["amount"], trade["usd"])


@pytest.mark.parametrize(("title", "expected"), [
    ("Arthur Hayes added another 15,625 $VVV to his position, with an average entry of $31.08",
     ("hayes", "BUY", "VVV", 15_625, None)),
    ("Arthur Hayes adds to his altcoin holdings again, just purchased 8237 units of VVV.",
     ("hayes", "BUY", "VVV", 8_237, None)),
    ("Arthur Hayes Adds $2.5M in ETH After HYPE and ZEC Criticism", ("hayes", "BUY", "ETH", None, 2.5e6)),
    ("Kyle Samani sold another 100K $SOL, 1.57M SOL sold since Nov 18", ("samani", "SELL", "SOL", 1e5, None)),
    ("Kyle Samani unstaked 220,000 SOL again and sent 100,000 SOL to FalconX",
     ("samani", "TO_EXCHANGE", "SOL", 1e5, None)),
    ("Garrett Jin withdrew another 150 million USDT from Binance", ("jin", "FROM_EXCHANGE", "USD", None, 1.5e8)),
    ("Garrett Jin withdrew another $68.31M in stablecoins from Binance", ("jin", "FROM_EXCHANGE", "USD", None, 6.831e7)),
    ("Strategy buys 1,500 Bitcoin for $68 million", ("saylor", "BUY", "BTC", 1_500, None)),
    ("World Liberty Financial sold 5,000 ETH", ("trump", "SELL", "ETH", 5_000, None)),
    # What did not happen, what someone else did, and what names no coin.
    ("Strategy may buy 1,500 BTC", None),
    ("Will Strategy stop buying after 1,500 BTC?", None),
    ("Hyperliquid Strategies bought 900 HYPE", None),
    ("SOL Strategies sold 35% of its SOL", None),
    ("Trader copies Arthur Hayes", None),
    ("Trump Media stock sells off as 500 BTC move", None),
    ("Arthur Hayes has accumulated $4.52M in crypto since Dec 8, across HYPE, ENA, UNI and VVV", None),
    ("A whale bought 900 ETH from Garrett Jin", None),
])
def test_a_headline_counts_only_when_it_plainly_says_who_traded_which_coin(title: str, expected: tuple | None) -> None:
    assert read(title) == expected


def event(hours: float, **changes: object) -> dict:
    return {"person": "samani", "action": "SELL", "coin": "SOL", "amount": 3e5, "usd": None, "source": "Lookonchain",
            "atMs": round(hours * HOUR), "url": f"https://x/{hours}/{changes}", **changes}


def test_two_reports_of_one_trade_count_once() -> None:
    kept = smart.merge([event(1)], [
        event(0, action="TO_EXCHANGE"),                        # its transfer to the desk
        event(3, source="Decrypt", amount=None, usd=1.8e7),    # the press, with dollars
        event(4, amount=1e5), event(5, coin="ETH"), event(30)], 24)
    assert [row["atMs"] // HOUR for row in kept] == [0, 4, 5, 30]


def sitemap(*rows: tuple[int, str]) -> bytes:
    urls = "".join(
        f"<url><loc>https://www.lookonchain.com/feeds/{number}</loc><news:news><news:publication_date>"
        f"{datetime.fromtimestamp(at / 1000, UTC).isoformat()}</news:publication_date><news:title>{title}</news:title>"
        "</news:news></url>" for number, (at, title) in enumerate(rows))
    return ('<?xml version="1.0"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" '
            f'xmlns:news="http://www.google.com/schemas/sitemap-news/0.9">{urls}</urlset>').encode()


def rss(at: int, title: str, link: str) -> bytes:
    when = format_datetime(datetime.fromtimestamp(at / 1000, UTC))
    return (f"<rss><channel><item><title><![CDATA[{title}]]></title><link>{link}?source=rss</link>"
            f"<pubDate>{when}</pubDate></item></channel></rss>").encode()


class Web:
    """The public sources."""

    def __init__(self) -> None:
        self.asked: list[str] = []
        self.down: tuple[str, ...] = ()
        self.headlines = [(NOW - 2 * HOUR, "Arthur Hayes bought 100 $VVV"),
                          (NOW - 3 * HOUR, "Arthur Hayes: Adding altcoins now is a last gasp"),
                          (NOW - 3 * HOUR, "Bitcoin rebounds above $50,000")]

    def __call__(self, url: str, body: dict | None = None) -> bytes:
        kind = body["type"] if body else url
        self.asked.append(kind)
        if any(part in kind for part in self.down):
            raise OSError("down")
        if kind == "allMids":
            return b'{"VVV": "33", "BTC": "50000", "ETH": "1500", "@1": "2"}'
        if kind == "candleSnapshot":
            return json.dumps([{"t": body["req"]["startTime"], "o": "30"}]).encode()
        if url == CONFIG["sources"]["headlines"]["url"]:
            return sitemap(*self.headlines)
        if "medium" in url:
            return rss(NOW - 11 * DAY, "Santa Baby", "https://cryptohayes.medium.com/santa-baby")
        return rss(NOW - DAY, "ZachXBT accuses a team", "https://news.example/a")


def refresh(folder: Path, web: Web, now_ms: int = NOW) -> dict:
    return runner.refresh(folder, now_ms=now_ms, config=CONFIG, fetcher=web, sleep=lambda _: None, listed=lambda: {"BTC"})


def test_the_view_shows_who_bought_what_and_keeps_it_after_the_headline_is_gone(tmp_path: Path) -> None:
    web = Web()
    view = refresh(tmp_path, web)
    first = view["events"][0]
    assert (first["person"], first["action"], first["coin"], first["price"], first["priceNow"], first["listed"]) == (
        "hayes", "BUY", "VVV", 30, 33, False)
    assert [row["person"] for row in view["events"]] == ["hayes", "saylor", "trump"]
    assert [row["title"] for row in view["statements"]] == ["Arthur Hayes: Adding altcoins now is a last gasp", "Santa Baby"]
    assert view["statements"][1]["url"] == "https://cryptohayes.medium.com/santa-baby"
    assert view["warnings"][0]["title"] == "ZachXBT accuses a team" and len(view["warnings"]) == 2
    assert {row["id"]: row["lastAtMs"] for row in view["people"]}["jin"] is None

    web.asked.clear()
    web.headlines = [(NOW, "Nothing about them")]
    later = refresh(tmp_path, web, NOW + HOUR)
    assert later["events"][0]["title"] == first["title"]
    assert "candleSnapshot" not in web.asked  # The price at the news is asked only once.
    assert len(web.asked) == len(set(web.asked))
    assert not [row for row in refresh(tmp_path, web, NOW + 61 * DAY)["events"]]


def test_a_source_that_is_down_keeps_the_last_answer_with_its_time(tmp_path: Path) -> None:
    web = Web()
    refresh(tmp_path, web)
    web.down = ("cointelegraph", "allMids")
    assert refresh(tmp_path, web, NOW + HOUR)["readAtMs"] == NOW + HOUR
    web.down = ("lookonchain",)
    with pytest.raises(SystemExit):
        refresh(tmp_path, web, NOW + 2 * HOUR)
    view = json.loads((tmp_path / "view.json").read_text(encoding="utf-8"))
    assert view["readAtMs"] == NOW + HOUR and view["events"][0]["person"] == "hayes"


def test_an_older_state_is_not_read(tmp_path: Path) -> None:
    (tmp_path / "state.json").write_text('{"selection": {}, "parts": {}}', encoding="utf-8")
    assert refresh(tmp_path, Web())["status"] == "READY"


def test_a_document_with_entities_is_refused() -> None:
    with pytest.raises(ValueError, match="Unexpected"):
        smart.read_feed(b'<!DOCTYPE a [<!ENTITY b "c">]><rss/>', "x")


def test_the_feature_is_free_display_only_and_names_few_people() -> None:
    limits = CONFIG["limits"]
    assert limits["hyperliquid_weight_per_minute"] < limits["hyperliquid_official_weight_per_minute"]
    assert len(PEOPLE) <= 6 and {person["basis"] for person in PEOPLE} == {"TRACKED_WALLET", "COMPANY"}
    assert CONFIG["monthly_budget_usd"] == 0 and not any(CONFIG["authority"].values())
    receipt = json.loads((ROOT / CONFIG["authority_receipt"]).read_text(encoding="utf-8"))
    workflow = (ROOT / receipt["workflow"]).read_text(encoding="utf-8")
    for denied in ("secrets.", ": write", "pull_request", "schedule:"):
        assert denied not in workflow
    readers = [path for folder in ("src", "scripts") for path in (ROOT / folder).rglob("*.py")
               if "smart_money" in path.read_text(encoding="utf-8")]
    assert {path.name for path in readers} == {"run_smart_money_v0_1.py", "validate_dashboard_static.py"}
