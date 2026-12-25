#!/usr/bin/env python3
"""Run one approved strategy-family evaluation on public market history."""

from __future__ import annotations

import argparse
import json
import os
import time
from collections.abc import Callable, Mapping
from functools import partial
from http.client import HTTPException
from pathlib import Path
from typing import Any
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from crypto_autopilot.backtest import FundingPoint
from crypto_autopilot.binance.vision import (
    BinanceVisionArchiveKey,
    BinanceVisionEvidenceError,
    ingest_kline_archive,
)
from crypto_autopilot.binance_funding import (
    BinanceFundingEvidenceError,
    BinanceVisionFundingArchiveKey,
    ingest_funding_archive,
)
from crypto_autopilot.exchanges.pionex_public import PionexPublicClient
from crypto_autopilot.lineage import sha256_bytes, sha256_json
from crypto_autopilot.research import (
    channel_2140_methods_v0_1,
    coin_long_short_v0_1,
    coin_rotation_v0_1,
    crash_rebound_v0_1,
    daily_breakout_earlier_years_v0_1,
    dynamic_grid_v0_1,
    fibonacci_pullback_evaluation_v0_1,
    funding_portfolio_v0_1,
    funding_rank_v0_1,
    generated_batch_evaluation_v0_1,
    generated_idea_earlier_years_v0_1,
    hedged_funding_forward_v0_1,
    hedged_funding_v0_1,
    later_generated_batch_evaluation_v0_1,
    learned_rank_v0_1,
    low_volume_reversal_v0_1,
    market_state_selection_v0_1,
    new_listing_short_v0_1,
    order_flow_rank_v0_1,
    pionex_all_coin_evaluation_v0_1,
    pionex_all_coin_sources_v0_1,
    price_family_evaluation_v0_2,
    score_models_history_v0_1,
    trend_ensemble_v0_1,
    trend_family_evaluation_v0_1,
    trendline_break_earlier_years_v0_1,
    trendline_reversal_v0_1,
    venue_funding_gap_v0_1,
)
from crypto_autopilot.research.trend_family_evaluation_v0_1 import SymbolSeries, utc_ms

