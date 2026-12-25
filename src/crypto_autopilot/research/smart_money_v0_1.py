"""Read from public headlines what well-known people bought or sold.

A headline is what a news source says. It does not prove who owns a wallet, so every result
keeps the headline and its link.
"""
from __future__ import annotations

import re
from collections.abc import Iterable, Mapping, Sequence
from datetime import datetime
from email.utils import parsedate_to_datetime
from xml.etree import ElementTree

HOUR_MS = 3_600_000
DAY_MS = 24 * HOUR_MS
MAXIMUM_BYTES = 5_000_000

NEWS = "{http://www.google.com/schemas/sitemap-news/0.9}"
SITEMAP = "{http://www.sitemaps.org/schemas/sitemap/0.9}"

COIN_NAMES = {"BITCOIN": "BTC", "BITCOINS": "BTC", "ETHER": "ETH", "ETHEREUM": "ETH", "SOLANA": "SOL",
              "STABLECOINS": "USD", "USDT": "USD", "USDC": "USD", "USD1": "USD"}
UNITS = {"": 1, "K": 1e3, "M": 1e6, "MILLION": 1e6, "B": 1e9, "BILLION": 1e9}

# The first kind that matches wins, so a sale is not hidden by the transfer that led to it.
ACTIONS = (
    ("SELL", r"sells|sold|dumps|dumped|offloads|offloaded"),
    ("BUY", r"buys|bought|purchases|purchased|acquires|acquired|adds|added|accumulates|accumulated"),
    ("LONG", r"longs|longed|opens? (?:an? )?(?:\S+ )?long|opened (?:an? )?(?:\S+ )?long"),
    ("SHORT", r"shorts|shorted|opens? (?:an? )?(?:\S+ )?short|opened (?:an? )?(?:\S+ )?short"),
    ("TO_EXCHANGE", r"deposits|deposited|sends|sent|transfers|transferred|moves|moved"),
    ("FROM_EXCHANGE", r"withdraws|withdrew"),
)
# Something that did not happen, or that someone only asks or expects.
UNSURE = re.compile(r"\?|\b(?:not|never|stops?|stopped|halts?|paus\w+|den(?:y|ies|ied)|may|might|could|would|will|"
                    r"if|plans?|planned|expect\w*|consider\w*|rumou?r\w*|shares|stock)\b", re.IGNORECASE)
SAYS = re.compile(r":|\b(?:says?|said|calls?|believes?|predicts?|warns?|bullish|bearish|recommend\w*)\b", re.IGNORECASE)

NUMBER = r"(?P<number>\d[\d,]*(?:\.\d+)?)\s?(?P<unit>[KMB]\b|million\b|billion\b)?"
COUNT_OF_COIN = re.compile(rf"(?P<dollar>\$?){NUMBER}\s+(?:worth of\s+|in\s+|of\s+)?(?:units of\s+|tokens of\s+)?"
                           r"\$?(?P<coin>[A-Za-z][A-Za-z0-9]{1,11})\b", re.IGNORECASE)


def read_sitemap(body: bytes, source: str) -> list[dict]:
    """The headlines of a news sitemap."""
    return [{"title": row.findtext(f".//{NEWS}title", "").strip(), "url": row.findtext(f"{SITEMAP}loc", "").strip(),
             "atMs": iso_ms(row.findtext(f".//{NEWS}publication_date", "")), "source": source}
            for row in parse(body).iter(f"{SITEMAP}url")]


def read_feed(body: bytes, source: str) -> list[dict]:
    """The headlines of an RSS feed."""
    return [{"title": row.findtext("title", "").strip(), "url": row.findtext("link", "").strip().split("?")[0],
             "atMs": round(parsedate_to_datetime(row.findtext("pubDate", "")).timestamp() * 1000), "source": source}
            for row in parse(body).iter("item")]


def parse(body: bytes) -> ElementTree.Element:
    if len(body) > MAXIMUM_BYTES or b"<!ENTITY" in body:
        raise ValueError("Unexpected document")
    return ElementTree.fromstring(body)


def iso_ms(text: str) -> int:
    return round(datetime.fromisoformat(text.replace("Z", "+00:00")).timestamp() * 1000)


def mentioned(title: str, people: Iterable[Mapping]) -> tuple[Mapping, int] | None:
    """The person a headline names first, and where the name ends."""
    found = [(match.start(), -match.end(), person) for person in people for name in person["names"]
             if (match := re.search(rf"(?<![\w-]){re.escape(name)}(?!\w)", title))]
    if not found:
        return None
    _, end, person = min(found, key=lambda row: row[:2])
    return person, -end


def read_trade(title: str, name_end: int, coins: set[str]) -> dict | None:
    """What the named person did with which coin, or None when the headline does not say so plainly."""
    rest = title[name_end:]
    if UNSURE.search(rest):
        return None
    for action, words in ACTIONS:
        verb = re.search(rf"\b(?:{words})\b", rest, re.IGNORECASE)
        if not verb:
            continue
        for match in COUNT_OF_COIN.finditer(rest, verb.end()):
            name = match["coin"].upper()
            coin = COIN_NAMES.get(name, name)
            if coin not in coins and coin != "USD":
                continue
            if coin == "USD" and action not in {"TO_EXCHANGE", "FROM_EXCHANGE"}:
                continue
            value = float(match["number"].replace(",", "")) * UNITS[(match["unit"] or "").upper()]
            dollars = bool(match["dollar"]) or coin == "USD"
            return {"action": action, "coin": coin, "amount": None if dollars else value,
                    "usd": value if dollars else None}
    return None


def is_statement(title: str, name_end: int) -> bool:
    return bool(SAYS.search(title[name_end:]))


def merge(known: Sequence[Mapping], new: Iterable[Mapping], same_hours: float) -> list[dict]:
    """Add new events. Two reports of one trade count once, and the earlier one stays."""
    events: list[dict] = []
    for row in sorted((*known, *new), key=lambda row: row["atMs"]):
        if any(row["url"] == old["url"] or is_same(row, old, same_hours) for old in events):
            continue
        events.append(dict(row))
    return events


def is_same(row: Mapping, old: Mapping, same_hours: float) -> bool:
    if (row["person"], row["coin"]) != (old["person"], old["coin"]) or row["atMs"] - old["atMs"] > same_hours * HOUR_MS:
        return False
    # Coins that go to an exchange and their sale are often reported as two events.
    leaving = {"SELL", "TO_EXCHANGE"}
    if row["action"] != old["action"] and not {row["action"], old["action"]} <= leaving:
        return False
    for key in ("amount", "usd"):
        if row[key] is not None and old[key] is not None:
            return row[key] == old[key]
    return row["source"] != old["source"]
