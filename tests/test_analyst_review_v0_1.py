from __future__ import annotations

from crypto_autopilot.models import Candle
from crypto_autopilot.research import analyst_review_v0_1 as monthly
from crypto_autopilot.research.trend_family_evaluation_v0_1 import utc_ms

START, FEBRUARY, MARCH = (utc_ms(f"2027-0{month}T00:00:00Z") for month in ("1-03", "2-01", "3-01"))
DAY = 86_400_000
RULES = {"capital": 10_000, "minimum_closed_trades": 30, "minimum_trades_per_method": 10}
OVERLAP = {"minimum_days": 20, "minimum_correlation": 0.8, "minimum_positions": 2,
           "minimum_shared_positions": 0.5}


def trades(play: str, count: int, r: float, at: int = FEBRUARY - DAY) -> list[dict]:
    return [{"play": play, "situation": "UP_QUIET", "r": r, "netPnlUsd": r * 50, "exitedAtMs": at,
             "coin": str(i)} for i in range(count)]


def account(closed: list[dict], equity: float = 10_100) -> dict:
    return {"closed": closed, "days": [{"atMs": FEBRUARY - DAY, "equityUsd": equity}]}


def look(row: dict, through: int = FEBRUARY + DAY) -> dict:
    bitcoin = [Candle(START, 100, 100, 100, 100, 1), Candle(FEBRUARY - DAY, 102, 103, 101, 102, 1),
               Candle(FEBRUARY, 1, 1, 1, 1, 1)]
    return monthly.review(row, start_ms=START, through_ms=through, rules=RULES, bitcoin=bitcoin)


def test_a_review_comes_once_a_month_and_waits_for_enough_trades() -> None:
    first = look(account([]), START + DAY)
    assert first == {"nextAtMs": FEBRUARY, "status": "NOT_YET"}
    late = trades("A", 29, 1) + trades("A", 5, 1, FEBRUARY + 1)
    few = look(account(late))
    assert few["status"] == "TOO_FEW_TRADES" and few["closedCount"] == 29
    assert few["nextAtMs"] == MARCH and "lookAt" not in few


def test_it_names_one_weak_method_and_compares_with_cash_and_bitcoin() -> None:
    row = account([*trades("A", 20, 0.5), *trades("B", 12, -0.2), *trades("C", 11, -0.4),
                   *trades("D", 3, -1)])
    found = look(row)
    # D lost more, but three trades say nothing yet.
    assert found["status"] == "LOOK_AT_ONE_METHOD" and found["lookAt"] == "C"
    assert found["beatsCash"] and not found["beatsBitcoin"] and found["bitcoinPct"] == 2
    assert [play["closedCount"] for play in found["plays"]] == [20, 12, 11, 3]
    assert look(account(trades("A", 30, 0.5)))["status"] == "KEEP"
    assert monthly.month_start(utc_ms("2027-12-31T23:00:00Z"), 1) == utc_ms("2028-01-01T00:00:00Z")


def test_only_different_people_who_do_the_same_are_reported() -> None:
    def row(name: str, person: str, coins: str, sign: int = 1) -> dict:
        return {"id": name, "inspiredBy": person, "open": [{"coin": c, "side": "LONG"} for c in coins],
                "days": [{"equityUsd": 10_000 + sign * (i % 3) * 10} for i in range(25)]}
    rows = [row("a", "A", "XY"), row("a2", "A", "XY"), row("b", "B", "Q"), row("c", "C", "XYZ", -1)]
    found = monthly.overlap(rows, capital=10_000, rules=OVERLAP)
    assert [pair["ids"] for pair in found] == [["a", "b"], ["a", "c"], ["a2", "b"], ["a2", "c"]]
    assert found[0]["correlation"] == 1 and found[1]["sharedPositions"] == 2
    short = [{**item, "days": item["days"][:5]} for item in rows[2:]]
    assert monthly.overlap(short, capital=10_000, rules=OVERLAP) == []