ROOT = Path(__file__).resolve().parents[1]
TREND_PLAN = "config/trend_family_historical_evaluation_proposal_v0_1.json"
PLANS = {
    "trend-v0-1": (TREND_PLAN, trend_family_evaluation_v0_1.evaluate),
    "breakout-reversion-v0-2": (
        "config/price_family_historical_evaluation_v0_2.json",
        price_family_evaluation_v0_2.evaluate,
    ),
    "market-state-v0-1": (
        "config/market_state_strategy_selection_plan_v0_1.json",
        market_state_selection_v0_1.evaluate,
    ),
    "fibonacci-pullback-v0-1": (
        "config/fibonacci_pullback_research_plan_v0_1.json",
        fibonacci_pullback_evaluation_v0_1.evaluate,
    ),
    "pionex-all-coin-v0-1": (
        "config/pionex_all_coin_evaluation_plan_v0_1.json",
        pionex_all_coin_evaluation_v0_1.evaluate,
    ),
    "generated-batch-1-v0-1": (
        "config/generated_batch_1_historical_evaluation_v0_1.json",
        generated_batch_evaluation_v0_1.evaluate,
    ),
    "generated-pionex-batch-1-v0-1": (
        "config/generated_pionex_batch_1_evaluation_v0_1.json",
        generated_batch_evaluation_v0_1.evaluate_all_coins,
    ),
    "trendline-reversal-v0-1": (
        "config/trendline_reversal_evaluation_plan_v0_1.json",
        trendline_reversal_v0_1.evaluate,
    ),
    "channel-2140-methods-v0-1": (
        "config/channel_2140_methods_evaluation_plan_v0_1.json",
        channel_2140_methods_v0_1.evaluate,
    ),
    "daily-breakout-earlier-years-v0-1": (
        "config/daily_breakout_earlier_years_plan_v0_1.json",
        daily_breakout_earlier_years_v0_1.evaluate,
    ),
    "trendline-break-earlier-years-v0-1": (
        "config/trendline_break_earlier_years_plan_v0_1.json",
        trendline_break_earlier_years_v0_1.evaluate,
    ),
    "hedged-funding-v0-1": (
        "config/hedged_funding_plan_v0_1.json",
        hedged_funding_v0_1.evaluate,
    ),
    "hedged-funding-forward-v0-1": (
        "config/hedged_funding_forward_plan_v0_1.json",
        hedged_funding_forward_v0_1.evaluate,
    ),
    "coin-long-short-v0-1": (
        "config/coin_long_short_plan_v0_1.json",
        coin_long_short_v0_1.evaluate,
    ),
    "coin-rotation-v0-1": (
        "config/coin_rotation_plan_v0_1.json",
        coin_rotation_v0_1.evaluate,
    ),
    "crash-rebound-v0-1": (
        "config/crash_rebound_plan_v0_1.json",
        crash_rebound_v0_1.evaluate,
    ),
    "dynamic-grid-v0-1": (
        "config/dynamic_grid_plan_v0_1.json",
        dynamic_grid_v0_1.evaluate,
    ),
    "funding-portfolio-earlier-years-v0-1": (
        "config/funding_portfolio_earlier_years_plan_v0_1.json",
        funding_portfolio_v0_1.evaluate,
    ),
    "funding-rank-earlier-years-v0-1": (
        "config/funding_rank_plan_v0_1.json",
        funding_rank_v0_1.evaluate,
    ),
    "generated-pionex-batch-2-v0-1": (
        "config/generated_pionex_batch_2_evaluation_v0_1.json",
        later_generated_batch_evaluation_v0_1.evaluate,
    ),
    "learned-rank-earlier-years-v0-1": (
        "config/learned_rank_plan_v0_1.json",
        learned_rank_v0_1.evaluate,
    ),
    "learned-rank-later-years-v0-1": (
        "config/learned_rank_later_years_plan_v0_1.json",
        learned_rank_v0_1.evaluate_later_years,
    ),
    "low-volume-reversal-v0-1": (
        "config/low_volume_reversal_plan_v0_1.json",
        low_volume_reversal_v0_1.evaluate,
    ),
    "new-listing-short-v0-1": (
        "config/new_listing_short_plan_v0_1.json",
        new_listing_short_v0_1.evaluate,
    ),
    "order-flow-rank-v0-1": (
        "config/order_flow_rank_plan_v0_1.json",
        order_flow_rank_v0_1.evaluate,
    ),
    "score-models-history-v0-1": (
        "config/score_models_history_plan_v0_1.json",
        score_models_history_v0_1.evaluate,
    ),
    "trend-ensemble-v0-1": (
        "config/trend_ensemble_plan_v0_1.json",
        trend_ensemble_v0_1.evaluate,
    ),
    "venue-funding-gap-v0-1": (
        "config/venue_funding_gap_plan_v0_1.json",
        venue_funding_gap_v0_1.evaluate,
    ),
    "volume-thrust-earlier-years-v0-1": (
        "config/volume_thrust_earlier_years_plan_v0_1.json",
        generated_idea_earlier_years_v0_1.evaluate,
    ),
}
APPROVED = "OWNER_APPROVED_ONE_RUN"
REPOSITORY = "qookey109-pixel/crypto-autopilot"
RETRY_STATUS = (429, 500, 502, 503, 504)


class NotAuthorizedError(RuntimeError):
    pass


def _load(path: str) -> dict[str, Any]:
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


