"""Add the H.4.1 releases that are missing. No key, and no request before one can be out.

The committed history is never changed. New weeks go to a small state file beside it.
"""
from __future__ import annotations

import argparse
import json
import time
from collections.abc import Callable
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from crypto_autopilot.research import analyst_seven_liquidity_v0_1 as fed

ROOT = Path(__file__).resolve().parents[1]
HISTORY = ROOT / "config/fed_liquidity_history_v0_1.json"
PAGE = "https://www.federalreserve.gov/releases/h41/{:%Y%m%d}/default.htm"
# Thursday first. Around a holiday the page came on one of the other days.
OTHER_DAYS = (0, 1, 4, -1)
Fetch = Callable[[str], str | None]


def fetch(url: str) -> str | None:
    """The page, or None when no page has this date."""
    request = Request(url, headers={"User-Agent": "research-reader/1.0"})
    for attempt in range(3):
        try:
            with urlopen(request, timeout=60) as response:  # noqa: S310 - one fixed HTTPS host
                return response.read().decode("utf-8", errors="replace")
        except HTTPError as error:
            if error.code == 404:
                return None
            if attempt == 2:
                raise
        except OSError:
            if attempt == 2:
                raise
        time.sleep(5 * (attempt + 1))
    return None


def read(path: Path) -> list[dict[str, Any]]:
    return json.loads(path.read_text(encoding="utf-8"))["releases"] if path.exists() else []


def merged(*lists: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The first list wins, so the committed numbers stay."""
    found: dict[int, dict[str, Any]] = {}
    for rows in lists:
        for row in rows:
            fed.check(row)
            found.setdefault(row["published_ms"], row)
    return [found[key] for key in sorted(found)]


def update(known: list[dict[str, Any]], now_ms: int, *, most: int, get: Fetch = fetch,
           since: date | None = None, pause: float = 0.3) -> tuple[list[dict[str, Any]], list[str]]:
    """New releases after the last known one, and the Thursdays without a readable page."""
    new: list[dict[str, Any]] = []
    missing: list[str] = []
    if known:
        due = fed.next_release_ms(known[-1]["published_ms"])
        day = datetime.fromtimestamp(due / 1000, fed.NEW_YORK).date()
    elif since:
        day = since + timedelta(days=(3 - since.weekday()) % 7)
    else:
        raise ValueError("A first date is needed")
    for _ in range(most):
        due = int(datetime(day.year, day.month, day.day, 16, 30,
                           tzinfo=fed.NEW_YORK).timestamp() * 1000)
        if due > now_ms:
            break
        for shift in OTHER_DAYS:
            actual = day + timedelta(days=shift)
            if actual > datetime.fromtimestamp(now_ms / 1000, fed.NEW_YORK).date():
                continue
            page = get(PAGE.format(actual))
            time.sleep(pause)
            if page is None:
                continue
            try:
                row = fed.parse_release(page)
                # A server that answers every date with its newest page must not fool the reader.
                if datetime.fromtimestamp(row["published_ms"] / 1000, fed.NEW_YORK).date() != actual:
                    raise ValueError("The page has another date")
                new.append(row)
            except ValueError as error:
                print(f"::warning::{actual} {error}")
                continue
            break
        else:
            missing.append(day.isoformat())
            if len(missing) >= 3 and not new:
                break  # The pages changed, so more requests would not help.
        day += timedelta(days=7)
    return new, missing


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state", type=Path, required=True)
    parser.add_argument("--since", type=date.fromisoformat, help="start without any history")
    parser.add_argument("--most", type=int, default=8, help="the largest number of weeks to read")
    parser.add_argument("--output", type=Path, help="tell the workflow whether a week was added")
    args = parser.parse_args()
    known = [] if args.since else merged(read(HISTORY), read(args.state))
    new, missing = update(known, time.time_ns() // 1_000_000, most=args.most, since=args.since)
    rows = merged(known, new)
    args.state.parent.mkdir(parents=True, exist_ok=True)
    args.state.write_text(json.dumps({
        "source": "Federal Reserve H.4.1, dated pages", "unit": "millions of dollars",
        "releases": rows}, separators=(",", ":")) + "\n", encoding="utf-8")
    if args.output:
        with args.output.open("a", encoding="utf-8") as file:
            file.write(f"new={str(bool(new)).lower()}\n")
    print(json.dumps({"known": len(known), "new": len(new), "missing": missing,
                      "first": rows[:1], "last": rows[-1:]}, indent=1))


if __name__ == "__main__":
    main()
