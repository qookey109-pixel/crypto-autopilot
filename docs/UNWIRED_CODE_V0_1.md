# 沒接到自動工作的程式 V0.1

2027-01-02 台北時間 · 只是清單，不是授權 · 這次沒有刪除或搬動任何程式

`src/crypto_autopilot/` 的 335 個程式檔（不含 `__init__.py`）中，有 **119 個**沒有任何 GitHub 工作會用到，包含定期、手動和測試用的工作。這裡把它們標成**舊方案**。

| 會用到它的地方 | 檔數 |
| --- | ---: |
| 定期或連動的自動工作 | 142 |
| 只有檢查或發 PR 時會跑 | 32 |
| 只有手動工作，或期間已過的工作 | 42 |
| 沒有工作用到（本清單） | 119 |

## 怎麼確認的

1. 從每個工作檔列出它執行的程式，再沿著匯入關係一路往下找，包含套件自動載入的部分。
2. 另外用檔名和模組名搜尋整個專案，確認沒有工作檔提到這 119 個。
3. 測試不算「有人用」。113 個被測試引用，38 個還有手動指令檔會用到，18 個寫在設定或收據裡。所以要刪除時，測試和指令檔得一起處理，凍結的收據不能改。

限制：這是用程式掃描的結果。如果有人從外部手動執行，掃描看不到。分類依檔案用途整理，動手前要再查一次。

## Cloudflare 模擬帳戶的零件（42 個）

這個方案從未執行，已改用 GitHub 模擬帳戶。

2027-01-02 為了封存再查一次：42 個都不能單獨搬走。39 個有測試引用，另外 3 個是其他零件的底層。全部 42 個裡有 6 個還寫在凍結的設定或收據裡。所以全部留在原處，只標成舊方案。以後若要封存，得連同測試和相關零件一起搬，並先確認新分析師用不到。

