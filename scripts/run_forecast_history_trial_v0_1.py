"""Run the approved comparison of both forecasters on public market history once."""

from __future__ import annotations

import argparse
import json
import os
import resource
import time
from datetime import datetime
from pathlib import Path

import run_forecast_model_trial_v0_1 as trial
import run_trend_family_evaluation_v0_1 as history

from crypto_autopilot.lineage import sha256_bytes
from crypto_autopilot.research.forecast_bands_v0_1 import Candle
from crypto_autopilot.research.forecast_history_trial_v0_1 import (
    HOUR_MS,
    SCOPE,
    Layout,
    Market,
    chart_example,
    evaluate,
)
from crypto_autopilot.research.market_state_selection_v0_1 import market_states
from crypto_autopilot.research.trend_family_evaluation_v0_1 import (
    SymbolSeries,
    aggregate,
    utc_ms,
)

PLAN = "config/forecast_history_trial_v0_1.json"


def to_market(item: SymbolSeries, rule: dict) -> Market:
    """Build closed hourly candles with the last market state known at each close."""
    states = market_states(item, rule)
    candles = tuple(Candle(*(float(v) for v in (c.open, c.high, c.low, c.close, c.volume)))
                    for c in aggregate(item.candles, 4))
    known = [states[(i + 1) // 4 - 1] if i >= 3 else None for i in range(len(candles))]
    return Market(item.symbol, candles, tuple(state or "UNKNOWN" for state in known))


def require_older_weights(weights: list[dict], first_origin_ms: int) -> None:
    """Stop unless every file was published before the first forecast."""
    for item in weights:
        changed = datetime.fromisoformat(item["last_modified"].replace("Z", "+00:00"))
        if changed.timestamp() * 1000 >= first_origin_ms:
            raise SystemExit(f"{item['repository']}: weights are newer than the test period")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--work-dir", type=Path, required=True)
    parser.add_argument("--code-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    plan = history.load_plan(PLAN)
    history.require_authority(plan, dict(os.environ))
    models = history._load(plan["models"])
    data, rolling = plan["data"], plan["rolling_test"]
    layout = Layout(rolling["window_hours"], tuple(rolling["horizons_hours"]),
                    rolling["hours_between_origins"], rolling["origins_per_block"],
                    rolling["blocks"])
    start_ms = utc_ms(data["start_utc"])
    rows = (utc_ms(data["end_exclusive_utc"]) - start_ms) // HOUR_MS
    first_origin_ms = start_ms + (layout.first_row(rows) + layout.window) * HOUR_MS

    weights = [found for spec in models["models"].values()
               for found in trial.check_metadata(spec, models["max_download_bytes"])]
    require_older_weights(weights, first_origin_ms)
    settings = {"window": layout.window, "horizons": layout.horizons,
                "interval_ms": HOUR_MS, "start_ms": start_ms}
    predictors, seconds = {}, {}

    def timed(name, predict):
        def run(contexts, horizons):
            begin = time.monotonic()
            replies = predict(contexts, horizons)
            seconds.setdefault(name, time.monotonic() - begin)
            return replies
        return run

    for name, spec in models["models"].items():
        folders = trial.download(spec, args.work_dir / name)
        build = trial.kronos if name == "kronos-mini" else trial.timesfm
        predict, has_bands = build(folders, spec["settings"], settings, args.code_dir)
        predictors[name] = (timed(name, predict), has_bands)

    series, sources, requests = history.load_series(data, history.fetch)
    rule = history._load(rolling["market_state_rule"])["market_state"]
    markets = [to_market(item, rule) for item in series]
    report = evaluate(predictors, markets, layout, plan["decision"])
    report["charts"] = [
        chart_example(market, predictors["timesfm-2.5"][0], model="timesfm-2.5",
                      layout=layout, start_ms=start_ms) for market in markets]
    report["run"] = {
        "plan": PLAN, "scope": SCOPE, "main_sha": os.environ["GITHUB_SHA"],
        "run_id": os.environ["GITHUB_RUN_ID"], "provider_requests": requests,
        "sources": sources, "weights": weights, "first_forecast_ms": first_origin_ms,
        "forecast_seconds": seconds,
        "peak_memory_bytes": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024,
    }
    text = json.dumps(report, sort_keys=True, allow_nan=False) + "\n"
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(text, encoding="utf-8")
    print("RESULT " + text)
    print("report_sha256", sha256_bytes(text.encode("utf-8")))


if __name__ == "__main__":
    main()
