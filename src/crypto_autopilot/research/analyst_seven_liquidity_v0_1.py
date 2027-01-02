"""Dollar liquidity as the Federal Reserve published it, from the dated pages of its H.4.1 release.

A dated page keeps the numbers of its own day, so a later revision never reaches an earlier
decision. The pages need no key. All amounts are millions of dollars, and the three numbers are
the levels of the same Wednesday:

    net liquidity = total assets - Treasury General Account - reverse repurchases with others

A number may be used from the minute of its publication, usually Thursday 16:30 in New York.
"""
from __future__ import annotations

import re
from bisect import bisect_right
from collections.abc import Iterable, Mapping, Sequence
from datetime import datetime, timedelta
from html.parser import HTMLParser
from typing import Any
from zoneinfo import ZoneInfo

NEW_YORK = ZoneInfo("America/New_York")
# The first date of a dated page is its own. Not every page repeats the time, which is 16:30.
DATE = re.compile(
    r"\b((?:January|February|March|April|May|June|July|August|September|October|November|December)"
    r" \d{1,2}, \d{4})\b")
NUMBER = re.compile(r"[+-]?\s*\d{1,3}(?:,\d{3})*")
# Until 2021 a table was plain text: a name, then numbers with a detached sign.
PLAIN = re.compile(r"[-+\d,()\s]+")
DAY_MS, WEEK_DAYS = 86_400_000, 7


class _Rows(HTMLParser):
    """The cells of every table row, and the plain text of the page."""

    def __init__(self) -> None:
        super().__init__()
        self.rows: list[list[str]] = []
        self.text: list[str] = []
        self._row: list[str] | None = None
        self._cell: list[str] | None = None

    def _close_cell(self) -> None:
        if self._cell is not None and self._row is not None:
            self._row.append(" ".join("".join(self._cell).split()))
        self._cell = None

    def _close_row(self) -> None:
        self._close_cell()
        if self._row:
            self.rows.append(self._row)
        self._row = None

    def handle_starttag(self, tag: str, attrs: Any) -> None:
        if tag == "tr":
            self._close_row()
            self._row = []
        elif tag in ("td", "th"):
            self._close_cell()
            self._cell = []
        elif tag in ("br", "p") and self._cell is not None:
            self._cell.append(" ")

    def handle_endtag(self, tag: str) -> None:
        if tag in ("td", "th"):
            self._close_cell()
        elif tag in ("tr", "table"):
            self._close_row()

    def handle_data(self, data: str) -> None:
        self.text.append(data)
        if self._cell is not None:
            self._cell.append(data)


def _label(row: Sequence[str]) -> str:
    """The name of a row without its footnote numbers."""
    return re.sub(r"[\s\d(),]+$", "", row[0]).casefold() if row else ""


def _numbers(row: Sequence[str]) -> list[int]:
    return [int(re.sub(r"[\s,]", "", cell)) for cell in row[1:] if NUMBER.fullmatch(cell)]


def parse_release(html: str) -> dict[str, Any]:
    """The publication time and the three Wednesday levels of one page, or ValueError."""
    page = _Rows()
    page.feed(html)
    page.close()
    found = DATE.search(" ".join(" ".join(page.text).split()))
    if not found:
        raise ValueError("The release date is missing")
    published = datetime.strptime(found[1] + " 16:30", "%B %d, %Y %H:%M")
    rows = page.rows + [
        [line[0], *re.findall(r"\(0\)|[+-]?\s*\d[\d,]*", line[1])]
        for text in page.text if "\n" in text for line in (
            row.strip().split("  ", 1) for row in text.splitlines())
        if len(line) == 2 and PLAIN.fullmatch(line[1])]
    values: dict[str, int] = {}
    repurchases = False
    for row in rows:
        label, numbers = _label(row), _numbers(row)
        if label.startswith("reverse repurchase agreements"):
            repurchases = True
        # Table 1 ends each row with the level of the Wednesday.
        elif label == "others" and repurchases and numbers:
            values.setdefault("reverse_repos", numbers[-1])
        elif label.startswith("u.s. treasury, general account") and numbers:
            values.setdefault("treasury_account", numbers[-1])
        # The statement of condition gives the level first and then two changes.
        elif label == "total assets" and len(numbers) >= 3:
            values.setdefault("total_assets", numbers[-3])
    if set(values) != {"reverse_repos", "treasury_account", "total_assets"}:
        raise ValueError(f"The page lacks a number: {sorted(values)}")
    check(values)
    return {"published_ms": int(published.replace(tzinfo=NEW_YORK).timestamp() * 1000), **values}


def check(values: Mapping[str, int]) -> None:
    """A wrong unit or column shows as an impossible size."""
    if not (500_000 < values["total_assets"] < 50_000_000
            and 0 <= values["treasury_account"] < values["total_assets"] / 2
            and 0 <= values["reverse_repos"] < values["total_assets"] / 2):
        raise ValueError(f"Impossible amounts: {dict(values)}")


def next_release_ms(published_ms: int) -> int:
    """The Thursday 16:30 after the last release. A holiday only makes the page come later."""
    last = datetime.fromtimestamp(published_ms / 1000, NEW_YORK)
    day = last.date() + timedelta(days=(3 - last.weekday() - 1) % WEEK_DAYS + 1)
    if day - last.date() < timedelta(days=3):  # It came early, on a Wednesday.
        day += timedelta(days=WEEK_DAYS)
    return int(datetime(day.year, day.month, day.day, 16, 30, tzinfo=NEW_YORK).timestamp() * 1000)


class Liquidity:
    """RISING, FALLING or FLAT at any time, from the releases that were public by then."""

    def __init__(self, releases: Iterable[Mapping[str, int]]) -> None:
        self.releases = sorted(releases, key=lambda row: row["published_ms"])
        self._times = [row["published_ms"] for row in self.releases]

    @staticmethod
    def net(row: Mapping[str, int]) -> int:
        return row["total_assets"] - row["treasury_account"] - row["reverse_repos"]

    def state(self, at_ms: int, *, weeks: int, minimum_change: float,
              oldest_days: int) -> str | None:
        """None means that the numbers are missing or too old, which allows no purchase."""
        last = bisect_right(self._times, at_ms) - 1
        if last < weeks or at_ms - self._times[last] > oldest_days * DAY_MS:
            return None
        # A missing week would compare a longer time, so it is not used.
        if self._times[last] - self._times[last - weeks] > (weeks * WEEK_DAYS + 4) * DAY_MS:
            return None
        before = self.net(self.releases[last - weeks])
        change = self.net(self.releases[last]) / before - 1
        return "RISING" if change >= minimum_change else (
            "FALLING" if change <= -minimum_change else "FLAT")