| 程式 | 測試 | 指令檔 | 設定或收據 |
| --- | :-: | :-: | :-: |
| [`paper.cloud_candidate_windows_v0_1`](../src/crypto_autopilot/paper/cloud_candidate_windows_v0_1.py) | 有 |  |  |
| [`paper.cloud_four_hour_slot_v0_1`](../src/crypto_autopilot/paper/cloud_four_hour_slot_v0_1.py) | 有 |  |  |
| [`paper.cloud_loop_v0_2`](../src/crypto_autopilot/paper/cloud_loop_v0_2.py) | 有 |  | 有 |
| [`paper.cloud_multiframe_inputs_v0_1`](../src/crypto_autopilot/paper/cloud_multiframe_inputs_v0_1.py) | 有 |  |  |
| [`paper.cloud_multiframe_inputs_v0_2`](../src/crypto_autopilot/paper/cloud_multiframe_inputs_v0_2.py) | 有 |  |  |
| [`paper.cloud_result_seal_validation_v0_1`](../src/crypto_autopilot/paper/cloud_result_seal_validation_v0_1.py) | 有 |  |  |
| [`paper.cloud_result_seal_validation_v0_2`](../src/crypto_autopilot/paper/cloud_result_seal_validation_v0_2.py) | 有 |  |  |
| [`paper.cloud_runtime_v0_3`](../src/crypto_autopilot/paper/cloud_runtime_v0_3.py) | 有 |  |  |
| [`paper.cloud_runtime_v0_5`](../src/crypto_autopilot/paper/cloud_runtime_v0_5.py) | 有 |  |  |
| [`paper.prepaid_cloud_paper_recovery_v0_1`](../src/crypto_autopilot/paper/prepaid_cloud_paper_recovery_v0_1.py) | 有 |  |  |
| [`paper.prepaid_cloud_paper_recovery_v0_2`](../src/crypto_autopilot/paper/prepaid_cloud_paper_recovery_v0_2.py) | 有 |  |  |
| [`paper.prepaid_cloud_paper_recovery_v0_3`](../src/crypto_autopilot/paper/prepaid_cloud_paper_recovery_v0_3.py) | 有 |  |  |
| [`paper.prepaid_live_coordinator_v0_1`](../src/crypto_autopilot/paper/prepaid_live_coordinator_v0_1.py) | 有 |  |  |
| [`paper.prepaid_live_coordinator_v0_2`](../src/crypto_autopilot/paper/prepaid_live_coordinator_v0_2.py) | 有 |  |  |
| [`paper.prepaid_recovery_d1_v0_2`](../src/crypto_autopilot/paper/prepaid_recovery_d1_v0_2.py) | 有 |  | 有 |
| [`paper.prepaid_shared_recovery_v0_1`](../src/crypto_autopilot/paper/prepaid_shared_recovery_v0_1.py) | 有 |  |  |
| [`paper.prepaid_shared_recovery_v0_2`](../src/crypto_autopilot/paper/prepaid_shared_recovery_v0_2.py) | 有 |  |  |
| [`paper.prepaid_shared_recovery_v0_3`](../src/crypto_autopilot/paper/prepaid_shared_recovery_v0_3.py) | 有 |  |  |
| [`paper.run_recovery_v0_2`](../src/crypto_autopilot/paper/run_recovery_v0_2.py) | 有 |  | 有 |
| [`paper.shared_capacity_forecast_v0_1`](../src/crypto_autopilot/paper/shared_capacity_forecast_v0_1.py) | 有 |  |  |
| [`paper.shared_cloud_paper_recovery_v0_1`](../src/crypto_autopilot/paper/shared_cloud_paper_recovery_v0_1.py) |  |  |  |
| [`paper.shared_run_recovery_v0_1`](../src/crypto_autopilot/paper/shared_run_recovery_v0_1.py) | 有 |  | 有 |
| [`paper.shared_run_recovery_v0_2`](../src/crypto_autopilot/paper/shared_run_recovery_v0_2.py) |  |  |  |
| [`paper.shared_writer_admission_v0_1`](../src/crypto_autopilot/paper/shared_writer_admission_v0_1.py) | 有 |  | 有 |
| [`paper.shared_writer_admission_v0_2`](../src/crypto_autopilot/paper/shared_writer_admission_v0_2.py) | 有 |  |  |
| [`paper.shared_writer_admission_v0_3`](../src/crypto_autopilot/paper/shared_writer_admission_v0_3.py) | 有 |  |  |
| [`paper.shared_writer_budget_gate_v0_6`](../src/crypto_autopilot/paper/shared_writer_budget_gate_v0_6.py) | 有 |  |  |
| [`paper.shared_writer_r2_budget_v0_1`](../src/crypto_autopilot/paper/shared_writer_r2_budget_v0_1.py) | 有 |  |  |
| [`paper.shared_writer_r2_budget_v0_2`](../src/crypto_autopilot/paper/shared_writer_r2_budget_v0_2.py) |  |  |  |
| [`paper.shared_writer_r2_budget_v0_3`](../src/crypto_autopilot/paper/shared_writer_r2_budget_v0_3.py) | 有 |  |  |
| [`research.prepaid_research_d1_v0_1`](../src/crypto_autopilot/research/prepaid_research_d1_v0_1.py) | 有 |  |  |
| [`research.scheduled_admission_v0_2`](../src/crypto_autopilot/research/scheduled_admission_v0_2.py) | 有 |  |  |
| [`research.shared_quality_read_v0_1`](../src/crypto_autopilot/research/shared_quality_read_v0_1.py) | 有 |  |  |
| [`research.shared_signal_collection_v0_1`](../src/crypto_autopilot/research/shared_signal_collection_v0_1.py) | 有 |  | 有 |
| [`research.shared_signal_collection_v0_2`](../src/crypto_autopilot/research/shared_signal_collection_v0_2.py) | 有 |  |  |
| [`research.shared_signal_collection_v0_3`](../src/crypto_autopilot/research/shared_signal_collection_v0_3.py) | 有 |  |  |
| [`research.shared_signal_publish_v0_1`](../src/crypto_autopilot/research/shared_signal_publish_v0_1.py) | 有 |  |  |
| [`research.signal_quality_admission`](../src/crypto_autopilot/research/signal_quality_admission.py) | 有 |  |  |
| [`training.prepaid_core100_comparison_v0_1`](../src/crypto_autopilot/training/prepaid_core100_comparison_v0_1.py) | 有 |  |  |
| [`training.prepaid_core100_comparison_v0_2`](../src/crypto_autopilot/training/prepaid_core100_comparison_v0_2.py) | 有 |  |  |
| [`training.prepaid_core100_d1_v0_1`](../src/crypto_autopilot/training/prepaid_core100_d1_v0_1.py) | 有 |  |  |
| [`training.runtime_manifest_field_review_v0_1`](../src/crypto_autopilot/training/runtime_manifest_field_review_v0_1.py) | 有 |  |  |

