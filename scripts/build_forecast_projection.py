#!/usr/bin/env python3
"""Turn the saved forecast comparison into the read-only data of the forecast page."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
REPORT = "research/receipts/2026-12-22-forecast-history-trial-v0-1-report.json"
PLAN = "config/forecast_history_trial_v0_1.json"
NAMES = {"timesfm-2.5": "TimesFM 2.5", "kronos-mini": "Kronos mini"}
SAFETY = (
    "paperAccountChanged",
    "strategyRegistered",
    "modelPromoted",
    "tradePlanAuthorized",
    "liveTradingAuthorized",
)


def _coverage(model: dict[str, Any], horizon: str) -> float | None:
    rows = [row[horizon] for row in model["by_symbol"].values()]
    if any("coverage" not in row for row in rows):
        return None
    return sum(row["inside"] for row in rows) / sum(row["scored"] for row in rows)


def _chart(chart: dict[str, Any]) -> dict[str, Any]:
    if chart["synthetic"] or not (chart["expired"] and chart["scored"]):
        raise ValueError("only a finished forecast of real prices may be shown")
    times = [point["time_ms"] for point in chart["forecast"]]
    if times != [point["time_ms"] for point in chart["actual"]]:
        raise ValueError("forecast and actual prices cover different hours")
    last = chart["history"][-1]["close"]
    actual = [point["close"] for point in chart["actual"]]

    def error(values: list[float]) -> float:
        return sum(abs(a - b) for a, b in zip(values, actual)) / len(actual) / last * 100

    return {
        "model": NAMES[chart["model"]],
        "symbol": chart["symbol"],
        "forecastStartMs": chart["forecast_start_ms"],
        "dataUntilMs": chart["data_until_ms"],
        "expired": True,
        "scored": True,
        "forecastErrorPct": error([point["p50"] for point in chart["forecast"]]),
        "unchangedErrorPct": error([last] * len(actual)),
        "history": [[point["time_ms"], point["close"]] for point in chart["history"]],
        "forecast": [
            [point["time_ms"], real, point["p50"], point["p10"], point["p90"]]
            for point, real in zip(chart["forecast"], actual)
        ],
    }


def build(report: dict[str, Any] | None, plan: dict[str, Any]) -> dict[str, Any]:
    base = {
        "schema": "qookey-forecast-trial-projection-v0.1",
        "authority": False,
        "mode": "RESEARCH_DISPLAY_ONLY",
        "synthetic": False,
        "safetyBoundary": {name: False for name in SAFETY},
    }
    if report is None:
        return {**base, "status": "WAITING_RESULT"}
    if report["scope"] != "PUBLIC_HISTORY_RESEARCH_ONLY":
        raise ValueError("only the real-price comparison may be shown")
    models = []
    for model in plan["decision"]["point_tests"]:
        tests = {t["horizon_hours"]: t for t in report["tests"]
                 if t["model"] == model and t["kind"] == "POINT"}
        ranges = {t["horizon_hours"]: t for t in report["tests"]
                  if t["model"] == model and t["kind"] == "RANGE"}
        models.append({
            "name": NAMES[model],
            "horizons": [{
                "hours": hours,
                "errorVsUnchangedPct": None if test["improvement"] is None
                else -test["improvement"] * 100,
                "failedPct": test["failed_share"] * 100,
                "passed": test["passed"],
                "coveragePct": None if (share := _coverage(
                    report["models"][model], str(hours))) is None else share * 100,
                "rangePassed": ranges[hours]["passed"] if hours in ranges else None,
            } for hours, test in sorted(tests.items())],
        })
    sources = report["run"]["sources"]
    ensemble = report["ensemble"]["horizons"].values()
    return {
        **base,
        "status": "READY",
        "outcome": report["outcome"],
        "ensembleUsed": any(r["decision"] == "STUDY_ENSEMBLE_FURTHER" for r in ensemble),
        "forecastsPerModel": report["forecasts_per_model"],
        "firstForecastMs": report["run"]["first_forecast_ms"],
        "lastPriceMs": max(point["time_ms"] for chart in report["charts"]
                           for point in chart["actual"]),
        "symbols": sorted({source["symbol"] for source in sources}),
        "provider": "Binance USD-M 公開歷史資料",
        "runUrl": "https://github.com/qookey109-pixel/crypto-autopilot/actions/runs/"
                  f"{report['run']['run_id']}",
        "models": models,
        "charts": [_chart(chart) for chart in report["charts"]],
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=ROOT / "web/data/forecasts.json")
    arguments = parser.parse_args()
    path = ROOT / REPORT
    report = json.loads(path.read_text(encoding="utf-8")) if path.exists() else None
    plan = json.loads((ROOT / PLAN).read_text(encoding="utf-8"))
    text = json.dumps(build(report, plan), ensure_ascii=False, indent=1)
    arguments.output.write_text(text + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
