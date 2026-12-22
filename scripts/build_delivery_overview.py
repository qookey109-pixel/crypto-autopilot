"""Build the homepage from repository evidence without granting runtime authority."""
from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
import html
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
CURRENT_OPERATIONS = "research/status/current-operations-v0-3.json"

SHADOW_REPLAY_RECEIPT = "research/receipts/2026-10-28-shadow-existing-causal-replay-audit-v0-1.json"
# Exact receipt prevents changed numbers, authority or provenance from becoming a UI claim.
_EXPECTED_SHADOW_REPLAY_RECEIPT = json.loads('''
{
  "schema": "qookey-shadow-existing-causal-replay-audit-receipt-v0.1",
  "observed_date": "2026-10-28",
  "status": "PARTIAL_RESEARCH_ONLY",
  "scope": "SINGLE_PREEXISTING_GITHUB_ARCHIVE_NO_PROVIDER_OR_CLOUD_WRITE",
  "evidence_basis": {
    "reviewed_parent_main_sha": "e543c3b30237298bef46f54358722063ca780b8f",
    "audit_pr": 825,
    "audit_pr_head": "759f6a07671590ffc007ae7cac36093c0f435f6d",
    "audit_run_id": 40618806942,
    "audit_job_id": 122587526045,
    "audit_job_conclusion": "success",
    "whole_pr_ci_passed": false,
    "whole_pr_ci_failure": "R2_WRITER_INVENTORY_RECORDED_100_ACTUAL_101_TEMPORARY_WORKFLOW"
  },
  "source": {
    "run_id": 40162915838,
    "run_attempt": 1,
    "artifact_id": 12586364157,
    "head_sha": "944895170f80af21e8f9b544ec42b279c45c0d6e",
    "original_zip_sha256": "191fa626fbddd7f4a2a639618157605ab382a343936584fa2755ec2f6c08f03d",
    "capture_utc": "2026-10-25T04:43:38.396000Z",
    "github_metadata_and_zip_verified_by_hosted_audit": true
  },
  "result": {
    "markets": 5,
    "closed_60m_bars_per_market": 240,
    "capture_cutoff_replays": 5,
    "sampled_prefix_future_mutation_checks": 20,
    "source_lag_minutes": 43,
    "feature_fields_missing": [
      "market_event_radar.oi_change_pct",
      "market_event_radar.liquidation_imbalance"
    ],
    "new_context_observations_added": 0,
    "earlier_historical_source_vintage_verified": false,
    "historical_entry_cutoff_proven": false,
    "timeframes_15m_4h_verified": false,
    "costs_known": false,
    "predictive_edge_proven": false,
    "formal_paper_executed": false
  },
  "authority": {
    "research_only": true,
    "provider_accessed": false,
    "r2_accessed": false,
    "d1_accessed": false,
    "holdout_accessed": false,
    "model_promotion": false,
    "paper_submission": false,
    "live_trading": false
  }
}
''')

SHADOW_GRID_RECEIPT = "research/receipts/2026-10-09-shadow-nine-run-cron-grid-v0-1.json"
SHADOW_GRID_CRON = "17 */4 * * *"
SHADOW_NINE_METADATA = (
    (37510931727, "2026-10-06T18:23:26Z", "cad0aea7273acc1cb1eaa138955b6381e30bd5a6"),
    (37548642486, "2026-10-06T23:49:19Z", "cad0aea7273acc1cb1eaa138955b6381e30bd5a6"),
    (37579330430, "2026-10-07T06:02:07Z", "cad0aea7273acc1cb1eaa138955b6381e30bd5a6"),
    (37644930944, "2026-10-07T15:33:59Z", "cad0aea7273acc1cb1eaa138955b6381e30bd5a6"),
    (37688505983, "2026-10-07T21:18:56Z", "cad0aea7273acc1cb1eaa138955b6381e30bd5a6"),
    (37735861279, "2026-10-08T06:06:55Z", "cad0aea7273acc1cb1eaa138955b6381e30bd5a6"),
    (37802372751, "2026-10-08T15:38:05Z", "cad0aea7273acc1cb1eaa138955b6381e30bd5a6"),
    (37846141319, "2026-10-08T21:21:03Z", "cad0aea7273acc1cb1eaa138955b6381e30bd5a6"),
    (37892197952, "2026-10-09T06:10:49Z", "3466235f4a706ae5ea953158ab75f0f346ff0699"),
)