## 做完的一次性資料工作和診斷（39 個）

當時的收據記錄了結果。程式留著只是為了重現。

| 程式 | 測試 | 指令檔 | 設定或收據 |
| --- | :-: | :-: | :-: |
| [`binance.coverage`](../src/crypto_autopilot/binance/coverage.py) | 有 | 有 |  |
| [`binance.funding_coverage`](../src/crypto_autopilot/binance/funding_coverage.py) | 有 | 有 | 有 |
| [`binance.funding_materializer_v0_2`](../src/crypto_autopilot/binance/funding_materializer_v0_2.py) | 有 | 有 |  |
| [`binance.pilot_2025`](../src/crypto_autopilot/binance/pilot_2025.py) | 有 | 有 |  |
| [`binance_expansion_plan`](../src/crypto_autopilot/binance_expansion_plan.py) | 有 | 有 | 有 |
| [`binance_funding_budget`](../src/crypto_autopilot/binance_funding_budget.py) | 有 | 有 | 有 |
| [`binance_funding_materialization_plan`](../src/crypto_autopilot/binance_funding_materialization_plan.py) | 有 | 有 | 有 |
| [`binance_funding_materialization_plan_v0_2`](../src/crypto_autopilot/binance_funding_materialization_plan_v0_2.py) | 有 | 有 | 有 |
| [`features.orderflow`](../src/crypto_autopilot/features/orderflow.py) | 有 |  |  |
| [`history.ctk_diagnosis_v0_1`](../src/crypto_autopilot/history/ctk_diagnosis_v0_1.py) | 有 | 有 |  |
| [`history.ctk_diagnosis_v0_2`](../src/crypto_autopilot/history/ctk_diagnosis_v0_2.py) | 有 | 有 |  |
| [`history.ctk_lifecycle_diagnosis_v0_3`](../src/crypto_autopilot/history/ctk_lifecycle_diagnosis_v0_3.py) | 有 | 有 | 有 |
| [`history.lit_diagnosis`](../src/crypto_autopilot/history/lit_diagnosis.py) |  | 有 |  |
| [`history.pionex_150_history_plan_v0_1`](../src/crypto_autopilot/history/pionex_150_history_plan_v0_1.py) | 有 |  |  |
| [`history.pionex_bounded_pilot`](../src/crypto_autopilot/history/pionex_bounded_pilot.py) | 有 | 有 |  |
| [`history.pionex_reach_v0_3`](../src/crypto_autopilot/history/pionex_reach_v0_3.py) | 有 | 有 | 有 |
| [`history.universe_review`](../src/crypto_autopilot/history/universe_review.py) | 有 | 有 |  |
| [`paper.exploration`](../src/crypto_autopilot/paper/exploration.py) | 有 |  |  |
| [`paper.simulation_demo`](../src/crypto_autopilot/paper/simulation_demo.py) | 有 | 有 |  |
| [`paper.simulation_funding_v0_1`](../src/crypto_autopilot/paper/simulation_funding_v0_1.py) | 有 | 有 |  |
| [`paper.simulation_readiness_v0_3`](../src/crypto_autopilot/paper/simulation_readiness_v0_3.py) | 有 | 有 |  |
| [`providers.context_forward_capture_receipt`](../src/crypto_autopilot/providers/context_forward_capture_receipt.py) | 有 | 有 |  |
| [`providers.context_forward_capture_report`](../src/crypto_autopilot/providers/context_forward_capture_report.py) | 有 | 有 |  |
| [`providers.equivalence`](../src/crypto_autopilot/providers/equivalence.py) | 有 | 有 |  |
| [`providers.equivalence_forensics`](../src/crypto_autopilot/providers/equivalence_forensics.py) | 有 | 有 |  |
| [`providers.metadata_capture_suspension_v0_2`](../src/crypto_autopilot/providers/metadata_capture_suspension_v0_2.py) | 有 |  |  |
| [`research.bitget_macd_validation`](../src/crypto_autopilot/research/bitget_macd_validation.py) | 有 | 有 |  |
| [`research.experiment_registry`](../src/crypto_autopilot/research/experiment_registry.py) | 有 |  |  |
| [`research.pilot_evidence`](../src/crypto_autopilot/research/pilot_evidence.py) | 有 | 有 |  |
| [`research.pionex_asset_classification_verifier_v0_1`](../src/crypto_autopilot/research/pionex_asset_classification_verifier_v0_1.py) | 有 | 有 |  |
| [`research.pionex_universe_execution_v0_1`](../src/crypto_autopilot/research/pionex_universe_execution_v0_1.py) | 有 | 有 |  |
| [`research.shadow_feature_coverage_v0_1`](../src/crypto_autopilot/research/shadow_feature_coverage_v0_1.py) | 有 |  | 有 |
| [`research.shadow_schedule_cadence_v0_1`](../src/crypto_autopilot/research/shadow_schedule_cadence_v0_1.py) | 有 |  |  |
| [`storage.historical_backfill`](../src/crypto_autopilot/storage/historical_backfill.py) | 有 | 有 |  |
| [`storage.layout`](../src/crypto_autopilot/storage/layout.py) | 有 | 有 |  |
| [`storage.m1a_dataset`](../src/crypto_autopilot/storage/m1a_dataset.py) | 有 | 有 |  |
| [`training.effective_signal_audit_v0_1`](../src/crypto_autopilot/training/effective_signal_audit_v0_1.py) | 有 | 有 |  |
| [`training.shadow_ablation`](../src/crypto_autopilot/training/shadow_ablation.py) | 有 | 有 |  |
| [`training.threshold_diagnostics`](../src/crypto_autopilot/training/threshold_diagnostics.py) | 有 | 有 |  |

