from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import statistics
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
SOURCES = {
    "baseline": ROOT / "config" / "strategy_v0_1.json",
    "opportunity_engine": ROOT / "config" / "daily_opportunity_engine_v0_1.json",
    "strategy_router": ROOT / "config" / "strategy_router_v0_1.json",
    "strategy_library": ROOT / "config" / "strategy_library_v0_1.json",
    "technical": ROOT / "config" / "technical_analysis_v0_2.json",
    "parameter_sweep": ROOT / "config" / "strategy_parameter_sweep_v0_1.json",
    "shadow": ROOT / "config" / "binance_spot_shadow_v0_6.json",
    "edge": ROOT / "config" / "strategy_edge_validation_v0_1.json",
    "research_loop": ROOT / "config" / "strategy_research_loop_v0_1.json",
    "score_models": ROOT / "config" / "score_models_v0_1.json",
}


def _load(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _utc_timestamp(value: str | None) -> str:
    if value is None:
        return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo != timezone.utc:
        raise RuntimeError("generated timestamp must be explicit UTC")
    return parsed.isoformat(timespec="seconds").replace("+00:00", "Z")


def _assert_false(mapping: dict[str, Any], keys: tuple[str, ...], source: str) -> None:
    for key in keys:
        if mapping.get(key) is not False:
            raise RuntimeError(f"{source}.{key} must remain false")


def build_projection(
    *, generated_at_utc: str | None = None, checked_in_fixture: bool = False
) -> dict[str, Any]:
    loaded = {name: _load(path) for name, path in SOURCES.items()}
    baseline = loaded["baseline"]
    opportunity = loaded["opportunity_engine"]
    strategy_router = loaded["strategy_router"]
    strategy_library = loaded["strategy_library"]
    technical = loaded["technical"]
    sweep = loaded["parameter_sweep"]
    shadow = loaded["shadow"]
    edge = loaded["edge"]
    loop = loaded["research_loop"]
    scores = loaded["score_models"]

    _assert_false(
        technical["authority"],
        (
            "strategy_gate_change_authorized",
            "holdout_access_authorized",
            "production_r2_access_authorized",
            "trade_plan_authorized",
            "live_trading_authorized",
        ),
        "technical.authority",
    )
    _assert_false(
        shadow["authority"],
        (
            "provider_reads_authorized",
            "r2_writes_authorized",
            "automatic_model_promotion_authorized",
            "automatic_trade_plan_authorized",
            "real_money_order_authorized",
            "live_trading_authorized",
        ),
        "shadow.authority",
    )
    _assert_false(
        edge["execution"],
        (
            "production_dataset_execution_authorized",
            "provider_requests_authorized",
            "r2_list_read_write_authorized",
            "persistent_local_training_artifacts_authorized",
        ),
        "edge.execution",
    )
    _assert_false(
        loop["execution"],
        (
            "production_dataset_execution_authorized",
            "candidate_return_materialization_authorized",
            "provider_requests_authorized",
            "r2_list_read_write_authorized",
            "second_broker_created",
        ),
        "research_loop.execution",
    )
    _assert_false(
        opportunity["authority"],
        (
            "provider_access_authorized",
            "r2_access_authorized",
            "holdout_access_authorized",
            "source_switch_authorized",
            "strategy_promotion_authorized",
            "model_promotion_authorized",
            "formal_trade_plan_authorized",
            "real_money_order_authorized",
            "live_trading_authorized",
            "merge_authority_granted",
        ),
        "opportunity_engine.authority",
    )
    _assert_false(
        strategy_router["authority"],
        (
            "strategy_edge_claimed",
            "strategy_promotion_authorized",
            "short_execution_authorized",
            "provider_access_authorized",
            "r2_access_authorized",
            "holdout_access_authorized",
            "source_switch_authorized",
            "model_promotion_authorized",
            "formal_trade_plan_authorized",
            "real_money_order_authorized",
            "live_trading_authorized",
            "merge_authority_granted",
        ),
        "strategy_router.authority",
    )
    _assert_false(
        strategy_library["authority"],
        (
            "strategy_edge_claimed",
            "position_sizing_authorized",
            "paper_execution_authorized",
            "short_execution_authorized",
            "provider_access_authorized",
            "r2_access_authorized",
            "holdout_access_authorized",
            "strategy_promotion_authorized",
            "model_promotion_authorized",
            "formal_trade_plan_authorized",
            "real_money_order_authorized",
            "live_trading_authorized",
            "merge_authority_granted",
        ),
        "strategy_library.authority",
    )
    _assert_false(scores["authority"], tuple(scores["authority"]), "score_models.authority")
    if sweep.get("trade_plan_authorized") is not False:
        raise RuntimeError("parameter_sweep.trade_plan_authorized must remain false")
    if loop["composition"].get("automatic_promotion") is not False:
        raise RuntimeError("research_loop automatic promotion must remain false")

    families = loop["candidate_search"]["families"]
    horizons = sorted({horizon for family in families for horizon in family["horizons"]})
    router_families = strategy_router["strategy_families"]
    library_families = [family["family"] for family in strategy_library["families"]]
    if router_families != library_families:
        raise RuntimeError("strategy router/library family registries must match")
    if opportunity["behavior"].get("may_return_zero_candidates") is not True:
        raise RuntimeError("daily opportunity engine must preserve NO_CANDIDATE")
    if strategy_router["behavior"].get("zero_matches_returns") != "NO_TRADE":
        raise RuntimeError("strategy router must preserve NO_TRADE")
    feature_groups = shadow["training"]["groups"]
    return {
        "schema": "qookey-dashboard-strategy-projection-v0.1",
        "authority": False,
        "locale": "zh-Hant-TW",
        "generatedAtUtc": None if checked_in_fixture else _utc_timestamp(generated_at_utc),
        "sourceConfigs": [str(path.relative_to(ROOT)) for path in SOURCES.values()],
        "riskLimits": {
            "maxNewTradesPerDay": baseline["max_new_trades_per_day"],
            "riskFractionPerTrade": baseline["risk"]["risk_fraction_per_trade"],
            "maxLeverage": baseline["risk"]["max_leverage"],
            "dailyLossLimitR": baseline["risk"]["daily_loss_limit_r"],
        },
        "scoreModels": {
            "weightSets": list(scores["weight_sets"].values()),
            "minimumScores": scores["minimum_scores"],
            "periods": list(scores["periods"]),
            "modelCount": math.prod(len(scores[name]) for name in (
                "weight_sets", "minimum_scores", "periods", "sides")),
            "exits": scores["exits"],
            "startUtc": scores["start_utc"],
            "reviewUtc": scores["review"]["at_utc"],
        },
        "summary": {
            "candidateCount": loop["candidate_search"]["expected_candidate_count"],
            "familyCount": len(families),
            "routerFamilyCount": len(router_families),
            "opportunityBiasCount": len(opportunity["directional_biases"]),
            "maximumDailyOpportunityCandidates": opportunity["policy"]["maximum_candidates"],
            "horizonCount": len(horizons),
            "edgeMethodCount": len(edge["methods"]),
            "technicalIntervalCount": len(technical["supported_intervals"]),
            "shadowFeatureGroupCount": len(feature_groups),
        },
        "analysisLayers": [
            {
                "id": "opportunity_engine",
                "name": "Daily Opportunity Engine V0.1",
                "status": opportunity["status"],
                "detail": (
                    f"多資產注意力候選；{len(opportunity['directional_biases'])} 種 bias，"
                    f"最多 {opportunity['policy']['maximum_candidates']} 個候選，也允許 NO_CANDIDATE。"
                ),
            },
            {
                "id": "strategy_router",
                "name": "Strategy Router / Library V0.1",
                "status": strategy_router["status"],
                "detail": (
                    f"{len(router_families)} 個研究策略家族支援 LONG/SHORT compatibility routing；"
                    "零符合回 NO_TRADE，最終取捨仍交由 Portfolio / Risk。"
                ),
            },
            {
                "id": "technical",
                "name": "技術特徵 V0.2",
                "status": "RESEARCH_ONLY",
                "detail": f"{len(technical['supported_intervals'])} 個週期；只允許閉合 K 線與因果特徵。",
            },
            {
                "id": "shadow",
                "name": "Shadow Ablation V0.6",
                "status": shadow["status"],
                "detail": f"{len(feature_groups)} 組特徵逐組比較，不自動晉升模型。",
            },
            {
                "id": "research_loop",
                "name": "策略研究閉環 V0.1",
                "status": loop["status"],
                "detail": f"{loop['candidate_search']['expected_candidate_count']} 個預註冊候選，synthetic only。",
            },
            {
                "id": "edge",
                "name": "Edge 驗證 V0.1",
                "status": edge["status"],
                "detail": f"{len(edge['methods'])} 種抗過擬合方法；通過也只進人工審查。",
            },
            {
                "id": "parameter_sweep",
                "name": "參數搜尋 V0.1",
                "status": sweep["status"],
                "detail": "候選值與驗證切分尚未凍結，不執行正式搜尋。",
            },
        ],
        "qualification": build_qualification(),
        "researchResources": build_research_resources(),
        "safetyBoundary": {
            "providerAccessAuthorized": False,
            "r2AccessAuthorized": False,
            "holdoutAccessAuthorized": False,
            "backtestAdmissionAuthorized": False,
            "automaticModelPromotionAuthorized": False,
            "shortExecutionAuthorized": False,
            "tradePlanAuthorized": False,
            "realMoneyOrderAuthorized": False,
            "liveTradingAuthorized": False,
        },
    }


QUALIFICATION_SCHEMA = "qookey-strategy-qualification-projection-v0.1"
QUALIFICATION_SOURCES = {
    "library": "config/strategy_library_v0_1.json",
    "family_validation": "config/strategy_family_validation_v0_1.json",
    "paper_registry": "config/paper_strategy_registry_v0_2.json",
    "zec_v0_3_matrix": "config/zec_strategy_v0_3_development_matrix_v0_1.json",
    "zec_v0_4_matrix": "config/zec_strategy_v0_4_development_matrix_v0_1.json",
    "zec_v0_3": "research/receipts/2026-09-21-zec-v0-3-development-completion-v0-1.json",
    "zec_v0_4": "research/receipts/2026-09-21-zec-v0-4-development-completion-v0-1.json",
    "macd_zec_v0_2": (
        "research/receipts/"
        "2026-09-18-bitget-macd-zec-binance-vision-read-only-completion-v0-2.json"
    ),
    "trend_evaluation": (
        "research/receipts/2026-12-22-trend-family-evaluation-v0-1-completion.json"
    ),
    "price_evaluation": (
        "research/receipts/2026-12-22-price-family-evaluation-v0-2-completion.json"
    ),
    "pullback_evaluation": (
        "research/receipts/2026-12-22-fibonacci-pullback-v0-1-completion.json"
    ),
    "generated_evaluation": (
        "research/receipts/2026-12-22-generated-batch-1-evaluation-v0-1-completion.json"
    ),
    "all_coin_evaluation": (
        "research/receipts/2026-12-22-pionex-all-coin-evaluation-v0-1-completion.json"
    ),
    "trendline_evaluation": (
        "research/receipts/2026-12-22-trendline-reversal-evaluation-v0-1-completion.json"
    ),
    "daily_breakout_years": (
        "research/receipts/2026-12-22-daily-breakout-earlier-years-v0-1-completion.json"
    ),
    "trendline_break_years": (
        "research/receipts/2026-12-22-trendline-break-earlier-years-v0-1-completion.json"
    ),
    "hedged_funding": "research/receipts/2026-12-22-hedged-funding-v0-1-completion.json",
    "generated_pionex_evaluation": (
        "research/receipts/2026-12-22-generated-pionex-batch-1-evaluation-v0-1-completion.json"
    ),
    "channel_2140_evaluation": (
        "research/receipts/2026-12-22-channel-2140-methods-evaluation-v0-1-completion.json"
    ),
    "generated_pionex_evaluation_2": (
        "research/receipts/2026-12-23-generated-pionex-batch-2-evaluation-v0-1-completion.json"
    ),
    "volume_thrust_years": (
        "research/receipts/2026-12-23-volume-thrust-earlier-years-v0-1-completion.json"
    ),
    "coin_rotation": "research/receipts/2026-12-23-coin-rotation-v0-1-completion.json",
    "coin_long_short": "research/receipts/2026-12-23-coin-long-short-v0-1-completion.json",
    "funding_portfolio_years": (
        "research/receipts/2026-12-23-funding-portfolio-earlier-years-v0-1-completion.json"
    ),
    "funding_rank": "research/receipts/2026-12-23-funding-rank-v0-1-completion.json",
    "learned_rank": (
        "research/receipts/2026-12-24-learned-rank-later-years-v0-1-completion.json"
    ),
    "new_listing_short": "research/receipts/2026-12-24-new-listing-short-v0-1-completion.json",
    "order_flow_rank": "research/receipts/2026-12-24-order-flow-rank-v0-1-completion.json",
    "crash_rebound": "research/receipts/2026-12-24-crash-rebound-v0-1-completion.json",
    "low_volume_reversal": (
        "research/receipts/2026-12-25-low-volume-reversal-v0-1-completion.json"
    ),
    "dynamic_grid": "research/receipts/2026-12-25-dynamic-grid-v0-1-completion.json",
    "venue_funding_gap": "research/receipts/2026-12-26-venue-funding-gap-v0-1-completion.json",
    "score_models": "research/receipts/2026-12-25-score-models-history-v0-1-completion.json",
    "trend_ensemble": "research/receipts/2026-12-23-trend-ensemble-v0-1-completion.json",
    "selection_evaluation": (
        "research/receipts/2026-12-22-market-state-selection-v0-1-completion.json"
    ),
}
# Completed historical evaluations. A family uses the last receipt that names it.
FAMILY_EVALUATIONS = (
    "trend_evaluation",
    "price_evaluation",
    "pullback_evaluation",
    "generated_evaluation",
    "all_coin_evaluation",
    "trendline_evaluation",
    "generated_pionex_evaluation",
    "channel_2140_evaluation",
    "generated_pionex_evaluation_2",
)
# Tested ideas that are not part of the strategy library.
TESTED_FAMILIES = (
    "FIBONACCI_PULLBACK",
    "GENERATED_BATCH_1",
    "GENERATED_PIONEX_BATCH_1",
    "GENERATED_PIONEX_BATCH_2",
    "PIONEX_ALL_COIN",
    "TRENDLINE_REVERSAL",
    "CHANNEL_2140_METHODS",
)
# Fixed versions that ran once, with their bars. Nothing was selected in these runs.
FIXED_VERSION_EVALUATIONS = {
    "daily_breakout_years": ("日線突破（2020 到 2023 年）", "POSITION"),
    "trendline_break_years": ("日線趨勢線突破（2020 到 2023 年）", "POSITION"),
    "hedged_funding": ("買現貨並放空合約，賺取資金費率", "POSITION"),
    "volume_thrust_years": ("放量大漲（2020 到 2023 年）", "SWING"),
    "coin_rotation": ("輪動持有最強的幣", "POSITION"),
    "coin_long_short": ("買最強的幣，放空最弱的幣", "POSITION"),
    "funding_portfolio_years": ("賺取資金費率，集中到費率最高的幣（2020 到 2023 年）", "POSITION"),
    "funding_rank": ("買費率最低的幣，放空費率最高的幣（2020 到 2023 年）", "POSITION"),
    "learned_rank": ("會學習的模型選幣，買進與放空各一半（2020 到 2025 年）", "POSITION"),
    "new_listing_short": ("放空剛上市的幣，同時買進老幣（2020 到 2025 年）", "POSITION"),
    "order_flow_rank": ("買被主動買進的幣，放空被主動賣出的幣（2020 到 2025 年）", "POSITION"),
    "crash_rebound": ("暴跌後買進，24 小時後賣出（2020 到 2025 年）", "INTRADAY"),
    "low_volume_reversal": ("買冷清中下跌的幣，放空冷清中上漲的幣（2020 到 2025 年）", "POSITION"),
    "dynamic_grid": ("會自動重開的網格，只做比特幣和以太幣（對照組，2020 到 2025 年）", "INTRADAY"),
    "venue_funding_gap": ("同一個幣在兩家交易所一多一空，賺取費率差（2023 到 2025 年）", "POSITION"),
    "trend_ensemble": ("跟隨九種長度的趨勢，不設停利（2020 到 2023 年）", "POSITION"),
}
VERSION_NAMES = {
    "EVERY_SIGNAL": "每個訊號都做",
    "ONLY_WHILE_BITCOIN_RISES": "只在比特幣上漲時做",
    "HEDGED_FUNDING": "資金費率夠高時才持有",
    "COIN_ROTATION": "比特幣轉弱時抱現金",
    "COIN_LONG_SHORT": "買進與放空各一半",
    "HEDGED_FUNDING_TEN_SLOTS": "最多同時持有十個幣",
    "TREND_ENSEMBLE": "九種長度各占一份",
    "FUNDING_RANK": "看過去七天的費率，兩邊各三分之一",
    "LEARNED_RANK": "從 28 個指標學習，兩邊各五分之一",
    "NEW_LISTING_SHORT": "上市後放空 14 天，兩邊同樣金額",
    "ORDER_FLOW_RANK": "看最近 7 天的主動買賣，兩邊各五分之一",
    "CRASH_REBOUND": "半小時跌 4% 後買進，最多 10 個幣",
    "LOW_VOLUME_REVERSAL": "看前一天的漲跌和成交量，每天換一次",
    "DYNAMIC_GRID": "四種網格各占一份",
    "VENUE_FUNDING_GAP": "在費率高的一邊放空，最多十個幣",
}
FAMILY_NAMES = {
    "TREND_FOLLOWING": "趨勢追蹤",
    "BREAKOUT": "突破交易",
    "MOMENTUM": "動能交易",
    "MEAN_REVERSION": "均值回歸",
    "HIGH_VOLATILITY_TREND": "高波動趨勢",
    "LOW_VOLATILITY_RANGE": "低波動區間",
    "FIBONACCI_PULLBACK": "斐波那契拉回",
    "GENERATED_BATCH_1": "自動產生的策略（第一批）",
    "GENERATED_PIONEX_BATCH_1": "自動產生的策略（全部 Pionex 幣種第一批）",
    "GENERATED_PIONEX_BATCH_2": "自動產生的策略（全部 Pionex 幣種第二批）",
    "PIONEX_ALL_COIN": "全部 Pionex 幣種：趨勢、突破、均值回歸",
    "TRENDLINE_REVERSAL": "趨勢線反轉（2140 影片）",
    "CHANNEL_2140_METHODS": "假突破後做空與區間網格（2140 影片）",
    "FAILED_BREAKOUT_SHORT": "假突破後做空",
    "RANGE_GRID": "區間網格",
}
# A generated idea is named "trigger/filter/exit". The trigger says what the idea waits for.
TRIGGER_NAMES = {
    "momentum": "動能",
    "macd_turn": "MACD 轉強",
    "squeeze_release": "波動縮小後突破",
    "volume_thrust": "放量大漲",
    "rsi_recovery": "RSI 回升",
    "range_bounce": "區間反彈",
    "trend_pullback": "趨勢中拉回",
}
# Research directions from the integration specification mapped to the existing library.
RESEARCH_DIRECTIONS = (
    ("TREND_FOLLOWING", "趨勢追蹤", "P1", ("TREND_FOLLOWING",)),
    ("MEAN_REVERSION", "均值回歸", "P1", ("MEAN_REVERSION",)),
    ("BREAKOUT", "突破交易", "P1", ("BREAKOUT",)),
    ("MOMENTUM", "動能交易", "P1", ("MOMENTUM",)),
    ("VOLATILITY", "波動率策略", "P1", ("HIGH_VOLATILITY_TREND", "LOW_VOLATILITY_RANGE")),
    ("AI_HYBRID", "AI 混合預測", "P1", ()),
    ("REGIME_ADAPTIVE", "市場環境自適應", "P1", ()),
    ("ENSEMBLE", "多模型集成", "P2", ()),
)
RESEARCH_STATES = ("PENDING_VERIFICATION", "IN_RESEARCH", "REJECTED", "RESEARCH_QUALIFIED")


def _is_count(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


def _profitable_settings(total: int, good: int) -> str:
    found = f"{good} 種每年都賺錢" if good else "沒有一種每年都賺錢"
    return f"試了 {total} 種設定，{found}"


def classify_family_report(
    report: dict[str, Any] | None, policy: dict[str, Any]
) -> tuple[str, str]:
    """Map an existing family-validation state; readiness for review is not a pass."""
    if report is None:
        return (
            "PENDING_VERIFICATION",
            f"還沒有測試過；至少需要 {policy['minimum_receipts']} 份證據、"
            f"{policy['minimum_distinct_assets']} 種資產、"
            f"{policy['minimum_distinct_regimes']} 種市場環境",
        )
    state = report.get("state")
    if state == "REJECT":
        return "REJECTED", "策略族驗證未通過"
    if state == "INSUFFICIENT_GENERALIZATION_COVERAGE":
        return "IN_RESEARCH", "資產或市場環境的涵蓋範圍不足"
    if state == "FAMILY_EVIDENCE_READY_FOR_HUMAN_REVIEW":
        return "IN_RESEARCH", "證據已齊，等待人工審查"
    return "PENDING_VERIFICATION", "驗證報告狀態無法辨識"


def classify_development_receipt(receipt: dict[str, Any]) -> tuple[str, str]:
    """Read a completed development matrix; success of a workflow is not a pass."""
    development = receipt.get("development")
    if not isinstance(development, dict) or development.get("complete_matrix") is not True:
        return "PENDING_VERIFICATION", "評估結果缺失或不完整"
    total = development.get("candidate_count")
    positive = development.get("candidates_with_positive_worst_fold_return")
    gate = development.get("minimum_worst_fold_return_pct_exclusive_gate")
    if not _is_count(total) or not _is_count(positive) or not isinstance(gate, (int, float)):
        return "PENDING_VERIFICATION", "評估門檻或實測數值缺失"
    status = development.get("selection_status")
    if status == "NO_ELIGIBLE_DEVELOPMENT_CANDIDATE":
        return (
            "REJECTED",
            _profitable_settings(total, positive)
            if gate == 0
            else f"試了 {total} 種設定，{positive} 種在最差一年的報酬率超過 {gate}%",
        )
    if development.get("champion_frozen") is True and development.get("selected_candidate_id"):
        return "IN_RESEARCH", "已選出一種設定，還要用另一段資料確認"
    return "PENDING_VERIFICATION", "評估狀態無法辨識"


def classify_family_evaluation(result: dict[str, Any]) -> tuple[str, str]:
    """Read one family from a completed evaluation. A pass only opens the next review."""
    total = result.get("candidate_count")
    profitable = result.get("candidates_with_positive_worst_year")
    if (
        result.get("complete_matrix") is not True
        or not _is_count(total)
        or not _is_count(profitable)
    ):
        return "PENDING_VERIFICATION", "評估結果缺失或不完整"
    status, outcome = result.get("selection_status"), result.get("outcome")
    if outcome == "REJECT" and status == "NO_ELIGIBLE_CANDIDATE":
        return (
            "REJECTED",
            _profitable_settings(total, profitable) + ("，但交易次數不夠" if profitable else ""),
        )
    if outcome == "REJECT" and status == "ISOLATED_PEAK_REJECTED":
        # The settings next to the best one keep too little of its worst year.
        return (
            "REJECTED",
            f"{_profitable_settings(total, profitable)}，但最好的那種稍改就不行",
        )
    if outcome == "REJECT" and status == "CANDIDATE_FROZEN":
        checks = result.get("validation") or {}
        failed = sum(check.get("passed") is not True for check in checks.values())
        return (
            "REJECTED",
            f"選出的設定換到最後一年驗證就沒過關，{len(checks)} 個幣種中 {failed} 個不合格",
        )
    if outcome == "STAGE_TWO_REVIEW" and status == "CANDIDATE_FROZEN":
        return "IN_RESEARCH", "通過第一階段歷史驗證，尚待分市場環境驗證與人工審查"
    return "PENDING_VERIFICATION", "評估狀態無法辨識"


def classify_selection_receipt(receipt: dict[str, Any]) -> tuple[str, str]:
    """Read the market-state evaluation. A pass still needs new forward data."""
    result = receipt.get("result") or {}
    gates = result.get("gates") or {}
    names = ("beats_cash", "beats_best_single_candidate", "beats_shifted_labels")
    if any(not isinstance(gates.get(name), bool) for name in names):
        return "PENDING_VERIFICATION", "評估結果缺失或不完整"
    if result.get("outcome") == "REJECT":
        missed = [
            text
            for name, text in zip(names, ("沒有獲利", "沒有贏過固定用同一個策略", "沒有贏過隨機錯開的市場狀態"))
            if not gates[name]
        ]
        return "REJECTED", "、".join(missed) or "驗證年度未過關"
    if result.get("outcome") == "FORWARD_SHADOW_REVIEW" and all(gates[name] for name in names):
        return "IN_RESEARCH", "通過歷史驗證，尚待新資料的影子觀察"
    return "PENDING_VERIFICATION", "評估狀態無法辨識"


def classify_fixed_versions(result: dict[str, Any]) -> tuple[str, str]:
    """Read a run that tested fixed versions once. A pass still needs Shadow."""
    versions = list((result.get("versions") or {}).values())
    returns = [version.get("year_return_pct") for version in versions]
    if not returns or not all(returns):
        return "PENDING_VERIFICATION", "評估結果缺失或不完整"
    if result.get("outcome") == "REJECT":
        best_version = max(
            versions, key=lambda version: sum(value > 0 for value in version["year_return_pct"])
        )
        best = best_version["year_return_pct"]
        if min(best) > 0:
            failed = best_version.get("failed_checks") or []
            if "mean_return_is_significant" in failed:
                missed = "無法排除只是運氣"
            elif "better_than_always_hedged" in failed:
                missed = "賺得比一直持有同樣的部位還少"
            elif failed == ["profit_after_stress_costs"]:
                missed = "交易成本再高一些就會虧損"
            else:
                missed = "沒有通過其他檢查"
            return "REJECTED", f"{len(best)} 年都有獲利，但{missed}"
        good = sum(value > 0 for value in best)
        if len(versions) == 1:
            if "more_profit_than_holding" in (best_version.get("failed_checks") or []):
                return "REJECTED", f"{len(best)} 年中有 {good} 年獲利，但賺得比直接持有還少"
            if not good:
                return "REJECTED", f"{len(best)} 年都虧損"
            return "REJECTED", f"{len(best)} 年中只有 {good} 年獲利"
        return (
            "REJECTED",
            f"{len(versions)} 個固定版本都不合格，最好的版本 {len(best)} 年中有 {good} 年獲利",
        )
    if result.get("outcome") == "FORWARD_SHADOW_REVIEW":
        return "IN_RESEARCH", "通過歷史驗證，尚待新資料的影子觀察"
    return "PENDING_VERIFICATION", "評估狀態無法辨識"


def classify_confirmation_receipt(receipt: dict[str, Any]) -> tuple[str, str]:
    passed = (receipt.get("interpretation") or {}).get("strategy_evidence_passed")
    counts = (receipt.get("selected_candidate_confirmation") or {}).get(
        "positive_return_counts"
    ) or {}
    selected = (receipt.get("preregistration") or {}).get("top_k")
    positive = counts.get("2_bps")
    if not _is_count(selected) or not _is_count(positive):
        return "PENDING_VERIFICATION", "確認段數值缺失"
    if passed is False:
        return (
            "REJECTED",
            f"選出 {selected} 種設定，換一段時間再測，"
            + (f"只有 {positive} 種賺錢" if positive else "沒有一種賺錢"),
        )
    if passed is True:
        return "IN_RESEARCH", "確認段證據通過，等待人工審查"
    return "PENDING_VERIFICATION", "確認結果無法辨識"


def _qualification_record(
    strategy_id: str,
    name: str,
    version: str,
    research: tuple[str, str],
    source_status: str,
    evidence: str,
    *,
    latest: bool = True,
    evaluated_on: str | None = None,
    run_id: int | None = None,
    metrics: dict[str, Any] | None = None,
    yearly_results: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return {
        "strategyId": strategy_id,
        "name": name,
        "version": version,
        "latest": latest,
        "research": {
            "state": research[0],
            "reason": research[1],
            "sourceStatus": source_status,
            "evaluatedOn": evaluated_on,
            "evidence": evidence,
            "runId": run_id,
        },
        "shadow": "NO_EVIDENCE",
        "paper": "NOT_ADMITTED",
        "metrics": metrics,
        "yearlyResults": yearly_results,
    }


HORIZON_NAMES = {
    "INTRADAY": "短線（15 分 K 線）",
    "MULTIDAY": "中線（1 小時 K 線）",
    "SWING": "長線（4 小時 K 線）",
    "POSITION": "長線（日 K 線）",
}


def _load_report(path: str, sha256: str) -> dict[str, Any]:
    content = (ROOT / path).read_bytes()
    if hashlib.sha256(content).hexdigest() != sha256:
        raise RuntimeError(f"saved report does not match its receipt: {path}")
    return json.loads(content)


def _yearly_group(name: str, returns: list[list[float]]) -> dict[str, Any]:
    """Spread of all candidates in each year. returns holds one row per candidate."""
    return {
        "name": name,
        "candidateCount": len(returns),
        "years": [
            {
                "lowestPct": min(year),
                "medianPct": statistics.median(year),
                "highestPct": max(year),
                "profitableCount": sum(value > 0 for value in year),
            }
            for year in zip(*returns, strict=True)
        ],
    }


def _selected_candidate(result: dict[str, Any], candidates: dict[str, Any]) -> dict[str, Any] | None:
    """Follow the chosen candidate into the validation year, which decides the outcome."""
    checks = result.get("validation")
    if not checks:
        return None
    candidate = candidates[result["selected_candidate_id"]]
    return {
        "name": f"選出的設定：{HORIZON_NAMES[candidate['horizon']]}",
        "returnsPct": candidate["fold_return_pct"],
        "validation": {
            # Every year pools the symbols with equal weight, as the evaluation plan does.
            "returnPct": statistics.fmean(check["base_return_pct"] for check in checks.values()),
            "symbols": [
                {"symbol": symbol, "returnPct": check["base_return_pct"]}
                for symbol, check in checks.items()
            ],
        },
    }


def _family_yearly_results(receipt: dict[str, Any], family_id: str) -> dict[str, Any]:
    source = receipt["report"]
    report = _load_report(source["path"], source["sha256"])
    if "families" in report:
        report = report["families"][family_id.lower()]
    candidates = report.get("candidates") or {
        candidate_id: candidate
        for part in (report.get("ideas") or report["groups"]).values()
        # Later all-coin plans repeat earlier strategies, which already have their own record.
        if part["selection"]["status"] != "COMPARISON_ONLY"
        for candidate_id, candidate in part["candidates"].items()
    }
    # An all-coin report can hold several families or ideas, so each group also names its own.
    named = "groups" in report and len({c["family"] for c in candidates.values()}) > 1
    groups: dict[str, list[list[float]]] = {}
    for candidate in sorted(candidates.values(), key=lambda c: list(HORIZON_NAMES).index(c["horizon"])):
        name = HORIZON_NAMES[candidate["horizon"]]
        if named:
            family, *parts = candidate["family"].split("/")
            title = TRIGGER_NAMES[family] if parts else FAMILY_NAMES[family.upper()]
            name = f"{title}：{name}"
        groups.setdefault(name, []).append(candidate["fold_return_pct"])
    first, last = (int(day[:4]) for day in receipt["update_period"])
    return {
        "source": source["path"],
        "yearStarts": [f"{year}{receipt['update_period'][0][4:]}" for year in range(first, last)],
        "groups": [_yearly_group(name, returns) for name, returns in groups.items()],
        "selected": _selected_candidate(receipt["families"][family_id], candidates),
        "validationStart": receipt["update_period"][1],
    }


def _fold_start(fold_id: str) -> str:
    return f"{fold_id.removeprefix('dev-')[:7]}-01"


def _zec_v0_3_yearly_results() -> dict[str, Any]:
    """Only the 16 candidates with the lowest risk setting have a saved yearly summary."""
    path = "research/receipts/2026-09-21-zec-v0-3-development-diagnostic-v0-1.json"
    saved = _load(ROOT / path)["one_percent_risk_slice"]
    return {
        "source": path,
        "yearStarts": [_fold_start(fold["fold_id"]) for fold in saved["fold_summary"]],
        "groups": [
            {
                "name": "ZEC（15 分 K 線，每筆風險 1%）",
                "candidateCount": saved["signal_configuration_count"],
                "years": [
                    {
                        "lowestPct": fold["worst_return_pct"],
                        "medianPct": fold["median_return_pct"],
                        "highestPct": fold["best_return_pct"],
                        "profitableCount": fold["positive_signal_config_count"],
                    }
                    for fold in saved["fold_summary"]
                ],
            }
        ],
    }


def _zec_v0_4_yearly_results(receipt: dict[str, Any]) -> dict[str, Any]:
    saved = receipt["artifact"]
    path = saved["permanent_report_path"]
    folds: dict[str, dict[str, float]] = {}
    for cell in _load_report(path, saved["report_sha256"])["development"]["matrix"]:
        folds.setdefault(cell["candidate_id"], {})[cell["fold_id"]] = cell["metrics"]["return_pct"]
    years = sorted(next(iter(folds.values())))
    return {
        "source": path,
        "yearStarts": [_fold_start(fold_id) for fold_id in years],
        "groups": [
            _yearly_group(
                "ZEC（15 分 K 線）", [[row[year] for year in years] for row in folds.values()]
            )
        ],
    }


def _development_metrics(receipt: dict[str, Any], matrix: dict[str, Any]) -> dict[str, Any]:
    leader = receipt["development"]["diagnostic_leader"]
    window = matrix["development_window"]
    return {
        "basis": "最好的設定在最差一年的成績",
        "period": f"{window['start_utc'][:10]} 至 {window['end_exclusive_utc'][:10]}（不含）",
        "provider": receipt["source"]["provider"],
        "costs": "資金費率未取得；其他成本見收據",
        "netReturnPct": leader["worst_fold_return_pct"],
        "winRatePct": None,
        "maxDrawdownPct": leader["worst_fold_drawdown_pct"],
        "sharpe": None,
        "profitFactor": None,
        "tradeCount": leader["total_realized_trades"],
    }


def _family_metrics(receipt: dict[str, Any], result: dict[str, Any]) -> dict[str, Any]:
    leader = result["diagnostic_leader"]
    start, end = receipt["update_period"]
    return {
        "basis": "最好的設定在最差一年的成績",
        "period": f"{start} 至 {end}（不含）",
        "provider": receipt["source"]["provider"],
        "costs": "含手續費、滑價與資金費率",
        "netReturnPct": leader["worst_fold_return_pct"],
        "winRatePct": None,
        "maxDrawdownPct": leader["worst_fold_drawdown_pct"],
        "sharpe": None,
        "profitFactor": None,
        "tradeCount": leader["total_trades"],
    }


def _selection_metrics(receipt: dict[str, Any]) -> dict[str, Any]:
    worst = min(receipt["result"]["test_years"], key=lambda year: year["return_pct"])
    start, end = worst["period"]
    return {
        "basis": "兩個測試年度中較差的一年",
        "period": f"{start} 至 {end}（不含）",
        "provider": receipt["source"]["provider"],
        "costs": "含手續費、滑價與資金費率",
        "netReturnPct": worst["return_pct"],
        "winRatePct": None,
        "maxDrawdownPct": None,
        "sharpe": None,
        "profitFactor": None,
        "tradeCount": worst["trades"],
    }


def _fixed_versions_record(key: str, receipt: dict[str, Any]) -> dict[str, Any]:
    result, source = receipt["result"], receipt["report"]
    report = _load_report(source["path"], source["sha256"])
    name, best = max(
        result["versions"].items(), key=lambda item: min(item[1]["year_return_pct"])
    )
    worst = min(range(len(best["year_return_pct"])), key=best["year_return_pct"].__getitem__)
    start, end = receipt["update_period"]
    title, horizon = FIXED_VERSION_EVALUATIONS[key]
    # A portfolio of many coins has a turnover but no separate trades.
    trades = best.get("year_trades_per_setting")
    # A second test of the same version keeps the years of both tests together.
    yearly = report.get("all_years", report)["setting_year_return_pct"]
    if len(result["versions"]) == 1 and name not in yearly:
        yearly = {name: yearly}  # A report about one version lists its settings directly.
    return _qualification_record(
        receipt["strategy"],
        title,
        "v0.1",
        classify_fixed_versions(result),
        receipt["status"],
        QUALIFICATION_SOURCES[key],
        evaluated_on=receipt["date"],
        run_id=receipt["workflow"]["run_id"],
        metrics={
            "basis": f"最好的版本（{VERSION_NAMES[name]}）在最差一年的成績"
            + ("，交易數是每種設定的平均" if trades else ""),
            "period": f"{start} 至 {end}（不含）",
            "provider": receipt["source"]["provider"],
            "costs": "含手續費、滑價與資金費率",
            "netReturnPct": best["year_return_pct"][worst],
            "winRatePct": None,
            "maxDrawdownPct": best["daily_drawdown_pct"],
            "sharpe": best["annualized_sharpe"],
            "profitFactor": None,
            "tradeCount": round(trades[worst]) if trades else None,
        },
        yearly_results={
            "source": source["path"],
            "yearStarts": [f"{year}{start[4:]}" for year in range(int(start[:4]), int(end[:4]))],
            "groups": [
                _yearly_group(
                    f"{HORIZON_NAMES[horizon]}：{VERSION_NAMES[version]}", list(rows.values())
                )
                for version, rows in yearly.items()
            ],
        },
    )


def _score_models_record(receipt: dict[str, Any]) -> dict[str, Any]:
    """The 48 score models on past prices. None was selected, so nothing was validated."""
    result, source = receipt["result"], receipt["report"]
    models = _load_report(source["path"], source["sha256"])["learning_years"]["models"]
    if result["outcome"] != "REJECT" or result["selected_model"] is not None:
        raise RuntimeError("the record of a selected score model is not defined")
    best = max(models, key=lambda model: model["total_return_pct"])
    worst = min(range(3), key=best["year_return_pct"].__getitem__)
    start, end = receipt["learning_period"]
    return _qualification_record(
        receipt["strategy"],
        "新版 100 分評分，48 組規則（2020 到 2023 年）",
        "v0.1",
        ("REJECTED", f"{len(models)} 組沒有一組每年都獲利，也都沒有贏過最好的隨機對照"),
        receipt["status"],
        QUALIFICATION_SOURCES["score_models"],
        evaluated_on=receipt["date"],
        run_id=receipt["workflow"]["run_id"],
        metrics={
            "basis": "總報酬最高的一組在最差一年的成績",
            "period": f"{start} 至 {end}（不含）",
            "provider": receipt["source"]["provider"],
            "costs": "含手續費、滑價與資金費率",
            "netReturnPct": best["year_return_pct"][worst],
            "winRatePct": None,
            "maxDrawdownPct": best["daily_drawdown_pct"],
            "sharpe": best["annualized_sharpe"],
            "profitFactor": None,
            "tradeCount": best["year_trades"][worst],
        },
        yearly_results={
            "source": source["path"],
            "yearStarts": [f"{year}{start[4:]}" for year in range(int(start[:4]), int(end[:4]))],
            "groups": [
                _yearly_group(HORIZON_NAMES[horizon], [
                    model["year_return_pct"] for model in models if model["period"] == period])
                for period, horizon in (("1H", "MULTIDAY"), ("4H", "SWING"))
            ],
        },
    )


def _paper_record(entry: dict[str, Any]) -> dict[str, Any]:
    """A strategy of the Paper account, with its result on data after its registration."""
    qualification = entry["qualification"]
    receipt = _load_report(
        qualification["shadow_receipt_path"], qualification["shadow_receipt_sha256"]
    )
    report = receipt["shadow_report"]
    rows, window = list(report["results"].values()), report["window"]
    start, end = (
        datetime.fromtimestamp(window[key] / 1000, timezone.utc).date().isoformat()
        for key in ("start_ms", "end_ms")
    )
    record = _qualification_record(
        entry["strategy_id"],
        entry["name"],
        entry["version"],
        ("RESEARCH_QUALIFIED", "通過歷史驗證與影子觀察，已自動進入模擬帳戶"),
        receipt["decision"],
        qualification["shadow_receipt_path"],
        evaluated_on=receipt["date"],
        run_id=int(receipt["run"]["run_id"]),
        metrics={
            "basis": "影子觀察各幣種的平均報酬，回撤是最大的一個幣種",
            "period": f"{start} 至 {end}（不含）",
            "provider": "pionex_public_futures",
            "costs": "含手續費、滑價與資金費率",
            "netReturnPct": statistics.fmean(row["return_pct"] for row in rows),
            "winRatePct": None,
            "maxDrawdownPct": max(row["daily_drawdown_pct"] for row in rows),
            "sharpe": None,
            "profitFactor": None,
            "tradeCount": sum(row["trade_count"] for row in rows),
        },
    )
    return {**record, "shadow": "SHADOW_PASSED", "paper": "PAPER_ADMITTED"}


def _family_record(
    family: dict[str, Any], loaded: dict[str, dict[str, Any]], policy: dict[str, Any]
) -> dict[str, Any]:
    family_id = family["family"]
    name = FAMILY_NAMES.get(family_id, family_id)
    for key in reversed(FAMILY_EVALUATIONS):
        receipt = loaded[key]
        result = receipt["families"].get(family_id)
        if result is not None:
            return _qualification_record(
                family_id,
                name,
                family.get("version", "library-v0.1"),
                classify_family_evaluation(result),
                receipt["status"],
                QUALIFICATION_SOURCES[key],
                evaluated_on=receipt["date"],
                run_id=receipt["workflow"]["run_id"],
                metrics=_family_metrics(receipt, result),
                yearly_results=_family_yearly_results(receipt, family_id),
            )
    return _qualification_record(
        family_id,
        name,
        "library-v0.1",
        classify_family_report(None, policy),
        family["validation_state"],
        QUALIFICATION_SOURCES["library"],
    )


def _confirmation_metrics(receipt: dict[str, Any]) -> dict[str, Any]:
    best = receipt["selected_candidate_confirmation"]["best_observed_confirmation"]
    source = receipt["source"]
    return {
        "basis": "最好的設定在確認期間的成績",
        "period": f"{source['source_month_start']} 至 {source['source_month_end']} 的後段",
        "provider": source["provider"],
        "costs": (
            f"每邊手續費 {best['config']['taker_fee_bps_per_side']:g} 基點、滑價 2 基點"
        ),
        "netReturnPct": best["2_bps"]["return_pct"],
        "winRatePct": None,
        "maxDrawdownPct": best["2_bps"]["max_drawdown_pct"],
        "sharpe": None,
        "profitFactor": best["2_bps"]["profit_factor"],
        "tradeCount": best["2_bps"]["trade_count"],
    }


MARKET_STATES = ("UP", "DOWN", "RANGE")


STRATEGY_FIT_COMPLETION = "research/receipts/2026-12-23-strategy-fit-v0-1-completion.json"


def _market_states(receipt: dict[str, Any]) -> dict[str, Any]:
    """The only saved report that splits its results by market state.

    It tested whether choosing a strategy by state helps. The counts per state are
    shown beside that result, because they are no proof that a strategy suits a state.
    """
    source, result = receipt["report"], receipt["result"]
    report = _load_report(source["path"], source["sha256"])
    shares = list(report["state_share"].values())
    families: dict[str, list[dict[str, Any]]] = {}
    for candidate in report["candidates"].values():
        families.setdefault(candidate["family"].upper(), []).append(candidate["by_market_state"])
    # A later comparison with finer situations and more strategies. Each coin's page shows it.
    fit = _load(ROOT / STRATEGY_FIT_COMPLETION)
    return {
        "source": source["path"],
        "provider": receipt["source"]["provider"],
        "period": receipt["update_period"],
        "situations": {
            "source": STRATEGY_FIT_COMPLETION,
            "comparedCount": fit["result"]["situations_compared"],
            "withAFitCount": fit["result"]["with_a_fit"],
            "strategyCount": fit["result"]["strategies_compared"],
        },
        "states": [
            {
                "state": state,
                "lowestSharePct": min(share[state] for share in shares) * 100,
                "highestSharePct": max(share[state] for share in shares) * 100,
            }
            for state in MARKET_STATES
        ],
        "families": [
            {
                "strategyId": family,
                "name": FAMILY_NAMES[family],
                "settingCount": len(settings),
                "states": [
                    {
                        "state": state,
                        "profitableEveryYearCount": sum(
                            min(setting[state]["return_pct"]) > 0 for setting in settings
                        ),
                        "medianTradeCount": statistics.median(
                            sum(setting[state]["trades"]) for setting in settings
                        ),
                    }
                    for state in MARKET_STATES
                ],
            }
            for family, settings in families.items()
        ],
        "switching": {
            "years": [
                {
                    "start": year["period"][0],
                    "byStatePct": year["return_pct"],
                    "fixedPct": year["best_single_candidate_return_pct"],
                }
                for year in result["test_years"]
            ],
            "beatsFixed": result["gates"]["beats_best_single_candidate"],
            "shiftPercentile": result["shift_percentile"],
            "requiredShiftPercentile": result["required_shift_percentile"],
        },
    }


def summarize_qualification(records: list[dict[str, Any]]) -> dict[str, Any]:
    """Count each strategy once by its latest version; stages are never added together."""
    ids = {record["strategyId"] for record in records}
    latest = [record for record in records if record["latest"]]
    if len(latest) != len(ids) or {record["strategyId"] for record in latest} != ids:
        raise RuntimeError("each strategy must have exactly one latest version")
    counts = {state: 0 for state in RESEARCH_STATES}
    for record in latest:
        counts[record["research"]["state"]] += 1
    return {
        "strategyCount": len(ids),
        "versionCount": len(records),
        "latestResearchCounts": counts,
        "shadowPassedCount": len(
            {r["strategyId"] for r in records if r["shadow"] == "SHADOW_PASSED"}
        ),
        "paperAdmittedCount": len(
            {r["strategyId"] for r in records if r["paper"] == "PAPER_ADMITTED"}
        ),
    }


def build_qualification(sources: dict[str, dict[str, Any]] | None = None) -> dict[str, Any]:
    """Project recorded evidence only. This grants no selection or Paper authority."""
    loaded = sources or {
        name: _load(ROOT / path) for name, path in QUALIFICATION_SOURCES.items()
    }
    registry = loaded["paper_registry"]
    admitted = registry["strategies"]
    expected = (
        "QUALIFIED_PAPER_STRATEGIES_AVAILABLE" if admitted else "EMPTY_NO_ELIGIBLE_STRATEGIES"
    )
    if registry.get("status") != expected:
        raise RuntimeError("the Paper registry status does not match its strategies")
    policy = loaded["family_validation"]["policy"]
    families = [family["family"] for family in loaded["library"]["families"]]
    tested = [{"family": name, "version": "v0.1"} for name in TESTED_FAMILIES]
    records = [
        _family_record(family, loaded, policy)
        for family in (*loaded["library"]["families"], *tested)
    ]
    records += [_fixed_versions_record(key, loaded[key]) for key in FIXED_VERSION_EVALUATIONS]
    records.append(_score_models_record(loaded["score_models"]))
    selection = loaded["selection_evaluation"]
    records.append(
        _qualification_record(
            "MARKET_STATE_SELECTION",
            "依市場狀態選策略",
            "v0.1",
            classify_selection_receipt(selection),
            selection["status"],
            QUALIFICATION_SOURCES["selection_evaluation"],
            evaluated_on=selection["date"],
            run_id=selection["workflow"]["run_id"],
            metrics=_selection_metrics(selection),
        )
    )
    for key, version, latest, yearly_results in (
        ("zec_v0_3", "v0.3", False, _zec_v0_3_yearly_results()),
        ("zec_v0_4", "v0.4", True, _zec_v0_4_yearly_results(loaded["zec_v0_4"])),
    ):
        receipt = loaded[key]
        records.append(
            _qualification_record(
                "ZEC_STRATEGY",
                "ZEC 趨勢 MACD",
                version,
                classify_development_receipt(receipt),
                receipt["status"],
                QUALIFICATION_SOURCES[key],
                latest=latest,
                evaluated_on=receipt["date"],
                run_id=receipt["authority"]["run_id"],
                metrics=_development_metrics(receipt, loaded[f"{key}_matrix"]),
                yearly_results=yearly_results,
            )
        )
    macd = loaded["macd_zec_v0_2"]
    records.append(
        _qualification_record(
            "BITGET_MACD_ZEC",
            "ZEC MACD 範本",
            "v0.2",
            classify_confirmation_receipt(macd),
            macd["status"],
            QUALIFICATION_SOURCES["macd_zec_v0_2"],
            evaluated_on=macd["date"],
            run_id=macd["workflow"]["run_id"],
            metrics=_confirmation_metrics(macd),
        )
    )
    records += [_paper_record(entry) for entry in admitted]
    return {
        "schema": QUALIFICATION_SCHEMA,
        "authority": False,
        "sources": list(QUALIFICATION_SOURCES.values()),
        "summary": summarize_qualification(records),
        "paperRegistry": {
            "status": registry["status"],
            "admittedCount": len(admitted),
            "modelQuality": registry["model_quality"],
            "source": QUALIFICATION_SOURCES["paper_registry"],
        },
        "directions": [
            {
                "id": direction_id,
                "name": name,
                "priority": priority,
                "libraryFamilies": [family for family in mapped if family in families],
            }
            for direction_id, name, priority, mapped in RESEARCH_DIRECTIONS
        ],
        "records": records,
        "marketStates": _market_states(selection),
    }



RESOURCE_CONFIG = "config/strategy_research_resources_v0_1.json"
ACCEPTED_LICENSES = ("MIT", "Apache-2.0")


def classify_resource(resource: dict[str, Any]) -> tuple[str, str]:
    """Hold a candidate until its version, license, cost and permissions are settled.

    Listing a resource installs nothing and never admits a strategy.
    """
    if resource.get("intended_use") == "REFERENCE":
        return "REFERENCE", "只參考方法，沒有安裝或連線"
    open_items = []
    commit = resource.get("observed_commit")
    if not isinstance(commit, str) or not re.fullmatch(r"[0-9a-f]{40}", commit):
        open_items.append("版本未固定")
    if resource.get("license") not in ACCEPTED_LICENSES:
        open_items.append("授權未確認")
    if resource.get("cost") != "ZERO_CONFIRMED":
        open_items.append("尚未確認零額外費用")
    permissions = resource.get("added_permissions")
    if not isinstance(permissions, list):
        open_items.append("所需權限未查核")
    elif permissions:
        open_items.append(f"需要額外權限：{'、'.join(permissions)}")
    if resource.get("intended_use") != "CANDIDATE":
        open_items.append("用途無法辨識")
    if open_items:
        return "ON_HOLD", "；".join(open_items)
    return "READY_FOR_SYNTHETIC_TEST", "可進行隔離的合成測試，仍無 Paper 權限"


def build_research_resources(source: dict[str, Any] | None = None) -> dict[str, Any]:
    source = source or _load(ROOT / RESOURCE_CONFIG)
    if source.get("authority") is not False:
        raise RuntimeError("research resources must not carry authority")
    items = []
    for resource in source["resources"]:
        state, reason = classify_resource(resource)
        items.append(
            {
                "id": resource["id"],
                "name": resource["name"],
                "url": resource["url"],
                "use": resource["use"],
                "license": resource["license"],
                "observedCommit": resource["observed_commit"],
                "state": state,
                "reason": reason,
            }
        )
    return {
        "schema": "qookey-strategy-research-resources-projection-v0.1",
        "authority": False,
        "source": RESOURCE_CONFIG,
        "observedOn": source["observed_on"],
        "hubUrl": source["hub_url"],
        "items": items,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Build the safe dashboard strategy projection")
    parser.add_argument("--output", default="web/data/strategy.json")
    parser.add_argument("--generated-at-utc")
    parser.add_argument("--checked-in-fixture", action="store_true")
    args = parser.parse_args()
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(
            build_projection(
                generated_at_utc=args.generated_at_utc,
                checked_in_fixture=args.checked_in_fixture,
            ),
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