def load_plan(
    path: str, read: Callable[[str], dict[str, Any]] | None = None
) -> dict[str, Any]:
    """Return a plan. A later plan takes data, periods and costs from the shared one.

    Its candidate plan supplies the earlier trials and the rules to repeat them.
    Pass `read` to build the plan from the files of another commit.
    """

    read = read or _load
    plan = read(path)
    if "shared_plan" not in plan:
        return plan
    shared = read(plan["shared_plan"])
    candidates = read(plan["candidate_plan"]) if "candidate_plan" in plan else plan
    keep = ["data", "partitions", "costs_bps_per_side", "decision"]
    optional = ("selection", "eligibility", "breadth_gate", "delisted_check", "gates")
    keep += [name for name in optional if name in shared]
    rules = {**shared["rules"], **candidates["rules"], **plan.get("rules", {})}
    if "generated_batch" in plan:
        batch = dict(plan["generated_batch"])
        batch.update({name: read(batch[name]) for name in ("config", "budget", "ledger")})
        plan = {**plan, "generated_batch": batch}
        rules = {**rules, "exits": batch["config"]["parts"]["exits"]}
    for name in ("earlier_pullback_plan", "earlier_trendline_plan"):
        if name in plan:
            plan = {**plan, name: read(plan[name])}
            rules = {**rules, **plan[name]["rules"]}
    if "earlier_plan" in plan:
        earlier = load_plan(plan["earlier_plan"], read)
        plan = {**plan, "earlier_plan": earlier}
        rules = {**earlier["rules"], **rules}
    taken = {name: shared[name] for name in keep}
    if "data_changes" in plan:
        taken["data"] = {**shared["data"], **plan["data_changes"]}
    for name, source in plan.get("sections_from", {}).items():
        if name == "rules":
            rules = {**read(source)[name], **plan.get("rules", {})}
        else:
            taken[name] = read(source)[name]
    if "edge_policy" in plan:
        taken["decision"] = {**shared["decision"], "edge_policy": plan["edge_policy"]}
    return {
        **plan,
        **taken,
        "trial_registry": candidates["trial_registry"],
        "rules": rules,
    }


def require_authority(proposal: dict[str, Any], environment: dict[str, str]) -> None:
    """Stop before any request unless the merged config approves one hosted run."""

    authority = proposal["authority"]
    allowed = {"execution_authorized", "provider_access_authorized", "workflow_created"}
    if proposal["status"] != APPROVED or not all(authority[name] is True for name in allowed):
        raise NotAuthorizedError("the owner has not approved this evaluation")
    if any(value is not False for name, value in authority.items() if name not in allowed):
        raise NotAuthorizedError("the config grants more than one evaluation run")
    if "not_before_utc" in proposal and time.time() * 1000 < utc_ms(proposal["not_before_utc"]):
        raise NotAuthorizedError("the window of this plan has not ended")
    expected = {
        "GITHUB_ACTIONS": "true",
        "GITHUB_REPOSITORY": REPOSITORY,
        "GITHUB_REF": "refs/heads/main",
        "GITHUB_RUN_ATTEMPT": "1",
    }
    if any(environment.get(name) != value for name, value in expected.items()):
        raise NotAuthorizedError("only the first attempt on hosted main may run")


def ask(url: str, body: Mapping[str, Any]) -> Any:
    """Ask a public endpoint that takes its question as JSON."""

    headers = {"Content-Type": "application/json", "User-Agent": "historical-evaluation/0.1"}
    return json.loads(_read(Request(url, json.dumps(body).encode("utf-8"), headers)))


def fetch(url: str) -> bytes:
    """Read one public file."""

    return _read(Request(url, headers={"User-Agent": "qookey-trend-evaluation/0.1"}))


def _read(request: Request) -> bytes:
    """A lost connection or a busy server is tried again."""

    for wait in (5, 30, 120, 300, None):
        try:
            with urlopen(request, timeout=45) as response:  # noqa: S310 - fixed public host
                return response.read()
        except (OSError, HTTPException) as error:
            refused = isinstance(error, HTTPError) and error.code not in RETRY_STATUS
            if refused or wait is None:
                raise RuntimeError("a required public archive could not be read") from error
        time.sleep(wait)
    raise AssertionError("unreachable")


def fetch_published(url: str) -> bytes | None:
    """Read one archive. A file that was never published gives None."""

    try:
        return fetch(url)
    except RuntimeError as error:
        if isinstance(error.__cause__, HTTPError) and error.__cause__.code == 404:
            return None
        raise


def months(start: str, end_exclusive: str) -> list[str]:
    year, month = int(start[:4]), int(start[5:7])
    output = []
    while f"{year:04d}-{month:02d}" < end_exclusive[:7]:
        output.append(f"{year:04d}-{month:02d}")
        year, month = (year + 1, 1) if month == 12 else (year, month + 1)
    return output