def shadow_cron_grid_diagnostic(receipt: dict, config: dict, run_ids: list[int]) -> dict:
    """Pure reference-grid check; a created_at is not an intended cron-slot ID."""
    expected = [
        {
            "run_id": rid, "created_at_utc": ts, "event": "schedule",
            "run_attempt": 1, "conclusion": "success", "head_sha": sha,
        }
        for rid, ts, sha in SHADOW_NINE_METADATA
    ]
    expected_false = (
        "created_at_is_nominal_schedule_slot_identity",
        "per_run_original_cron_slot_id_authenticated",
        "schedule_delivery_latency_proven",
        "exact_skipped_slot_identified",
        "github_dispatch_delay_root_cause_proven",
        "collector_failure_root_cause_proven",
        "all_nominal_slots_covered_proven",
        "consecutive_research_context_warmup_proven",
        "signal_outcome_predictive_edge_proven",
        "production_eligibility_proven",
        "execution_authority_granted",
        "r2_or_d1_access_authorized",
        "holdout_access_authorized",
        "training_authorized",
        "paper_submission_authorized",
        "live_trading_authorized",
    )
    if (
        not isinstance(receipt, dict)
        or receipt.get("schema") != "qookey-shadow-nine-run-cron-grid-reconciliation-v0.1"
        or receipt.get("status") != "REFERENCE_CRON_GRID_ONLY_ASSIGNMENT_AND_CAUSE_UNKNOWN"
        or receipt.get("basis_main_sha") != "36de16ee68a0be323e4d2b61716cdf2c1458ed32"
        or receipt.get("evidence_date_utc") != "2026-10-09"
        or receipt.get("data_scope") != "EXISTING_ACTIONS_RUN_CREATED_AT_ONLY_NOT_NEXT_RUN_SCHEDULED_SLOT_PROOF"
        or receipt.get("cron") != {
            "workflow": ".github/workflows/prospective-shadow-collection-v0-1.yml",
            "execution_config": "config/prospective_shadow_collection_execution_v0_1.json",
            "expression_utc": SHADOW_GRID_CRON,
            "max_theoretical_slots_in_observed_window": 1000,
        }
        or receipt.get("original_artifact_integrity_audit") != {
            "audit_workflow_run_id": 37895797841,
            "temporary_pull_request": 790,
            "state": "CLOSED_UNMERGED",
            "verified_nine_zip_archives": True,
            "continuous_schedule_proven": False,
        }
        or not isinstance(config, dict)
        or config.get("execution", {}).get("cron_utc") != SHADOW_GRID_CRON
        or run_ids != [row[0] for row in SHADOW_NINE_METADATA]
        or receipt.get("run_metadata") != expected
        or not isinstance(receipt.get("truth_boundaries"), dict)
        or set(receipt["truth_boundaries"]) != set(expected_false)
        or any(receipt["truth_boundaries"][key] is not False for key in expected_false)
    ):
        raise ValueError("Shadow schedule metadata / authority mismatch")

    created = [
        datetime.fromisoformat(ts.replace("Z", "+00:00"))
        for _, ts, _ in SHADOW_NINE_METADATA
    ]
    if not all(t.tzinfo == timezone.utc for t in created):
        raise ValueError("Shadow schedule times must use UTC")
    gaps = [
        int((b - a).total_seconds() // 60)
        for a, b in zip(created, created[1:])
    ]
    if any(delta <= 0 for delta in gaps):
        raise ValueError("Non-increasing run creation time")

    # Reference time points strictly inside the interval. Never treat a grid
    # point as an assigned, missed, delayed or failed real schedule event.
    grid = created[0].replace(hour=0, minute=17, second=0, microsecond=0)
    grid_count = 0
    while grid < created[-1]:
        if grid > created[0]:
            grid_count += 1
        if grid_count > 1000:
            raise ValueError("Unbounded cron grid")
        grid += timedelta(hours=4)
    offsets = []
    for at in created:
        midnight_grid = at.replace(hour=0, minute=17, second=0, microsecond=0)
        reference = midnight_grid + timedelta(
            hours=4 * int((at - midnight_grid) // timedelta(hours=4))
        )
        offsets.append(int((at - reference).total_seconds() // 60))
    return {
        "status": "UNDETERMINED_RUN_TO_CRON_SLOT",
        "actual_successful_run_created_count": len(created),
        "nominal_reference_slots_between_first_last_created": grid_count,
        "run_created_gap_minutes": gaps,
        "created_gaps_over_six_hours": sum(value > 360 for value in gaps),
        "offset_from_latest_prior_reference_slot_min_minutes": min(offsets),
        "offset_from_latest_prior_reference_slot_max_minutes": max(offsets),
        "grid_offset_is_actual_dispatch_delay": False,
        "nominal_slot_assignment_proven": False,
        "skipped_slot_or_root_cause_proven": False,
        "continuous_collection_proven": False,
        "production_eligibility_proven": False,
        "execution_authority": False,
    }




def read_json(path: str, root: Path = ROOT) -> dict:
    return json.loads((root / path).read_text(encoding="utf-8"))


def _validate_pionex_completion(pionex: dict) -> None:
    expected = {
        "workflow": ".github/workflows/pionex-validation-materialization-v0-2.yml",
        "dispatch_mode": "MANUAL_ONLY",
        "repository_materialization_status": "COMPLETE_PASS",
        "completion_evidence": "research/receipts/2026-09-16-pionex-validation-materialization-v0-2-completion.json",
        "materialization_run_id": 35054729471,
        "materialization_run_attempt": 1,
        "materialization_run_head_sha": "5eaf57133d013fad030681182b379a02d915766e",
        "materialization_run_outcome": "PASS",
        "report_stage": "PIONEX_VALIDATION_DATASET_MATERIALIZED_V0_2",
        "artifact_id": 10430054351,
        "artifact_digest": "sha256:5f8c3406ee5dc9a491cd800241c1cc7e2dd66bc98fa292da1c8bb05535dede55",
        "selected_market_count": 197,
        "partition_count": 682,
        "provider_requests": 1534,
        "manifest_key": "market-data/pionex/validation-dataset-v0.2/runs/run=github-35054729471-1/manifest.json",
        "manifest_sha256": "192eddd1c69dd435d2ea12a0bf68e05e1cbc1a0fd512f4321f631755c61ca225",
        "r2_latest_pointer_written_last": True,
        "complete_197_market_multiyear_history_claimed": False,
        "core100_pionex_training_performed": False,
    }
    for key, value in expected.items():
        if pionex.get(key) != value:
            raise ValueError(f"Pionex V0.2 completion evidence changed: {key}")


def _validate_current(current: dict) -> tuple[dict, dict, dict]:
    if current.get("schema") != "qookey-current-operations-v0.3":
        raise ValueError("Unexpected current-operations schema")
    if current.get("repository_authority") != "RESOLVE_MAIN_LIVE_AT_READ_TIME":
        raise ValueError("Repository authority semantics changed")
    if current.get("mode") != "PAPER_AND_LIVE_PAPER_ONLY":
        raise ValueError("Homepage projection must remain PAPER_AND_LIVE_PAPER_ONLY")

    basis = current.get("evidence_basis") or {}
    if basis.get("semantics") != "REPOSITORY_MAIN_REVIEWED_BEFORE_THIS_STATUS_VERSION":
        raise ValueError("Evidence-basis semantics changed")
    if basis.get("is_latest_main_claim") is not False:
        raise ValueError("Homepage cannot project a self-referential latest-main claim")

    core = current.get("core100") or {}
    quality = core.get("model_quality_gate") or {}
    replay = core.get("threshold_replay") or {}
    if core.get("history_status") != "COMPLETE":
        raise ValueError("Core100 history is not complete")
    if (core.get("history_complete_shards"), core.get("history_total_shards")) != (10, 10):
        raise ValueError("Core100 shard state changed")
    if core.get("training_workflow_conclusion") != "success" or core.get("training_report_status") != "PASS":
        raise ValueError("Core100 training state changed")
    if quality.get("status") != "REJECT" or quality.get("automatic_promotion") is not False:
        raise ValueError("Core100 model-quality boundary changed")
    if replay.get("workflow_conclusion") != "success":
        raise ValueError("Threshold replay is not complete")
    if replay.get("supported_thresholds") != [] or replay.get("threshold_change_supported") is not False:
        raise ValueError("Threshold replay unexpectedly supports a change")
    if replay.get("configured_threshold_changed") is not False:
        raise ValueError("Configured threshold changed")

    pionex = current.get("pionex_validation") or {}
    _validate_pionex_completion(pionex)
    authority = pionex.get("authority") or {}
    if authority.get("public_pionex_kline_reads") is not True:
        raise ValueError("Pionex public validation read authority changed")
    if authority.get("r2_validation_dataset_writes") is not True:
        raise ValueError("Pionex validation R2 authority changed")
    for key in (
        "private_api",
        "account_data",
        "replacement_holdout_access",
        "training",
        "source_switch",
        "automatic_model_promotion",
        "formal_trade_plan",
        "real_money_orders",
        "live_trading",
    ):
        if authority.get(key) is not False:
            raise ValueError(f"Unsafe Pionex homepage projection boundary: {key}")

    gates = current.get("gates") or {}
    if gates.get("strategy_validation") != "CLOSED":
        raise ValueError("Strategy-validation boundary changed")
    if gates.get("holdout") != "FROZEN_UNOPENED":
        raise ValueError("Holdout boundary changed")
    if gates.get("automatic_model_promotion") != "CLOSED":
        raise ValueError("Promotion boundary changed")
    if gates.get("formal_trade_plan") != "CLOSED":
        raise ValueError("Trade-plan boundary changed")
    if gates.get("real_money_orders") != "CLOSED":
        raise ValueError("Real-money boundary changed")
    if gates.get("source_switch_authorized") is not False or gates.get("live_trading") != "CLOSED":
        raise ValueError("Real trading/source-switch boundary changed")
    if gates.get("live_paper_simulation") != "AUTHORIZED_PUBLIC_MARKET_PAPER_ONLY":
        raise ValueError("Live-paper simulation boundary changed")

    live_paper = current.get("live_paper") or {}
    expected_live_paper = {
        "status": "AUTHORIZED_PUBLIC_MARKET_PAPER_ONLY",
        "contract": "config/live_paper_simulation_v0_1.json",
        "run_store_contract": "config/paper_run_store_v0_1.json",
        "public_live_market_data": True,
        "live_paper_simulation": True,
        "paper_state_persistence": True,
        "private_exchange_api": False,
        "replacement_holdout_access": False,
        "real_money_orders": False,
        "live_real_trading": False,
    }
    for key, value in expected_live_paper.items():
        if live_paper.get(key) != value:
            raise ValueError(f"Live-paper current projection changed: {key}")
    return core, replay, pionex


def _validate_historical_sample(root: Path) -> tuple[dict, dict]:
    """Keep the dated readiness file as historical BTC sample evidence only."""
    index = read_json("research/status/simulation-readiness-v0-1.json", root)
    if index.get("authority") is not False:
        raise ValueError("Historical readiness projection cannot be authority")
    if index.get("full_simulation_ready") is not False or index.get("full_universe_ready") is not False:
        raise ValueError("Historical readiness unexpectedly claims full readiness")
    if not index.get("safety_boundary") or any(index["safety_boundary"].values()):
        raise ValueError("Historical readiness safety boundary changed")

    btc = read_json(index["btc_fixed_sample"]["formal_receipt"], root)
    if btc.get("status") != "PASS" or btc.get("scope") != "BTC_FIXED_27_DAY_ENGINE_VALIDATION_ONLY":
        raise ValueError("BTC fixed-sample evidence changed")
    if btc.get("full_universe_ready") is not False or btc.get("full_simulation_ready") is not False:
        raise ValueError("BTC fixed sample cannot promote full readiness")
    return index, btc


def overview(root: Path = ROOT) -> tuple[str, str, dict, dict]:
    current = read_json(CURRENT_OPERATIONS, root)
    core, replay, pionex = _validate_current(current)
    historical, btc = _validate_historical_sample(root)

    training_run = int(core["training_run_id"])
    replay_run = int(replay["run_id"])
    pionex_run = int(pionex["materialization_run_id"])
    sample_run = int(btc["workflow_run_id"])
    current_date = html.escape(str(current["updated_date"]))

    summary = f'''      <section class="panel readiness-summary" aria-labelledby="readiness-heading">
        <h3 id="readiness-heading">{current_date} 目前作業狀態</h3>
        <p><strong>Core100 資料與訓練已完成；Model Quality REJECT</strong>。真錢策略驗證、holdout、promotion 與 real trading 仍關閉；public-market Live Paper simulation 已獨立授權。</p>
        <div class="delivery-metrics" aria-label="目前已核實進度">
          <article><p>BTC 27 天固定樣本</p><strong>已完成 · {btc['executed_trade_count']} 筆成交</strong><p>歷史 engine validation only；不代表全市場策略有效。</p></article>
          <article><p>Binance Core 100</p><strong>10/10 · COMPLETE</strong><p>不得因 model-quality REJECT 自動重啟歷史取得。</p></article>
          <article><p>Core100 Training</p><strong>COMPLETED · PASS</strong><p>Run {training_run}；pipeline PASS 與 model-quality acceptance 分離。</p></article>
          <article><p>Pionex Validation</p><strong>COMPLETE · PASS</strong><p>V0.2 run {pionex_run}；{pionex['selected_market_count']} markets / {pionex['partition_count']} partitions。</p></article>
        </div>
        <p>模型品質閘門：<strong>REJECT</strong>。Threshold replay run {replay_run} 已完成；0.50–0.55 沒有 supported threshold change，configured threshold 保持不變。</p>
        <p>Pionex V0.2 materialization 已完成，但這不代表完整 197-market multiyear history，也沒有執行 Core100 Pionex training；Strategy Validation、holdout、promotion、source switch 與 real trading 仍關閉。Live Paper 僅使用公開市場資料與模擬帳戶。</p>
        <p>Current Operations 更新日期：{current_date}。下列自動排程監控顯示 latest schedule run / SHA / evidence time；workflow success 只代表執行層，business result 必須有正式 artifact / receipt 才能判定。</p>
        <p id="cloud-run-updated" role="status">雲端執行狀態尚未載入。</p>
        <ul id="cloud-run-list" class="cloud-run-list" aria-live="polite"></ul>
        <details><summary>查看資料證據與後續步驟</summary>
          <p><a href="https://github.com/qookey109-pixel/crypto-autopilot/actions/runs/{sample_run}" target="_blank" rel="noopener noreferrer">BTC 固定樣本 ↗</a> · <a href="https://github.com/qookey109-pixel/crypto-autopilot/actions/runs/{training_run}" target="_blank" rel="noopener noreferrer">Core100 Training ↗</a> · <a href="https://github.com/qookey109-pixel/crypto-autopilot/actions/runs/{replay_run}" target="_blank" rel="noopener noreferrer">Threshold Replay ↗</a> · <a href="https://github.com/qookey109-pixel/crypto-autopilot/actions/runs/{pionex_run}" target="_blank" rel="noopener noreferrer">Pionex V0.2 Materialization ↗</a></p>
          <p>較舊的進度敘述保留於 Repository 歷史證據，不再作為 present-tense homepage state。V0.12 bounded metadata window 已結束。</p>
        </details>
      </section>'''

    labels = {
        "coin-plans-v0-1.yml": (
            "各幣種交易方案",
            "每小時 :07（可能延遲）",
            "讀取 Pionex 公開 K 線，更新到期的幣種與週期；只供網站顯示，不進模擬帳戶",
        ),
        "github-paper-continuous-v0-1.yml": (
            "GitHub Paper 模擬帳戶",
            "每 2 小時 :37（可能延遲）",
            "公開行情、虛擬現金帳本、每輪決策依據與獨立讀回；無合格策略不成交，延遲不補跑",
        ),
        "github-paper-market-pilot-v0-1.yml": (
            "GitHub Paper 行情驗收",
            "2026/12/13 10:32、11:32",
            "兩輪公開行情、現金帳本與獨立讀回；無成交，過期不補跑",
        ),
        "binance-usdm-detailed-training-v0-1.yml": (
            "Core100 研究訓練",
            "每週日 12:37",
            "先比對 experiment fingerprint；相同即 NO_CHANGE，不重訓、不寫 R2；promotion 仍未授權",
        ),
        "research-signal-layer-v0-2.yml": ("研究訊號", "每日 10:17", "結構化研究訊號收集"),
        "research-signal-quality-v0-1.yml": ("訊號品質", "每日 10:47", "檢查來源與資料鏈"),
        "research-automation-health-v0-2.yml": (
            "排程健康",
            "每日偶數小時 :57",
            "依 Repository exact schedule inventory 監控；manual run 不算 automation health",
        ),
        "pionex-alternative-assets-observability-v0-2.yml": (
            "Pionex 商品觀測",
            "9/20、9/27 11:53（9/13 已過）",
            "只觀測商品 metadata；與 Pionex Validation Dataset materialization 分離",
        ),
        "provider-equivalence-v0-12-successor-metadata-capture.yml": (
            "V0.12 metadata",
            "視窗已於 9/12 12:00 結束",
            "HISTORICAL；保留 schedule registration lineage，不是目前 active execution path",
        ),
        "resource-hub-supply-chain-v0-2.yml": (
            "外部資源追蹤",
            "每日 09:13",
            "只讀 Resource Hub 公開 catalog；來源 commit 不變時 NO_CHANGE，不自動安裝、執行或開 PR",
        ),
        "dashboard-github-pages.yml": (
            "網站投影補查",
            "每日 12:43 + 核准上游完成事件",
            "authority=false；業務內容 hash 相同時跳過重複部署",
        ),
        "prospective-shadow-collection-v0-1.yml": (
            "前瞻 Shadow 研究收集",
            "每 4 小時 :17",
            "公開 Pionex + CoinPaprika；90 天 GitHub Artifact，無 R2/D1、無下單",
        ),
    }
    declared = read_json("config/project_convergence_v0_1.json", root)["scheduled_workflows"]
    inventory = {item["workflow"]: item["cron_utc"] for group in declared.values() for item in group}
    if set(inventory) != set(labels):
        raise ValueError("Schedule inventory changed; review display labels")

    rows: list[str] = []
    for name, (label, timing, detail) in labels.items():
        actual = re.findall(
            r'^\s+- cron: "([^"]+)"',
            (root / ".github/workflows" / name).read_text(encoding="utf-8"),
            re.M,
        )
        if actual != inventory[name]:
            raise ValueError(f"Schedule index disagrees with workflow: {name}")
        rows.append(f'<tr><th scope="row">{label}</th><td>{timing}</td><td>{detail}</td></tr>')

    schedule = '''      <section class="panel" aria-label="目前雲端排程">
        <h3>後續排程（臺灣時間）</h3>
        <p>由 GitHub Actions 雲端執行；時間為預定觸發時間，可能延遲。排程存在不代表目前 lifecycle stage 尚未完成。</p>
        <div class="table-wrap"><table><thead><tr><th>作業</th><th>預定時間</th><th>條件與狀態</th></tr></thead><tbody>''' + "\n".join(rows) + '''</tbody></table></div>
        <p>Pionex Validation Dataset V0.2 是 manual-only workflow，materialization 已 COMPLETE / PASS；沒有新增自動排程，也沒有 holdout/training/source-switch/promotion/trading authority。</p>
        <p><a href="https://github.com/qookey109-pixel/crypto-autopilot/blob/main/CURRENT_STATUS.md" target="_blank" rel="noopener noreferrer">Current Operations ↗</a></p>
      </section>'''

    progress = {
        "schema": "qookey-dashboard-history-progress-v0.2",
        "authority": False,
        "snapshotType": "CURRENT_OPERATIONS_PROJECTION",
        "source": CURRENT_OPERATIONS,
        "status": "COMPLETE",
        "provider": "binance_usdm",
        "mode": "current_operations",
        "shardCount": 10,
        "shardsComplete": 10,
        "historyReacquisitionRequired": False,
        "trainingRunId": training_run,
        "modelQualityStatus": "REJECT",
        "safetyBoundary": {
            "holdoutAccessed": False,
            "sourceSwitchAuthorized": False,
            "automaticModelPromotionAuthorized": False,
            "tradePlanAuthorized": False,
            "realMoneyOrderAuthorized": False,
            "liveTradingAuthorized": False,
        },
    }

    web_current = {
        "schema": "qookey-current-operations-web-v0.3",
        "authority": False,
        "mode": "PAPER_AND_LIVE_PAPER_ONLY",
        "repositoryAuthority": current["repository_authority"],
        "evidenceBasisParentMainSha": current["evidence_basis"]["parent_main_sha"],
        "evidenceBasisIsLatestMainClaim": False,
        "updatedDate": current["updated_date"],
        "historyStatus": core["history_status"],
        "historyCompleteShards": core["history_complete_shards"],
        "historyTotalShards": core["history_total_shards"],
        "trainingStatus": "COMPLETED_PASS",
        "trainingRunId": training_run,
        "modelQualityStatus": core["model_quality_gate"]["status"],
        "thresholdReplayRunId": replay_run,
        "thresholdChangeSupported": replay["threshold_change_supported"],
        "pionexValidationStatus": pionex["repository_materialization_status"],
        "pionexMaterializationRunId": pionex_run,
        "pionexSelectedMarketCount": pionex["selected_market_count"],
        "pionexPartitionCount": pionex["partition_count"],
        "holdoutState": current["gates"]["holdout"],
        "sourceSwitchAuthorized": current["gates"]["source_switch_authorized"],
        "livePaperSimulationAuthorized": True,
        "publicLiveMarketDataAuthorized": True,
        "liveTradingAuthorized": False,
        "liveRealTradingAuthorized": False,
    }
    return summary, schedule, progress, web_current



# Versioned metadata *observation*, not an original ZIP content audit.
SHADOW_OBSERVED_METADATA = (
    "research/status/vnext-shadow-observed-metadata-2026-10-25-1311-v0-1.json"
)


def facts_panel(current: dict) -> str:
    """State the verified data and model facts in plain words, for the top of the system page."""
    core, _, pionex = _validate_current(current)
    facts = (
        ("歷史行情", f"{core['symbol_count']} 個幣種（Binance）已補齊"),
        ("預測模型", "已訓練，但品質不合格，沒有使用"),
        ("Pionex 驗證資料", f"{pionex['selected_market_count']} 個市場的樣本已完成"),
        ("真實交易", "停用，只做模擬"),
    )
    rows = "".join(
        f"<div><dt>{label}</dt><dd>{html.escape(value)}</dd></div>" for label, value in facts
    )
    return f'''      <section class="panel block" aria-labelledby="system-facts-heading">
        <div class="block-bar"><h2 id="system-facts-heading">資料與模型</h2><i class="block-marks" aria-hidden="true"></i></div>
        <div class="block-body">
          <dl class="plan-facts">{rows}</dl>
          <p class="panel-intro">{html.escape(str(current["updated_date"]))} 核實。</p>
        </div>
      </section>'''


def observed_shadow_metadata_panel(
    snapshot: object, *, verified_count: int | None = None
) -> str:
    """Render dated GitHub metadata only after exact reviewed bindings are intact.

    The metadata layer cannot authenticate original ZIP bytes, raw candles or
    feature coverage; it NEVER increases the verified research count.
    """
    unknown = (
        '<section class="vnext-observed-shadow" aria-label="Shadow 最新觀測來源">'
        '<h4>最近一次自然 Shadow 觀測：UNKNOWN</h4>'
        '<p>GitHub run / artifact 中繼資料缺失或未通過來源格式核對；'
        '原始 ZIP 內容未驗證，已驗證數量仍須由獨立原始 ZIP 稽核裁定。</p></section>'
    )
    if not isinstance(snapshot, dict):
        return unknown
    run = snapshot.get("run")
    artifact = snapshot.get("artifact")
    assurance = snapshot.get("assurance")
    if not isinstance(run, dict) or not isinstance(artifact, dict) or not isinstance(assurance, dict):
        return unknown
    # Dated public GitHub metadata bindings; intentionally separate from original ZIP
    # authentication. An older artifact remains a distinct historical observation.
    identities = {
        40162915838: {
            "run_time": "2026-10-25T04:43:22Z",
            "head_sha": "944895170f80af21e8f9b544ec42b279c45c0d6e",
            "artifact_id": 12586364157,
            "artifact_name": "prospective-shadow-v0-1-40162915838-1",
            "artifact_time": "2026-10-25T04:43:42Z",
            "digest": "sha256:191fa626fbddd7f4a2a639618157605ab382a343936584fa2755ec2f6c08f03d",
            "size_bytes": 31975,
        },
        40196502726: {
            "run_time": "2026-10-25T13:11:49Z",
            "head_sha": "805c43d687a37366f53c50c453679bb179222512",
            "artifact_id": 12599619291,
            "artifact_name": "prospective-shadow-v0-1-40196502726-1",
            "artifact_time": "2026-10-25T13:12:06Z",
            "digest": "sha256:8c4439e41d0816b9bb6de131e29652d2b499994e5f5c5294c5b9a9d6b61d4fda",
            "size_bytes": 31514,
        },
    }
    binding = identities.get(run.get("id")) if type(run.get("id")) is int else None
    if binding is None:
        return unknown
    required_false = (
        "original_zip_content_authenticated",
        "source_candle_timestamp_authenticated",
        "feature_coverage_authenticated",
        "production_eligibility_proven",
        "additional_verified_shadow_batch",
        "paper_cycle_executed",
    )
    if (
        set(snapshot) != {"schema", "metadata_checked_date_utc", "source", "run", "artifact", "assurance"}
        or snapshot["schema"] != "qookey-vnext-shadow-observed-metadata-v0.1"
        or snapshot["metadata_checked_date_utc"] != "2026-10-25"
        or snapshot["source"] != "GITHUB_ACTIONS_EXISTING_NATURAL_RUN_METADATA_ONLY"
        or set(run) != {"id", "attempt", "event", "created_at_utc", "head_sha", "conclusion"}
        or type(run["id"]) is not int or run["id"] not in identities
        or type(run["attempt"]) is not int or run["attempt"] != 1
        or run["event"] != "schedule" or run["conclusion"] != "success"
        or run["head_sha"] != binding["head_sha"]
        or set(artifact) != {"id", "name", "created_at_utc", "digest", "size_bytes", "expired"}
        or type(artifact["id"]) is not int or artifact["id"] != binding["artifact_id"]
        or artifact["name"] != binding["artifact_name"]
        or artifact["digest"] != binding["digest"]
        or type(artifact["size_bytes"]) is not int or artifact["size_bytes"] != binding["size_bytes"]
        or artifact["expired"] is not False
        or set(assurance) != set(required_false)
        or any(assurance[name] is not False for name in required_false)
    ):
        return unknown

    def strict_utc(value: object) -> datetime | None:
        if not isinstance(value, str) or not re.fullmatch(
            r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", value
        ):
            return None
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None
        return parsed if parsed.strftime("%Y-%m-%dT%H:%M:%SZ") == value else None

    run_utc = strict_utc(run["created_at_utc"])
    artifact_utc = strict_utc(artifact["created_at_utc"])
    if (
        run_utc is None or artifact_utc is None or artifact_utc < run_utc
        or run["created_at_utc"] != binding["run_time"]
        or artifact["created_at_utc"] != binding["artifact_time"]
    ):
        return unknown
    # Escaped even for reviewed, exact-bound values: no HTML from JSON.
    run_time = html.escape(run["created_at_utc"])
    archive_time = html.escape(artifact["created_at_utc"])
    run_id = run["id"]
    artifact_id = artifact["id"]
    verified_label = (
        '16/21' if type(verified_count) is int and verified_count == 16
        else 'UNKNOWN（須獨立原始 ZIP 稽核）'
    )
    return (
        '<section class="vnext-observed-shadow" aria-label="Shadow 最新觀測來源">'
        '<h4>自然 Shadow Run · 僅中繼資料（2026-10-25 查核）</h4>'
        '<p>原始 ZIP 內容：尚未驗證；來源 K 線可用時間：UNKNOWN。'
        f'已驗證批次 {verified_label}，連續性 REVIEW_REQUIRED。'
        'GitHub 自然工作成功與 artifact metadata 存在，不代表這個 Run 的 ZIP 已認證；'
        '另一份較早獨立 ZIP 稽核另列，不可併算連續暖機。</p>'
        '<dl class="vnext-evidence-times">'
        f'<div><dt>GitHub Run 建立 UTC</dt><dd>{run_time}</dd></div>'
        f'<div><dt>Artifact 建立 UTC</dt><dd>{archive_time}</dd></div>'
        '<div><dt>資料來源 K 線／網站發布</dt><dd>UNKNOWN／獨立 Pages 部署</dd></div>'
        '</dl>'
        f'<p><a href="https://github.com/qookey109-pixel/crypto-autopilot/actions/runs/{run_id}" '
        f'target="_blank" rel="noopener noreferrer">GitHub Run #{run_id} ↗</a>'
        f' · Artifact #{artifact_id}（僅 GitHub 中繼資料）</p>'
        '</section>'
    )


# Keep the historical sixteen frozen; separately audit one later, non-adjacent ZIP.
SHADOW_SINGLETON_RECEIPT = (
    "research/receipts/2026-10-25-shadow-natural-zip-singleton-authentication-v0-1.json"
)


def _singleton_receipt_is_authenticated(receipt: object) -> bool:
    """Exact reviewed source/run/archive/audit binding; no external calls."""
    required = {
        "schema": "qookey-shadow-archived-singleton-authentication-v0.1",
        "review_date_utc": "2026-10-25",
        "validation_mode": "PR_ONLY_GITHUB_HOSTED_READ_ONLY_ORIGINAL_ZIP",
        "source_run_id": 40162915838,
        "source_run_attempt": 1,
        "source_run_number": 69,
        "source_run_head_sha": "944895170f80af21e8f9b544ec42b279c45c0d6e",
        "artifact_id": 12586364157,
        "original_zip_sha256": "191fa626fbddd7f4a2a639618157605ab382a343936584fa2755ec2f6c08f03d",
        "capture_time_utc": "2026-10-25T04:43:38.396000Z",
        "audit_run_id": 40183609493,
        "audit_job_id": 121139641155,
        "audit_pr_number": 813,
        "audit_pr_state": "CLOSED_UNMERGED",
        "audit_head_sha": "53f230d2d92e7ac50d884d5e09a1802b6a8c024b",
        "audit_job_conclusion": "success",
        "verified_governed_market_count": 5,
        "verified_closed_60m_candles_per_market": 240,
        "single_original_zip_content_verified": True,
        "prior_independent_original_zip_count": 16,
        "prior_frozen_receipt_path": "research/receipts/2026-10-11-shadow-sixteen-incremental-audit-v0-1.json",
        "continuous_sequence_of_17_proven": False,
        "adjacent_pair_overlap_verified": False,
        "multi_timeframe_feature_coverage_verified": False,
        "full_schedule_coverage_proven": False,
        "production_eligibility_proven": False,
        "live_paper_cycle_executed": False,
        "provider_requests_by_audit": 0,
        "r2_access_by_audit": False,
        "d1_access_by_audit": False,
        "source_switch_authorized": False,
        "model_promotion_authorized": False,
        "live_trading_authorized": False,
    }
    if (
        not isinstance(receipt, dict)
        or set(receipt) != set(required)
        or any(type(receipt[k]) is not type(expected) or receipt[k] != expected
               for k, expected in required.items())
    ):
        return False
    return True


def authenticated_shadow_singleton_panel(
    receipt: object, *, prior_sixteen_verified: bool = False
) -> str:
    """Require exact versioned read-only ZIP receipt, without assuming continuity."""
    unknown = (
        '<section class="vnext-observed-shadow vnext-authenticated-shadow" aria-label="原始 ZIP 稽核結果">'
        '<h4>2026-10-25 原始 ZIP 稽核：UNKNOWN</h4>'
        '<p>缺少可信的獨立稽核證據；不可新增合格批次或交易資格。</p>'
        '</section>'
    )
    if not _singleton_receipt_is_authenticated(receipt):
        return unknown
    prior = (
        "既有 16 批已通過原始稽核，另新增 1 份獨立 ZIP 驗證；這不是連續 17/21。"
        if prior_sixteen_verified is True else
        "歷史批次稽核狀態 UNKNOWN；新 ZIP 不可併算為連續暖機。"
    )
    return (
        '<section class="vnext-observed-shadow vnext-authenticated-shadow" aria-label="原始 ZIP 稽核結果">'
        '<h4>2026-10-25 原始 ZIP 獨立驗證：PASS（單批）</h4>'
        '<p>已透過僅限 PR 的 GitHub 雲端工作流程核實原始 ZIP 的 SHA-256、'
        '原始 Run 身分、內部報告、5 市場 × 各 240 根已收盤 60M K 線。'
        f'{prior}跨批重疊、因果特徵覆蓋與正式 PAPER 資格：UNKNOWN／未驗證。</p>'
        '<dl class="vnext-evidence-times">'
        '<div><dt>來源資料擷取 UTC</dt><dd>2026-10-25T04:43:38.396000Z</dd></div>'
        '<div><dt>原始 ZIP／來源 Run</dt><dd>Artifact #12586364157 ／ #40162915838</dd></div>'
        '<div><dt>稽核完成來源</dt><dd>GitHub PR-only Run #40183609493</dd></div>'
        '</dl>'
        '<p><a href="https://github.com/qookey109-pixel/crypto-autopilot/actions/runs/40183609493"'
        ' target="_blank" rel="noopener noreferrer">查看獨立原始 ZIP 稽核 ↗</a></p>'
        '</section>'
    )


def shadow_decision_lineage_panel(
    receipt: object,
    *,
    prior_sixteen_verified: bool = False,
    production_disabled: bool = False,
    historical_detail: str = "UNKNOWN",
) -> str:
    """A research-evidence trace only, never a formal decision-run receipt.

    Preserve the frozen sixteen/21 context separately from the single later
    independently authenticated ZIP. Missing or altered ZIP attestation never
    becomes a pass through UI text or GitHub metadata alone.
    """
    audited = _singleton_receipt_is_authenticated(receipt)
    historical = (
        "歷史暖機：16/21，連續性 REVIEW_REQUIRED。"
        + html.escape(historical_detail)
        if prior_sixteen_verified is True
        else "歷史暖機：UNKNOWN；未採信凍結批次身分。"
    )
    source = (
        '原始 ZIP 稽核：已驗證的獨立 ZIP（非連續第十七份獨立 ZIP）。'
        '來源自然 Run #40162915838，Artifact #12586364157；'
        '<a href="https://github.com/qookey109-pixel/crypto-autopilot/actions/runs/40183609493"'
        ' target="_blank" rel="noopener noreferrer">唯讀稽核 Run #40183609493</a>。'
        if audited else
        "原始 ZIP 稽核：UNKNOWN；缺少可驗證的獨立來源證據。"
    )
    capture = (
        "來源資料擷取 UTC：2026-10-25T04:43:38.396000Z；"
        "來源 K 線可用時間：UNKNOWN；不是即時報價。"
        if audited else
        "來源資料擷取 UTC：UNKNOWN；來源 K 線可用時間：UNKNOWN。"
    )
    features = (
        "資料覆蓋：5 市場 × 各 240 根已收盤 60M K 線；"
        "技術特徵因果可用性：UNKNOWN；15M／4H：UNKNOWN；"
        "手續費、滑價、資金費率：UNKNOWN。"
        if audited else
        "資料覆蓋：UNKNOWN；技術特徵因果可用性：UNKNOWN；"
        "15M／4H：UNKNOWN；成本：UNKNOWN。"
    )
    admission = (
        "策略准入：REJECT；僅可呈現設計時拒絕原因，不是正式執行結果。"
        if production_disabled is True else
        "策略准入：UNKNOWN；禁止推定候選資格。"
    )
    cycle = (
        "正式 PAPER：NOT_RUN（非 NO_TRADE）；沒有可核對的交易、餘額或損益。"
        if production_disabled is True else
        "正式 PAPER：UNKNOWN；未核對執行、交易或報告。"
    )
    return (
        '<div class="vnext-trace vnext-decision-lineage" aria-label="Decision Trace 來源譜系">'
        '<h4>Decision Trace · 證據到正式決策</h4>'
        '<ol>'
        f'<li>{historical}</li>'
        f'<li>{source}</li>'
        f'<li>{capture}</li>'
        f'<li>{features}</li>'
        f'<li>{admission}</li>'
        f'<li>{cycle}</li>'
        '</ol>'
        '<p class="vnext-evidence-note">此追溯鏈是唯讀研究投影，不是交易演算、'
        'LIVE-PAPER 執行報告或自動策略排名。網站發布時間須由獨立 Pages 部署驗證。</p>'
        '</div>'
    )


def shadow_replay_evidence_panel(receipt: object) -> str:
    """Project one dated research audit only when every recorded field matches."""
    unknown = (
        '<section class="vnext-trace vnext-replay-evidence" aria-label="歷史研究回放">'
        '<h4>歷史研究回放：UNKNOWN</h4>'
        '<p>缺少可驗證的回放收據；不推定測試結果或正式交易。</p></section>'
    )
    try:
        actual = json.dumps(receipt, sort_keys=True, separators=(",", ":"), allow_nan=False)
        expected = json.dumps(
            _EXPECTED_SHADOW_REPLAY_RECEIPT, sort_keys=True, separators=(",", ":"),
            allow_nan=False,
        )
    except (TypeError, ValueError):
        return unknown
    if actual != expected:
        return unknown
    return (
        '<section class="vnext-trace vnext-replay-evidence" aria-label="歷史研究回放">'
        '<h4>歷史研究回放 · 單份資料，非正式決策</h4>'
        '<p>5 市場 × 各 240 根 60M K 線；5 次採集時回放，'
        '20 次抽樣後續行情變更檢查。僅測試指定前綴，不代表全面無前視。</p>'
        '<p>歷史資料版本：UNKNOWN；15M／4H、成本、入場時點與策略績效未驗證。'
        '正式 PAPER 未由本次研究執行。</p>'
        '<p>來源擷取 UTC：2026-10-25T04:43:38.396000Z；'
        '來源 Run #40162915838／Artifact #12586364157。'
        '<a href="https://github.com/qookey109-pixel/crypto-autopilot/actions/runs/40618806942"'
        ' target="_blank" rel="noopener noreferrer">查看唯讀稽核 Run #40618806942 ↗</a>。'
        '稽核工作成功；臨時 PR 整體 CI 未通過。</p></section>'
    )


def _vnext_design_time_reason(root: Path) -> str:
    """A prepared empty registry never constitutes an executed NO_TRADE."""
    unknown = "正式原因碼：UNKNOWN；缺少可驗證的正式 PAPER 執行與結果報告。"
    try:
        registry = read_json("config/cloud_paper_strategy_registry_v0_1.json", root)
    except (OSError, ValueError, json.JSONDecodeError):
        return unknown
    if (
        isinstance(registry, dict)
        and registry.get("schema") == "qookey-cloud-paper-strategy-registry-v0.1"
        and registry.get("status") == "EMPTY_NO_ELIGIBLE_STRATEGIES"
        and registry.get("provider") == "PIONEX_PUBLIC"
        and registry.get("strategies") == []
        and registry.get("model_quality") == "REJECT"
        and registry.get("production_fixture_admission") is False
        and registry.get("automatic_promotion") is False
    ):
        return (
            "僅設計時原因：NO_ELIGIBLE_STRATEGY；目前策略登錄為空。"
            "正式 PAPER 尚未執行，這不是 runtime reason 或已發生的 NO_TRADE。"
        )
    return unknown


def market_decision_panel(current: dict, root: Path = ROOT) -> str:
    """Expose only verified historical research coverage, never a trade recommendation."""
    checkpoint = current.get("vnext_delivery_checkpoint")
    shadow = checkpoint.get("prospective_shadow") if isinstance(checkpoint, dict) else None
    audit = shadow.get("content_audit") if isinstance(shadow, dict) else None
    gateway = current.get("cloudflare_prepaid_d1_runtime_gateway_v0_1")
    core = current.get("core100")

    verified = (
        isinstance(checkpoint, dict)
        and checkpoint.get("authority") is False
        and isinstance(shadow, dict)
        and shadow.get("content_validation") == "VERIFIED_ONE_EXISTING_ARTIFACT_ONLY"
        and shadow.get("event") == "schedule"
        and shadow.get("workflow_conclusion") == "success"
        and type(shadow.get("run_id")) is int
        and shadow.get("run_id") == 37846141319
        and type(shadow.get("artifact_id")) is int
        and shadow.get("artifact_id") == 11579982145
        and isinstance(audit, dict)
        and audit.get("result") == "PASS"
        and audit.get("audit_run_id") == 37878449661
        and audit.get("original_archive_sha256_verified") is True
        and audit.get("record_id_verified") is True
        and audit.get("candle_sha256_count_verified") == 5
        and audit.get("governed_markets_verified") == 5
        and audit.get("closed_60m_candles_per_market") == 240
        and audit.get("consecutive_closed_candles_verified") is True
        and audit.get("provenance_and_availability_verified") is True
        and audit.get("provider_request_count_verified") is True
        and audit.get("production_eligibility_proven") is False
        and audit.get("signal_predictive_edge_proven") is False
        and audit.get("execution_authority_granted") is False
    )
    cross = shadow.get("cross_batch_audit") if isinstance(shadow, dict) else None
    cross_verified = (
        verified
        and isinstance(cross, dict)
        and cross.get("status") == "PASS_PARTIAL_ONLY_NOT_PRODUCTION"
        and cross.get("audit_run_id") == 37882460289
        and cross.get("audit_pr_number") == 783
        and cross.get("audit_pr_state") == "CLOSED_UNMERGED"
        and cross.get("audit_workflow_merged") is False
        and cross.get("natural_run_ids") == [37802372751, 37846141319]
        and cross.get("artifact_ids") == [11561747502, 11579982145]
        and cross.get("source_main_sha") == "cad0aea7273acc1cb1eaa138955b6381e30bd5a6"
        and cross.get("zip_sha256_verified_for_both") is True
        and cross.get("embedded_run_identity_and_capture_time_verified") is True
        and cross.get("self_consistent_records_verified") is True
        and cross.get("validated_report_count") == 2
        and cross.get("overlapping_identical_candles") == 936
        and cross.get("observed_gap_over_6h_count") == 0
        and cross.get("maximum_source_lag_minutes") == 38
        and cross.get("context_warmup_count") == 2
        and cross.get("context_warmup_required") == 21
        and cross.get("context_warmup_state") == "INSUFFICIENT"
        and cross.get("full_natural_schedule_coverage_proven") is False
        and cross.get("signal_outcome_predictive_edge_proven") is False
        and cross.get("production_eligibility_proven") is False
        and cross.get("paper_submission_performed") is False
        and cross.get("training_performed") is False
        and cross.get("r2_or_d1_accessed") is False
        and cross.get("execution_authority_granted") is False
        and cross.get("replay_maturity_proven") is False
    )

    three = shadow.get("three_batch_audit") if isinstance(shadow, dict) else None
    three_verified = (
        cross_verified
        and isinstance(three, dict)
        and three.get("status") == "REVIEW_REQUIRED_SOURCE_GAP"
        and three.get("audit_run_id") == 37893825259
        and three.get("audit_pr_number") == 787
        and three.get("audit_pr_state") == "CLOSED_UNMERGED"
        and three.get("audit_workflow_merged") is False
        and three.get("artifact_source") == "THREE_EXISTING_GITHUB_ACTIONS_ZIPS_ONLY"
        and three.get("natural_run_ids") == [37802372751, 37846141319, 37892197952]
        and three.get("artifact_ids") == [11561747502, 11579982145, 11597884258]
        and three.get("archive_zip_sha256") == [
            "01c0c62cff750a41a02e8f2d7dcf26c481327135cff8fcd38610874140a54891",
            "adcfc5e1382b1b248bae0e14f5a9acbd305c88b30fca7931dbcf0b0a2b6862df",
            "f4d98a6e46a904e0922d2740070b4f7073da9717621e60e8bb5d62921aad76d0",
        ]
        and three.get("source_main_shas") == [
            "cad0aea7273acc1cb1eaa138955b6381e30bd5a6",
            "cad0aea7273acc1cb1eaa138955b6381e30bd5a6",
            "3466235f4a706ae5ea953158ab75f0f346ff0699",
        ]
        and three.get("zip_sha256_verified_for_all_three") is True
        and three.get("embedded_natural_run_identity_and_capture_bounds_verified") is True
        and three.get("self_consistent_candle_and_record_hashes_verified") is True
        and three.get("validated_report_count") == 3
        and three.get("overlapping_identical_candles") == 2091
        and three.get("observed_gap_over_6h_count") == 1
        and three.get("observed_gap_minutes") == 529
        and three.get("observed_gap_from_run") == 37846141319
        and three.get("observed_gap_to_run") == 37892197952
        and three.get("maximum_source_lag_minutes") == 38
        and three.get("distinct_context_observations") == 3
        and three.get("context_warmup_required") == 21
        and three.get("context_warmup_state") == "INSUFFICIENT"
        and all(three.get(k) is False for k in (
            "uninterrupted_collection_proven",
            "full_natural_schedule_coverage_proven",
            "signal_outcome_predictive_edge_proven",
            "production_eligibility_proven",
            "paper_submission_performed",
            "training_performed",
            "r2_or_d1_accessed",
            "execution_authority_granted",
            "replay_maturity_proven",
        ))
    )

    nine = shadow.get("nine_batch_audit") if isinstance(shadow, dict) else None
    nine_verified = (
        three_verified
        and isinstance(nine, dict)
        and nine.get("status") == "REVIEW_REQUIRED_MULTIPLE_SOURCE_GAPS"
        and nine.get("audit_run_id") == 37895797841
        and nine.get("audit_pr_number") == 790
        and nine.get("audit_pr_state") == "CLOSED_UNMERGED"
        and nine.get("audit_workflow_merged") is False
        and nine.get("artifact_source") == "NINE_EXISTING_GITHUB_ACTIONS_ZIPS_ONLY"
        and nine.get("natural_run_ids") == [
            37510931727, 37548642486, 37579330430,
            37644930944, 37688505983, 37735861279,
            37802372751, 37846141319, 37892197952,
        ]
        and nine.get("artifact_ids") == [
            11434212008, 11451820918, 11463439332,
            11494027170, 11512615320, 11531652676,
            11561747502, 11579982145, 11597884258,
        ]
        and nine.get("archive_zip_sha256") == [
            "a94dd84a633eda8208fecfda40e3dce299ab7532e1bd8b69c5625673f29b2289",
            "4b7af3b33a2a534b3c63bfc22fe6f81a099dedbeba4cb1355e4ae135cbfcdf4d",
            "fd007373ee5038c4b6f290dd1ae744089d0af9031ad63251366a60d263f9bffc",
            "d3a32403e8aca76db7b85edaf89232dde6aa3bc7a69a81dadee8fab88e4122d3",
            "7f1a26a2b399a003a2972dfd8e6315120406a831061ac309004997b1f9267ed5",
            "007c739246773551174e419dce64cba1766218b924b0d08961aa71ea09882c84",
            "01c0c62cff750a41a02e8f2d7dcf26c481327135cff8fcd38610874140a54891",
            "adcfc5e1382b1b248bae0e14f5a9acbd305c88b30fca7931dbcf0b0a2b6862df",
            "f4d98a6e46a904e0922d2740070b4f7073da9717621e60e8bb5d62921aad76d0",
        ]
        and nine.get("source_main_sha_first_eight") == "cad0aea7273acc1cb1eaa138955b6381e30bd5a6"
        and nine.get("source_main_sha_ninth") == "3466235f4a706ae5ea953158ab75f0f346ff0699"
        and nine.get("source_archive_sha256_all_nine_authenticated_in_outer_github_action") is True
        and nine.get("embedded_run_source_identity_capture_bounds_verified") is True
        and nine.get("singleton_record_hash_and_candle_integrity_verified") is True
        and nine.get("adjacent_pair_consistency_verified") is True
        and nine.get("validated_report_count") == 9
        and nine.get("overlapping_identical_candles") == 8604
        and nine.get("observed_gap_over_6h_count") == 5
        and nine.get("observed_gap_minutes") == [372, 571, 527, 571, 529]
        and nine.get("maximum_source_lag_minutes") == 49
        and nine.get("distinct_context_observations") == 9
        and nine.get("context_warmup_required") == 21
        and nine.get("context_warmup_state") == "INSUFFICIENT"
        and all(nine.get(k) is False for k in (
            "original_nominal_cron_slot_mapping_authenticated",
            "schedule_gap_root_cause_proven",
            "uninterrupted_collection_proven",
            "full_natural_schedule_coverage_proven",
            "signal_outcome_predictive_edge_proven",
            "production_eligibility_proven",
            "paper_submission_performed",
            "training_performed",
            "r2_or_d1_accessed",
            "execution_authority_granted",
            "replay_maturity_proven",
        ))
    )

    fifteen = shadow.get("fifteen_batch_audit") if isinstance(shadow, dict) else None
    fifteen_verified = False
    expected_fifteen = {
        "status": "REVIEW_REQUIRED_MULTIPLE_SOURCE_GAPS",
        "receipt_path": "research/receipts/2026-10-11-shadow-fifteen-incremental-audit-v0-1.json",
        "prior_nine_audit_run_id": 37895797841,
        "six_new_audit_run_id": 38105742124,
        "six_new_temp_pr_number": 794,
        "six_new_temp_pr_state": "CLOSED_UNMERGED",
        "previous_report_count": 9,
        "incremental_report_count": 6,
        "cumulative_distinct_observations": 15,
        "required_observations": 21,
        "consistent_overlap_candles": 14668,
        "observed_gaps_over_six_hours_count": 8,
        "maximum_source_lag_minutes": 55,
        "continuity": "REVIEW_REQUIRED",
        "maturity": "INSUFFICIENT",
        "original_cron_slot_identity_proven": False,
        "schedule_gap_root_cause_proven": False,
        "continuous_collection_proven": False,
        "production_eligibility_proven": False,
        "model_promotion_authorized": False,
        "paper_activated": False,
        "real_money_trading_authorized": False,
    }
    if nine_verified and fifteen == expected_fifteen:
        try:
            receipt = read_json(expected_fifteen["receipt_path"], root)
            previous = receipt.get("prior_nine_audit")
            new = receipt.get("new_six_audit")
            cumulative = receipt.get("cumulative")
            bounds = receipt.get("boundaries")
            fifteen_verified = (
                receipt.get("schema") == "qookey-shadow-fifteen-authenticated-bridge-receipt-v0.1"
                and receipt.get("evidence_date") == "2026-10-11"
                and receipt.get("mode") == "READ_ONLY_GITHUB_ARTIFACT_AUDIT"
                and previous == {
                    "run_id": 37895797841, "report_count": 9,
                    "adjacent_overlap_candles": 8604,
                    "gaps_over_six_hours": [372, 571, 527, 571, 529],
                    "max_source_lag_minutes": 49,
                }
                and isinstance(new, dict)
                and new.get("run_id") == 38105742124
                and new.get("ephemeral_pr_number") == 794
                and new.get("ephemeral_pr_state") == "CLOSED_UNMERGED"
                and new.get("bridge_prior_run_id") == 37892197952
                and new.get("bridge_artifact_id") == 11597884258
                and new.get("run_ids") == [
                    37950817788, 37990196700, 38029103490,
                    38059744280, 38082311705, 38095502539,
                ]
                and new.get("artifact_ids") == [
                    11625946588, 11644831928, 11660849983,
                    11673205237, 11680538139, 11684968889,
                ]
                and new.get("source_main_sha") == "e0f742011ddb56f5f1325605f73f0868a3d81f47"
                and new.get("original_zip_sha256") == [
                    "73afbf16ae4b8b48f78af121127a5dc7cbfe709b3e5bab1775439e892f41c62b",
                    "7eea75326726834afc5965608193f03525f8dfb26e1d3ed732a54c059694004c",
                    "b4ef68041a99a6505bee2222ebd505f436ade108a80938a2ab02b0e8360e321c",
                    "0c04802496a92b9011d17904aac4a9e0ee0c8b349721e1898d800fad25fc0967",
                    "a1f361f915769868adbe359c4203d983a0a6818aa470a2c1ab81d2e8f390c3d4",
                    "81645faad3b2167a2cf50db1012898fd2aa576f0dcc593cce1370a26664c8153",
                ]
                and new.get("status") == "REVIEW_REQUIRED"
                and new.get("new_validated_report_count") == 6
                and new.get("new_adjacent_overlaps_consistent") == 6064
                and new.get("new_gaps_over_six_hours_minutes") == [548, 539, 513]
                and new.get("new_max_source_lag_minutes") == 55
                and all(new.get(key) is True for key in (
                    "original_zip_hashes_verified_by_outer_github_action",
                    "embedded_run_attempt_source_capture_and_successful_collect_jobs_verified",
                    "singleton_and_adjacent_pair_validator_passed",
                ))
                and cumulative == {
                    "verified_distinct_observations": 15,
                    "warmup_target_observations": 21,
                    "warmup_state": "INSUFFICIENT",
                    "overlap_consistent_candles_across_14_adjacent_pairs": 14668,
                    "gaps_over_six_hours_count": 8,
                    "max_source_lag_minutes": 55,
                    "continuity_state": "REVIEW_REQUIRED",
                }
                and isinstance(bounds, dict)
                and bounds.get("previous_nine_receipt_unchanged") is True
                and bounds.get("source_archive_authenticated_by_outer_workflow_only") is True
                and all(bounds.get(key) is False for key in (
                    "original_scheduled_slot_identity_authenticated",
                    "skipped_trigger_or_github_queue_delay_root_cause_proven",
                    "uninterrupted_collection_proven",
                    "strategy_predictive_edge_proven",
                    "model_promotion_authorized", "cloud_paper_activated",
                    "live_trading_authorized", "provider_or_cloudflare_called_by_audit",
                    "cron_changed",
                ))
            )
        except (OSError, ValueError, TypeError, AttributeError, KeyError):
            # Neither absent nor modified evidence may silently increase coverage.
            fifteen_verified = False

    sixteen = shadow.get("sixteen_batch_audit") if isinstance(shadow, dict) else None
    expected_sixteen = {
        "status": "REVIEW_REQUIRED_MULTIPLE_SOURCE_GAPS",
        "receipt_path": "research/receipts/2026-10-11-shadow-sixteen-incremental-audit-v0-1.json",
        "prior_fifteen_receipt_path": "research/receipts/2026-10-11-shadow-fifteen-incremental-audit-v0-1.json",
        "audit_run_id": 38117712031,
        "temporary_pr_number": 799,
        "temporary_pr_state": "CLOSED_UNMERGED",
        "bridge_run_id": 38095502539,
        "new_run_id": 38116008986,
        "new_artifact_id": 11693298438,
        "new_original_zip_sha256": "39ed4318db20acd17f736e1d77c79c9d4babe668d07a91b1e625cb7ce52b61ab",
        "cumulative_distinct_observations": 16,
        "required_observations": 21,
        "consistent_overlap_candles": 15604,
        "observed_gaps_over_six_hours_count": 9,
        "new_observed_gap_minutes": 374,
        "maximum_source_lag_minutes": 55,
        "continuity": "REVIEW_REQUIRED",
        "maturity": "INSUFFICIENT",
        "original_cron_slot_identity_proven": False,
        "schedule_gap_root_cause_proven": False,
        "continuous_collection_proven": False,
        "production_eligibility_proven": False,
        "model_promotion_authorized": False,
        "paper_activated": False,
        "real_money_trading_authorized": False,
    }
    sixteen_verified = False
    if fifteen_verified and sixteen == expected_sixteen:
        try:
            receipt16 = read_json(expected_sixteen["receipt_path"], root)
            prior16 = receipt16.get("prior_fifteen")
            new16 = receipt16.get("run_sixteen")
            cum16 = receipt16.get("cumulative")
            bounds16 = receipt16.get("boundaries")
            sixteen_verified = (
                receipt16.get("schema") == "qookey-shadow-sixteen-authenticated-incremental-bridge-receipt-v0.1"
                and receipt16.get("evidence_date") == "2026-10-11"
                and receipt16.get("mode") == "READ_ONLY_EXISTING_GITHUB_ZIPS_ONLY"
                and prior16 == {
                    "evidence_receipt": expected_fifteen["receipt_path"],
                    "verified_distinct_observations": 15,
                    "overlap_consistent_candles": 14668,
                    "observed_gaps_over_six_hours_count": 8,
                    "max_source_lag_minutes": 55,
                    "audit_runs": [37895797841, 38105742124],
                }
                and new16 == {
                    "read_only_audit_run_id": 38117712031,
                    "temporary_pr_number": 799,
                    "temporary_pr_state": "CLOSED_UNMERGED",
                    "verification_helper_pr": 798,
                    "prior_bridge_run_id": 38095502539,
                    "prior_bridge_artifact_id": 11684968889,
                    "prior_bridge_zip_sha256": "81645faad3b2167a2cf50db1012898fd2aa576f0dcc593cce1370a26664c8153",
                    "prior_bridge_created_at_utc": "2026-10-10T23:34:31Z",
                    "new_run_id": 38116008986,
                    "new_run_number": 16,
                    "new_artifact_id": 11693298438,
                    "new_original_zip_sha256": "39ed4318db20acd17f736e1d77c79c9d4babe668d07a91b1e625cb7ce52b61ab",
                    "new_created_at_utc": "2026-10-11T05:48:56Z",
                    "source_main_sha": "e0f742011ddb56f5f1325605f73f0868a3d81f47",
                    "event": "schedule",
                    "run_attempt": 1,
                    "successful_collect_jobs_verified": True,
                    "archive_sha256_and_original_rest_metadata_verified_by_outer_github_action": True,
                    "singleton_report_hash_and_closed_candle_validation_passed": True,
                    "adjacent_pair_overlap_validation_passed": True,
                    "overlap_consistent_candles": 936,
                    "observed_gap_over_six_hours_minutes": 374,
                    "max_source_lag_in_pair_minutes": 49,
                    "continuity_state": "REVIEW_REQUIRED",
                }
                and cum16 == {
                    "verified_distinct_observations": 16,
                    "warmup_target_observations": 21,
                    "warmup_state": "INSUFFICIENT",
                    "overlap_consistent_candles_across_15_adjacent_pairs": 15604,
                    "gaps_over_six_hours_count": 9,
                    "max_source_lag_minutes": 55,
                    "continuity_state": "REVIEW_REQUIRED",
                }
                and isinstance(bounds16, dict)
                and bounds16.get("prior_fifteen_receipt_unchanged") is True
                and bounds16.get("source_archive_authenticated_by_outer_workflow_only") is True
                and all(bounds16.get(key) is False for key in (
                    "original_scheduled_slot_identity_authenticated",
                    "skipped_trigger_or_github_queue_delay_root_cause_proven",
                    "uninterrupted_collection_proven",
                    "strategy_predictive_edge_proven",
                    "model_promotion_authorized", "cloud_paper_activated",
                    "live_trading_authorized", "provider_or_cloudflare_called_by_audit",
                    "cron_changed",
                ))
            )
        except (OSError, ValueError, TypeError, AttributeError, KeyError):
            # Invalid new evidence retains the last independently verified 15.
            sixteen_verified = False

    cron_grid = None
    if nine_verified:
        try:
            cron_grid = shadow_cron_grid_diagnostic(
                read_json(SHADOW_GRID_RECEIPT, root),
                read_json("config/prospective_shadow_collection_execution_v0_1.json", root),
                nine["natural_run_ids"],
            )
        except (ValueError, OSError, TypeError, KeyError):
            # Do not project unauthenticated slot identity or diagnostic state.
            cron_grid = None

    production_disabled = (
        isinstance(gateway, dict)
        and gateway.get("entrypoint") == "NOT_WIRED"
        and gateway.get("production_cycle_status") == "NOT_RUN"
        and gateway.get("natural_schedule_status") == "NOT_CONFIGURED"
        and gateway.get("cloud_paper_activation") is False
        and isinstance(core, dict)
        and core.get("model_quality_gate", {}).get("status") == "REJECT"
    )

    if nine_verified:
        pulse_label = "九批觀測需複核 · 非即時"
        pulse = (
            "九份 GitHub 自然排程既存研究資料的原始檔 Hash、來源身分、"
            "各批 5 市場 × 240 根 60M 已收盤 K 線及跨批一致性均核實；"
            "共 8,604 根重疊 K 線一致，最大來源延遲 49 分鐘。"
            "但共 5 段實際收集間隔超過六小時（372、571、527、571、529 分鐘），"
            "連續性 REVIEW_REQUIRED；背景暖機 9/21 不足且不連續。"
            "無法證明名義 cron 時槽是否被跳過、延遲或原因，"
            "不能當作即時行情、預測能力或正式交易訊號。"
        )
    elif three_verified:
        pulse_label = "三批觀測需複核 · 非即時"
        pulse = (
            "三份既存 GitHub 研究資料 Hash、時間與跨批一致性已核實："
            "5 個市場各 240 根已收盤 60M K 線，跨批 2,091 根重疊 K 線一致；"
            "最大來源延遲 38 分鐘。但收集間隔出現 529 分鐘缺口（逾 6 小時），"
            "連續性 REVIEW_REQUIRED。背景僅 3/21 次觀測且不連續，"
            "不可當成即時行情、正式訊號或策略資格。"
        )
    elif cross_verified:
        pulse_label = "雙批研究驗證 · 非即時"
        pulse = (
            "兩批 GitHub 既存研究資料已驗證：5 個市場各 240 根 60M K 線的單批覆蓋，"
            "跨批 936 根重疊 K 線一致；最大來源延遲 38 分鐘。"
            "市場背景暖機 2/21 不足，不能當作即時價格、行情方向或正式訊號。"
        )
    else:
        pulse = (
            "已驗證單批研究輸入：5 個市場各 240 根已收盤 60M K 線；"
            "原始檔、時間順序及 Hash 通過。沒有核實的當前價格或市場方向。"
            if verified
            else "研究來源未通過完整性檢查；即時行情與市場方向維持 UNKNOWN。"
        )
        pulse_label = "單批歷史觀測 · 非即時" if verified else "UNKNOWN · 未核實"
    decision = (
        "Cloud Paper 正式入口尚未接通、循環 NOT_RUN；不能將工程測試或策略庫為空"
        "當成已執行的 NO_TRADE。"
        if production_disabled
        else "正式 Paper 執行狀態 UNKNOWN；不得宣稱已交易或已產生 NO_TRADE。"
    )
    funnel = (
        "Core100 模型品質 REJECT；研究觀測尚未取得正式策略資格，"
        "不得自動提高分數或繞過風險／組合閘門。"
        if production_disabled
        else "策略品質與正式候選資格尚未核實；不顯示推薦或信號排名。"
    )
    evidence = (
        '<a href="https://github.com/qookey109-pixel/crypto-autopilot/actions/runs/'
        '37846141319" target="_blank" rel="noopener noreferrer">研究來源 Run #37846141319 ↗</a>'
        ' · <a href="https://github.com/qookey109-pixel/crypto-autopilot/actions/runs/'
        '37878449661" target="_blank" rel="noopener noreferrer">單批驗證 Run #37878449661 ↗</a>'
        if verified
        else "可用完整性證據：UNKNOWN"
    )
    if cross_verified:
        evidence += (
            ' · <a href="https://github.com/qookey109-pixel/crypto-autopilot/actions/runs/'
            '37882460289" target="_blank" rel="noopener noreferrer">'
            '跨批次唯讀驗證 Run #37882460289 ↗</a>'
        )
    if three_verified:
        evidence += (
            ' · <a href="https://github.com/qookey109-pixel/crypto-autopilot/actions/runs/'
            '37893825259" target="_blank" rel="noopener noreferrer">'
            '三批唯讀稽核 Run #37893825259（529 分鐘缺口）↗</a>'
        )
    if nine_verified:
        evidence += (
            ' · <a href="https://github.com/qookey109-pixel/crypto-autopilot/actions/runs/'
            '37895797841" target="_blank" rel="noopener noreferrer">'
            '九批唯讀稽核 Run #37895797841（5 段缺口）↗</a>'
        )
    execution_source = (
        "9 次研究自然執行（2026-10-06 至 10-09）；"
        "九批稽核 #37895797841（連續性 REVIEW_REQUIRED）"
        if nine_verified else
        ("研究執行 #37802372751 + #37846141319 + #37892197952；"
        "完整性稽核 #37893825259（連續性 REVIEW_REQUIRED）"
        if three_verified else
        ("研究執行 #37802372751 + #37846141319；跨批驗證 #37882460289"
         if cross_verified else
         ("GitHub Actions Run #37846141319" if verified else "UNKNOWN")))
    )
    radar_detail = (
        "該批研究證據含五個市場的 radar 欄位，但未投影逐市場事件或方向；"
        "不代表即時警報。"
        if verified else
        "Radar 研究來源未核實，事件、異動與方向均為 UNKNOWN。"
    )
    top_detail = (
        "5 個 governed research markets 已完成單批結構完整性驗證；"
        "實際標的代碼與排名未投影，不能推定為熱門或推薦標的。"
        if verified else
        "研究市場數量及標的代碼尚未核實；不顯示排名。"
    )
    context_detail = (
        "已記錄公開 Pionex／CoinPaprika 研究來源；"
        "TOP5 breadth 僅為研究 proxy，未證明 production SState 相容。"
        if verified else
        "宏觀來源及可用時間未核實，維持 REGIME_UNAVAILABLE。"
    )
    if nine_verified:
        context_detail += (
            " 九批研究 9/21 次背景觀測尚不足；5 段超過六小時的時序缺口"
            "尚未能歸因，不可宣稱完成連續暖機或產生正式 regime。"
        )
        if cron_grid is not None:
            context_detail += (
                f" UTC 排程參考 {SHADOW_GRID_CRON}；在首末 Run 建立時間之間"
                f"有 {cron_grid['nominal_reference_slots_between_first_last_created']}"
                " 個理論時槽，不能據此認定漏跑數量。各 Run 建立時間距最近較早"
                "的理論時槽約 "
                f"{cron_grid['offset_from_latest_prior_reference_slot_min_minutes']}"
                "–"
                f"{cron_grid['offset_from_latest_prior_reference_slot_max_minutes']}"
                " 分鐘；這不是已證實的 GitHub 排程延遲。缺少原定時槽 ID，"
                "無法區分排程延遲、沒有觸發或收集端問題。"
            )
        radar_detail += " 跨批資料一致性不代表價格方向或事件具預測能力。"
    elif three_verified:
        context_detail += (
            " 三批研究背景觀測 3/21 不足，且 529 分鐘收集缺口需複核；"
            "不得宣稱已連續暖機或產出正式 regime。"
        )
        radar_detail += " 研究 K 線一致性不代表事件或方向具有預測能力。"
    elif cross_verified:
        context_detail += " 跨批研究僅 2/21 次背景觀測；暫不能產生正式市場 regime。"
        radar_detail += " 多批一致性驗證不代表事件具預測能力。"

    if fifteen_verified:
        pulse_label = "十五批觀測需複核 · 非即時"
        pulse = (
            "已獨立核實 15 批 GitHub 自然排程 Shadow 研究資料；"
            "各批 5 市場 × 240 根 60M 已收盤 K 線，"
            "跨 14 組相鄰批次合計 14,668 根重疊 K 線一致；最大來源延遲 55 分鐘。"
            "其中 8 段實際收集間隔超過六小時（新增 548、539、513 分鐘），"
            "連續性 REVIEW_REQUIRED；背景暖機 15/21 尚不足且不連續。"
            "名義排程是否漏觸發及原因均 UNKNOWN，不能推定策略報酬或交易資格。"
        )
        execution_source = (
            "已核實 15 次自然研究觀測（2026-10-06 至 10-10）；"
            "九批稽核 #37895797841 ＋ 六批增量稽核 #38105742124"
        )
        evidence += (
            ' · <a href="https://github.com/qookey109-pixel/crypto-autopilot/actions/runs/'
            '38105742124" target="_blank" rel="noopener noreferrer">'
            '新增六批原始稽核 Run #38105742124（總計八段缺口）↗</a>'
        )
        context_detail = context_detail.replace(
            "九批研究 9/21 次背景觀測尚不足；5 段超過六小時的時序缺口",
            "十五批研究 15/21 次背景觀測尚不足；8 段超過六小時的時序缺口",
        )
        context_detail += (
            " 上述 15 個觀測數與舊九批 UTC 理論時槽診斷採不同範圍，"
            "不得推論新增漏跑次數或視為完整 30–90 天研究。"
        )
    trace_evidence = (
        "十五批資料完整性 PASS，連續性 REVIEW_REQUIRED（8 段缺口）"
        if fifteen_verified else
        ("九批資料完整性 PASS，連續性 REVIEW_REQUIRED（5 段缺口）"
         if nine_verified else
         ("三批資料完整性 PASS，連續性 REVIEW_REQUIRED（529 分鐘缺口）"
          if three_verified else
          ("兩批研究驗證 PASS（僅完整性）" if cross_verified else
           ("單批資料驗證 PASS" if verified else "UNKNOWN"))))
    )
    if sixteen_verified:
        pulse_label = "十六批觀測需複核 · 非即時"
        pulse = (
            "已獨立核實 16 批 GitHub 自然排程 Shadow 研究資料；"
            "各批 5 市場 × 240 根 60M 已收盤 K 線，"
            "跨 15 組相鄰批次合計 15,604 根重疊 K 線一致；最大來源延遲 55 分鐘。"
            "9 段實際收集間隔超過六小時（最新新增 374 分鐘），"
            "連續性 REVIEW_REQUIRED；背景暖機 16/21 尚不足且不連續。"
            "原定 Cron 時槽、是否漏觸發及原因均 UNKNOWN；不能推定交易資格或獲利。"
        )
        execution_source = (
            "已核實 16 次自然研究觀測（2026-10-06 至 10-11）；"
            "九批 #37895797841 ＋ 六批 #38105742124 ＋ 第十六批 #38117712031"
        )
        evidence += (
            ' · <a href="https://github.com/qookey109-pixel/crypto-autopilot/actions/runs/'
            '38117712031" target="_blank" rel="noopener noreferrer">'
            '第十六批原始 ZIP 驗證 Run #38117712031（新增 374 分鐘缺口）↗</a>'
        )
        context_detail = context_detail.replace(
            "十五批研究 15/21 次背景觀測尚不足；8 段超過六小時的時序缺口",
            "十六批研究 16/21 次背景觀測尚不足；9 段超過六小時的時序缺口",
        ).replace(
            "上述 15 個觀測數與舊九批 UTC 理論時槽診斷採不同範圍",
            "上述 16 個觀測數與舊九批 UTC 理論時槽診斷採不同範圍",
        )
        trace_evidence = (
            "十六批資料完整性 PASS，連續性 REVIEW_REQUIRED（9 段缺口）"
        )
    no_trade_reason = (
        _vnext_design_time_reason(root)
        if production_disabled else
        "正式原因碼：UNKNOWN；缺少可驗證的正式 PAPER 執行與結果報告。"
    )
    feature_coverage = (
        "歷史 K 線結構／Hash 已核實（5 個研究市場，每批 240 根 60M 已收盤資料）；"
        "技術特徵的有效樣本數、缺值率、因果可用時間、15M/4H 覆蓋及成本：UNKNOWN。"
        "研究樣本驗證不代表正式策略資格。"
        if verified else
        "技術特徵的有效樣本數、缺值率、來源時間及成本：UNKNOWN。"
    )
    try:
        observed_snapshot = read_json(SHADOW_OBSERVED_METADATA, root)
    except (OSError, ValueError, json.JSONDecodeError):
        observed_snapshot = None
    observed_panel = observed_shadow_metadata_panel(
        observed_snapshot, verified_count=16 if sixteen_verified else None
    )
    try:
        singleton_receipt = read_json(SHADOW_SINGLETON_RECEIPT, root)
    except (OSError, ValueError, json.JSONDecodeError):
        singleton_receipt = None
    singleton_panel = authenticated_shadow_singleton_panel(
        singleton_receipt, prior_sixteen_verified=sixteen_verified
    )
    try:
        replay_receipt = read_json(SHADOW_REPLAY_RECEIPT, root)
    except (OSError, ValueError, json.JSONDecodeError):
        replay_receipt = None
    replay_panel = shadow_replay_evidence_panel(replay_receipt)
    lineage_panel = shadow_decision_lineage_panel(
        singleton_receipt,
        prior_sixteen_verified=sixteen_verified,
        production_disabled=production_disabled,
        historical_detail=trace_evidence,
    )
    return f"""      <section class="panel vnext-market-panel" aria-labelledby="vnext-market-heading">
        <div class="vnext-evidence-head">
          <div><p class="card-kicker">MARKET INTELLIGENCE / RESEARCH-ONLY</p>
            <h3 id="vnext-market-heading">市場觀測與決策狀態</h3></div>
          <span class="badge neutral">非即時行情 · 無正式下單</span>
        </div>
        <div class="vnext-market-grid">
          <article><p class="card-kicker">MARKET PULSE</p><h4>{pulse_label}</h4><p>{pulse}</p></article>
          <article><p class="card-kicker">CURRENT DECISION</p><h4>正式決策尚未產生</h4><p>{decision}</p></article>
          <article><p class="card-kicker">CANDIDATE FUNNEL</p><h4>候選資格未通過</h4><p>{funnel}</p></article>
        </div>
        <details class="vnext-context-disclosure" open>
          <summary>研究 Radar · Top Markets · Market Context <span>查看資料覆蓋與缺口</span></summary>
          <div class="vnext-context-grid">
            <article><p class="card-kicker">RADAR / RESEARCH</p><h4>事件資訊未發布</h4><p>{radar_detail}</p></article>
            <article><p class="card-kicker">TOP MARKETS / COVERAGE</p><h4>{"5 個研究市場 · 非排名" if verified else "UNKNOWN · 非排名"}</h4><p>{top_detail}</p></article>
            <article><p class="card-kicker">MARKET CONTEXT / SOURCE</p><h4>REGIME_UNAVAILABLE</h4><p>{context_detail}</p></article>
          </div>
          <p class="vnext-evidence-note">資料來源、研究時點與網站發布時間獨立；未提供逐市場可用時間、即時行情與正式訊號時，不會補值或產生買賣建議。</p>
        </details>
        <div class="vnext-trace" aria-label="原因碼與資料缺口">
          <h4>Reason Code / Feature Coverage · 研究與正式循環分離</h4>
          <p>{no_trade_reason}</p>
          <p>{feature_coverage}</p>
        </div>
        {observed_panel}
        {singleton_panel}
        {replay_panel}
        {lineage_panel}
        <dl class="vnext-evidence-times">
          <div><dt>來源 K 線時間</dt><dd>UNKNOWN · 尚未投影精確來源時間</dd></div>
          <div><dt>研究執行證據</dt><dd>{execution_source} · 執行時間請查看 Run</dd></div>
          <div><dt>網站發布時間</dt><dd>獨立於研究 Run · 請查看 Pages 部署</dd></div>
        </dl>
        <p class="vnext-evidence-note">{evidence}</p>
        <p class="vnext-evidence-note">沒有合格策略是正常的准入限制，但正式 NO_TRADE 需要已執行且驗證的 Paper 報告。此區不查詢第三方市場、不讀取 R2/D1、不推定訊號獲利能力。</p>
      </section>"""


def build(site: Path, root: Path = ROOT) -> None:
    summary, schedule, progress, web_current = overview(root)
    current = read_json(CURRENT_OPERATIONS, root)
    market_panel = market_decision_panel(current, root)
    path = site / "index.html"
    content = path.read_text(encoding="utf-8")
    blocks = (("FACTS", facts_panel(current)), ("OVERVIEW", summary), ("SCHEDULE", schedule))
    for label, replacement in blocks:
        pattern = rf'<!-- DELIVERY_{label}_START -->.*?<!-- DELIVERY_{label}_END -->'
        content, count = re.subn(
            pattern,
            lambda _: f'<!-- DELIVERY_{label}_START -->\n{replacement}\n      <!-- DELIVERY_{label}_END -->',
            content,
            flags=re.S,
        )
        if count != 1:
            raise ValueError(f"Expected exactly one {label} block")

    market_pattern = r'<!-- VNEXT_MARKET_START -->.*?<!-- VNEXT_MARKET_END -->'
    content, market_count = re.subn(
        market_pattern,
        lambda _: (
            '<!-- VNEXT_MARKET_START -->\n'
            + market_panel
            + '\n      <!-- VNEXT_MARKET_END -->'
        ),
        content,
        flags=re.S,
    )
    if market_count != 1:
        raise ValueError("Expected exactly one VNEXT_MARKET block")

    if "./assets/js/current-operations.js" not in content:
        script_pattern = r'(\s*<script src="\./assets/js/app\.js[^"]*" defer></script>)'
        content, count = re.subn(
            script_pattern,
            r'\1\n  <script src="./assets/js/current-operations.js?v=current-ops-v0-4" defer></script>',
            content,
            count=1,
        )
        if count != 1:
            raise ValueError("Expected exactly one app.js script tag")

    path.write_text(content, encoding="utf-8")
    data_dir = site / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    (data_dir / "history-progress.json").write_text(
        json.dumps(progress, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    (data_dir / "current-operations.json").write_text(
        json.dumps(web_current, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--site", type=Path, required=True)
    build(parser.parse_args().site)
