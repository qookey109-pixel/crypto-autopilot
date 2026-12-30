"""Read-only study notes and a feature recipe for closed, single-market bars.

Keep study records out of the rule loader. Only the optional numerical check needs TA-Lib.
"""

from __future__ import annotations

import json
import math
import re
import unicodedata
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from .bars import Bars, KnowledgeError, Series, load_talib

GROUPS = ("prediction", "execution", "risk", "market", "validation", "failures")
SCALES = {"raw": "原值", "ratio": "X/C", "mid_delta": "(X−M)/C", "close_delta": "(X−C)/C"}
TOPIC_FIELDS = {"id", "question", "method", "example", "check", "refs"}


def _unique(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise KnowledgeError("duplicate JSON key")
    return result


def _key(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKC", text).casefold() if c.isalnum())


def validate_research(
    root: Path, entries: Mapping[str, Any], guide: dict[str, Any], features: dict[str, Any]
) -> None:
    if (set(guide) != {"schema", "status", "sources", "groups"}
            or guide["schema"] != "qookey-knowledge-research-v0.1"
            or set(features) != {"schema", "status", "source", "recipes"}
            or features["schema"] != "qookey-knowledge-feature-map-v0.1"
            or guide["status"] != "RESEARCH_ONLY" or features["status"] != "RESEARCH_ONLY"):
        raise KnowledgeError("unknown research format or status")
    sources = guide["sources"]
    if set(sources).intersection(entries) or features["source"] not in sources:
        raise KnowledgeError("ambiguous or missing research source")
    paths: set[str] = set()
    for key, source in sources.items():
        path = source["path"]
        if set(source) != {"name", "path"} or not source["name"].strip() or path in paths:
            raise KnowledgeError(f"invalid or duplicate source: {key}")
        paths.add(path)
        if path.startswith("https://"):
            continue
        name, _, anchor = path.partition("#")
        file = (root / name).resolve()
        if (not name.startswith(("docs/", "config/", "src/")) or ".." in Path(name).parts
                or not file.is_relative_to(root.resolve()) or not file.is_file()):
            raise KnowledgeError(f"missing local source: {path}")
        if anchor and not any(
            line.startswith("#") and line.lstrip("# ").strip() == anchor
            for line in file.read_text(encoding="utf-8").splitlines()
        ):
            raise KnowledgeError(f"missing heading: {path}")

    if tuple(g["id"] for g in guide["groups"]) != GROUPS:
        raise KnowledgeError("unexpected study sections")
    ids = {key.split(".")[-1] for key in entries}
    titles = {_key(v) for entry in entries.values() for v in entry["name"].values()}
    methods: set[str] = set()
    for group in guide["groups"]:
        if (set(group) != {"id", "title", "summary", "topics"} or not group["topics"]
                or not group["title"].strip() or not group["summary"].strip()):
            raise KnowledgeError("empty or invalid study section")
        for item in group["topics"]:
            if set(item) != TOPIC_FIELDS or not all(
                isinstance(item[k], str) and item[k].strip() for k in TOPIC_FIELDS - {"refs"}
            ):
                raise KnowledgeError("missing field or executable rule in study topic")
            slug, title, method = item["id"], _key(item["question"]), _key(item["method"])
            if (not re.fullmatch("[a-z][a-z0-9_]*", slug) or slug in ids or not title
                    or title in titles or method in methods):
                raise KnowledgeError(f"duplicate or invalid topic: {slug}")
            ids.add(slug)
            titles.add(title)
            methods.add(method)
            refs = item["refs"]
            if (not isinstance(refs, list) or not refs or len(refs) != len(set(refs))
                    or any(r not in sources and r not in entries for r in refs)):
                raise KnowledgeError(f"duplicate or unknown reference: {slug}")

    functions: set[str] = set()
    columns: set[str] = set()
    for row in features["recipes"]:
        if set(row) - {"note"} != {"fn", "inputs", "params", "scale", "columns"}:
            raise KnowledgeError("invalid feature fields")
        fn, names = row["fn"], row["columns"]
        if (not re.fullmatch("[A-Z][A-Z0-9_]*", fn) or fn in functions
                or row["scale"] not in SCALES or not row["inputs"]
                or set(row["inputs"]) - {"high", "low", "close", "volume"}
                or not isinstance(row["params"], dict)
                or not all(type(n) in (int, float) and math.isfinite(n)
                           for n in row["params"].values())):
            raise KnowledgeError(f"invalid or duplicate recipe: {fn}")
        functions.add(fn)
        if not isinstance(names, list) or not names:
            raise KnowledgeError(f"missing outputs: {fn}")
        for name in names:
            if name in columns or not re.fullmatch(fn + r"(?:_[a-z]+)?", name):
                raise KnowledgeError(f"invalid or duplicate output: {name}")
            columns.add(name)
    if len(columns) != 43:
        raise KnowledgeError("the pinned tutorial has 43 input columns")


def load_research(
    root: Path, entries: Mapping[str, Any]
) -> tuple[dict[str, Any], dict[str, Any]]:
    base = root / "knowledge" / "research"

    def read(name: str) -> dict[str, Any]:
        return json.loads((base / name).read_text(encoding="utf-8"), object_pairs_hook=_unique)

    guide, features = read("index.json"), read("features.json")
    validate_research(root, entries, guide, features)
    return guide, features


def feature_columns(bars: Bars, features: Mapping[str, Any]) -> dict[str, Series]:
    """Compute the study inputs from validated recipes. No labels, fitting or order logic."""
    talib = load_talib()
    import numpy as np

    inputs = {k: np.asarray(getattr(bars, k), dtype=float)
              for k in ("high", "low", "close", "volume")}
    close = inputs["close"]
    middle = (inputs["high"] + inputs["low"]) / 2
    allowed = set(talib.get_functions())
    columns: dict[str, Series] = {}
    for row in features["recipes"]:
        fn = row["fn"]
        if fn not in allowed:
            raise KnowledgeError(f"unavailable study function: {fn}")
        args = [inputs[k] for k in row["inputs"]]
        out = getattr(talib, fn)(*args, **row["params"])
        outputs = out if isinstance(out, (tuple, list)) else (out,)
        # Use the leading outputs in their native order. STOCHF only contributes fast K.
        for i, name in enumerate(row["columns"]):
            values = outputs[i]
            if row["scale"] == "mid_delta":
                values = (values - middle) / close
            elif row["scale"] == "close_delta":
                values = (values - close) / close
            elif row["scale"] == "ratio":
                values = values / close
            columns[name] = [float(v) if math.isfinite(v) else None for v in values]
    return dict(sorted(columns.items()))