def load_series(
    data: dict[str, Any], read: Callable[[str], bytes]
) -> tuple[list[SymbolSeries], list[dict[str, Any]], int]:
    """Download, verify and join the frozen months. Nothing is written to disk."""

    requests = 0

    def bounded(url: str) -> bytes:
        nonlocal requests
        if requests >= data["maximum_requests"]:
            raise RuntimeError("request limit reached")
        requests += 1
        return read(url)

    series, sources, rejected = [], [], []
    for symbol in data["symbols"]:
        candles, funding = [], []
        for period in months(data["start_utc"], data["end_exclusive_utc"]):
            key = BinanceVisionArchiveKey(
                "klines", "monthly", symbol, data["source_interval"], period
            )
            funding_key = BinanceVisionFundingArchiveKey(symbol, period)
            try:
                bars = ingest_kline_archive(
                    key,
                    archive_bytes=bounded(key.url),
                    checksum_payload=bounded(key.checksum_url),
                )
                rates = ingest_funding_archive(
                    funding_key,
                    archive_bytes=bounded(funding_key.url),
                    checksum_payload=bounded(funding_key.checksum_url),
                    cadence_jitter_tolerance_ms=data["funding_timestamp_tolerance_ms"],
                )
            except (BinanceVisionEvidenceError, BinanceFundingEvidenceError) as error:
                rejected.append(f"{symbol} {period}: {error}")
                continue
            candles.extend(bars.candles)
            funding.extend(
                FundingPoint(symbol, p.funding_time_ms, p.rate) for p in rates.observations
            )
            sources.append(
                {
                    "symbol": symbol,
                    "period": period,
                    "candle_sha256": bars.receipt.archive_sha256,
                    "candle_rows": bars.receipt.row_count,
                    "funding_sha256": rates.receipt.archive_sha256,
                    "funding_rows": rates.receipt.row_count,
                }
            )
        if rejected:
            continue
        item = SymbolSeries(symbol, tuple(candles), tuple(funding))
        last = item.candles[-1].time_ms + 15 * 60_000
        if (item.candles[0].time_ms, last) != (
            utc_ms(data["start_utc"]),
            utc_ms(data["end_exclusive_utc"]),
        ):
            raise RuntimeError("candles do not cover the frozen window")
        series.append(item)
    if rejected:
        # List every bad month at once. Nothing has been evaluated yet.
        raise RuntimeError("source files failed their audit:\n" + "\n".join(rejected))
    return series, sources, requests


def run_pionex(
    proposal: dict[str, Any], evaluate: Callable[..., dict[str, Any]], policies: dict[str, Any]
) -> tuple[dict[str, Any], list[dict[str, Any]], int]:
    """Evaluate all listed coins on Pionex data. Delisted coins are read on demand."""

    data, check = proposal["data"], proposal["delisted_check"]
    client = PionexPublicClient(
        timeout_seconds=30, requests_per_second=float(data["requests_per_second"])
    )
    series, sources, requests = pionex_all_coin_sources_v0_1.load_pionex(client, data)
    delisted_source: dict[str, Any] = {}

    def load_delisted() -> list[SymbolSeries]:
        gone, receipt = pionex_all_coin_sources_v0_1.load_delisted(fetch_published, check, data)
        delisted_source.update(receipt)
        return gone

    report = evaluate(series=series, load_delisted=load_delisted, proposal=proposal, **policies)
    report["delisted_source"] = delisted_source
    return report, sources, requests


def run_hedged_pionex(
    proposal: dict[str, Any], evaluate: Callable[..., dict[str, Any]], policies: dict[str, Any]
) -> tuple[dict[str, Any], list[dict[str, Any]], int]:
    """Evaluate a position in both the spot pair and the perpetual of each coin."""

    data = proposal["data"]
    client = PionexPublicClient(
        timeout_seconds=30, requests_per_second=float(data["requests_per_second"])
    )
    series, sources, requests = pionex_all_coin_sources_v0_1.load_pionex(client, data)
    spot, spot_sources, spot_requests = hedged_funding_v0_1.load_spot(client, data)
    report = evaluate(series=series, spot=spot, proposal=proposal, **policies)
    return report, sources + spot_sources, requests + spot_requests


