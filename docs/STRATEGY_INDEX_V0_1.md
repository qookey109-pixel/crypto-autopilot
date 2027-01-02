# Strategy Index V0.1

The project has one Paper baseline and several non-authoritative research layers.
They are not interchangeable and are not added together into an invented score.

| Layer | Source | Current state | Purpose |
| --- | --- | --- | --- |
| Risk limits | `config/strategy_v0_1.json` | PAPER | only its risk limits are used. The SState admission, 100-point score and exits of the old baseline were [retired](STRATEGY_V0_1.md) on 2026-12-25, because 45 of the 100 points need SState history that does not exist |
| Score models | `config/score_models_v0_1.json` | STOPPED | stopped and removed on 2027-01-01 at the owner's request; 48 versions of a new 100-point score from Pionex data, each on virtual money beside a random twin, from 2026-12-26 ([details](SCORE_MODELS_V0_1.md)) |
| Seven analysts | `config/research_seven_v0_1.json` | RESEARCH_ONLY | Analysts modelled on the public methods of known traders, each with its own rules, listed knowledge, virtual money and branch. CryptoCred, AOA and Brandt start on 2027-01-03, each as a playbook and as a single method, together with GCR, Sam and Arthur Hayes, who buys only while the dollar liquidity of the Federal Reserve allows it. A second version of Sam with the methods of 2026 runs beside them, and richmanbtc with trees that were trained once on Binance history before 2025-08. Each of the seven has a main account that handles its money as the trader described in public; the others stand beside it to compare with. An eighth, top, hears the seven and has two ideas of its own ([details](RESEARCH_SEVEN_V0_1.md)) |
| High-risk contracts | `config/high_risk_contracts_v0_1.json` | RESEARCH_ONLY | Three plain ideas at 3, 5 and 10 times leverage beside 60 random accounts, and an unleveraged mix of three league analysts, on virtual money from 2026-12-28 ([details](HIGH_RISK_CONTRACTS_V0_1.md)) |
| Fixed-risk pullback | `config/fixed_risk_pullback_v0_1.json` | RESEARCH_ONLY | A pullback in strong coins that risks half a percent on each trade, beside 20 random accounts, on virtual money from 2026-12-30 ([details](HIGH_RISK_CONTRACTS_V0_1.md#冠軍回檔)) |
| Paper successor | `config/post_window_paper_training_v0_2.json` | PREPARED_WAITING_FOR_HOLDOUT_AUTHORITY | resume current-market simulation with the existing broker after the scientific access gates are satisfied |
| Technical analysis | `config/technical_analysis_v0_2.json` | RESEARCH_ONLY | causal 4H/60M/15M indicators and market structure |
| Knowledge base | `knowledge/index.json` | RESEARCH_ONLY | candlesticks, chart patterns, base strategies and indicators as rule files with tested code; no entry has passed a historical test and no analyst or Paper job uses them ([details](KNOWLEDGE_BASE_V0_1.md)) |
| Shadow ablation | `config/binance_spot_shadow_v0_6.json` | PREPARED_NOT_ACTIVE | compare eight feature groups without automatic promotion |
| Research loop | `config/strategy_research_loop_v0_1.json` | PREPARED_RESEARCH_ONLY | 120 preregistered candidates over four families and three horizons |
| Strategy generation | `config/strategy_generation_v0_1.json` (BTC, ETH, SOL), `config/strategy_generation_v0_2.json` (all Pionex coins) | RESEARCH_ONLY | draw new ideas from a fixed list, screen them on synthetic candles and record every one; submits at most 24 candidates per batch under the trial cap of that history |
| Edge validation | `config/strategy_edge_validation_v0_1.json` | PREPARED_RESEARCH_ONLY | six anti-overfitting and disjoint-validation methods |
| Edge validation, corrected | `config/strategy_edge_validation_v0_2.json` | OWNER_APPROVED_RESEARCH_ONLY | the same six methods and limits; losing trials no longer raise the luck hurdle. All-coin plans without a result use it ([receipt](../research/receipts/2026-12-22-strategy-edge-validation-v0-2-authority.json)) |
| Parameter sweep | `config/strategy_parameter_sweep_v0_1.json` | FRAMEWORK_ONLY | protocol only; candidate values and split are still undefined |
| Similar situations | `docs/SIMILAR_SITUATIONS_V0_1.md` | REJECTED | one check of choosing with or against the trend by the 50 most similar 30-day price paths, Binance spot 2021-01 to 2025-07; right in 52.5 percent of 1,821 answers and no better than always following the trend, so it is information only |
| Trendline reversal | `config/trendline_reversal_evaluation_plan_v0_1.json` | REJECTED | one all-coin evaluation of the livestream method of the 2140 channel; no candidate made money in both years |
| Hedged funding | `config/hedged_funding_plan_v0_1.json` | REJECTED | one test of buying a coin on Pionex spot and shorting its perpetual to earn funding, 2023-08 to 2025-07; earned 5.1 percent in two years, less than holding the same hedge all the time |
| Hedged funding, ten slots | `config/funding_portfolio_earlier_years_plan_v0_1.json` | REJECTED | one test of the same hedge in one account that takes the coins with the highest funding, Binance 2020-08 to 2023-07; passed nine of ten checks, but lost 0.2 percent in the last year, so hedged funding is closed |
| Hedged funding, new prices | `config/hedged_funding_forward_plan_v0_1.json` | WAITING_FOR_NEW_PRICES | the same version with ten slots once more, on Pionex prices from 2027-01 to 2027-06 that did not exist when the plan was fixed; it runs once after the window ends |
| Funding gap of two exchanges | `config/venue_funding_gap_plan_v0_1.json` | REJECTED | one test of holding a coin short on the exchange with the higher funding and long on the other, Binance and Hyperliquid 2023-08 to 2025-07; it earned 10.7 and 1.7 percent in the two years and passed nine of the ten checks, but with the higher stress costs it lost 0.9 percent in total |
| Coin rotation | `config/coin_rotation_plan_v0_1.json` | REJECTED | one test of holding the strongest Pionex coins while Bitcoin rises, 2023-08 to 2025-07; the ranking beat random coins, but the account lost money in the second year and fell 70 percent from its peak |
| Coin long and short | `config/coin_long_short_plan_v0_1.json` | REJECTED | one test of buying the strongest and shorting the weakest coins, Binance 2020-08 to 2023-07; the market risk was gone, but it earned money only in the first year and the ranking did not beat random coins |
| Funding rank | `config/funding_rank_plan_v0_1.json` | REJECTED | one test of buying the coins with the lowest funding and shorting those with the highest, Binance 2020-08 to 2023-07; the ranking beat random coins and passed six of eight checks, but nearly all profit came from the first year and the last year lost 2.7 percent |
| Learned rank | `config/learned_rank_plan_v0_1.json` | REJECTED | one test of a model that learns each day which of 28 price and volume signals ranked the coins well, then buys the best fifth and shorts the worst, Binance 2020-08 to 2023-07; passed seven of eight checks and earned money in every year, but the profit missed the limit for a ninth version on these years (p-value 0.023, limit 0.0056) |
| Learned rank, later years | `config/learned_rank_later_years_plan_v0_1.json` | REJECTED | one more test of the same unchanged version, Binance 2020-08 to 2025-07; on the two years that it had not seen it lost 17.6 and 24.4 percent and chose worse than chance, so the idea is closed on all history |
| New listing short | `config/new_listing_short_plan_v0_1.json` | REJECTED | one test of selling every new perpetual short for 14 days against the same amount of older coins, Binance 2020-08 to 2025-07; earned 187.7 percent and money in four of five years, but lost 7.3 percent in 2023-08 to 2024-07 and missed both limits for chance of an eleventh test (p-values 0.013 and 0.025, limit 0.0045) |
| Order flow rank | `config/order_flow_rank_plan_v0_1.json` | REJECTED | one test of buying the coins that takers bought most beyond their price and shorting the opposite ones, Binance 2020-08 to 2025-07; earned 101.5 percent and the ranking beat random coins, but nearly all of it came from the first two years and two of the last three lost money, so six of eight checks passed |
| Crash rebound | `config/crash_rebound_plan_v0_1.json` | REJECTED | one test of buying every coin that lost 4 percent within half an hour and selling it 24 hours later, Binance 2020-08 to 2025-07; the average trade earned 0.8 percent after costs, but most crashes come together and the account has ten places, so it lost 65.0 percent and earned money only in the first year |
| Low-volume reversal | `config/low_volume_reversal_plan_v0_1.json` | REJECTED | one test of buying the coins that fell yesterday on little trading and shorting those that rose on little trading, for one day and with extra slippage, Binance 2020-08 to 2025-07; it lost between 58 and 68 percent in every year, and even before costs its coins did no better than random ones |
| Dynamic grid | `config/dynamic_grid_plan_v0_1.json` | REJECTED | a control: one run of a grid on Bitcoin and Ether that restarts whenever the price leaves it, Binance 2020-08 to 2025-07; it earned 362.0 percent, but holding both coins earned 494.2 percent with a better return for its swings, and it fell 74.5 percent from its peak |
| Score models on past prices | `config/score_models_history_plan_v0_1.json` | REJECTED | the 48 score models of the paper contest compared on Binance 2020-08 to 2023-07; 46 lost money, none earned money in every year and the best random twin earned far more than the best model, so none was selected and 2023-08 to 2025-07 stayed closed |
| Trend ensemble | `config/trend_ensemble_plan_v0_1.json` | REJECTED | one test of trends of nine lengths with a trailing stop and no profit target, Binance 2020-08 to 2023-07; it lost far less than holding the same coins, but earned money only in the first year and chance explains the profit as well |
| Daily trendline break | `config/trendline_break_earlier_years_plan_v0_1.json` | REJECTED | one test of the daily trendline break without the RSI condition on Binance 2020-08 to 2023-07; a small profit that chance explains as well |
| 4H volume thrust | `config/volume_thrust_earlier_years_plan_v0_1.json` | REJECTED | one test of the best idea of the first generated Pionex batch on Binance 2020-08 to 2023-07; earned money only in the first of three years |
| 2140 short and grid | `config/channel_2140_methods_evaluation_plan_v0_1.json` | REJECTED | one all-coin evaluation of shorts after a failed breakout and of bounded range grids; adds both position types beside the long-only engine; no group qualified |
| TradingAgents challenger | `config/tradingagents_research_challenger_v0_1.json` | PREPARED_RESEARCH_ONLY | normalize point-in-time multi-agent research as descriptive context; no upstream execution or trading authority |
| Daily Opportunity Engine | `config/daily_opportunity_engine_v0_1.json` | PREPARED_RESEARCH_ONLY | multi-asset attention selector; DIRECTIONAL and RANGE_EXTREMITY profiles; may return NO_CANDIDATE |
| Strategy Router | `config/strategy_router_v0_1.json` | PREPARED_RESEARCH_ONLY | map one selected asset to zero or more compatible strategy families or NO_TRADE |
| Multi-Strategy Library | `config/strategy_library_v0_1.json` | PREPARED_RESEARCH_ONLY | canonical six-family registry and lifecycle/authority metadata used by Strategy Router |
| Strategy Family Validation | `config/strategy_family_validation_v0_1.json` | PREPARED_RESEARCH_ONLY | aggregate existing Edge PASS evidence into cross-asset/cross-regime family generalization review without ranking or promotion |
| Strategy Research Scorecard / Ranking | `config/strategy_research_scorecard_v0_1.json` | PREPARED_RESEARCH_RANKING_ONLY | rank governed family evidence for research-review priority only; no winner selection, automatic strategy selection, sizing or execution authority |
| Risk / Position Sizing | `config/risk_position_sizing_v0_1.json` | PREPARED_RESEARCH_ONLY | preserve upstream stop, separate target vs realized risk, and bound notional by leverage/notional constraints without order authority |
| Portfolio Admission | `config/portfolio_admission_v0_1.json` | PREPARED_RESEARCH_PAPER_ONLY | evaluate explicit multi-asset/multi-strategy baskets against total-risk, concentration, overlap and gross-notional gates without ranking or subset optimization |
| Paper Execution | `config/paper_execution_v0_1.json` | PREPARED_PAPER_ONLY | bind validated family lineage and approved risk notional into deterministic idempotent Repository Paper Broker LONG intents; no automatic/live execution |
| Paper Fill / Order Lifecycle | `config/paper_fill_lifecycle_v0_1.json` | PREPARED_PAPER_SIMULATION_ONLY | simulate causal LONG fills, partial fills, slippage, fees and stop/target lifecycle from accepted paper intents; normalized liquidity only, no live execution |
| Paper Account / Position State | `config/paper_account_state_v0_1.json` | PREPARED_PAPER_STATE_ONLY | rebuild immutable cash/equity/open-position state from lifecycle evidence and marks; export current open exposure back to Portfolio Admission |
| Paper Cycle Orchestrator | `config/paper_cycle_orchestrator_v0_1.json` | PREPARED_MANUAL_CYCLE_ONLY | rebuild current account context, evaluate one explicit basket, and prepare all-or-none paper intents without broker submission or lifecycle execution |
| Paper Submission Session | `config/paper_submission_session_v0_1.json` | PREPARED_EXPLICIT_PAPER_SUBMISSION_ONLY | require exact cycle-id confirmation and complete-basket preflight before idempotent in-memory PaperBroker submission; no scheduling/persistence/live path |
| Paper Lifecycle Batch | `config/paper_lifecycle_batch_v0_1.json` | PREPARED_EXPLICIT_PAPER_LIFECYCLE_BATCH_ONLY | require exact session-id confirmation and complete accepted-basket lifecycle inputs; reuse existing Lifecycle engine and emit Account-ready records without provider/persistence/live path |
| Paper Account Advance | `config/paper_account_advance_v0_1.json` | PREPARED_EXPLICIT_ACCOUNT_REMATERIALIZATION_ONLY | require exact batch-id confirmation, replace latest lifecycle record by intent, rematerialize account, and emit next account input without persistence/live path |
| Paper Loop Checkpoint | `config/paper_loop_checkpoint_v0_1.json` | PREPARED_PORTABLE_HANDOFF_ONLY | require exact advance-id confirmation, rematerialize next account, reconcile exposure and package deterministic next-cycle handoff without persistence/live path |
| Paper Loop Resume | `config/paper_loop_resume_v0_1.json` | PREPARED_EXPLICIT_MANUAL_RESUME_ONLY | require exact checkpoint-id confirmation, validate account/policy/exposure lineage and reuse the existing Paper Cycle engine without submission/persistence/live path |
| Paper Loop Integrity / Multi-Cycle Replay | `config/paper_loop_integrity_v0_1.json` | PREPARED_AUDIT_ONLY | audit 2–8 complete forward rounds, recompute all stage ids, require exact Checkpoint chaining and deterministic transcript replay without executing or ranking strategies |
| Paper Loop Run Package / Transcript | `config/paper_loop_run_package_v0_1.json` | PREPARED_PORTABLE_AUDIT_PACKAGE_ONLY | re-audit Integrity transcript, bind complete proof/stage manifest/terminal Checkpoint into deterministic portable JSON; package is not execution authority |
| Paper Run Package Artifact Export | `config/paper_run_package_artifact_export_v0_1.json` | PREPARED_SECONDARY_AUDIT_EXPORT_ONLY | re-verify a Run Package and prepare canonical package/manifest/SHA evidence for manual GitHub Artifact upload; Artifact never becomes execution authority |
| Live Paper Simulation | `config/live_paper_simulation_v0_1.json` | PREPARED_LIVE_PAPER_SIMULATION | allow public Pionex market data and tick-by-tick paper lifecycle/account/checkpoint progress; private API, real-money orders and real live trading remain false |
| Live Paper Run Coordinator | `config/live_paper_run_coordinator_v0_1.json` | PREPARED_EXPLICIT_PERSISTENT_COORDINATION_ONLY | chain verified Live Paper ticks into restartable append-only run steps and committed-request replay; manual-only, no auto candidate/Scorecard selection, no real orders |
| Live Paper Run Recovery / Reconciliation | `config/live_paper_run_recovery_v0_1.json` | PREPARED_AUDIT_AND_RESULT_SEAL_REPAIR_ONLY | audit persisted run chains and repair only missing immutable request-result seals after complete state/tick/step verification; no provider replay or state mutation |
| Paper Run Store | `config/paper_run_store_v0_1.json` | PREPARED_PAPER_EVIDENCE_PERSISTENCE | persist deterministic paper state/evidence through Local JSON or existing Cloudflare R2 adapter; stored objects never become execution authority |

## Analysis flow

```text
SState context gate
        ↓
technical entry-quality gate
        ↓
Repository Paper evidence
        ↓
research registry + Edge checks + family validation
        ↓
research Scorecard / priority ranking
        ↓
cost/risk audit + human review eligibility only
```

The dashboard strategy page is generated by
`scripts/build_strategy_projection.py`. It reads the governed projection inputs
for that surface and fails closed if provider, R2, holdout, promotion or trading
authority appears. The product-stage selector/library/validation contracts above
are separate research architecture and are not silently added to the dashboard
entry score.
The checked-in `web/data/strategy.json` is a fixture with `authority=false`;
Pages rebuilds it during deployment.

No strategy parameter, SHORT score, model-promotion rule or live authority is
changed by this index. The Paper successor is an execution-readiness contract,
not a seventh score or a strategy promotion.

The TradingAgents challenger is also not a new strategy score. Its upstream
rating and report hashes may be evaluated only as comparable research evidence;
they cannot replace the canonical strategy, Risk Engine or Paper Broker.

The product-stage Daily Opportunity Engine, Strategy Router, Multi-Strategy
Library and Risk / Position Sizing layer are selectors/registries/planners rather
than additional entry-score components.
Their outputs must not be added to the Paper baseline score. Router family names
come from the governed strategy library registry, and a family remains
research-only until separate multi-asset/generalization evidence supports a
later lifecycle transition.
