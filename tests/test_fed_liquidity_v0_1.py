from __future__ import annotations

import sys
from datetime import date, datetime
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import run_fed_liquidity_v0_1 as runner

from crypto_autopilot.research import analyst_seven_liquidity_v0_1 as fed


def page(day: str = "July 16, 2020", total: str = "6,958,604", treasury: str = "1,740,455") -> str:
    """Made-up layout with the numbers of one real release."""
    return f"""<html><p>For Release at</p><p>4:30 P.M. Eastern time</p><p>{day}</p>
    <table><tr><th>Others</th><td>9</td></tr>
    <tr><th>Reverse repurchase agreements (12)</th><td>221,442</td><td>-  6,673</td><td>224,229</td></tr>
    <tr><th>Foreign official and international accounts</th><td>221,441</td><td>224,228</td></tr>
    <tr><th>Others</th><td>0</td><td>-      1</td><td>-  4,418</td><td>1</td></tr>
    <tr><th>U.S. Treasury, General Account</th><td>1,655,320</td><td>+  2,222</td><td>{treasury}</td></tr>
    </table><table><tr><th>Total assets</th><td>(0)</td><td>{total}</td><td>+ 37,888</td>
    <td>+3,150,494</td></tr></table></html>"""


def ms(text: str) -> int:
    return int(datetime.fromisoformat(text).timestamp() * 1000)


def rows(values: list[int], first: str = "2026-01-01T21:30:00+00:00") -> list[dict[str, int]]:
    return [{"published_ms": ms(first) + i * 7 * fed.DAY_MS, "total_assets": value,
             "treasury_account": 800_000, "reverse_repos": 0} for i, value in enumerate(values)]


def test_a_page_gives_its_own_publication_time_and_wednesday_levels() -> None:
    assert fed.parse_release(page()) == {
        "published_ms": ms("2020-07-16T20:30:00+00:00"), "total_assets": 6_958_604,
        "treasury_account": 1_740_455, "reverse_repos": 1}
    # Winter time in New York is one hour further from UTC.
    assert fed.parse_release(page("January 7, 2021"))["published_ms"] == ms("2021-01-07T21:30:00+00:00")


def test_an_early_page_is_plain_text() -> None:
    text = """<html><title>H.4.1 Release-- January 04, 2018</title><pre>
  Reverse repurchase agreements (11)                           420,135   +   88,404   -  244,100      392,302
    Foreign official and international accounts                241,000   +    1,000   -   10,000      239,000
    Others                                                     179,135   +   87,404   -  234,100      153,302
  Deposits with F.R. Banks, other than reserve balances
    A name with a long gap                                                                                       x
    U.S. Treasury, General Account                             211,566   +   21,283   -  176,423      169,957 
 Total assets                                                       (0)    4,443,718   -    4,962   -    9,383  
    U.S. Treasury, General Account                                           169,957   -   16,529   -  201,876 
</pre></html>"""
    assert fed.parse_release(text) == {
        "published_ms": ms("2018-01-04T21:30:00+00:00"), "total_assets": 4_443_718,
        "treasury_account": 169_957, "reverse_repos": 153_302}


@pytest.mark.parametrize("bad", [
    "<html>Not found</html>", page(total="6,958"), page().replace("Total assets", "Assets")])
def test_an_unreadable_page_or_a_wrong_unit_is_refused(bad: str) -> None:
    with pytest.raises(ValueError):
        fed.parse_release(bad)


def test_only_published_numbers_decide_and_old_ones_do_not() -> None:
    rule = {"weeks": 4, "minimum_change": 0.003, "oldest_days": 12}
    source = fed.Liquidity(rows([7_000_000] * 5 + [7_100_000, 7_100_000]))
    sixth = source.releases[5]["published_ms"]
    assert source.state(sixth - 1, **rule) == "FLAT"
    assert source.state(sixth, **rule) == "RISING"
    assert source.state(source.releases[3]["published_ms"], **rule) is None
    assert source.state(source.releases[-1]["published_ms"] + 13 * fed.DAY_MS, **rule) is None
    assert fed.Liquidity(rows([7_000_000] * 4 + [6_900_000])).state(
        ms("2026-01-30T00:00:00+00:00"), **rule) == "FALLING"
    gap = rows([7_000_000] * 7)
    del gap[4]
    assert fed.Liquidity(gap).state(gap[-1]["published_ms"], **rule) is None


def test_the_reader_asks_only_when_a_release_is_due_and_finds_a_holiday_page() -> None:
    asked: list[str] = []

    def get(url: str) -> str | None:
        asked.append(url)
        return page("November 27, 2020") if "20201127" in url else None

    known = [fed.parse_release(page("November 19, 2020"))]
    assert runner.update(known, ms("2020-11-26T21:29:00+00:00"), most=8, get=get, pause=0) == ([], [])
    assert not asked
    new, missing = runner.update(known, ms("2020-11-28T00:00:00+00:00"), most=8, get=get, pause=0)
    assert [row["published_ms"] for row in new] == [ms("2020-11-27T21:30:00+00:00")] and not missing
    # After a Friday page the next one is due on the Thursday after it.
    assert fed.next_release_ms(new[0]["published_ms"]) == ms("2020-12-03T21:30:00+00:00")
    assert fed.next_release_ms(ms("2020-11-25T21:30:00+00:00")) == ms("2020-12-03T21:30:00+00:00")
    # Another date on the page means that it is not the page that was asked for.
    assert runner.update(known, ms("2020-11-28T00:00:00+00:00"), most=8, pause=0,
                         get=lambda url: page("July 16, 2020")) == ([], ["2020-11-26"])


def test_the_committed_numbers_stay() -> None:
    old, changed = rows([7_000_000]), rows([7_000_001, 7_000_002])
    assert [row["total_assets"] for row in runner.merged(old, changed)] == [7_000_000, 7_000_002]
    assert runner.update([], ms("2018-01-12T00:00:00+00:00"), most=9, since=date(2018, 1, 9),
                         pause=0, get=lambda url: page("January 11, 2018"))[0]
