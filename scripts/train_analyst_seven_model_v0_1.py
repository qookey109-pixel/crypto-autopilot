"""Train the trees of one analyst on public Binance history before the closed year.

Everything is fixed in the config before the first run: signals, trees, coins, and the end of each
training. Nothing is compared or chosen here, and nothing after a training is read or reported.
"""
from __future__ import annotations

import argparse
import json
import time
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import lightgbm
import numpy as np
import run_seven_history_check_v0_1 as history
from run_trend_family_evaluation_v0_1 import fetch_published

from crypto_autopilot.lineage import sha256_json
from crypto_autopilot.research import analyst_seven_model_v0_1 as model
from crypto_autopilot.research import seven_history_check_v0_1 as check
from crypto_autopilot.research.trend_family_evaluation_v0_1 import utc_ms

ROOT = Path(__file__).resolve().parents[1]
CONFIG = "config/analyst_seven_training_v0_1.json"


def trainings(config: Mapping[str, Any], split: Mapping[str, Any]) -> list[dict[str, str]]:
    """The folds of the history check, and the one for live use."""
    rows = [{"train_end_exclusive_utc": fold["train_end_exclusive_utc"],
             "use_from_utc": fold["check"][0]} for fold in split["folds"]]
    rows.append(dict(config["live_training"]))
    for row in rows:
        if utc_ms(row["train_end_exclusive_utc"]) > check.CLOSED_FROM_MS:
            raise ValueError("The closed year may not be trained on")
    return rows


def samples(pieces: Sequence[check.Piece], rules: Mapping[str, Any], cost: float,
            largest: int) -> dict[str, np.ndarray]:
    """One row for each candle of the largest coins of each month, gone coins included."""
    months = sorted({month for piece in pieces for month in piece.turnover})
    chosen: dict[int, list[int]] = {}
    for month in months:
        for index in check.universe(pieces, month, largest):
            chosen.setdefault(index, []).append(month)
    parts: dict[str, list[np.ndarray]] = {name: [] for name in ("x", "ends", *model.TARGETS)}
    for index, its_months in sorted(chosen.items()):
        piece = pieces[index]
        bars = np.frombuffer(piece.bars, dtype=float).reshape(-1, check.COLUMNS)
        at = piece.first_ms + (np.arange(len(bars)) + 1) * check.STEP_MS
        keep = np.zeros(len(bars), bool)
        for month in its_months:
            keep |= (at >= month) & (at < check.next_month(month))
        high, low = model.next_edges(bars)
        found = {"buy": model.results(bars, 1, rules, cost),
                 "sell": model.results(bars, -1, rules, cost),
                 "high": np.clip(high, -10, 10), "low": np.clip(low, -10, 10)}
        keep &= ~np.isnan(np.stack(list(found.values()))).any(axis=0)
        parts["x"].append(model.signals(bars)[keep])
        # The time at which the outcome of the order is known.
        parts["ends"].append(at[keep] + (rules["hold_bars"] + 2) * check.STEP_MS)
        for name, values in found.items():
            parts[name].append(values[keep].astype(np.float32))
    return {name: np.concatenate(rows) for name, rows in parts.items()}


def flat(tree: Mapping[str, Any]) -> dict[str, list[float]]:
    """One tree as arrays. A negative child -k-1 is leaf k."""
    output: dict[str, list[float]] = {
        name: [] for name in ("signal", "threshold", "left", "right", "value")}

    def add(node: Mapping[str, Any]) -> int:
        if "leaf_value" in node:
            output["value"].append(float(f"{node['leaf_value']:.7g}"))
            return -len(output["value"])
        here = len(output["signal"])
        if node["decision_type"] != "<=":
            raise ValueError("Unexpected kind of split")
        # The largest float32 that is not above the threshold decides the same for float32 rows.
        limit = np.float32(node["threshold"])
        if float(limit) > node["threshold"]:
            limit = np.nextafter(limit, np.float32(-np.inf))
        output["signal"].append(node["split_feature"])
        output["threshold"].append(float(str(limit)))
        output["left"].append(0)
        output["right"].append(0)
        output["left"][here] = add(node["left_child"])
        output["right"][here] = add(node["right_child"])
        return here
    if add(tree["tree_structure"]) < 0:  # A tree without a split says the same for every row.
        output.update(signal=[0], threshold=[0.0], left=[-1], right=[-1])
    return output


def fit(x: np.ndarray, y: np.ndarray, settings: Mapping[str, Any]) -> list[dict[str, list[float]]]:
    found = lightgbm.train({**settings, "feature_pre_filter": False}, lightgbm.Dataset(x, y),
                           num_boost_round=settings["num_iterations"])
    trees = [flat(tree) for tree in found.dump_model()["tree_info"]]
    sample = x[:: max(1, len(x) // 20_000)]
    if not np.allclose(model.Forest.of(trees).predict(sample), found.predict(sample), atol=1e-5):
        raise ValueError("The stored trees do not repeat the trained ones")
    return trees


def train(config: Mapping[str, Any], pieces: Sequence[check.Piece],
          rows: Sequence[Mapping[str, str]], cost: float) -> dict[str, Any]:
    data = samples(pieces, config["order"], cost, config["largest_coins"])
    output, report = [], []
    for row in rows:
        known = data["ends"] <= utc_ms(row["train_end_exclusive_utc"])
        x = data["x"][known]
        forests = {name: fit(x, data[name][known], config["trees"]) for name in model.TARGETS}
        output.append({**row, "forests": forests})
        report.append({**row, "rows": int(known.sum()), "averageResultR": {
            name: round(float(data[name][known].mean()), 4) for name in ("buy", "sell")}})
        print(json.dumps(report[-1]), flush=True)
    return {"schema": "qookey-analyst-seven-model-v0.1", "provider": "BINANCE_USDM",
            "signals": list(model.SIGNALS), "configSha256": sha256_json(config),
            "report": report, "trainings": output}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--trial", action="store_true", help="three coins and the first training")
    args = parser.parse_args()
    config = json.loads((ROOT / CONFIG).read_text(encoding="utf-8"))
    checks = history.load(history.CONFIG)
    rows = trainings(config, checks["training_split"])
    began = time.monotonic()
    if args.trial:
        rows = rows[:1]
        plan = history.load(checks["data_plan"])
        few = [coin for coin in plan["data"]["coins"] if coin["symbol"] in config["trial_symbols"]]
        checks["data_changes"] = {**checks["data_changes"], "coins": few}
        checks["periods"] = {**checks["periods"],
                             "end_exclusive_utc": rows[0]["train_end_exclusive_utc"]}
    pieces, receipt = history.read_history(checks, fetch_published)
    print(json.dumps({"read": receipt, "seconds": round(time.monotonic() - began)}), flush=True)
    found = train(config, pieces, rows, sum(config["costs_bps_per_side"].values()) / 10_000)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps({**found, "source": receipt}, separators=(",", ":")) + "\n",
                           encoding="utf-8")
    print(json.dumps({"seconds": round(time.monotonic() - began),
                      "bytes": args.output.stat().st_size}))


if __name__ == "__main__":
    main()