def run_every_binance_coin(
    proposal: dict[str, Any], evaluate: Callable[..., dict[str, Any]], policies: dict[str, Any]
) -> tuple[dict[str, Any], list[dict[str, Any]], int]:
    """Evaluate every coin that Binance listed in the plan's years, later delisted ones too."""

    data, requests = proposal["data"], []

    def read(url: str) -> bytes | None:
        requests.append(url)
        return fetch_published(url)

    series, receipt = pionex_all_coin_sources_v0_1.load_delisted(read, data, data)
    receipts = [receipt]
    if "spot_provider" in data:
        spot, spot_receipt = funding_portfolio_v0_1.load_binance_spot(read, data)
        receipts.append(spot_receipt)
        policies = {**policies, "spot": spot}
    if "second_venue" in data:
        venue, venue_receipt = venue_funding_gap_v0_1.load_second_venue(
            partial(ask, data["second_venue"]["url"]), data, proposal["rules"]
        )
        receipts.append(venue_receipt)
        policies = {**policies, "second_venue": venue}
    report = evaluate(series=series, proposal=proposal, **policies)
    rows = [
        [s.symbol, [[c.time_ms, c.open, c.high, c.low, c.close, c.volume] for c in s.candles],
         [[p.time_ms, p.rate] for p in s.funding]]
        for s in series
    ]
    receipt["candles"] = sum(len(s.candles) for s in series)
    receipt["rows_sha256"] = sha256_json(rows)
    if data.get("taker_values"):
        receipt["taker_values_sha256"] = sha256_json(
            [[s.symbol, [[c.value, c.taker_buy_value] for c in s.candles]] for s in series]
        )
    if data.get("half_hours"):
        receipt["half_hours_sha256"] = sha256_json([
            [s.symbol, sha256_bytes(b"".join(
                part.tobytes() for c in s.candles for part in (c.opens, c.closes)
            ))]
            for s in series
        ])
    if data.get("hours"):
        receipt["hours_sha256"] = sha256_json([
            [s.symbol, sha256_bytes(b"".join(c.hours.tobytes() for c in s.candles))]
            for s in series
        ])
    return report, receipts, len(requests) + sum(r.get("requests", 0) for r in receipts)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--plan", choices=sorted(PLANS), required=True)
    parser.add_argument("--output", type=Path, required=True)
    arguments = parser.parse_args()
    output = arguments.output
    path, evaluate = PLANS[arguments.plan]
    proposal = load_plan(path)
    require_authority(proposal, dict(os.environ))
    policies = {
        "registry_config": _load(_load(TREND_PLAN)["family"]["registry_config"]),
        "edge_policy": _load(proposal["decision"]["edge_policy"]),
        "strategy_config": _load(proposal["rules"]["risk_config"]),
    }
    if "selection" in proposal:
        policies["selection_policy"] = _load(proposal["selection"]["policy"])
    if "coins" in proposal["data"]:
        report, sources, requests = run_every_binance_coin(proposal, evaluate, policies)
    elif "spot_provider" in proposal["data"]:
        report, sources, requests = run_hedged_pionex(proposal, evaluate, policies)
    elif proposal["data"]["provider"] == "pionex_public_futures":
        report, sources, requests = run_pionex(proposal, evaluate, policies)
    else:
        series, sources, requests = load_series(proposal["data"], fetch)
        report = evaluate(series=series, proposal=proposal, **policies)
    report["run"] = {
        "plan": path,
        "main_sha": os.environ["GITHUB_SHA"],
        "run_id": os.environ["GITHUB_RUN_ID"],
        "provider_requests": requests,
        "sources": sources,
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(report, indent=2, sort_keys=True) + "\n"
    output.write_text(text, encoding="utf-8")
    # The log keeps a readable copy of this aggregate report.
    print(text)
    print("report_sha256", sha256_bytes(text.encode("utf-8")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
