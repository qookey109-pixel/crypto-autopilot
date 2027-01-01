"""Load, check and list the entries under knowledge/entries."""

from __future__ import annotations

import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from .bars import KnowledgeError
from .rules import check_rule, needs_data, needs_talib

SCHEMA = "qookey-knowledge-entry-v0.1"
KINDS = {
    "CANDLESTICK": "candlestick",
    "CHART_PATTERN": "chart_pattern",
    "STRATEGY": "strategy",
    "INDICATOR": "indicator",
}
TYPES = {
    "REVERSAL", "CONTINUATION", "INDECISION", "BREAKOUT", "TREND", "MEAN_REVERSION", "MOMENTUM",
    "VOLATILITY", "VOLUME", "CYCLE", "STATISTIC", "PRICE",
}
MARKETS = {"UP", "DOWN", "RANGE", "QUIET", "VOLATILE", "ANY"}
# NOT_TESTED: no result on real crypto history. REJECTED: the project tested this rule or a
# close relative and it did not qualify. There is no value for a proven profit.
HISTORY = {"NOT_TESTED", "REJECTED"}
FIELDS = {
    "schema", "id", "kind", "name", "tags", "talib", "text", "suited_market", "evidence",
    "sources", "rule",
}
TEXTS = {"recognise", "meaning", "fails"}
STRATEGY_TEXTS = TEXTS | {"entry", "exit", "stop"}


def check_entry(entry: Mapping[str, Any], root: Path | None = None) -> None:
    """Fail on anything that a reader or an analyst could not rely on."""

    name = entry.get("id", "?")

    def need(ok: bool, reason: str) -> None:
        if not ok:
            raise KnowledgeError(f"{name}: {reason}")

    need(set(entry) == FIELDS, f"fields differ: {sorted(set(entry) ^ FIELDS)}")
    need(entry["schema"] == SCHEMA, "unknown schema")
    need(entry["kind"] in KINDS, "unknown kind")
    need(name.split(".")[0] == KINDS[entry["kind"]], "the id has to start with its kind")
    need(all(entry["name"].get(k) for k in ("zh", "en")), "a name is missing")
    tags = entry["tags"]
    need(set(tags) == {"type", "directions", "indicators", "bars", "needs_gap"}, "wrong tags")
    need(bool(tags["type"]) and set(tags["type"]) <= TYPES, "unknown type")
    text = entry["text"]
    wanted = STRATEGY_TEXTS if entry["kind"] == "STRATEGY" else TEXTS
    need(wanted <= set(text), f"text is missing: {sorted(wanted - set(text))}")
    need(all(isinstance(v, str) and v.strip() for v in text.values()), "an empty text")
    market = entry["suited_market"]
    need(set(market) == {"textbook", "textbook_text", "tested"}, "wrong suited_market")
    need(bool(market["textbook"]) and set(market["textbook"]) <= MARKETS, "unknown market")
    evidence = entry["evidence"]
    need(
        set(evidence) == {"crypto_history", "references", "note", "source_statistics"},
        "wrong evidence",
    )
    need(evidence["crypto_history"] in HISTORY, "unknown test state")
    if evidence["crypto_history"] == "NOT_TESTED":
        need(market["tested"] is None, "an untested entry has no tested market")
    else:
        need(bool(evidence["references"]), "a test result needs its record")
    if root is not None:
        for path in evidence["references"]:
            need((root / path).is_file(), f"missing record: {path}")
    need(bool(entry["sources"]), "no source")
    for source in entry["sources"]:
        need(set(source) == {"site", "url", "read"}, "wrong source fields")
        need(source["url"].startswith("https://"), "a source needs an https address")
        need(isinstance(source["read"], bool), "read is true or false")
    for item in evidence["source_statistics"]:
        need(set(item) == {"text", "agrees_with_textbook", "url"}, "wrong statistic")
        need(any(s["url"] == item["url"] and s["read"] for s in entry["sources"]),
             "a number comes from a page that was read")
    check_rule(entry["rule"])
    if entry["kind"] == "STRATEGY":
        need(bool(entry["rule"]["setups"]), "a strategy needs a setup")
    directions = {d["direction"] for d in entry["rule"]["detect"]}
    directions |= {s["direction"] for s in entry["rule"]["setups"]}
    need(set(tags["directions"]) == directions, "directions differ from the rule")


def load_entries(root: Path) -> dict[str, dict[str, Any]]:
    """All entries by id, each one checked."""

    output: dict[str, dict[str, Any]] = {}
    for path in sorted((root / "knowledge" / "entries").glob("*/*.json")):
        entry = json.loads(path.read_text(encoding="utf-8"))
        check_entry(entry, root)
        if entry["id"] != f"{path.parent.name}.{path.stem}":
            raise KnowledgeError(f"{path}: the file name differs from its id")
        output[entry["id"]] = entry
    return output


def index_row(entry: Mapping[str, Any]) -> dict[str, Any]:
    """What an analyst needs to choose an entry without opening its file."""

    statistics = [s["agrees_with_textbook"] for s in entry["evidence"]["source_statistics"]]
    return {
        "id": entry["id"],
        "kind": entry["kind"],
        "name": entry["name"],
        **{k: entry["tags"][k] for k in ("type", "directions", "indicators", "bars", "needs_gap")},
        "talib": entry["talib"],
        "needs_talib": needs_talib(entry["rule"]),
        "needs_data": needs_data(entry["rule"]),
        "suited_market_textbook": entry["suited_market"]["textbook"],
        "suited_market_tested": entry["suited_market"]["tested"],
        "crypto_history": entry["evidence"]["crypto_history"],
        "source_disagrees_with_textbook": False in statistics,
        "setups": len(entry["rule"]["setups"]),
        "file": f"knowledge/entries/{entry['id'].replace('.', '/', 1)}.json",
    }
