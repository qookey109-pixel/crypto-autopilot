"""Edge validation V0.2: V0.1 with one changed hurdle for the deflated Sharpe ratio.

V0.1 scales the best Sharpe that luck can give by the spread between all trials. Trials that
lose to costs widen that spread, so the hurdle rose to a yearly Sharpe of 4 to 6 on recorded
runs. V0.2 uses the sampling error of a strategy without skill instead. Every other check and
every limit stays as in V0.1, whose files are frozen by their receipt.
"""

from __future__ import annotations

import math
from statistics import NormalDist
from typing import Any, Mapping

from crypto_autopilot import strategy_edge_validation as v0_1

SCHEMA = "strategy_edge_validation_v0_2"
FAILED = "deflated_sharpe_below_probability_gate"
EULER_GAMMA = 0.5772156649015329


def policy_from_dict(payload: Mapping[str, Any]) -> v0_1.EdgeValidationPolicy:
    changed = payload.get("changed_method") or {}
    if payload.get("schema_version") != SCHEMA or changed.get("trial_spread") != "SAMPLING_ERROR":
        raise v0_1.EdgeValidationError("unsupported strategy edge validation policy")
    return v0_1.policy_from_dict({**payload, "schema_version": "strategy_edge_validation_v0_1"})


def luck_hurdle(trial_count: int, observations: int) -> float:
    """Expected best daily Sharpe among independent trials that all have no skill."""

    normal = NormalDist()
    first = normal.inv_cdf(1.0 - 1.0 / trial_count)
    second = normal.inv_cdf(1.0 - 1.0 / (trial_count * math.e))
    return ((1.0 - EULER_GAMMA) * first + EULER_GAMMA * second) / math.sqrt(observations - 1)


def replace_luck_hurdle(
    report: Mapping[str, Any], *, observations: int, policy: v0_1.EdgeValidationPolicy
) -> dict[str, Any]:
    """Judge the deflated Sharpe ratio of a V0.1 report again with the V0.2 hurdle."""

    reasons = [r for r in report["reasons"] if r not in (FAILED, "all_frozen_edge_gates_pass")]
    methods = dict(report["methods"])
    if "deflated_sharpe" in methods:
        old = methods["deflated_sharpe"]
        sharpe, kurtosis = old["selected_periodic_sharpe"], old["selected_kurtosis"]
        variance = 1.0 - old["selected_skewness"] * sharpe + (kurtosis - 1.0) / 4.0 * sharpe**2
        hurdle = luck_hurdle(old["trial_count"], observations)
        z_score = (sharpe - hurdle) * math.sqrt(observations - 1) / math.sqrt(variance)
        probability = NormalDist().cdf(z_score)
        methods["deflated_sharpe"] = {
            **old,
            "method": "deflated_sharpe_ratio_sampling_error_hurdle",
            "probability": probability,
            "z_score": z_score,
            "expected_maximum_periodic_sharpe": hurdle,
            "v0_1_probability": old["probability"],
            "v0_1_expected_maximum_periodic_sharpe": old["expected_maximum_periodic_sharpe"],
        }
        if probability < 1.0 - policy.alpha:
            reasons.append(FAILED)
    verdict = v0_1.EdgeVerdict.REJECT if reasons else v0_1.EdgeVerdict.PASS
    return {
        **report,
        "schema": "qookey-strategy-edge-validation-report-v0.2",
        "verdict": verdict.value,
        "reasons": reasons or ["all_frozen_edge_gates_pass"],
        "methods": methods,
    }
