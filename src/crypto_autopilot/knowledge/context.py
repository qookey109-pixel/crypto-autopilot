"""Choose what the website shows beside each analyst. It is for reading and decides no trade.

The choice follows fixed rules, so the same catalog always gives the same lists. Nothing here
reads a price, an account or a ranking.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Mapping
from typing import Any

from .catalog import ACCESS, ANALYSTS, STATUS, USES, need

# The page opens with this many. One of them is a counterexample when the analyst has one.
SHOWN = 3
WHY = {"OWN": "這位的知識", "SHARED": "七位共用", "COUNTER": "反例"}
# These two notes explain the sentence about the prices before a trade.
MARKET_NOTES = ("note.regime_axes", "note.closed_frames")


def plain(text: str) -> str:
    """The words of a Markdown text on one line."""
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text).replace("**", "")
    text = " ".join(line.strip().removeprefix("- ") for line in text.splitlines() if line.strip())
    return text.replace("： ", "：").replace("。 ", "。")


def related(catalog: Mapping[str, Any], who: str, use: str) -> list[dict[str, str]]:
    """Own knowledge, then shared knowledge, with a counterexample among the first ones."""
    lists = catalog["analysts"]
    found = [{"id": key, "why": why}
             for why, name in (("OWN", who), ("SHARED", "SHARED"))
             for key, uses in lists[name]["uses"].items() if use in uses]
    if not found:
        return []
    against = sorted(lists[who]["counterexamples"],
                     key=lambda key: use not in catalog["items"][key]["use"])
    counters = [{"id": key, "why": "COUNTER"} for key in against]
    place = min(SHOWN - 1, len(found))
    return [*found[:place], *counters[:1], *found[place:], *counters[1:]]


def describe(
    key: str, catalog: Mapping[str, Any], entries: Mapping[str, Any],
    topics: Mapping[str, Mapping[str, Any]], limits: Mapping[str, str], links: Mapping[str, str],
) -> dict[str, Any]:
    variant = catalog["variants"].get(key)
    row = variant or catalog["items"][key]
    source = variant["parent"] if variant else key
    if source.startswith("note."):
        topic = topics[source[5:]]
        record = row["status"] == "RECORDED"
        text = topic["example"].split("｜", 1)[1] if record else topic["method"]
        title, limit = topic["question"], limits[source[5:]]
    else:
        entry = entries[source]
        title = variant["name"] if variant else entry["name"]["zh"]
        text = (entry["text"]["crypto_note"].replace("本條", "原條目") if variant
                else entry["text"]["recognise"])
        if row["status"] == "REJECTED":
            text += entry["evidence"]["note"]
        limit = entry["text"]["fails"]
    item = {"title": title, "status": row["status"], "text": plain(text), "limit": plain(limit),
            "path": "knowledge/" + links[source]}
    data = None if variant else catalog["data"].get(key) or catalog["data"].get(row["subject"])
    if data:
        item["data"] = {"access": data["access"], "what": data["what"], "note": data["note"]}
    return item


def page_data(
    catalog: Mapping[str, Any], entries: Mapping[str, Any], guide: Mapping[str, Any],
    limits: Mapping[str, str], links: Mapping[str, str],
) -> dict[str, Any]:
    topics = {t["id"]: t for g in guide["groups"] for t in g["topics"]}
    analysts = [
        {"id": who, "name": name, "lists": {
            use: rows for use in USES if (rows := related(catalog, who, use))}}
        for who, name in ANALYSTS.items() if who != "SHARED"
    ]
    keys = {row["id"] for a in analysts for rows in a["lists"].values() for row in rows}
    items = {key: describe(key, catalog, entries, topics, limits, links)
             for key in sorted(keys | set(MARKET_NOTES))}
    need(all(i["text"] and i["limit"] and i["path"] for i in items.values()),
         "every shown item needs its text, its limit and its page")
    body = {
        "shown": SHOWN,
        "names": {"use": USES, "status": STATUS, "why": WHY, "access": ACCESS},
        "marketNotes": list(MARKET_NOTES), "analysts": analysts, "items": items,
    }
    digest = hashlib.sha256(json.dumps(body, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
    return {"schema": "qookey-analyst-knowledge-v0.1", "authority": False, "mode": "REFERENCE_ONLY",
            "affectsDecision": False, "revision": digest, **body}