## SState 相關（4 個）

沒有歷史資料可用。`AGENTS.md` 規定只能透過轉接程式整合 SState，所以先不建議動。

| 程式 | 測試 | 指令檔 | 設定或收據 |
| --- | :-: | :-: | :-: |
| [`history.replay_readiness`](../src/crypto_autopilot/history/replay_readiness.py) | 有 |  |  |
| [`history.sstate`](../src/crypto_autopilot/history/sstate.py) | 有 |  |  |
| [`sstate_adapter`](../src/crypto_autopilot/sstate_adapter.py) |  |  |  |
| [`sstate_evidence`](../src/crypto_autopilot/sstate_evidence.py) | 有 |  |  |

## 寫好但沒接上的研究功能（34 個）

有些對新分析師可能有用，例如多週期、突破、VWAP、清算，以及避免倖存者偏差的幣種與流動性檢查。先看用不用得到，再決定。

| 程式 | 測試 | 指令檔 | 設定或收據 |
| --- | :-: | :-: | :-: |
| [`features.breakout`](../src/crypto_autopilot/features/breakout.py) | 有 |  |  |
| [`features.multi_timeframe`](../src/crypto_autopilot/features/multi_timeframe.py) | 有 |  |  |
| [`features.vwap_research`](../src/crypto_autopilot/features/vwap_research.py) | 有 |  |  |
| [`history.admission`](../src/crypto_autopilot/history/admission.py) | 有 |  |  |
| [`history.liquidity`](../src/crypto_autopilot/history/liquidity.py) | 有 |  |  |
| [`history.universe`](../src/crypto_autopilot/history/universe.py) | 有 | 有 |  |
| [`operator_messaging_v0_1`](../src/crypto_autopilot/operator_messaging_v0_1.py) | 有 | 有 |  |
| [`operator_status_resolver_v0_1`](../src/crypto_autopilot/operator_status_resolver_v0_1.py) | 有 | 有 |  |
| [`paper.conditional_write_v0_1`](../src/crypto_autopilot/paper/conditional_write_v0_1.py) | 有 |  |  |
| [`research.causal_prefix_replay_v0_1`](../src/crypto_autopilot/research/causal_prefix_replay_v0_1.py) | 有 |  |  |
| [`research.context`](../src/crypto_autopilot/research/context.py) | 有 |  |  |
| [`research.contextual_edge`](../src/crypto_autopilot/research/contextual_edge.py) | 有 |  |  |
| [`research.decision_classification_v0_1`](../src/crypto_autopilot/research/decision_classification_v0_1.py) | 有 |  |  |
| [`research.evaluation_integrity`](../src/crypto_autopilot/research/evaluation_integrity.py) | 有 |  |  |
| [`research.external_market_context_v0_1`](../src/crypto_autopilot/research/external_market_context_v0_1.py) | 有 |  |  |
| [`research.frozen_trials_v0_1`](../src/crypto_autopilot/research/frozen_trials_v0_1.py) |  | 有 |  |
| [`research.liquidation_coverage_sensitivity_v0_1`](../src/crypto_autopilot/research/liquidation_coverage_sensitivity_v0_1.py) | 有 |  |  |
| [`research.liquidation_cross_venue_gate_v0_1`](../src/crypto_autopilot/research/liquidation_cross_venue_gate_v0_1.py) | 有 |  |  |
| [`research.liquidation_quality_context_v0_1`](../src/crypto_autopilot/research/liquidation_quality_context_v0_1.py) | 有 |  |  |
| [`research.liquidation_sensitivity_scenario_runner_v0_1`](../src/crypto_autopilot/research/liquidation_sensitivity_scenario_runner_v0_1.py) | 有 |  | 有 |
| [`research.liquidation_synthetic_degradation_v0_1`](../src/crypto_autopilot/research/liquidation_synthetic_degradation_v0_1.py) | 有 |  |  |
| [`research.opportunity_research_adapter_v0_1`](../src/crypto_autopilot/research/opportunity_research_adapter_v0_1.py) | 有 |  |  |
| [`research.parameter_sweep`](../src/crypto_autopilot/research/parameter_sweep.py) | 有 |  |  |
| [`research.prefetched_derivatives_context_v0_1`](../src/crypto_autopilot/research/prefetched_derivatives_context_v0_1.py) | 有 |  |  |
| [`research.resource_planning`](../src/crypto_autopilot/research/resource_planning.py) | 有 |  |  |
| [`research.statistical_edge_gate`](../src/crypto_autopilot/research/statistical_edge_gate.py) | 有 |  |  |
| [`research.strategy_scorecard_v0_1`](../src/crypto_autopilot/research/strategy_scorecard_v0_1.py) | 有 | 有 | 有 |
| [`research.stress_comparison_v0_1`](../src/crypto_autopilot/research/stress_comparison_v0_1.py) | 有 |  |  |
| [`research.technical_confluence_v0_1`](../src/crypto_autopilot/research/technical_confluence_v0_1.py) | 有 |  |  |
| [`research.tradingagents_challenger`](../src/crypto_autopilot/research/tradingagents_challenger.py) | 有 |  | 有 |
| [`research.venue_local_liquidation_summary_v0_1`](../src/crypto_autopilot/research/venue_local_liquidation_summary_v0_1.py) | 有 |  |  |
| [`strategy_family_validation`](../src/crypto_autopilot/strategy_family_validation.py) | 有 | 有 |  |
| [`toolkit.descriptive_context_v0_1`](../src/crypto_autopilot/toolkit/descriptive_context_v0_1.py) | 有 |  | 有 |
| [`toolkit.statistical_crosscheck_v0_1`](../src/crypto_autopilot/toolkit/statistical_crosscheck_v0_1.py) | 有 |  |  |
